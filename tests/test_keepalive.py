import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from experiments.bootstrap import World
from experiments.stack import Stack
from pep.status_client import StatusClient


def test_explicit_keepalive_preserves_other_transport_defaults(tmp_path, key):
    default = StatusClient("http://invalid", key.public_key(), tmp_path / "default.db")
    variant = StatusClient("http://invalid", key.public_key(), tmp_path / "variant.db", keepalive_expiry=2.0)
    try:
        normal, changed = default.client._transport._pool, variant.client._transport._pool
        assert changed._keepalive_expiry == 2.0
        assert normal._keepalive_expiry == httpx.Client.__init__.__kwdefaults__["limits"].keepalive_expiry
        assert changed._max_connections == normal._max_connections
        assert changed._max_keepalive_connections == normal._max_keepalive_connections
        assert variant.client.timeout == default.client.timeout
        assert variant.ttl == default.ttl and variant.fail_mode == default.fail_mode
    finally:
        default.close()
        variant.close()


@pytest.mark.parametrize("expiry", [-1, float("nan"), float("inf")])
def test_invalid_keepalive_rejected(tmp_path, key, expiry):
    with pytest.raises(ValueError, match="keepalive"):
        StatusClient("http://invalid", key.public_key(), tmp_path / "invalid.db", keepalive_expiry=expiry)


def test_idle_connection_is_replaced_after_expiry(tmp_path, key):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            super().setup()
            with self.server.counter_lock:
                self.server.counter += 1
                self.connection_number = self.server.counter

        def do_GET(self):
            body = str(self.connection_number).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.counter, server.counter_lock = 0, threading.Lock()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = None
    try:
        client = StatusClient(f"http://127.0.0.1:{server.server_port}", key.public_key(),
                              tmp_path / "pooled.db", keepalive_expiry=0.2)
        first = client.client.get(client.base).text
        assert client.client.get(client.base).text == first
        time.sleep(0.3)
        assert client.client.get(client.base).text != first
    finally:
        if client:
            client.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.slow
async def test_variant_processors_record_expiry_and_enforce_withdrawal():
    # Fetch on each request: asynchronous push timing is measured by the TTL5 campaign,
    # rather than assumed instantaneous by this transport/enforcement regression.
    with Stack(139, ttl=0, processor_app="experiments.keepalive_processor:app") as stack:
        async with World(stack) as world:
            await world.prepare()
            delivery = lambda: world.delivery_client.call("delivery", "P001", "delivery", ["address"])
            analytics = lambda: world.analytics_client.call("analytics", "P001", "analytics", ["order_history"])
            assert [r.status for r in await asyncio.gather(delivery(), analytics())] == [200, 200]
            for proc in ("delivery", "analytics"):
                recorded = json.loads((stack.run_dir / proc / "status_transport.json").read_text())
                assert recorded["keepalive_expiry_s"] == 2.0
            await world.withdraw("P001")
            assert (await analytics()).body["error"] == "revoked"
            assert (await delivery()).status == 200
            await asyncio.to_thread(stack.stop_consent)
            denied = await delivery()
            assert denied.status == 403 and denied.body == {"error": "cm_down"}
