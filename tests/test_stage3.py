import json
import pytest
from common.crypto_utils import b64u_dec, jws_verify, pub_from_b64
from consent_service.status_list import StatusList


@pytest.mark.parametrize("change,status", [({"sid": ""}, 401), ({"action": "decline"}, 403),
    ({"notice_version": 2}, 403), ({"categories": ["address"]}, 403), ({"aud": "delivery"}, 403),
    ({"purpose": "marketing"}, 403), ({"holder_pub": "bad"}, 400), ({"categories": []}, 403)])
def test_consent_validation(api, consent_request, change, status):
    response = api.post("/consent", json=dict(consent_request, **change))
    assert response.status_code == status
    assert not api.app.state.db.query("SELECT * FROM tokens")


def test_expired_session(api, consent_request):
    with api.app.state.db.transaction() as conn:
        conn.execute("UPDATE sessions SET exp=0")
    assert api.post("/consent", json=consent_request).status_code == 401


def test_receipt_traceability_and_independent_withdrawal(api, consent_request):
    analytics = api.post("/consent", json=consent_request).json()
    delivery = api.post("/consent", json=dict(consent_request, purpose="delivery", aud="delivery", categories=["address"])).json()
    pub = pub_from_b64(api.get("/.well-known/jwks.json").json()["keys"]["cs-key-1"])
    claims = [jws_verify(result["token"], {"cs-key-1": pub}) for result in (analytics, delivery)]
    a, d = claims
    assert a["status"]["index"] != d["status"]["index"]
    assert a["consent_event"] == analytics["event_hash"]
    assert a["cnf"]["x"] == consent_request["holder_pub"]
    pub.verify(b64u_dec(analytics["receipt"]), bytes.fromhex(analytics["event_hash"]))
    assert api.app.state.service.check_token_has_event(analytics["token"])
    other_sid = api.post("/login", json={"pid": "P002"}).json()["sid"]
    url = f'/consent/{analytics["event"]["event_id"]}/withdraw'
    assert api.post(url, json={"sid": other_sid}).status_code == 403
    response = api.post(url, json={"sid": consent_request["sid"]})
    assert response.status_code == 200
    assert response.json()["state"] == "propagation_pending"
    status = api.app.state.db.status()
    assert StatusList.is_revoked(status.bits, a["status"]["index"])
    assert not StatusList.is_revoked(status.bits, d["status"]["index"])
    api.post(url, json={"sid": consent_request["sid"]})
    assert api.app.state.db.status().version == status.version  # Idempotent retry.


def test_authenticated_ack_and_legal_annotation(api, consent_request):
    result = api.post("/consent", json=consent_request).json()
    event = result["event"]["event_id"]
    version = api.post(f"/consent/{event}/withdraw", json={"sid": consent_request["sid"]}).json()["version"]
    assert api.post("/ack", json={"proc_id": "analytics", "version": version}).status_code == 403
    headers = {"X-Processor-Token": "test-analytics"}
    assert api.post("/ack", json={"proc_id": "analytics", "version": version + 1}, headers=headers).status_code == 400
    assert api.post("/ack", json={"proc_id": "analytics", "version": version}, headers=headers).status_code == 200
    assert api.app.state.db.query("SELECT state FROM withdrawals")[0]["state"] == "consent_dependent_processing_denied"
    url = f"/withdrawals/{event}/legal_basis"
    body = {"reason": "Lab annotation", "provision": "Synthetic provision", "owner": "DPO"}
    assert api.post(url, json=body).status_code == 403
    assert api.post(url, json=dict(body, reason=" "), headers={"X-Admin": "test-admin"}).status_code == 400
    assert api.post(url, json=body, headers={"X-Admin": "test-admin"}).status_code == 200
    api.post("/ack", json={"proc_id": "analytics", "version": version}, headers=headers)
    assert api.app.state.db.query("SELECT state FROM withdrawals")[0]["state"] == "continued_under_legal_basis"
    assert [row["state"] for row in api.app.state.db.query("SELECT state FROM withdrawal_transitions")] == [
        "withdrawn", "propagation_pending", "consent_dependent_processing_denied", "continued_under_legal_basis"]


def test_orphan_and_registration_security(api, consent_request):
    body = {"pid": "P001", "purpose": "analytics", "aud": "analytics", "holder_pub": consent_request["holder_pub"]}
    assert api.post("/test/mint_orphan", json=body).status_code == 403
    response = api.post("/test/mint_orphan", json=body, headers={"X-Admin": "test-admin"})
    assert response.status_code == 200
    assert len(api.app.state.service.audit_orphans()) == 1
    assert not api.app.state.service.check_token_has_event(response.json()["token"])
    assert api.post("/register_processor", json={"proc_id": "analytics", "notify_url": "http://example.com"},
                    headers={"X-Processor-Token": "test-analytics"}).status_code == 400


def test_disabled_hooks_and_empty_admin(settings):
    from dataclasses import replace
    from fastapi.testclient import TestClient
    from consent_service.app import create_app
    with TestClient(create_app(replace(settings, test_hooks=False, admin_token=""))) as client:
        assert client.post("/test/serve_version", json={"version": None}).status_code == 404
        assert client.post("/withdrawals/no-event/legal_basis", json={"reason": "r", "provision": "p", "owner": "o"}).status_code == 403
