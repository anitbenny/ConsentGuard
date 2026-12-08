"""Validate raw outage observations, summarize trials and execute the declared rule."""
import argparse
import csv
import json
import math
import os
from collections import defaultdict
from pathlib import Path

import numpy as np
from config import ROOT
from experiments.evidence import atomic_json, file_hash
from experiments.outage import derive_metrics
from experiments.run_outage import checkpoint_status
from experiments.stats import boot_ci


def choose_policy(rows):
    if not rows:
        raise ValueError("No outage policies")
    safe = [r for r in rows if r["analytics_grants_after_withdrawal_median"] == 0
            and r["analytics_grants_after_withdrawal_max"] == 0]
    if safe:
        chosen = min(safe, key=lambda r: (r["delivery_denied_median"], float(r["ttl"]), r["fail"]))
        branch = 1
    else:
        chosen = min(rows, key=lambda r: (r["analytics_grants_after_withdrawal_median"], float(r["ttl"]),
                                         r["delivery_denied_median"], r["fail"]))
        branch = 2
    return dict(branch=branch, chosen=chosen)


def summarize(directory=None, output=None):
    directory = (directory or ROOT / "runs" / "outage_full").resolve()
    output = (output or ROOT / "reports").resolve()
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    status = checkpoint_status(directory, manifest, verify_raw=True)
    if status["completed"] != status["requested"] or not (directory / "complete.json").is_file():
        raise ValueError("Outage campaign is incomplete")
    groups = defaultdict(list)
    for path in sorted(directory.glob("outage_stack_*.csv")):
        with path.open(newline="", encoding="utf-8") as stream:
            for row in csv.DictReader(stream):
                raw_path = ROOT / row["raw_file"]
                if file_hash(raw_path) != row["raw_sha256"]:
                    raise ValueError("Outage raw evidence changed")
                derived = derive_metrics(json.loads(raw_path.read_text(encoding="utf-8")))
                for key, value in derived.items():
                    actual = row[key]
                    valid = actual == "" if value is None else actual.lower() == str(value).lower() if isinstance(value, bool) else math.isclose(float(actual), value, rel_tol=1e-9, abs_tol=1e-9)
                    if not valid:
                        raise ValueError(f"Outage CSV/raw metric mismatch: {key}")
                groups[(row["fail"], float(row["ttl"]))].append(row)
    if set(groups) != {(c["fail"], c["ttl"]) for c in manifest["configurations"]}:
        raise ValueError("Outage summary configuration mismatch")
    rows = []
    metrics = ("analytics_grants_after_withdrawal", "fields_exposed", "delivery_denied", "delivery_total",
               "status_fetches_per_min", "first_deny_s", "settled_s", "delivery_unavailable", "analytics_unavailable")
    for (fail, ttl), trials in sorted(groups.items()):
        row = dict(fail=fail, ttl=ttl, n=len(trials), window_s=manifest["window"],
                   censored=sum(r["censored"].lower() == "true" for r in trials),
                   no_denial=sum(r["first_deny_s"] == "" for r in trials))
        for metric in metrics:
            values = [float(r[metric]) for r in trials if r[metric] != ""]
            if values:
                low, high = boot_ci(values)
                statistics = (float(np.median(values)), float(np.percentile(values, 95)), max(values), low, high)
            else:
                statistics = (None,) * 5
            row.update({f"{metric}_{suffix}": value for suffix, value in zip(("median", "p95", "max", "ci_low", "ci_high"), statistics)})
        rows.append(row)
    decision = dict(choose_policy(rows), source=directory.relative_to(ROOT).as_posix(),
                    rule="Branch 1: zero median AND maximum post-withdrawal grants; fewest median delivery false denials. "
                         "Otherwise branch 2: lowest median exposure, then smallest TTL, then fewest false denials. "
                         "Remaining ties sort by fail-mode name.")
    output.mkdir(parents=True, exist_ok=True)
    with (output / "outage_summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    atomic_json(output / "decision.json", decision)
    chosen = decision["chosen"]
    lines = ["# Outage policy decision", "", f"Source: `{directory.relative_to(ROOT).as_posix()}`. "
             f"Completed trials: {sum(r['n'] for r in rows)}. Window seconds: {manifest['window']}.", "",
             decision["rule"], "", f"Branch used: {decision['branch']}. Chosen policy: fail={chosen['fail']}, "
             f"TTL={chosen['ttl']:g} seconds. Observed median post-withdrawal grants="
             f"{chosen['analytics_grants_after_withdrawal_median']:g}; median delivery false denials="
             f"{chosen['delivery_denied_median']:g}.", "",
             "| Fail | TTL | Trials | Grants median [CI] | Grants maximum | False denials median [CI] | Censored |",
             "|---|---:|---:|---|---:|---|---:|"]
    for row in rows:
        def interval(metric):
            return f"{row[metric + '_median']:g} [{row[metric + '_ci_low']:g}, {row[metric + '_ci_high']:g}]"
        lines.append(f"| {row['fail']} | {row['ttl']:g} | {row['n']} | {interval('analytics_grants_after_withdrawal')} | "
                     f"{row['analytics_grants_after_withdrawal_max']:g} | {interval('delivery_denied')} | {row['censored']} |")
    lines += ["", "Intervals are bootstrap confidence intervals for the median. Full p95, maxima and unavailable "
              "response statistics are in outage_summary.csv. A finite-window observed maximum is not a future exposure bound.", "",
              "Withdrawal during the outage is simulated by an atomic write to the stopped consent store. "
              "Exposure uses requests sent after that commit. Delivery false denials count policy denials, "
              "including cm_down; connection failures remain unavailable. Status fetches subtract the warm-up "
              "counter, sum pre-stop and post-restart counts, and divide by the prescribed observation minutes. "
              "Requests between the pre-stop counter read and process termination can be missed. "
              "Raw timelines retain actual fault and commit times and elapsed window overruns.", ""]
    (output / "decision_table.md").write_text("\n".join(lines), encoding="utf-8")
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "runs" / "matplotlib"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 5))
    for row in rows:
        x, y = row["delivery_denied_median"], row["analytics_grants_after_withdrawal_median"]
        ax.errorbar(x, y, xerr=[[x-row['delivery_denied_ci_low']], [row['delivery_denied_ci_high']-x]],
                    yerr=[[y-row['analytics_grants_after_withdrawal_ci_low']], [row['analytics_grants_after_withdrawal_ci_high']-y]],
                    fmt={0: "o", 5: "s", 30: "^"}[row["ttl"]], capsize=3,
                    markersize=7 if row["ttl"] == 0 else 9, markerfacecolor="none",
                    label=f"{row['fail']}, TTL {row['ttl']:g} s")
    ax.set(xlabel="Median delivery false denials", ylabel="Median analytics grants after withdrawal",
           title="Observed outage availability and exposure trade-off")
    ax.legend(loc="upper right", frameon=False)
    ax.grid(alpha=.15)
    ax.spines[["top", "right"]].set_visible(False)
    fig.text(.5, .01, "Coincident policies share coordinates; hollow markers retain their measured positions.", ha="center", fontsize=8)
    fig.tight_layout(rect=(0, .04, 1, 1))
    fig.savefig(output / "outage_tradeoff.png", dpi=150)
    plt.close(fig)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--campaign-dir", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    summarize(args.campaign_dir, args.output)
