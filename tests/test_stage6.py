import asyncio
import sqlite3
import time

import pytest
from common.crypto_utils import b64u_dec, jws_verify, pub_from_b64
from common.request_sig import signed_headers
from experiments.bootstrap import World
from experiments.stack import Stack
from fiduciary.seed import CANARIES


@pytest.mark.slow
async def test_hardened_end_to_end_and_canary():
    with Stack(90, ttl=0, test_hooks=True) as stack:
        async with World(stack) as world:
            await world.prepare()
            d = lambda: world.delivery_client.call("delivery", "P001", "delivery", ["address"])
            a = lambda: world.analytics_client.call("analytics", "P001", "analytics", ["order_history"])
            g = lambda: world.agent.call("delivery", "P001", "order_status", ["order_status"])
            assert [r.status for r in await asyncio.gather(d(), a(), g())] == [200, 200, 200]
            agent_token = world.agent.tokens[("P001", "order_status")]
            denied = await world.agent.call("analytics", "P001", "analytics", ["order_history"], token=agent_token)
            assert denied.status == 403 and denied.body["error"] == "aud"
            token = world.delivery_client.tokens[("P001", "delivery")]
            wrong_subject = await world.delivery_client.call("delivery", "P002", "delivery", ["address"], token=token)
            assert wrong_subject.body["error"] == "subject"
            query = {"purpose": "delivery", "fields": "address"}
            headers = signed_headers(world.delivery_client.key, "GET", "/data/P001", query, b"", token)
            assert (await world.delivery_client.call("delivery", "P001", "delivery", ["address"], headers=headers)).status == 200
            assert (await world.delivery_client.call("delivery", "P001", "delivery", ["address"], headers=headers)).body["error"] == "replay"
            await world.withdraw("P001")
            assert (await a()).body["error"] == "revoked"
            assert (await d()).status == 200 and (await g()).status == 200
            await asyncio.to_thread(stack.restart, "analytics")
            assert (await a()).body["error"] == "revoked"
            await asyncio.to_thread(stack.stop_consent)
            assert (await d()).body["error"] == "cm_down"
            await asyncio.to_thread(stack.start_consent)
            assert (await d()).status == 200
            assert (await a()).body["error"] == "revoked"
        inspected = [p for p in stack.run_dir.rglob("*") if p.is_file() and (".db" in p.name or p.suffix == ".log")]
        assert inspected
        for path in inspected:
            assert not any(canary in path.read_bytes() for canary in CANARIES), path
        from config import ROOT
        source = (ROOT / "fiduciary" / "seed.py").read_bytes()
        assert all(canary in source for canary in CANARIES)
    assert all(p.poll() is not None for p in stack.processes.values())


@pytest.mark.slow
@pytest.mark.parametrize("mode", ["b1", "b2"])
async def test_baseline_withdrawal(mode):
    with Stack(91, mode=mode, prop="poll", drop=1, refresh_s=3600) as stack:
        async with World(stack) as world:
            await world.prepare()
            call = lambda: world.analytics_client.call("analytics", "P001", "analytics", ["order_history"])
            assert (await call()).status == 200
            if mode == "b2":
                assert (await world.admin("analytics", "refresh")).status_code == 200
            await world.withdraw("P001")
            assert (await call()).status == 200
            if mode == "b2":
                await asyncio.to_thread(stack.restart, "analytics")
                assert (await call()).status == 200  # Stale persisted baseline snapshot.
            assert (await world.admin("analytics", "refresh")).status_code == 200
            assert (await call()).status == 403


@pytest.mark.slow
def test_two_stacks_are_isolated():
    with Stack(92) as first, Stack(93) as second:
        assert first.run_dir != second.run_dir
        assert set(first.settings.proc_ports.values()).isdisjoint(second.settings.proc_ports.values())
        assert (first.run_dir / "cs_key.bin").read_bytes() != (second.run_dir / "cs_key.bin").read_bytes()
    assert all(p.poll() is not None for s in (first, second) for p in s.processes.values())
