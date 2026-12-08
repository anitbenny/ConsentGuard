"""Record a completed hardening phase using saved results and full-suite evidence."""
from config import ROOT
from docs.report_sources import read_json
from experiments.build_report_tables import test_counts


def append_once(path, marker, text):
    current = path.read_text(encoding="utf-8")
    following = ""
    if marker in current:
        current, previous = current.split(marker, 1)
        next_section = previous.find("\n## ")
        if next_section >= 0:
            following = previous[next_section:]
    path.write_text(current.rstrip() + "\n\n" + marker + "\n\n" + text + "\n" + following, encoding="utf-8")


def main():
    results = read_json(ROOT / "runs" / "hardening" / "results.json")
    manifest = results["manifest"]
    tests = test_counts(ROOT / "runs" / "hardening-tests.xml")
    if tests["failures"] or tests["errors"] or tests["skipped"]:
        raise RuntimeError("Cannot record a green phase from a non-green full suite")
    original = read_json(ROOT / "runs" / "false_denial_investigation.json")
    validation = read_json(ROOT / "runs" / "hardening" / "validation_snapshot.json")
    initial = test_counts(ROOT / "runs" / "hardening" / "initial_validation_failure" / "hardening-tests.xml")
    trials = sum(r["trials"] for r in results["summaries"])
    false = sum(r["false_denials"] for r in results["summaries"])
    assumptions = (
        "The user authorized a separate diagnostic rerun of only the originally affected H configurations. "
        f"The saved manifest declares configurations={len(manifest['configs'])}, repetitions each={manifest['reps']}, "
        f"window seconds={manifest['window']}, default retry count={manifest['retry_count']}. "
        "The original campaign CSVs, raw observations and historical investigation are not replaced. "
        "Frozen historical source bytes are verified against their Git revision; current source differences are explicit. "
        "Targeted regression checks overlapped the diagnostic campaign; final full pytest ran afterwards. "
        "The diagnostic workers do not reproduce identical historical host load, so results are not paired.\n\n"
        f"Separate trials={trials}; delivery false denials={false}; cm_down categories={results['category_counts']}; "
        f"exception types={results['exception_type_counts']}. Original false denials={original['count']} remain in the "
        "original acceptance result, which is NOT MET. Remote disconnect, reset, timeout and busy-service explanations "
        "are distinguished by evidence; HTTP service unavailable alone does not prove busy, and a remote protocol "
        "disconnect alone does not prove a TCP reset. Historical exception subtypes remain unavailable. "
        "A one-retry variant is conditional on a fetch timeout in the normal-condition diagnostic run; controlled "
        "stopped-service tests are not normal-condition campaign observations.\n\n"
        "Audit detail stores exception type and a safe message with cause types and numeric status/OS codes. "
        "Messages use an allowlist rather than logging arbitrary exception text, preventing credentials, URLs, "
        "tokens, response bodies and file paths from leaking. Public error codes remain unchanged. Legacy audit "
        "databases gain a default-empty detail column without rewriting historical rows. "
        "AGENTS.md now copies the handover section rules verbatim; this does not reconstruct missing early workflow history."
    )
    assumptions += (f"\n\nInitial main-workspace full-suite result={initial}. Its immutable-manifest guard correctly "
                    "refused the historical fixed outage-smoke directory under changed source bytes. The failed "
                    "validation record is archived. The unchanged full suite was rerun in a byte-verified fresh "
                    f"source snapshot ({validation['snapshot']}) with isolated run storage. Original smoke/campaign "
                    "rows, test assertions and the guard were preserved. Extra full-duration outage smoke trials "
                    "remain integration-test evidence and are excluded from all original campaign counts.")
    append_once(ROOT / "docs" / "ASSUMPTIONS.md", "## Diagnostic hardening phase", assumptions)
    record = (
        "- [x] Diagnostic hardening completed. Added safe exception diagnostics and persistent reason detail for "
        "data, notification and admin cm_down failures and retained details in safe audit exports; created AGENTS.md from the handover rules. "
        "Added a separately versioned background/resumable runner, attribution report generator and regression tests. "
        "Updated report generation, README reproduction instructions, assumptions and workflow review.\n\n"
        f"Separate diagnostic trials={trials}; requested repetitions per configuration={manifest['reps']}; "
        f"delivery false denials={false}; cm_down categories={results['category_counts']}. "
        f"Full pytest: {tests}. Source: runs/hardening-tests.xml. Red/green targeted evidence is retained locally. "
        "One new regression expectation initially assumed a stopped Windows listener always refuses immediately; "
        "it was corrected to accept either a diagnosed refusal or connect timeout. Existing tests were unchanged.\n\n"
        "Assumptions: separate source version and unmatched concurrent host load; historical exception subtypes "
        "cannot be recovered. Original campaign CSV hashes are verified unchanged. The original zero-false-denial "
        "criterion remains NOT MET. Remaining early phase-history limitations are disclosed, not fabricated. "
        "Sources: runs/hardening/results.json, reports/hardening.md and reports/workflow_review.md."
    )
    record += (f"\n\nInitial full-suite failure retained: {initial}. Cause: historical smoke manifest versus new source "
               "version. The unchanged suite passed from isolated source/run storage; no test assertion or source "
               "guard was weakened. Evidence: runs/hardening/validation_snapshot.json and initial_validation_failure/.")
    append_once(ROOT / "PROGRESS.md", "## Diagnostic hardening execution record", record)


if __name__ == "__main__":
    main()
