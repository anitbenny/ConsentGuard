"""Measure the actual CLI flows on fresh synthetic principals."""
import argparse
import csv
import statistics

from config import ROOT
from consentguard_cli import flow
from experiments.bootstrap import principal
from experiments.evidence import atomic_json, file_hash
from experiments.stack import Stack


def run(reps=30):
    rows = []
    with Stack(4, mode="h", ttl=0) as stack:
        for rep in range(reps):
            for action in ("give", "withdraw"):
                result = flow(stack.settings, principal(rep), "analytics", action, emit=lambda _: None)
                rows.append(dict(rep=rep, pid=principal(rep), **result))
        raw = stack.run_dir / "ease.csv"
        with raw.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    result = dict(repetitions=reps, raw_file=raw.relative_to(ROOT).as_posix(), raw_sha256=file_hash(raw))
    for action in ("give", "withdraw"):
        observations = [row for row in rows if row["action"] == action]
        steps = {row["steps"] for row in observations}
        if len(steps) != 1:
            raise ValueError("CLI step count varied")
        result[action] = dict(steps=steps.pop(), median_seconds=statistics.median(row["seconds"] for row in observations), n=len(observations))
    result["pass"] = result["withdraw"]["steps"] <= result["give"]["steps"]
    atomic_json(ROOT / "reports" / "ease_of_withdrawal.json", result)
    lines = ["# Ease of withdrawal", "", f"Source: `{result['raw_file']}`; SHA-256: `{result['raw_sha256']}`.", "",
             "| Flow | Repetitions | Steps | Median wall time (seconds) |", "|---|---:|---:|---:|"]
    for action in ("give", "withdraw"):
        row = result[action]
        lines.append(f"| {action} | {row['n']} | {row['steps']} | {row['median_seconds']:.6f} |")
    lines += ["", f"withdraw steps <= give steps: {'PASS' if result['pass'] else 'FAIL'}", "",
              "These are automated API/CLI timings, including local state persistence. No participant usability "
              "study was conducted. The CLI itself posts each measured flow to /ux/log.", ""]
    (ROOT / "reports" / "ease_of_withdrawal.md").write_text("\n".join(lines), encoding="utf-8")
    print(result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=30)
    args = parser.parse_args()
    if not 1 <= args.reps <= 120:
        parser.error("reps must be between 1 and 120")
    run(args.reps)
