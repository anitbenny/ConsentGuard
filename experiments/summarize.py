"""Generate tables and charts strictly from recorded propagation observations."""
import argparse
import csv
import os
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from config import ROOT
from experiments.stats import boot_ci
from experiments.evidence import file_hash


def summarize(paths, output=None):
    output = output or ROOT / "reports"
    groups, seen = defaultdict(list), set()
    paths = list(paths)
    if not paths:
        raise FileNotFoundError("No propagation CSVs; run an experiment first")
    required = {"design", "prop", "ttl", "cond", "rep", "window_s", "first_deny_s", "settled_s",
                "late_grants", "false_denials", "fields_exposed", "censored", "raw_file"}
    for path in paths:
        with path.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            if not required <= set(reader.fieldnames or []):
                raise ValueError(f"Missing columns in {path}")
            for row in reader:
                key = (row["design"], row["prop"], float(row["ttl"]), row["cond"], float(row["window_s"]))
                identity = (*key, int(row["rep"]))
                if identity in seen:
                    raise ValueError(f"Duplicate repetition: {identity}")
                seen.add(identity)
                if not (ROOT / row["raw_file"]).is_file():
                    raise FileNotFoundError(row["raw_file"])
                if row.get("raw_sha256") and file_hash(ROOT / row["raw_file"]) != row["raw_sha256"]:
                    raise ValueError("raw observation hash mismatch")
                for metric in ("settled_s", "late_grants", "false_denials", "fields_exposed"):
                    if not np.isfinite(float(row[metric])) or float(row[metric]) < 0:
                        raise ValueError(f"Invalid {metric}: {path}")
                groups[key].append(row)
    if not groups:
        raise ValueError("No recorded trials")
    summaries = []
    for key, rows in sorted(groups.items()):
        summary = dict(zip(("design", "prop", "ttl", "cond", "window_s"), key))
        summary.update(n=len(rows), no_denial=sum(not r["first_deny_s"] for r in rows),
                       censored=sum(r["censored"].lower() == "true" for r in rows),
                       late_grants=sum(int(r["late_grants"]) for r in rows),
                       trials_with_late_grants=sum(int(r["late_grants"]) > 0 for r in rows),
                       percent_trials_with_late_grants=100 * sum(int(r["late_grants"]) > 0 for r in rows) / len(rows),
                       false_denials=sum(int(r["false_denials"]) for r in rows),
                       analytics_unavailable=sum(int(r.get("analytics_unavailable", 0)) for r in rows),
                       delivery_unavailable=sum(int(r.get("delivery_unavailable", 0)) for r in rows),
                       fields_exposed=sum(int(r["fields_exposed"]) for r in rows))
        for metric in ("first_deny_s", "settled_s"):
            values = [float(r[metric]) for r in rows if r[metric] != ""]
            if values:
                low, high = boot_ci(values)
                stats = (float(np.median(values)), float(np.percentile(values, 95)), max(values), float(np.mean(values)), low, high)
            else:
                stats = (None,) * 6
            summary.update({f"{metric}_{name}": value for name, value in zip(("median", "p95", "max", "mean", "ci_low", "ci_high"), stats)})
        summaries.append(summary)
    output.mkdir(parents=True, exist_ok=True)
    with (output / "propagation_summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)
    lines = ["# Observed withdrawal propagation", "", "Sources: " + ", ".join(f"`{p.relative_to(ROOT)}`" for p in paths), "",
             "These are finite-window observations. Censored trials do not establish settled enforcement.",
             "Counts and windows below describe only the supplied source files; short validation runs are not the full campaign.", "",
             "| Design | Mode | Cache/refresh seconds | Condition | Window | Trials | First denial median | Last grant median | Late grants | False denials | Censored |",
             "|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|"]
    for row in summaries:
        values = [row[k] for k in ("design", "prop", "ttl", "cond", "window_s", "n", "first_deny_s_median", "settled_s_median", "late_grants", "false_denials", "censored")]
        lines.append("| " + " | ".join("not observed" if v is None else (f"{v:.4f}" if isinstance(v, float) else str(v)) for v in values) + " |")
    lines.extend(["", "Full median, p95, max, mean and bootstrap confidence intervals are in the companion CSV.",
                  "Cache/refresh seconds is the fixed flag-cache lifetime for B1, periodic refresh interval for B2, and status-cache TTL for H.",
                  "A single observation yields a degenerate bootstrap interval and cannot quantify repeatability.",
                  "Windows scheduling, loopback networking and injected latency limit external validity."])
    (output / "propagation_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "runs" / "matplotlib"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    for metric, filename, title in (("settled_s_median", "settled_time.png", "Last successful access within the observation window"),
                                    ("late_grants", "late_grants.png", "Grants after the first policy denial")):
        conditions = sorted({r["cond"] for r in summaries})
        fig, axes = plt.subplots(len(conditions), 1, figsize=(13, 3.4 * len(conditions)), squeeze=False)
        for condition, ax in zip(conditions, axes.flat):
            subset = [r for r in summaries if r["cond"] == condition]
            labels = [f'{r["design"].upper()}\n{r["prop"]}/{r["ttl"]:g}s; n={r["n"]}' for r in subset]
            ax.bar(labels, [r[metric] for r in subset], color=[{"h": "#168b83", "b1": "#718096", "b2": "#d58a32"}[r["design"]] for r in subset])
            if metric == "settled_s_median":
                values = np.array([r[metric] for r in subset])
                lower = values - np.array([r["settled_s_ci_low"] for r in subset])
                upper = np.array([r["settled_s_ci_high"] for r in subset]) - values
                ax.errorbar(range(len(labels)), values, yerr=[lower, upper], fmt="none", ecolor="#172938", capsize=4)
            else:
                ax.set_ylim(0, max(1, max(r[metric] for r in subset) * 1.2))
            ax.set_title(condition)
            ax.set_ylabel("Seconds" if metric == "settled_s_median" else "Count")
            ax.spines[["top", "right"]].set_visible(False)
            ax.grid(axis="y", alpha=.15)
            ax.set_axisbelow(True)
        fig.suptitle(title)
        fig.tight_layout(rect=(0, 0, 1, .96))
        fig.savefig(output / filename, dpi=150)
        plt.close(fig)
    return summaries


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, nargs="+")
    parser.add_argument("--campaign-dir", type=Path, default=ROOT / "runs" / "propagation_full")
    args = parser.parse_args()
    if args.input:
        summarize(args.input)
    else:
        from experiments.matrix import checkpoint_status
        manifest = json.loads((args.campaign_dir / "manifest.json").read_text(encoding="utf-8"))
        status = checkpoint_status(args.campaign_dir, manifest, verify_raw=True)
        if status["completed"] != status["requested"]:
            raise ValueError("Full propagation campaign is incomplete")
        summarize(sorted(args.campaign_dir.glob("propagation_stack_*.csv")))
