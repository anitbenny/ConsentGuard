from concurrent.futures import ThreadPoolExecutor
import pytest
from consent_service.db import Database
from consent_service.status_list import StatusList, body_sha256, decode_bits, verify_status


def test_bit_order_and_snapshot(key):
    status = StatusList()
    for index in (0, 7, 8, 131071):
        status.revoke(index)
    assert status.bits[0] == 129 and status.bits[1] == 128 and status.bits[-1] == 1
    assert sum(x.bit_count() for x in status.bits) == 4
    loaded = StatusList.from_bytes(*status.snapshot())
    assert loaded.snapshot() == status.snapshot()
    signed = status.publish(key)
    assert decode_bits(verify_status(signed, key.public_key())) == bytes(status.bits)
    assert loaded.version == 4
    for index in (-1, 131072, True):
        with pytest.raises(ValueError):
            status.revoke(index)


def test_stable_publish_hash(key, monkeypatch):
    status = StatusList()
    monkeypatch.setattr("consent_service.status_list.time.time", lambda: 100)
    a = status.publish(key)["body"]
    monkeypatch.setattr("consent_service.status_list.time.time", lambda: 200)
    b = status.publish(key)["body"]
    assert a["valid_until"] != b["valid_until"]
    assert body_sha256(a) == body_sha256(b)


def test_indices_survive_restart_and_parallel_allocation(tmp_path):
    path = tmp_path / "db.sqlite"
    db = Database(path)
    with ThreadPoolExecutor(max_workers=8) as pool:
        values = list(pool.map(lambda _: db.next_status_index(), range(40)))
    assert sorted(values) == list(range(40))
    db.close()
    db = Database(path)
    assert db.next_status_index() == 40
    db.close()
