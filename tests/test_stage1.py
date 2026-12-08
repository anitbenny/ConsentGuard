import json
import pytest
from cryptography.exceptions import InvalidSignature
from common.crypto_utils import b64u, b64u_dec, canon, jws_sign, jws_verify, pub_b64
from common.request_sig import request_message, signed_headers, verify_request_sig
from config import Settings


def test_round_trip_and_tamper(key):
    claims = {"iss": "cg-consent-service", "nbf": 1, "exp": 2}
    token = jws_sign(claims, key)
    assert jws_verify(token, {"cs-key-1": key.public_key()}) == claims
    h, p, s = token.split(".")
    with pytest.raises(InvalidSignature):
        jws_verify(f'{h}.{b64u(canon(dict(claims, exp=3)))}.{s}', {"cs-key-1": key.public_key()})


@pytest.mark.parametrize("kind", ["iss", "kid", "none", "typ", "malformed", "missing_kid", "bad_time", "bool_time"])
def test_token_rejections(key, kind):
    claims = {"iss": "cg-consent-service", "nbf": 1, "exp": 2}
    if kind == "iss":
        claims["iss"] = "evil"
    if kind == "bad_time":
        claims["exp"] = "2"
    if kind == "bool_time":
        claims["exp"] = True
    token = jws_sign(claims, key, "evil" if kind == "kid" else "cs-key-1")
    if kind in {"none", "typ", "missing_kid"}:
        h, p, s = token.split(".")
        header = json.loads(b64u_dec(h))
        if kind == "none":
            header["alg"] = "none"
        elif kind == "typ":
            header["typ"] = "other"
        else:
            del header["kid"]
        token = f"{b64u(canon(header))}.{p}.{s}"
    if kind == "malformed":
        token += ".extra"
    with pytest.raises(ValueError):
        jws_verify(token, {"cs-key-1": key.public_key()})


def test_full_request_binding(key):
    args = ["GET", "/data/P001", {"fields": "address", "purpose": "delivery"}, b"body", "token", "nonce", 123]
    base = request_message(*args)
    variants = ["POST", "/data/P002", {"fields": "pin"}, b"other", "other-token", "other-nonce", 124]
    for i, value in enumerate(variants):
        changed = args.copy()
        changed[i] = value
        assert request_message(*changed) != base
    headers = signed_headers(key, *args[:5])
    verify_args = [pub_b64(key), *args[:5], headers["X-Nonce"], headers["X-Ts"], headers["X-Req-Sig"]]
    assert verify_request_sig(*verify_args)
    verify_args[4] = b"tampered"
    assert not verify_request_sig(*verify_args)


def test_call_time_settings(monkeypatch):
    monkeypatch.setenv("STACK_ID", "2")
    cfg = Settings.from_env()
    assert (cfg.consent_port, cfg.proc_ports["delivery"], cfg.proc_ports["analytics"]) == (8020, 8121, 8122)
    monkeypatch.setenv("STACK_ID", "3")
    assert Settings.from_env().consent_port == 8030
