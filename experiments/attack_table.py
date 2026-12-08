import csv
from config import ROOT
import json

TARGET_REASONS = {
    "A1": {"replay"}, "A2": {"pop"}, "A3": {"time"}, "A4": {"sig"}, "A5": {"sig"},
    "A6": {"aud"}, "A7": {"subject"}, "A8": {"purpose"}, "A9": {"fields"},
    "A10": {"pop"}, "A11": {"aud", "purpose", "fields"}, "A12": {"rollback", "status_fork"},
    "A13": {"cm_down"}, "A14": {"orphan_audit"},
}


def attribution(row):
    details = json.loads(row["notes"])
    if not isinstance(details, list):
        return []
    return [{**d, "target_control": ", ".join(sorted(TARGET_REASONS[row["attack_id"]])),
             "different_control": d["status"] in (401, 403) and d["reason"] not in TARGET_REASONS[row["attack_id"]]}
            for d in details]


def cell(row):
    blocked = [d for d in attribution(row) if d["status"] in (401, 403)]
    reasons = "; ".join(f'{d.get("variant", "variant")}: {d["reason"]}' + (" [different control]" if d["different_control"] else "") for d in blocked)
    return row["result"] + (f" ({reasons})" if reasons else "")


def build(path=None):
    path = path or ROOT / "runs" / "attacks.csv"
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError("no attack results")
    keys = {(r["attack_id"], r["design"]) for r in rows}
    if len(keys) != len(rows):
        raise ValueError("duplicate attack results")
    designs = [d for d in ("b1", "b2", "h") if any(r["design"] == d for r in rows)]
    expected = {(f"A{i}", d) for i in range(1, 15) for d in designs}
    if keys != expected:
        raise ValueError("incomplete attack matrix")
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    (reports / "attack_matrix.csv").write_bytes(path.read_bytes())
    lines = ["# Observed attack results", "", f"Source: `{path.relative_to(ROOT)}`. Observations: {len(rows)}.", "",
             "| Attack | " + " | ".join(designs) + " |", "|---|" + "---|" * len(designs)]
    for i in range(1, 15):
        values = [cell(next(r for r in rows if r["attack_id"] == f"A{i}" and r["design"] == d)) for d in designs]
        lines.append(f"| A{i} | " + " | ".join(values) + " |")
    lines.extend(["", "NOT_APPLICABLE: B1 has no status list, so A12 is not run against B1.",
                  "A9 requests stored order_status with an address-only delivery token. A11(b) requests stored address with an order-status-only agent token.",
                  "Every variant must reach an existing resource; HTTP 404 is a harness error, not a successful control.",
                  "[different control] means a denial does not demonstrate the attack's intended control.",
                  "A10 targets request binding (pop). A subject or field denial demonstrates scope enforcement instead, including when H reaches subject validation before request binding.",
                  "A8 targets token purpose binding. B1's plain flag denial does not demonstrate that control.",
                  "The CSV retains every variant's status and reason. A14 tests the consent-service audit, not access enforcement.", "",
                  "| Attack | Design | Variant | Target reason | Observed denial | Attribution |", "|---|---|---|---|---|---|"])
    for row in rows:
        for detail in attribution(row):
            if detail["status"] in (401, 403):
                lines.append(f'| {row["attack_id"]} | {row["design"]} | {detail.get("variant", "variant")} | {detail["target_control"]} | {detail["reason"]} | {"DIFFERENT CONTROL" if detail["different_control"] else "target control"} |')
    (reports / "attack_matrix.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    build()
