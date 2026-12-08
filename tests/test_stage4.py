import time
from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from common.crypto_utils import jws_sign, pub_b64
from common.request_sig import signed_headers
from consent_service.status_list import LIST_ID, StatusList
from pep.hardened import hardened_check
from pep.nonce_store import NonceStore
from pep.status_client import StatusClient
from pep.types import Deny, Req, StatusView


@pytest.fixture
def pep_case(key, tmp_path):
    issuer = Ed25519PrivateKey.generate()
    now = int(time.time())
    claims = {"iss": "cg-consent-service", "sub": "P001", "aud": "delivery", "purpose": "delivery",
              "data_categories": ["address"], "nbf": now - 1, "exp": now + 100,
              "cnf": {"x": pub_b64(key)}, "status": {"list_id": LIST_ID, "index": 0}}
    view = StatusView(LIST_ID, 0, "hash", bytes(16384), now + 60, now)
    context = SimpleNamespace(processor_id="delivery", trusted_keys={"cs-key-1": issuer.public_key()},
                              nonces=NonceStore(tmp_path / "pep.db"), status=SimpleNamespace(list_id=LIST_ID, get=lambda now: view))

    def request(changes=None, purpose="delivery", fields="address"):
        token = jws_sign(dict(claims, **(changes or {})), issuer)
        query = {"purpose": purpose, "fields": fields}
        headers = signed_headers(key, "GET", "/data/P001", query, b"", token)
        return Req("GET", "/data/P001", query, b"", "P001", int(headers["X-Ts"]), headers["X-Nonce"],
                   headers["X-Req-Sig"], token, purpose, fields.split(","))
    return context, request, view


@pytest.mark.parametrize("change,reason", [({"aud": "analytics"}, "aud"), ({"exp": 1}, "time"),
    ({"nbf": 9999999999}, "time"), ({"sub": "P002"}, "subject"),
    ({"status": {"list_id": "other", "index": 0}}, "status_list")])
def test_token_steps(pep_case, change, reason):
    ctx, request, _ = pep_case
    req = request(change)
    with pytest.raises(Deny, match=f"^{reason}$"):
        hardened_check(req.token, req, time.time(), ctx)


def test_replay(pep_case):
    ctx, request, _ = pep_case
    req = request()
    assert hardened_check(req.token, req, time.time(), ctx)["sub"] == "P001"
    with pytest.raises(Deny, match="^replay$"):
        hardened_check(req.token, req, time.time(), ctx)


@pytest.mark.parametrize("field,value", [("query", {"purpose": "delivery", "fields": "pin"}),
                                         ("body", b"changed"), ("path", "/data/P002"), ("sig", "invalid")])
def test_request_tamper_does_not_consume_nonce(pep_case, field, value):
    ctx, request, _ = pep_case
    req = request()
    with pytest.raises(Deny, match="^pop$"):
        hardened_check(req.token, replace(req, **{field: value}), time.time(), ctx)
    assert hardened_check(req.token, req, time.time(), ctx)


def test_old_signed_timestamp(pep_case, key):
    from common.crypto_utils import b64u
    from common.request_sig import request_message
    ctx, request, _ = pep_case
    req = request()
    req.ts -= 120
    req.sig = b64u(key.sign(request_message(req.method, req.path, req.query, req.body, req.token, req.nonce, req.ts)))
    with pytest.raises(Deny, match="^replay$"):
        hardened_check(req.token, req, time.time(), ctx)


@pytest.mark.parametrize("purpose,fields,reason", [("marketing", "address", "purpose"), ("delivery", "pin", "fields")])
def test_scope(pep_case, purpose, fields, reason):
    ctx, request, _ = pep_case
    req = request(purpose=purpose, fields=fields)
    with pytest.raises(Deny, match=f"^{reason}$"):
        hardened_check(req.token, req, time.time(), ctx)


def test_revoked(pep_case):
    ctx, request, view = pep_case
    bits = StatusList()
    bits.revoke(0)
    view.bits = bytes(bits.bits)
    req = request()
    with pytest.raises(Deny, match="^revoked$"):
        hardened_check(req.token, req, time.time(), ctx)


def test_rollback_fork_cache_and_restart(tmp_path, key, monkeypatch):
    path = tmp_path / "pep.db"
    client = StatusClient("http://invalid", key.public_key(), path)
    now = time.time()
    accepted = StatusView(LIST_ID, 5, "hash5", bytes(16384), int(now) + 60, now)
    monkeypatch.setattr(client, "_fetch", lambda now: accepted)
    assert client.get(now, force=True) == accepted
    monkeypatch.setattr(client, "_fetch", lambda now: replace(accepted, version=4))
    with pytest.raises(Deny, match="rollback"):
        client.get(now, force=True)
    assert client.cache is accepted
    client.close()
    restarted = StatusClient("http://invalid", key.public_key(), path)
    try:
        assert restarted.persisted() == (5, "hash5")
        monkeypatch.setattr(restarted, "_fetch", lambda now: replace(accepted, version=4))
        with pytest.raises(Deny, match="rollback"):
            restarted.get(now)
        monkeypatch.setattr(restarted, "_fetch", lambda now: replace(accepted, body_sha256="fork"))
        with pytest.raises(Deny, match="status_fork"):
            restarted.get(now)
        assert restarted.cache is None
    finally:
        restarted.close()


@pytest.mark.parametrize("mode", ["open", "closed"])
def test_outage_policy(tmp_path, key, monkeypatch, mode):
    client = StatusClient("http://invalid", key.public_key(), tmp_path / "pep.db", ttl=0, fail_mode=mode)
    def unavailable(now):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(client, "_fetch", unavailable)
    try:
        if mode == "closed":
            with pytest.raises(Deny, match="cm_down"):
                client.get(time.time())
        else:
            assert client.get(time.time()) is None
        monkeypatch.setattr(client, "_fetch", lambda now: (_ for _ in ()).throw(ValueError("bad signature")))
        with pytest.raises(Deny, match="status_sig"):
            client.get(time.time())
    finally:
        client.close()
