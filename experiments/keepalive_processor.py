"""Explicit processor variant; default processor entrypoint remains unchanged."""
from experiments.evidence import atomic_json
from pep.status_client import StatusClient
from proc.server import create_app


KEEPALIVE_EXPIRY_S = 2.0


def variant_status_client(base_url, cs_pub, hwm_path, *args, **kwargs):
    client = StatusClient(base_url, cs_pub, hwm_path, *args, **kwargs,
                          keepalive_expiry=KEEPALIVE_EXPIRY_S)
    # Locked runtime introspection records the effective pool, not only requested settings.
    pool = client.client._transport._pool
    recorded = dict(keepalive_expiry_s=pool._keepalive_expiry,
                    max_connections=pool._max_connections,
                    max_keepalive_connections=pool._max_keepalive_connections,
                    timeout=client.client.timeout.as_dict(), retry_count=0)
    if recorded["keepalive_expiry_s"] != KEEPALIVE_EXPIRY_S:
        client.close()
        raise RuntimeError("Variant processor did not apply requested expiry")
    atomic_json(hwm_path.parent / "status_transport.json", recorded)
    return client


app = create_app(status_factory=variant_status_client)
