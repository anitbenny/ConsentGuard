import json
import pytest

from consentguard_cli import GIVE_STEPS, WITHDRAW_STEPS


def test_outage_decision_rule():
    from experiments.outage_summary import choose_policy
    def row(fail, ttl, exposure, maximum, denied):
        return dict(fail=fail, ttl=ttl, analytics_grants_after_withdrawal_median=exposure,
                    analytics_grants_after_withdrawal_max=maximum, delivery_denied_median=denied)
    rows = [row("closed", 0, 0, 0, 20), row("closed", 5, 0, 0, 10), row("open", 0, 10, 20, 0)]
    assert choose_policy(rows)["branch"] == 1
    assert choose_policy(rows)["chosen"]["ttl"] == 5
    rows = [row("closed", 30, 2, 3, 10), row("closed", 5, 2, 5, 20), row("open", 0, 10, 20, 0)]
    assert choose_policy(rows)["branch"] == 2
    assert choose_policy(rows)["chosen"]["ttl"] == 5
    # A zero median with a nonzero maximum cannot enter branch one.
    assert choose_policy([row("closed", 0, 0, 1, 20)])["branch"] == 2


def test_ease_steps():
    assert len(WITHDRAW_STEPS) <= len(GIVE_STEPS)


def test_offline_revoke_atomic_idempotent_and_owned_event(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from common.crypto_utils import pub_b64
    from consent_service.consent import ConsentService
    from consent_service.db import Database
    from consent_service.status_list import StatusList
    from experiments.outage import offline_revoke
    path = tmp_path / "consent_service.db"
    db = Database(path)
    service = ConsentService(db, Ed25519PrivateKey.generate())
    sid = service.login("P001")
    event = service.give(dict(sid=sid, purpose="analytics", aud="analytics", categories=["order_history"],
                             notice_version=3, action="agree", holder_pub=pub_b64(Ed25519PrivateKey.generate())))
    idx = db.query("SELECT status_index FROM tokens")[0]["status_index"]
    with pytest.raises(ValueError, match="stopped"):
        offline_revoke(path, idx)
    first = offline_revoke(path, idx, service_stopped=True)
    second = offline_revoke(path, idx, service_stopped=True)
    assert first["event_id"] == event["event"]["event_id"] == second["event_id"]
    assert db.status().version == 1 and StatusList.is_revoked(db.status().bits, idx)
    assert len(db.query("SELECT * FROM withdrawal_transitions")) == 2
    with pytest.raises(ValueError, match="stored consent"):
        offline_revoke(path, idx + 1, service_stopped=True)
    assert db.status().version == 1
    db.close()


def test_outage_metrics_send_boundary_and_unavailability():
    from experiments.outage import derive_metrics
    raw = dict(window_s=75, withdrawal=dict(perf_s=15), status_fetches=20, observations=[
        dict(processor="analytics", send_s=14.9, recv_s=15.1, status=200, fields=1, reason=""),
        dict(processor="analytics", send_s=15, recv_s=15.2, status=200, fields=1, reason=""),
        dict(processor="analytics", send_s=16, recv_s=16.2, status=403, fields=0, reason="cm_down"),
        dict(processor="analytics", send_s=17, recv_s=17.2, status=None, fields=0, reason=""),
        dict(processor="delivery", send_s=16, recv_s=16.2, status=403, fields=0, reason="cm_down"),
        dict(processor="delivery", send_s=17, recv_s=17.2, status=None, fields=0, reason=""),
    ])
    result = derive_metrics(raw)
    assert result["analytics_grants_after_withdrawal"] == result["fields_exposed"] == 1
    assert result["delivery_denied"] == 1 and result["delivery_unavailable"] == 1
    assert result["analytics_unavailable"] == 1 and result["censored"]
    assert result["first_deny_s"] == pytest.approx(1.2)


def test_outage_manifest_and_resume_integrity(tmp_path):
    from config import ROOT
    from experiments.evidence import atomic_json, file_hash
    from experiments.run_propagation import append_row
    from experiments.run_outage import make_manifest, checkpoint_status
    manifest = make_manifest(3, 30, 0)
    assert len(manifest["configurations"]) == 6
    assert manifest["window"] == 75
    config = manifest["queues"][0][0]
    raw = tmp_path / "raw.json"
    atomic_json(raw, {})
    path = tmp_path / "outage_stack_0.csv"
    append_row(path, dict(config, rep=0, window_s=75, raw_file=raw.relative_to(ROOT).as_posix(), raw_sha256=file_hash(raw)))
    assert checkpoint_status(tmp_path, manifest)["completed"] == 1
    raw.write_text("changed")
    with pytest.raises(ValueError, match="hash"):
        checkpoint_status(tmp_path, manifest, verify_raw=True)


@pytest.mark.slow
def test_full_window_outage_smoke():
    from config import ROOT
    from experiments.run_outage import make_manifest, launch, checkpoint_status
    directory = ROOT / "runs" / "outage_smoke_stage9"
    manifest = make_manifest(3, 2, 110)
    launch(directory, manifest)
    assert checkpoint_status(directory, manifest, verify_raw=True)["completed"] == 12
    for path in sorted(directory.glob("outage_stack_*.csv")):
        print(path.read_text(encoding="utf-8"))
