"""Export the executed incident stack's processor audit evidence."""
import argparse
from pathlib import Path

from config import ROOT
from docs.audit_evidence import export_audit, find_post_withdrawal_grants as find_grants
from docs.report_sources import read_json


def audit_paths(run_dir=None):
    run_dir = run_dir or ROOT / read_json(ROOT / "runs" / "ir_drill.json")["run_dir"]
    run_dir = Path(run_dir).resolve()
    if not run_dir.is_relative_to(ROOT / "runs"):
        raise ValueError("Audit source must be below runs/")
    return {processor: run_dir / processor / "pep.db" for processor in ("delivery", "analytics")}


def find_post_withdrawal_grants(withdraw_ts, paths=None, pid=None):
    return find_grants(withdraw_ts, paths or audit_paths(), pid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path)
    args = parser.parse_args()
    rows = export_audit(audit_paths(args.run_dir), ROOT / "reports" / "audit_log.csv")
    print(f"Exported audit observations: {len(rows)}")
