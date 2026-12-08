"""Late workflow verification; never replace or merge into the full campaign."""
import csv

from config import ROOT
from experiments.evidence import atomic_json, source_hashes
from experiments.run_propagation import execute_config


def run():
    output = ROOT / "runs" / "propagation_smoke_workflow_review.csv"
    configs = [dict(design="b1", prop="push", ttl=30, cond="normal"),
               dict(design="b2", prop="poll", ttl=10, cond="normal"),
               dict(design="h", prop="push", ttl=0, cond="normal")]
    atomic_json(ROOT / "runs" / "workflow_smoke_protocol.json",
                dict(purpose="Separate handover smoke procedure, executed during the workflow review",
                     configurations=configs, reps=3, window=15, source_sha256=source_hashes()))
    for config in configs:
        execute_config(config, 120, 3, 15, output)
    with output.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    h = [r for r in rows if r["design"] == "h"]
    if len(rows) != len(configs) * 3 or len(h) != 3:
        raise ValueError("Prescribed workflow smoke is incomplete")
    # Keep the handover's observed-performance checks separate from the full data.
    if any(r["first_deny_s"] == "" or float(r["first_deny_s"]) >= 1 or float(r["settled_s"]) >= 1
           or int(r["late_grants"]) or int(r["false_denials"]) for r in h):
        raise ValueError("H workflow smoke did not meet the prescribed observations; retain results and investigate")
    print(f"Separate smoke verified: {len(rows)} repetitions. Full campaign files were not used as output.")


if __name__ == "__main__":
    run()
