"""Independently check summary counters and retain non-revocation denial reasons."""
import csv
import json
import math
from collections import Counter

from docs.report_sources import ROOT, campaign, read_json


def derive(observations):
    analytics = [r for r in observations if r["processor"] == "analytics" and r["send_s"] >= 0]
    if not analytics:
        raise ValueError("No analytics observations")
    for row in observations:
        if row["recv_s"] < row["send_s"] or row["send_s"] < 0:
            raise ValueError("Invalid monotonic observation time")
    grants = [r for r in analytics if r["status"] == 200]
    denials = [r for r in analytics if r["status"] in (401, 403)]
    first = denials[0] if denials else None
    return {
        "grants_after": len(grants),
        "fields_exposed": sum(r["fields"] for r in grants),
        "late_grants": sum(r["recv_s"] > first["recv_s"] for r in grants) if first else 0,
        "first_deny_s": first["recv_s"] if first else None,
        "first_deny_reason": first["reason"] if first else "none",
        "settled_s": grants[-1]["recv_s"] if grants else 0.0,
        "false_denials": sum(r["processor"] == "delivery" and r["status"] in (401, 403) for r in observations),
        "agent_denials": sum(r["processor"] == "agent" and r["status"] in (401, 403) for r in observations),
        "censored": not first or analytics[-1]["status"] not in (401, 403),
    }


def build(root=ROOT):
    evidence = campaign(root, "propagation")
    reasons, first_reasons, counters = Counter(), Counter(), Counter()
    for row in evidence["raw"]:
        observations = read_json(root / row["raw_file"])
        values = derive(observations)
        for key, value in values.items():
            if key == "first_deny_reason":
                continue
            recorded = row[key]
            if value is None:
                valid = recorded == ""
            elif isinstance(value, bool):
                valid = recorded.lower() == str(value).lower()
            else:
                valid = math.isclose(float(recorded), value, rel_tol=1e-9, abs_tol=1e-9)
            if not valid:
                raise ValueError(f"Raw observations disagree with CSV {key}: {row['raw_file']}")
        first_reasons[(row["design"], values["first_deny_reason"])] += 1
        counters["trials_checked"] += 1
        for observed in observations:
            if observed["status"] in (401, 403):
                reasons[(row["design"], row["prop"], row["ttl"], row["cond"], observed["processor"], observed["reason"])] += 1
            counters["observations_checked"] += 1
    output = [{**dict(zip(("design", "prop", "ttl", "condition", "caller", "reason"), key)), "count": count}
              for key, count in sorted(reasons.items())]
    if not output:
        raise ValueError("No denial reasons found")
    with (root / "reports" / "denial_reasons.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    lines = ["# Raw-observation diagnostics", "",
             f"Independently checked {counters['trials_checked']} completed trials and "
             f"{counters['observations_checked']} recorded responses against their CSV counters.", "",
             "Source: runs/propagation_full CSVs and their hashed raw JSON observations. "
             "The complete per-configuration denial counts are in denial_reasons.csv.", "",
             "| Design | First analytics denial reason | Trials |", "|---|---|---:|"]
    lines += [f"| {design} | {reason} | {count} |" for (design, reason), count in sorted(first_reasons.items())]
    lines += ["", "| Caller | Non-revocation denial reason | Responses |", "|---|---|---:|"]
    unusual = Counter()
    for key, count in reasons.items():
        if key[-1] not in ("revoked", "flag"):
            unusual[(key[-2], key[-1])] += count
    lines += [f"| {caller} | {reason} | {count} |" for (caller, reason), count in sorted(unusual.items())]
    if not unusual:
        lines.append("| All callers | none observed | " + str(sum(unusual.values())) + " |")
    lines += ["", "A cm_down denial reflects failure-policy enforcement after a status-fetch failure; "
              "it does not by itself demonstrate that revocation was learned. Processor unavailability "
              "remains separate from HTTP policy denials. Generic error denials, if present, are retained "
              "as unexpected failures. Agent denials are reported separately from delivery false denials.", "",
              "Last-grant time is zero when no post-withdrawal request succeeded. That sentinel does not "
              "assert instantaneous propagation. Censored trials do not establish settled enforcement.", ""]
    (root / "reports" / "observation_diagnostics.md").write_text("\n".join(lines), encoding="utf-8")
    return dict(counters)


if __name__ == "__main__":
    print(json.dumps(build()))
