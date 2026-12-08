"""Generate policy and educational control mappings without fabricated results."""
import argparse
import json
from pathlib import Path

from docs.build_risk_register import render as render_risks
from docs.report_sources import ROOT, load_evidence, sha256, test_result, validate_test_reference


CONTROL_ROWS = (
    ("DPDP s.6(1)", "Affirmative action, current notice, purpose and category restrictions",
     "DPO; security lead", "tests/test_stage3.py::test_consent_validation"),
    ("DPDP s.6(4); GDPR Art.7(3)", "CLI withdrawal flow and measured steps/time",
     "Service owner", "tests/test_cli.py::test_cli_consent_and_withdrawal_steps"),
    ("DPDP s.6(5)", "Purpose-specific withdrawal preserves separate valid delivery consent and prior evidence",
     "DPO; service owner", "tests/test_stage3.py::test_receipt_traceability_and_independent_withdrawal"),
    ("DPDP s.6(6)", "Revocation propagation with separate outage/unavailability accounting",
     "Service owner; incident lead", "tests/test_stage8.py::test_observation_semantics"),
    ("DPDP s.6(6), exception boundary", "Explicit reason, provision and owner; annotation never restores access",
     "DPO", "tests/test_stage3.py::test_authenticated_ack_and_legal_annotation"),
    ("DPDP s.6(10)", "Signed receipt, stored notice hash and token-to-event audit",
     "DPO; security lead", "tests/test_stage3.py::test_orphan_and_registration_security"),
    ("CERT-In agent authorization scenario", "Audience, purpose and fields enforced on agent calls (A11)",
     "Security lead", "tests/test_attacks.py::test_complete_attack_matrix"),
    ("Payload-blind design boundary", "Sealed data at processors and selected-canary inspection",
     "Security lead", "tests/test_stage6.py::test_hardened_end_to_end_and_canary"),
)


def attack_details(data, design, identifier):
    row = next(r for r in data["attacks"] if r["design"] == design and r["attack_id"] == identifier)
    details = json.loads(row["notes"])
    reasons = sorted({d["reason"] for d in details if d.get("status") in (401, 403)}) if isinstance(details, list) else []
    return row["result"] + ("; reasons=" + ", ".join(reasons) if reasons else "")


def render_policy(data):
    hardened = [r for r in data["propagation"]["summary"] if r["design"] == "h"]
    baseline = [r for r in data["propagation"]["summary"] if r["design"] == "b2"]
    h_late = sum(int(r["late_grants"]) for r in hardened)
    b_exposed = sum(int(r["fields_exposed"]) for r in baseline)
    h_false = sum(int(r["false_denials"]) for r in hardened if r["cond"] == "normal")
    lines = ["# Consent and purpose-enforcement policy", "",
             "## Enterprise security policy (ESSP)", "",
             "The fiduciary processes personal data only for consented purposes in this lab's consent pathway "
             "and assigns a DPO and service owners. Any proposed processing on another legal basis requires "
             "a documented provision, reason and accountable owner, reviewed by the DPO; a database annotation "
             "is evidence of that review requirement, not automatic authorization.", "",
             "## Issue-specific policy (ISSP)", "",
             "Processors must enforce consent on every access. Withdrawal must reach participating processors; "
             "post-withdrawal use enters the incident-review workflow. The incident lead assesses the actual "
             "access, timing, data and authorization, while the DPO assesses legal consequences. The service "
             "owner measures propagation and availability; the security lead maintains scope and key controls.", "",
             f"Observed H late grants after the first denial: {h_late}. Normal-condition H delivery false "
             f"denials: {h_false}. B2 exposed fields after withdrawal: {b_exposed}. "
             "Source: reports/propagation_summary.csv. These observations govern the residual-risk discussion; "
             "they do not establish permanent cessation or a legally reasonable deadline.", "",
             "## System-specific policy (SysSP)", "",
             "Analytics credentials may request order_history only with a valid analytics-scoped token. "
             "The order agent may request order_status only. Check subject, audience, purpose, fields and "
             "the applicable request/revocation controls before decryption.", "",
             "| Rule example | Evidence | Observed result |", "|---|---|---|"]
    for identifier, rule in (("A6", "Reject wrong processor audience"), ("A9", "Reject a stored field outside token scope"),
                             ("A11", "Reject agent scope expansion")):
        lines.append(f"| {rule}; H satisfies this tested scope rule | {identifier}, reports/attack_matrix.csv | {attack_details(data, 'h', identifier)} |")
    lines.append(f"| B1 violates stored-field scope rule | A9, reports/attack_matrix.csv | {attack_details(data, 'b1', 'A9')} |")
    lines += ["", "The full attack matrix records each denial reason and flags blocks caused by a different "
              "control. A successful scope check does not prove request binding. The incident response "
              "procedure and executed timeline are in ir_drill_record.md. Roles are lab responsibilities, "
              "not claims that named staff or a registered Consent Manager exist.", ""]
    return "\n".join(lines)


def render_mapping(data, root=ROOT):
    legal = data["legal"]
    lines = ["# Educational control mapping", "", "This is a forward-looking engineering prototype, "
             "not a current-compliance claim. Educational mapping, not legal advice. "
             "The controls address technical fragments of duties; they do not establish valid real-world consent.", "",
             "| Obligation or scenario | Implemented control | Owner | Test ID | Executed result |",
             "|---|---|---|---|---|"]
    for obligation, control, owner, reference in CONTROL_ROWS:
        validate_test_reference(root, reference)
        lines.append(f"| {obligation} | {control} | {owner} | `{reference}` | {test_result(data['tests'], reference)} |")
    ease = data["ease"]
    lines += ["", f"The completed propagation campaign records {len(data['propagation']['raw'])} repetitions; "
              f"the outage campaign records {len(data['outage']['raw'])}. See the generated propagation and "
              "outage summaries for exposure, censoring, confidence intervals and availability costs.", "",
              f"Measured give steps: {ease['give']['steps']}; withdrawal steps: {ease['withdraw']['steps']}; "
              f"withdrawal step comparison: {'PASS' if ease['pass'] else 'FAIL'}. "
              "Source: reports/ease_of_withdrawal.json. This is not a participant usability study.", "",
              f"A11 evidence for {legal['cert_advisory']}: H {attack_details(data, 'h', 'A11')}; "
              f"B1 {attack_details(data, 'b1', 'A11')}. Source: reports/attack_matrix.csv.", "",
              f"The archived commencement instruments yield {legal['main_consent_duties_date']} for main "
              f"consent duties and {legal['consent_manager_date']} for s.6(9)/Rule 4, using the printed Gazette "
              "date. Verification, the corrigendum, authoritative links and scope limits are recorded in "
              "[legal_sources.md](legal_sources.md). Verify the operative instruments again before submission.", "",
              "Selected canaries were not found in the inspected files when the referenced test passed. "
              "This does not prove absence of all payloads or personal data. The service retains "
              "pseudonymous consent metadata. The status format is adapted from W3C Bitstring Status List v1.0; "
              "no full credential-format or consent-record standard conformance is claimed.", "",
              f"Executed test source: `{data['tests'].relative_to(root).as_posix()}`.", ""]
    return "\n".join(lines)


def build(root=ROOT, xml_path=None):
    data = load_evidence(root, xml_path)
    # Render all documents before writing any, so missing evidence cannot leave a partial build.
    documents = {"policy.md": render_policy(data), "risk_register.md": render_risks(data),
                 "control_mapping.md": render_mapping(data, root)}
    sources = [root / "reports" / name for name in ("propagation_summary.csv", "outage_summary.csv",
               "attack_matrix.csv", "decision.json", "ease_of_withdrawal.json")]
    sources += [data["tests"], root / "runs" / "legal" / "verified.json"]
    sources += data["propagation"]["paths"] + data["outage"]["paths"]
    provenance = {path.relative_to(root).as_posix(): sha256(path) for path in sources}
    for name, text in documents.items():
        (root / "docs" / name).write_text(text, encoding="utf-8")
    (root / "docs" / "evidence_sources.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    return documents


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-results", type=Path)
    args = parser.parse_args()
    build(xml_path=args.test_results)
