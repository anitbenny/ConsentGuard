"""Generate the submission draft and acceptance evidence from completed real runs."""
import argparse
import inspect
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from config import ROOT
from docs.build_campaign_history import collect
from docs.report_sources import load_evidence, read_json, read_csv, sha256, test_result
from experiments.evidence import atomic_json
from experiments.stats import boot_ci


def table(rows, columns):
    def value(item):
        if item is None or item == "":
            return "not observed"
        if isinstance(item, float):
            return f"{item:.4f}"
        return str(item).replace("|", "\\|").replace("\n", " ")
    return "\n".join(["| " + " | ".join(title for _, title in columns) + " |",
                       "|" + "---|" * len(columns),
                       *("| " + " | ".join(value(row[key]) for key, _ in columns) + " |" for row in rows)])


def test_counts(path):
    cases = list(ET.parse(path).iter("testcase"))
    return dict(tests=len(cases), failures=sum(c.find("failure") is not None for c in cases),
                errors=sum(c.find("error") is not None for c in cases), skipped=sum(c.find("skipped") is not None for c in cases))


def build(xml_path=None):
    xml_path = (xml_path or ROOT / "runs" / "keepalive_repro" / "tests.xml").resolve()
    test_source = xml_path.relative_to(ROOT).as_posix()
    data = load_evidence(xml_path=xml_path)
    counts = test_counts(xml_path)
    if counts["failures"] or counts["errors"] or counts["skipped"]:
        raise ValueError("Final test evidence is not completely green")
    prop, outage = data["propagation"], data["outage"]
    h = [r for r in prop["summary"] if r["design"] == "h"]
    normal_false = sum(int(r["false_denials"]) for r in h if r["cond"] == "normal")
    investigation = read_json(ROOT / "runs" / "false_denial_investigation.json")
    if investigation["count"] != normal_false:
        raise ValueError("False-denial investigation disagrees with the complete campaign")
    for name, digest in investigation["inputs"].items():
        if sha256(ROOT / name) != digest:
            raise ValueError(f"False-denial source changed: {name}")
    investigation_text = (ROOT / "reports" / "h_false_denials.md").read_text(encoding="utf-8")
    investigation_text = investigation_text.replace(
        "No measurement-code fix or campaign rerun is justified by these cases.",
        "The initial investigation established no measurement-code bug. The user subsequently authorized "
        "separate diagnostic hardening reruns, reported below; these do not replace the original data.")
    hardening = read_json(ROOT / "runs" / "hardening" / "results.json")
    for name, digest in hardening["inputs"].items():
        if sha256(ROOT / name) != digest:
            raise ValueError(f"Hardening evidence changed: {name}")
    hardening_text = (ROOT / "reports" / "hardening.md").read_text(encoding="utf-8")
    keepalive = read_json(ROOT / "runs" / "keepalive_variant" / "results.json")
    for name, digest in keepalive["inputs"].items():
        if sha256(ROOT / name) != digest:
            raise ValueError(f"Keepalive variant evidence changed: {name}")
    keepalive_text = (ROOT / "reports" / "keepalive_variant.md").read_text(encoding="utf-8")
    from experiments.keepalive_repro_report import build as build_repro
    repro_text = build_repro()
    repro = read_json(ROOT / "runs" / "keepalive_repro" / "results.json")
    late = sum(int(r["late_grants"]) for r in h)
    censored = sum(int(r["censored"]) for r in h)
    history = read_json(ROOT / "reports" / "consent_history_P001.json")
    ir = read_json(ROOT / "runs" / "ir_drill.json")
    governance = read_json(ROOT / "runs" / "governance.json")
    ease = data["ease"]
    ease_raw = ROOT / ease["raw_file"]
    if sha256(ease_raw) != ease["raw_sha256"]:
        raise ValueError("CLI evidence hash changed")
    audit = read_csv(ROOT / "reports" / "audit_log.csv")
    demo = read_json(ROOT / "runs" / "final_demo.json")
    processes = read_json(ROOT / "runs" / "final_process_check.json")
    commands = read_json(ROOT / "runs" / "final_commands.json")
    expected = ["pytest", "experiments.attacks", "experiments.summarize", "experiments.outage_summary",
                "experiments.ease", "demo.py", "experiments.final_check"]
    executed = [row["arguments"][1] if row["arguments"][0] == "-m" else row["arguments"][0] for row in commands]
    if executed != expected or any(row["exit_code"] != 0 for row in commands):
        raise ValueError("Required final command sequence is incomplete or failed")
    if processes["owned_uvicorn"]:
        raise ValueError("Owned service processes remain running")
    if any(row["status"] != row["expected"] for row in demo["checks"]):
        raise ValueError("Final demo did not pass")
    _, interruptions = collect(ROOT / "runs" / "propagation_full")
    _, outage_interruptions = collect(ROOT / "runs" / "outage_full")
    parameters = inspect.signature(boot_ci).parameters
    context = dict(propagation_trials=len(prop["raw"]), outage_trials=len(outage["raw"]),
                   bootstrap={**{key: parameters[key].default for key in ("n", "seed")},
                              "alpha": parameters["alpha"].default if "alpha" in parameters else .05},
                   tests=counts, test_source=test_source, h_normal_false_denials=normal_false, h_late_grants=late, h_censored=censored,
                   interruption_records=len(interruptions), outage_interruption_records=len(outage_interruptions),
                   audit_rows=len(audit), history_events=len(history["events"]))
    atomic_json(ROOT / "runs" / "report_context.json", context)
    acceptance = [
        dict(item="Token, issuer, subject and signed-query rejection", result="PASS", evidence=f"{test_source}; tests/test_stage1.py; tests/test_stage4.py"),
        dict(item="Status bit order and restart rollback rejection", result="PASS", evidence=f"{test_source}; tests/test_stage2.py; tests/test_stage6.py; reports/attack_matrix.csv"),
        dict(item="No H delivery false denial under normal conditions", result="PASS" if normal_false == 0 else "NOT MET", evidence="reports/propagation_summary.csv; reports/h_false_denials.md; runs/false_denial_investigation.json"),
        dict(item="Offline late grants and B2 reconnect behavior recorded", result="PASS", evidence="reports/propagation_summary.csv; reports/observation_diagnostics.md"),
        dict(item="Selected canaries absent from inspected files", result="PASS", evidence=f"{test_source}; tests/test_stage6.py::test_hardened_end_to_end_and_canary"),
        dict(item="Stored token/event mapping and deliberately injected orphan", result="PASS" if governance["orphan_count"] == 1 else "NOT MET", evidence="runs/governance.json; reports/orphan_audit.txt"),
        dict(item="Withdrawal step count no greater than give", result="PASS" if ease["pass"] else "NOT MET", evidence="reports/ease_of_withdrawal.json"),
        dict(item="Complete attack observations without harness errors", result="PASS", evidence="runs/attacks.csv; reports/attack_matrix.csv"),
        dict(item="Outage decision rule, branch and intervals generated", result="PASS", evidence="reports/decision.json; reports/outage_summary.csv"),
        dict(item="Demonstration and owned-service cleanup", result="PASS", evidence="runs/final_demo.json; runs/final_process_check.json"),
    ]
    atomic_json(ROOT / "reports" / "acceptance.json", acceptance)
    (ROOT / "reports" / "acceptance.md").write_text("# Acceptance evidence\n\n" + table(acceptance, [("item", "Criterion"), ("result", "Observed result"), ("evidence", "Evidence")]) + "\n\n" + investigation_text.replace("# H normal-condition", "## H normal-condition", 1) + "\n\n" + hardening_text + "\n\n" + keepalive_text + "\n\n" + repro_text.replace('(reports/keepalive_repro.png)', '(keepalive_repro.png)'), encoding="utf-8")
    attack_counts = Counter((r["design"], r["result"]) for r in data["attacks"])
    attack_rows = [dict(design=d, **{outcome: attack_counts[(d, outcome)] for outcome in sorted({r['result'] for r in data['attacks']})})
                   for d in sorted({r["design"] for r in data["attacks"]})]
    prop_columns = [(key, title) for key, title in (("design", "Design"), ("prop", "Mode"), ("ttl", "Cache/refresh s"),
                    ("cond", "Condition"), ("n", "Trials"), ("settled_s_median", "Last grant median s"),
                    ("settled_s_ci_low", "CI low"), ("settled_s_ci_high", "CI high"), ("settled_s_p95", "p95 s"),
                    ("late_grants", "Late grants"), ("false_denials", "False denials"), ("censored", "Censored"))]
    prop_typed = [{**row, **{k: float(row[k]) for k in ("ttl", "settled_s_median", "settled_s_ci_low", "settled_s_ci_high", "settled_s_p95")}} for row in prop["summary"]]
    legal = data["legal"]
    outcome_columns = [("design", "Design")] + [(key, key) for key in attack_rows[0] if key != "design"]
    text = "\n\n".join([
        "# ConsentGuard: measured consent enforcement and revocation",
        "Generated from complete real campaigns. This is a consent enforcement and revocation prototype aligned to DPDP obligations.",
        "## Problem and course case",
        "The supplied ShopSense–IFA case concerns secondary use: data supplied for delivery becomes useful for analytics. "
        "A consent checkbox alone cannot constrain a processor. ConsentGuard makes purpose, recipient, subject and fields "
        "part of enforceable credentials and measures what happens after purpose-specific withdrawal. The order agent "
        "illustrates least privilege when an automated caller attempts a broader task.",
        "## Legal triggers and scope",
        f"The verified source archive yields {legal['main_consent_duties_date']} for the main consent duties and "
        f"{legal['consent_manager_date']} for the Consent Manager provision and rule. "
        "See [legal source review](docs/legal_sources.md) for authoritative links, publication-date interpretation, "
        "corrigenda and the CERT-In agent advisory. Verify operative instruments again before submission. "
        "This is an educational mapping and forward-looking engineering prototype, not a current-compliance claim. "
        "Recorded propagation is measured evidence of technically achievable propagation; it does not define reasonable time.",
        "## Architecture and controls",
        "```mermaid\nflowchart LR\n P[Simulated principal] --> C[Consent service]\n C --> T[Signed purpose token and receipt]\n C --> S[Signed revocation status]\n T --> H[Holder client or order agent]\n H --> E[Processor PEP]\n S --> E\n F[Fiduciary seeder] --> D[Sealed synthetic processor records]\n E --> D\n E --> A[Decision audit]\n```",
        "The consent service is payload-blind and retains pseudonymous consent metadata. Separate delivery and analytics "
        "processes decrypt only fields permitted by their enforcement path. H checks holder proof, complete signed requests, "
        "replay, scope and signed revocation with persisted version/hash high-water state. The status format is adapted from "
        "W3C Bitstring Status List v1.0. B1 is the deliberately weak cached plain flag with notification and fail-open "
        "behavior. B2 verifies scoped signed tokens and periodically loads signed status, retaining a stale snapshot "
        "across restart; it omits request proof, replay and rollback protection. These are this project's baseline definitions.",
        "## Experiment method",
        f"Propagation completed {len(prop['raw'])} trials over {len(prop['manifest']['configurations'])} configurations, "
        f"with {prop['manifest']['reps']} repetitions per configuration. H configurations="
        f"{sum(c['design'] == 'h' for c in prop['manifest']['configurations'])}; "
        f"baseline configurations={sum(c['design'] != 'h' for c in prop['manifest']['configurations'])}. "
        f"Observed windows (seconds): {', '.join(str(v) for v in sorted({float(r['window_s']) for r in prop['raw']}))}. "
        f"Outage completed {len(outage['raw'])} trials over {len(outage['manifest']['configurations'])} configurations, "
        f"with {outage['manifest']['reps']} repetitions per configuration and window {outage['manifest']['window']} seconds. "
        f"Workers: {prop['manifest']['workers']} for propagation and {outage['manifest']['workers']} for outage. "
        "Sources: runs/propagation_full/manifest.json, runs/outage_full/manifest.json and their CSV checkpoints.",
        "The handover's stated configuration total contradicted its enumerated combinations. The user selected the "
        "explicitly enumerated matrix. This prunes the broader specification while retaining both baseline designs, "
        "push/poll, cache settings and normal/dropped-notification/reconnect conditions. Each repetition uses a fresh "
        "synthetic principal and consent events; each configuration owns an isolated service stack. Queues balance "
        "observation time and resumes use new stacks for missing repetitions. No completed row was edited or discarded.",
        f"Bootstrap resamples={context['bootstrap']['n']}; seed={context['bootstrap']['seed']}; "
        f"confidence level={(1-context['bootstrap']['alpha'])*100:g} percent. Source: runs/report_context.json. "
        "Intervals estimate the median. First denial is the received policy denial of a request sent after withdrawal "
        "was initiated. Last grant records the last successful response in the window; the zero sentinel means no "
        "successful post-withdrawal request. Connection errors and server errors are unavailable. An unavailable or "
        "successful tail is censored. Finite windows cannot prove permanent cessation.",
        "## Attack results",
        table(attack_rows, outcome_columns),
        "Source: runs/attacks.csv, generated reports/attack_matrix.csv and [complete matrix](reports/attack_matrix.md). "
        "Stored-field attacks exercise data actually present at the target processor. The B1 rollback case is "
        "NOT_APPLICABLE because B1 has no status list. Every block retains its reason; different-control blocks "
        "are flagged and cannot establish the attacked control. Token-to-event detection is reported as detection.",
        "## Propagation results",
        table(prop_typed, prop_columns),
        "Source: runs/propagation_full CSV checkpoints; reports/propagation_summary.csv. "
        "First-denial, mean, maximum and additional availability statistics are in the companion CSV. "
        "![Last successful access and median interval](reports/settled_time.png)\n\n"
        "![Grants after first denial](reports/late_grants.png)",
        f"H normal-condition delivery false denials={normal_false}; H late grants={late}; H censored trials={censored}. "
        "Source: runs/report_context.json derived from the complete CSVs. "
        "The normal-condition zero-false-denial criterion is " + ("met." if normal_false == 0 else "NOT MET. ") +
        "The [independent diagnostics](reports/observation_diagnostics.md) identify cm_down and replay denials "
        "outside revocation enforcement. cm_down alone is not evidence that revocation was learned. These findings "
        "remain in the results. A replay reason can include timestamp freshness failure; the stored response reason "
        "does not establish a repeated nonce or the underlying host cause.",
        f"Archived propagation interruptions={len(interruptions)}. Source: [campaign history](reports/campaign_history.md). "
        "Interrupted attempts are absent from completed-trial distributions, which can bias apparent performance. "
        "Withdrawal-response timeouts, startup failures and interruptions without a logged cause are disclosed. "
        "Host scheduling and pauses can affect the nominal normal condition. The preserved timelines and censoring "
        "are evidence of those limits; nominal configuration names do not guarantee uninterrupted host execution.",
        investigation_text.replace("# H normal-condition", "## H normal-condition", 1),
        hardening_text,
        keepalive_text,
        repro_text,
        "## Outage decision and withdrawal effort",
        f"Archived outage interruptions={len(outage_interruptions)}. Source: [outage history](reports/outage_history.md). "
        "The user-requested pause is separately preserved in runs/outage_full/pause.json. Resumes retain completed "
        "trials, but interrupted attempts are not part of the trial distributions.",
        (ROOT / "reports" / "decision_table.md").read_text(encoding="utf-8").replace("# Outage policy decision", "### Policy selection"),
        "![Outage trade-off](reports/outage_tradeoff.png)",
        (ROOT / "reports" / "ease_of_withdrawal.md").read_text(encoding="utf-8").replace("# Ease of withdrawal", "### Automated withdrawal flows"),
        "The privacy/availability choice connects the ShopSense–IFA secondary-use decision to measured exposure and "
        "lost legitimate delivery requests. Fewer UI steps do not establish faster responses or better human usability.",
        "## Governance and incident evidence",
        f"Executed audit rows={len(audit)}; consent-history events={len(history['events'])}; injected orphans detected="
        f"{governance['orphan_count']}; incident post-withdrawal grants={len(ir['post_withdrawal_grants'])}; "
        f"recovery observations={len(ir['recovery']['observations'])}. Sources: reports/audit_log.csv, "
        "reports/consent_history_P001.json, runs/governance.json, runs/ir_drill.json. "
        "See [policy](docs/policy.md), [risk register](docs/risk_register.md), [educational control mapping]"
        "(docs/control_mapping.md) and [executed incident drill](docs/ir_drill_record.md). "
        "The incident lead owns coordination, the service owner owns containment/availability, the security lead "
        "owns technical controls and the DPO owns legal assessment. Internal notification is a local drill record. "
        "Authorized processor status alone would not settle a real breach assessment; this lab uses synthetic data.",
        "## Limitations",
        "Authentication is simulated. All traffic is loopback on this Windows host, with injected processor latency; "
        "timer granularity, thread scheduling, service-start delays and host pauses limit external validity. "
        "Baseline choices and sequential, unpaired configuration runs limit generalization. Dropped pushes are "
        "random and the workload is small. The outage withdrawal is a direct-store simulation. Keys are local files "
        "and there is no deployment-grade identity, key rotation, consent-manager registration or organizational "
        "governance. A processor bypassing its PEP can retain or copy plaintext. Acknowledgement establishes loaded "
        "status, not completion of every in-flight request or erasure of earlier copies. Selected canaries were not "
        "found in the inspected files; that inspection cannot prove absence of all payloads. Consent-history field "
        "names imply no ISO/IEC or DPV conformance. This project makes no claim that a regulator has approved its "
        "status format or that its measured delay is legally reasonable.",
        "## Course mapping",
        "Source: SPEC.md course mapping. Foundations and IAAA connect to signatures, separate holder identities, "
        "scope checks and measured availability. GRC connects to owner/control/test evidence; policy to ESSP/ISSP/SysSP; "
        "risk management to measured residual exposure; incident response to the executed drill; defense technologies "
        "to request proof, encryption and attack controls; privacy measurement to purpose-specific exposure; breach "
        "analysis to the DPO assessment; DPDP/GDPR to consent evidence and withdrawal ease; privacy economics to "
        "the outage trade-off and secondary-use case.",
        "## Final verification and honest findings",
        f"Executed tests={counts['tests']}, failures={counts['failures']}, errors={counts['errors']}, "
        f"skipped={counts['skipped']}. Source: {xml_path.relative_to(ROOT).as_posix()}. "
        "The demonstration and cleanup evidence are stored in runs/final_demo.json and runs/final_process_check.json. "
        "Tests passing does not erase an unmet empirical acceptance criterion.",
        table(acceptance, [("item", "Criterion"), ("result", "Observed result"), ("evidence", "Evidence")]),
        "All measured table entries are generated from saved evidence. Raw runs are preserved locally and ignored "
        "by Git; generated artifacts and code are committed. [Assumptions](docs/ASSUMPTIONS.md) lists design "
        "adjustments and remaining interpretation limits. Missing required evidence causes this report builder to fail. "
        "The [workflow review](reports/workflow_review.md) distinguishes verified execution evidence from historical "
        "workflow steps that cannot be retrospectively established."
    ]) + "\n"
    if "TODO(data)" in text:
        raise ValueError("Unresolved report data")
    (ROOT / "REPORT.md").write_text(text, encoding="utf-8")
    sources = [ROOT / "runs" / "report_context.json", xml_path, ROOT / "runs" / "attacks.csv",
               ROOT / "runs" / "ir_drill.json", ROOT / "runs" / "governance.json", ROOT / "runs" / "final_demo.json",
               ROOT / "runs" / "final_process_check.json", ROOT / "runs" / "legal" / "verified.json", ease_raw,
               ROOT / "runs" / "final_commands.json",
               ROOT / "runs" / "false_denial_investigation.json", ROOT / "reports" / "h_false_denials.md",
               ROOT / "runs" / "hardening" / "results.json", ROOT / "reports" / "hardening.md",
               *[ROOT / name for name in hardening["inputs"]],
               ROOT / "runs" / "keepalive_variant" / "results.json", ROOT / "reports" / "keepalive_variant.md",
               *[ROOT / name for name in keepalive["inputs"]],
               ROOT / "runs" / "keepalive_repro" / "results.json", ROOT / "reports" / "keepalive_repro.md",
               ROOT / "reports" / "keepalive_repro.png", *[ROOT / name for name in repro["inputs"]],
               *prop["paths"], *outage["paths"], *sorted((ROOT / "reports").glob("*.csv")),
               ROOT / "reports" / "decision.json", ROOT / "reports" / "ease_of_withdrawal.json"]
    atomic_json(ROOT / "reports" / "report_sources.json", {p.relative_to(ROOT).as_posix(): sha256(p) for p in sources})
    return context


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-results", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.test_results), indent=2))
