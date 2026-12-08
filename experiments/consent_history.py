"""Generate a pseudonymous consent history from the executed evidence stack."""
import argparse
from pathlib import Path

from config import ROOT
from docs.consent_history_builder import consent_history
from docs.report_sources import read_json
from experiments.evidence import atomic_json


def build(pid="P001", db_path=None):
    path = db_path or ROOT / read_json(ROOT / "runs" / "governance.json")["run_dir"] / "consent_service.db"
    result = consent_history(path, pid)
    atomic_json(ROOT / "reports" / f"consent_history_{pid}.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pid", default="P001")
    parser.add_argument("--db", type=Path)
    args = parser.parse_args()
    build(args.pid, args.db)
