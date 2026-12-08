"""Governance evidence must be traceable, complete and privacy-preserving."""
import json
from pathlib import Path

import pytest

from docs.report_sources import load_evidence, test_result, validate_test_reference


def test_governance_missing_results_fail(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_evidence(tmp_path)


def test_interruption_archive_and_saved_rows_cannot_change(tmp_path):
    from docs.build_campaign_history import collect
    from docs.report_sources import sha256
    directory = tmp_path / "runs" / "propagation_full"
    archive_dir = directory / "interruptions" / "attempt"
    archive_dir.mkdir(parents=True)
    (directory / "manifest.json").write_text('{"configurations":[],"reps":30}')
    source = directory / "propagation_stack_0.csv"
    source.write_text("rep,value\n0,original\n1,later\n")
    archived = archive_dir / source.name
    archived.write_text("rep,value\n0,original\n")
    record = dict(recorded_at=1, completed_repetitions_preserved=1, worker_failures=[], files=[dict(
        source=source.relative_to(tmp_path).as_posix(), archive=archived.relative_to(tmp_path).as_posix(),
        bytes=archived.stat().st_size, sha256=sha256(archived))])
    (archive_dir / "record.json").write_text(json.dumps(record))
    assert collect(directory, tmp_path)[1][0]["completed"] == 1
    source.write_text("rep,value\n0,changed\n")
    with pytest.raises(ValueError, match="changed or removed"):
        collect(directory, tmp_path)
    archived.write_text("rep,value\n0,changed\n")
    with pytest.raises(ValueError, match="archive changed"):
        collect(directory, tmp_path)


def test_governance_unknown_test_fails(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_example.py").write_text("def test_actual():\n    pass\n")
    validate_test_reference(tmp_path, "tests/test_example.py::test_actual")
    with pytest.raises(ValueError, match="Unknown test"):
        validate_test_reference(tmp_path, "tests/test_example.py::test_invented")


def test_control_mapping_references_real_tests():
    from docs.build_governance import CONTROL_ROWS
    from config import ROOT
    for _, _, _, reference in CONTROL_ROWS:
        validate_test_reference(ROOT, reference)


def test_governance_junit_failure_cannot_be_called_pass(tmp_path):
    path = tmp_path / "tests.xml"
    path.write_text('<testsuites><testsuite><testcase classname="tests.test_example" name="test_actual[a]"/>'
                    '<testcase classname="tests.test_example" name="test_actual[b]"><failure/></testcase>'
                    '</testsuite></testsuites>')
    assert test_result(path, "tests/test_example.py::test_actual") == "FAIL (passed=1, failed=1, skipped=0)"
    with pytest.raises(ValueError, match="No executed"):
        test_result(path, "tests/test_example.py::test_invented")


def test_audit_filter_respects_time_principal_purpose_and_decision(tmp_path):
    import sqlite3
    from docs.audit_evidence import find_post_withdrawal_grants, export_audit
    path = tmp_path / "records.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE audit(ts REAL, principal_pid TEXT, purpose TEXT, fields TEXT, decision TEXT, reason TEXT, token_jti TEXT)")
        conn.executemany("INSERT INTO audit VALUES (?,?,?,?,?,?,?)", [
            (9, "P001", "analytics", '["order_history"]', "allow", "", "a"),
            (10, "P001", "analytics", '["order_history"]', "allow", "", "b"),
            (11, "P001", "analytics", '["order_history"]', "deny", "revoked", "c"),
            (12, "P002", "analytics", '["order_history"]', "allow", "", "d"),
            (13, "P001", "delivery", '["address"]', "allow", "", "e"),
        ])
    paths = {"analytics": path}
    rows = find_post_withdrawal_grants(10, paths, "P001")
    assert len(rows) == 1 and rows[0]["ts"] == 10
    exported = export_audit(paths, tmp_path / "audit.csv")
    assert len(exported) == 5
    assert "token_jti" not in (tmp_path / "audit.csv").read_text()


def test_consent_history_excludes_sessions_and_holder_material(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from common.crypto_utils import pub_b64
    from consent_service.consent import ConsentService
    from consent_service.db import Database
    from docs.consent_history_builder import consent_history
    path = tmp_path / "consent.db"
    db = Database(path)
    try:
        service = ConsentService(db, Ed25519PrivateKey.generate())
        sid = service.login("P001")
        consent = service.give(dict(sid=sid, purpose="analytics", aud="analytics", categories=["order_history"],
                                    notice_version=service.notice("analytics")["version"], action="agree",
                                    holder_pub=pub_b64(Ed25519PrivateKey.generate())))
        service.withdraw(consent["event"]["event_id"], sid)
        history = consent_history(path, "P001")
        assert len(history["events"]) == 1
        assert history["events"][0]["withdrawal"]["state"] == "propagation_pending"
        assert [r["state"] for r in history["events"][0]["withdrawal_transitions"]] == ["withdrawn", "propagation_pending"]
        encoded = json.dumps(history)
        assert sid not in encoded and "holder_pub" not in encoded and consent["token"] not in encoded
    finally:
        db.close()


def test_observation_diagnostics_preserve_late_grants_and_outage_reason():
    from docs.build_observation_diagnostics import derive
    rows = [dict(processor="analytics", send_s=t, recv_s=t + .1, status=status,
                 fields=int(status == 200), reason=reason)
            for t, status, reason in ((0, 200, ""), (1, 403, "cm_down"), (2, 200, ""), (3, 403, "revoked"))]
    result = derive(rows)
    assert result["grants_after"] == 2 and result["late_grants"] == 1
    assert result["first_deny_reason"] == "cm_down" and result["settled_s"] == 2.1
    assert not result["censored"]
    rows[-1]["status"] = None
    assert derive(rows)["censored"]


def test_incident_record_rejects_unavailable_recovery():
    from docs.build_ir_record import render
    raw = dict(pid="P001", design="b2", run_dir="runs/synthetic-test", withdraw_ts=0, forced_stale=False,
               root_cause="test cache", containment_observation={"status": 403},
               timeline=[dict(stage=stage, ts=i, detail="unit-test fixture")
                         for i, stage in enumerate(("Detect", "Triage", "Contain", "Notify", "Recover", "Close"))],
               post_withdrawal_grants=[dict(decision="allow", purpose="analytics", principal_pid="P001", ts=1, fields=["order_history"])],
               recovery=dict(start_epoch=10, end_epoch=20, requested_window_s=10,
                             observations=[dict(status=None, send_epoch=11)]))
    with pytest.raises(ValueError, match="uninterrupted policy denials"):
        render(raw, "unit-test fixture")
    raw["recovery"]["observations"][0]["status"] = 403
    assert "Observed post-withdrawal grants: 1" in render(raw, "unit-test fixture")
