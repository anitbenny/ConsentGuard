"""Generate qualitative risks with residual exposure read from measured evidence."""
import argparse
from pathlib import Path

from docs.report_sources import ROOT, load_evidence


def attack(data, design, attack_id):
    row = next(row for row in data["attacks"] if row["design"] == design and row["attack_id"] == attack_id)
    return row["result"]


def render(data):
    h = [row for row in data["propagation"]["summary"] if row["design"] == "h"]
    if not h:
        raise ValueError("Missing hardened propagation evidence")
    max_settled = max(float(row["settled_s_max"]) for row in h)
    late = sum(int(row["late_grants"]) for row in h)
    censored = sum(int(row["censored"]) for row in h)
    chosen = data["decision"]["chosen"]
    availability = float(chosen["delivery_denied_median"])
    exposure = float(chosen["analytics_grants_after_withdrawal_median"])
    rows = [
        ("Post-withdrawal use", "H status checks, notification, persisted version/hash; review propagation lag",
         "Service owner; DPO", "high / high", "medium / high",
         f"H observed maximum last-grant time {max_settled:.4f} s; late grants {late}; censored trials {censored}. "
         "Residual lag and finite windows remain. Source: reports/propagation_summary.csv."),
        ("Token theft or misuse", "Holder proof, signed requests, nonce replay protection, purpose/audience/field checks",
         "Security lead", "high / high", "low / high",
         f"H A2={attack(data, 'h', 'A2')}, A9={attack(data, 'h', 'A9')}, A11={attack(data, 'h', 'A11')}; "
         "host/key compromise and PEP bypass remain outside these controls. Source: reports/attack_matrix.csv."),
        ("Consent-service outage", "Measured failure policy, freshness bounds, restore service and refresh status",
         "Service owner; incident lead", "medium / high", "medium / high",
         f"Chosen fail={chosen['fail']}, TTL={float(chosen['ttl']):g} s: median false denials {availability:g}, "
         f"median post-withdrawal grants {exposure:g}; decision branch {data['decision']['branch']}. "
         "Source: reports/decision.json and reports/outage_summary.csv."),
    ]
    lines = ["# Risk register", "", "Generated from completed campaigns and attack evidence.", "",
             "Likelihood and impact are qualitative engineering judgments, not estimated incident probabilities. "
             "Before/after cells use likelihood / impact. Controls reduce opportunity; they do not reduce the "
             "consequences of a successful disclosure. No residual risk is treated as eliminated.", "",
             "| Risk | Control | Accountable roles | Before | After | Evidence and residual risk |",
             "|---|---|---|---|---|---|"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    lines += ["", "The DPO reviews purpose and legal-basis exceptions; the service owner owns availability and "
              "propagation targets; the security lead owns scope and key controls; the incident lead owns "
              "containment and recovery. A measured delay is not a legal safe harbour. "
              "Censored last-grant times are observations, not proven settling bounds.", ""]
    return "\n".join(lines)


def build(root=ROOT, xml_path=None):
    text = render(load_evidence(root, xml_path))
    (root / "docs" / "risk_register.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-results", type=Path)
    args = parser.parse_args()
    build(xml_path=args.test_results)
