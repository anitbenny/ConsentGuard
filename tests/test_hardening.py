import asyncio
import json
import sqlite3
import time

import httpx
import pytest

from experiments.bootstrap import World
from experiments.stack import Stack
from pep.status_client import StatusClient
from pep.types import Deny


@pytest.mark.parametrize("failure,category", [
    (httpx.ReadTimeout("secret bearer ABC https://user:password@host/?token=ABC"), "fetch_timeout"),
    (httpx.RemoteProtocolError("Server disconnected without sending a response."), "connection_interrupted"),
    (ConnectionResetError(10054, "secret ABC"), "connection_reset"),
    (httpx.HTTPStatusError("secret ABC", request=httpx.Request("GET", "http://secret/?token=ABC"),
                           response=httpx.Response(503)), "http_service_unavailable"),
])
def test_cm_down_diagnostics_are_safe(tmp_path, key, monkeypatch, failure, category):
    client = StatusClient("http://invalid", key.public_key(), tmp_path / "pep.db")
    monkeypatch.setattr(client, "_fetch", lambda now: (_ for _ in ()).throw(failure))
    try:
        with pytest.raises(Deny) as caught:
            client.get(time.time())
        assert caught.value.reason == "cm_down"
        detail = caught.value.detail
        assert detail["exception_type"] == type(failure).__name__
        assert detail["category"] == category
        assert detail["message"]
        assert not any(secret in json.dumps(detail) for secret in ("ABC", "password", "https://", "secret"))
    finally:
        client.close()


def test_wrapped_reset_retains_numeric_cause_without_private_message():
    from pep.diagnostics import fetch_failure_detail
    failure = httpx.ReadError("private URL and bearer token")
    failure.__cause__ = ConnectionResetError(10054, "private path")
    detail = fetch_failure_detail(failure)
    assert detail["exception_type"] == "ReadError"
    assert detail["cause_types"] == ["ConnectionResetError"]
    assert detail["category"] == "connection_reset" and detail["os_error_codes"] == [10054]
    assert "private" not in json.dumps(detail)


@pytest.mark.slow
async def test_cm_down_detail_survives_restart_and_is_not_public():
    with Stack(125, ttl=0, test_hooks=True) as stack:
        async with World(stack) as world:
            await world.prepare()
            await asyncio.to_thread(stack.stop_service, "delivery")
            # Exercise migration of a historical seven-column database, preserving its rows.
            with sqlite3.connect(stack.run_dir / "delivery" / "pep.db") as conn:
                before = conn.execute("SELECT count(*) FROM audit").fetchone()[0]
                conn.execute("ALTER TABLE audit DROP COLUMN reason_detail")
            await asyncio.to_thread(stack.restart, "delivery")
            with sqlite3.connect(stack.run_dir / "delivery" / "pep.db") as conn:
                assert conn.execute("SELECT count(*) FROM audit").fetchone()[0] == before
            await asyncio.to_thread(stack.stop_consent)
            denied = await world.delivery_client.call("delivery", "P001", "delivery", ["address"])
            assert denied.status == 403 and denied.body == {"error": "cm_down"}
            with sqlite3.connect(stack.run_dir / "delivery" / "pep.db") as conn:
                row = conn.execute("SELECT reason,reason_detail FROM audit WHERE purpose='delivery' ORDER BY rowid DESC LIMIT 1").fetchone()
            assert row[0] == "cm_down"
            detail = json.loads(row[1])
            # Windows may refuse immediately or time out connecting to the stopped listener.
            expected = {"ConnectError": "connection_failure", "ConnectTimeout": "fetch_timeout"}
            assert detail["exception_type"] in expected
            assert detail["message"] and detail["category"] == expected[detail["exception_type"]]
            assert (await world.admin("delivery", "refresh")).json() == {"error": "cm_down"}
            response = await world.client.post(stack.url("delivery") + "/notify", headers={
                "X-Processor-Token": stack.settings.processor_tokens["delivery"]})
            assert response.status_code == 200
            with sqlite3.connect(stack.run_dir / "delivery" / "pep.db") as conn:
                refreshes = conn.execute("SELECT purpose,reason_detail FROM audit WHERE purpose LIKE 'status_refresh:%'").fetchall()
            assert {r[0] for r in refreshes} == {"status_refresh:admin", "status_refresh:notify"}
            assert all(json.loads(r[1])["exception_type"] in expected for r in refreshes)
            from docs.audit_evidence import export_audit
            exported = export_audit({"delivery": stack.run_dir / "delivery" / "pep.db"}, stack.run_dir / "safe_audit.csv")
            failures = [r for r in exported if r["reason"] == "cm_down"]
            assert failures and all(r["reason_detail"]["message"] for r in failures)
