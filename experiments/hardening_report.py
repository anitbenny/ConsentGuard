"""Generate diagnostic rerun findings from untouched CSVs, raw responses and audits."""
import json
import sqlite3
import statistics
from collections import Counter
from contextlib import closing

from config import ROOT
from docs.report_sources import read_csv, read_json
from experiments.evidence import atomic_json, file_hash
from experiments.hardening import DIRECTORY, csv_path, verify_sources


def median(values):
    values = list(values)
    return statistics.median(values) if values else None


def seconds(value):
    return "not observed" if value is None else f"{value:.6f}"


def interpreted_cause(detail):
    """Interpret recorded types without rewriting the processor's stored category."""
    types = [detail["exception_type"], *detail["cause_types"]]
    if any(t in {"TimeoutError", "ConnectTimeout", "ReadTimeout", "WriteTimeout", "PoolTimeout"} for t in types):
        return "fetch_timeout"
    if "ConnectionAbortedError" in types:
        return "connection_aborted"
    return detail["category"]


def collect(require_complete=True):
    manifest = read_json(DIRECTORY / "manifest.json")
    verify_sources(manifest)
    if require_complete:
        complete = read_json(DIRECTORY / "complete.json")
        if complete["completed"] != complete["requested"]:
            raise ValueError("Hardening rerun is incomplete")
    summaries, denials, inputs, directories = [], [], {}, {}
    def preserve(path):
        inputs[path.relative_to(ROOT).as_posix()] = file_hash(path)
    preserve(DIRECTORY / "manifest.json")
    preserve(DIRECTORY / "runtime_context.json")
    if require_complete:
        preserve(DIRECTORY / "complete.json")
        resume = read_json(DIRECTORY / "resume_check.json")
        if not resume["completed_rerun_csvs_unchanged"] or any(file_hash(ROOT / name) != digest for name, digest in resume["csv_sha256"].items()):
            raise ValueError("Completed rerun CSV preservation check failed")
        preserve(DIRECTORY / "resume_check.json")
        validation = read_json(DIRECTORY / "validation_snapshot.json")
        if validation.get("exit_code") != 0:
            raise ValueError("Isolated full-suite validation is not green")
        preserve(DIRECTORY / "validation_snapshot.json")
        preserve(DIRECTORY / "initial_validation_failure" / "hardening-tests.xml")
        for name in ("manifest.json", "complete.json"):
            preserve(ROOT / validation["snapshot"] / "runs" / "outage_smoke_stage9" / name)
    for config in manifest["configs"]:
        path = csv_path(config["prop"])
        rows = read_csv(path) if path.exists() else []
        if require_complete and {int(r["rep"]) for r in rows} != set(range(manifest["reps"])):
            raise ValueError("Rerun repetitions missing")
        if len({int(r["rep"]) for r in rows}) != len(rows):
            raise ValueError("Duplicate rerun repetition")
        if rows:
            preserve(path)
        reasons = Counter()
        for row in rows:
            if (row["design"], row["prop"], float(row["ttl"]), row["cond"], float(row["window_s"])) != (
                    config["design"], config["prop"], config["ttl"], config["cond"], manifest["window"]):
                raise ValueError("Unexpected rerun configuration")
            raw = (ROOT / row["raw_file"]).resolve()
            if not raw.is_relative_to(ROOT / "runs") or file_hash(raw) != row["raw_sha256"]:
                raise ValueError("Rerun raw evidence changed")
            preserve(raw)
            directories[raw.parent] = config
            observations = read_json(raw)
            delivery = [o for o in observations if o["processor"] == "delivery"]
            denied = [o for o in delivery if o["status"] in (401, 403)]
            if len(denied) != int(row["false_denials"]) or len(delivery) != int(row["total_delivery_requests"]):
                raise ValueError("Raw response counts disagree with CSV")
            reasons.update(o["reason"] for o in denied)
            for observed in denied:
                db = raw.parent / "delivery" / "pep.db"
                start = float(row["t0_epoch"]) + observed["send_s"]
                end = float(row["t0_epoch"]) + observed["recv_s"]
                pid = f"P{int(row['rep']) + 1:03d}"
                with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
                    conn.row_factory = sqlite3.Row
                    matches = [dict(r) for r in conn.execute(
                        "SELECT rowid,ts,reason,reason_detail FROM audit WHERE principal_pid=? AND purpose='delivery' "
                        "AND decision='deny' AND ts>=? AND ts<=?", (pid, start, end))]
                if len(matches) != 1 or matches[0]["reason"] != observed["reason"]:
                    raise ValueError("Denied delivery response has no unique matching audit row")
                match = matches[0]
                match["reason_detail"] = json.loads(match["reason_detail"])
                if match["reason"] == "cm_down" and not match["reason_detail"].get("exception_type"):
                    raise ValueError("Missing cm_down exception diagnostic")
                consent_db = raw.parent / "consent_service.db"
                with closing(sqlite3.connect(consent_db.as_uri() + "?mode=ro", uri=True)) as conn:
                    consent = conn.execute(
                        "SELECT e.event_id,w.ts FROM consent_events e LEFT JOIN withdrawals w USING(event_id) "
                        "WHERE e.principal_pid=? AND e.purpose='delivery'", (pid,)).fetchall()
                if not consent or any(r[1] is not None for r in consent):
                    raise ValueError("Denied delivery consent was missing or withdrawn")
                position = delivery.index(observed)
                denials.append(dict(config, rep=int(row["rep"]), pid=pid, raw_file=row["raw_file"],
                                    audit_file=db.relative_to(ROOT).as_posix(), observation=observed, audit=match,
                                    delivery_neighbors=delivery[max(0, position-1):position+2],
                                    active_delivery_event_ids=[r[0] for r in consent]))
        summaries.append(dict(config, trials=len(rows), delivery_requests=sum(int(r["total_delivery_requests"]) for r in rows),
                              false_denials=sum(int(r["false_denials"]) for r in rows), reason_counts=dict(reasons),
                              delivery_unavailable=sum(int(r["delivery_unavailable"]) for r in rows),
                              late_grants=sum(int(r["late_grants"]) for r in rows), censored=sum(r["censored"].lower() in {"true", "1"} for r in rows),
                              first_deny_median_s=median(float(r["first_deny_s"]) for r in rows if r["first_deny_s"]),
                              last_grant_median_s=median(float(r["settled_s"]) for r in rows)))
    fetch_failures = []
    for directory, config in directories.items():
        if require_complete:
            preserve(directory / "consent_service.db")
            consent_wal = directory / "consent_service.db-wal"
            if consent_wal.exists():
                preserve(consent_wal)
        for processor in ("delivery", "analytics"):
            db = directory / processor / "pep.db"
            with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
                conn.row_factory = sqlite3.Row
                for r in conn.execute("SELECT rowid,ts,principal_pid,purpose,reason_detail FROM audit WHERE reason='cm_down'"):
                    event = dict(r)
                    event["reason_detail"] = json.loads(event["reason_detail"])
                    if not event["reason_detail"].get("exception_type") or not event["reason_detail"].get("message"):
                        raise ValueError("A cm_down audit row lacks diagnostic details")
                    event["interpreted_cause"] = interpreted_cause(event["reason_detail"])
                    fetch_failures.append(dict(config, processor=processor, audit_file=db.relative_to(ROOT).as_posix(), **event))
            if require_complete:
                preserve(db)
                wal = db.with_name(db.name + "-wal")
                if wal.exists():
                    preserve(wal)
    categories = Counter(e["reason_detail"]["category"] for e in fetch_failures)
    types = Counter(e["reason_detail"]["exception_type"] for e in fetch_failures)
    interpreted = Counter(e["interpreted_cause"] for e in fetch_failures)
    return dict(manifest=manifest, summaries=summaries, delivery_denials=denials, cm_down_events=fetch_failures,
                category_counts=dict(categories), interpreted_cause_counts=dict(interpreted), exception_type_counts=dict(types), inputs=inputs,
                retry_variant_required=bool(interpreted["fetch_timeout"]))


def build():
    result = collect()
    if result["retry_variant_required"]:
        raise RuntimeError("Fetch timeout observed: declare and measure the separate one-retry variant before finalizing")
    atomic_json(DIRECTORY / "results.json", result)
    manifest = result["manifest"]
    runtime = read_json(DIRECTORY / "runtime_context.json")
    original = read_json(ROOT / "runs" / "false_denial_investigation.json")
    original_manifest = read_json(ROOT / "runs" / "propagation_full" / "manifest.json")
    validation = read_json(DIRECTORY / "validation_snapshot.json")
    smoke_dir = ROOT / validation["snapshot"] / "runs" / "outage_smoke_stage9"
    smoke = read_json(smoke_dir / "complete.json")
    smoke_manifest = read_json(smoke_dir / "manifest.json")
    from experiments.build_report_tables import test_counts
    initial_validation = test_counts(DIRECTORY / "initial_validation_failure" / "hardening-tests.xml")
    attacks = read_csv(ROOT / "reports" / "attack_matrix.csv")
    b1_a12 = next(r for r in attacks if r["design"] == "b1" and r["attack_id"] == "A12")
    b1_a9 = next(r for r in attacks if r["design"] == "b1" and r["attack_id"] == "A9")
    if b1_a12["result"] != "NOT_APPLICABLE" or b1_a9["result"] not in {"SUCCEEDED", "BLOCKED"}:
        raise ValueError("B1 attack applicability or stored-field harness regressed")
    lines = ["## Diagnostic hardening and separate H reruns", "",
             "Sources: `runs/hardening/manifest.json`, `runs/hardening/results.json`, `runs/rerun_hardening_push.csv` "
             "and `runs/rerun_hardening_poll.csv`. Original campaign rows and results are preserved.", "",
             f"Separate configurations={len(result['summaries'])}; repetitions per configuration={manifest['reps']}; "
             f"completed trials={sum(r['trials'] for r in result['summaries'])}; observation window={manifest['window']} seconds. "
             "Only the originally affected normal-condition H push/poll configurations were rerun. "
             "This diagnostic source version changes audit detail, not the default enforcement/retry policy. "
             "Independent concurrent workers and host load differ from the historical campaign; this is not a paired comparison. "
             "Targeted regression checks overlapped the diagnostic campaign; the final full suite ran after it.", "",
             "| Mode | TTL s | Trials | Delivery requests | False denials | Unavailable delivery | Late analytics grants | Censored | First denial median s | Last grant median s |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in result["summaries"]:
        lines.append(f"| {r['prop']} | {r['ttl']:g} | {r['trials']} | {r['delivery_requests']} | {r['false_denials']} | "
                     f"{r['delivery_unavailable']} | {r['late_grants']} | {r['censored']} | "
                     f"{seconds(r['first_deny_median_s'])} | {seconds(r['last_grant_median_s'])} |")
    lines += ["", f"Original normal-condition H false denials remain {original['count']} over "
              f"{original['normal_delivery_requests']} delivery requests. The original zero-false-denial criterion remains **NOT MET**. "
              "The new reruns do not replace, subtract from or pool with that result.", "",
              f"Observed cm_down audit events across rerun processors (including warmup/refresh)={len(result['cm_down_events'])}; "
              f"exception types={json.dumps(result['exception_type_counts'], sort_keys=True)}; "
              f"cause categories={json.dumps(result['category_counts'], sort_keys=True)}.", ""]
    lines += [f"Interpreted exception-chain causes={json.dumps(result['interpreted_cause_counts'], sort_keys=True)}. "
              "ConnectionAbortedError is reported as connection aborted while retaining the audit's original generic "
              "transport/OS category and numeric code. This does not identify which software aborted it.", ""]
    if result["cm_down_events"]:
        lines += ["| Mode | Processor | Principal / operation | Exception type | Cause types | OS codes / HTTP status | Safe message | Category | Audit row |", "|---|---|---|---|---|---|---|---|---|"]
        for e in result["cm_down_events"]:
            d = e["reason_detail"]
            lines.append(f"| {e['prop']} | {e['processor']} | {e['principal_pid']} / {e['purpose']} | "
                         f"{d['exception_type']} | {', '.join(d['cause_types']) or 'none recorded'} | "
                         f"{json.dumps(d['os_error_codes'])} / {d['http_status']} | "
                         f"{d['message']} | {d['category']} / {e['interpreted_cause']} | {e['audit_file']}:{e['rowid']} |")
        lines += ["", "Root-cause attribution applies to the new rows shown above: the recorded exception identifies "
                  "the failed status-fetch operation and its transport/HTTP category. A remote peer disconnect "
                  "without a response establishes transport failure, not a proven timeout, TCP reset or busy issuer. "
                  "The reason the peer closed the connection is not established by these audits. The original "
                  "historical exceptions remain unknown and cannot be retroactively identified by similar new failures."]
    else:
        lines += ["No cm_down failure was reproduced in the rerun audits. Timeout, connection reset and consent-service "
                  "busy are therefore unproven for these reruns. The original failures remain attributable to fail-closed "
                  "status-fetch failure, with their underlying exception subtype unknown. Absence in this finite rerun "
                  "does not establish that the issue is fixed."]
    lines += ["", "### Delivery false-denial attribution in the separate rerun", ""]
    if result["delivery_denials"]:
        lines += ["| Mode | CSV rep | Principal | Reason | Exception type | Category | Audit row |", "|---|---:|---|---|---|---|---|"]
        for e in result["delivery_denials"]:
            audit = e["audit"]
            detail = audit["reason_detail"]
            lines.append(f"| {e['prop']} | {e['rep']} | {e['pid']} | {audit['reason']} | "
                         f"{detail.get('exception_type', 'not a fetch exception')} | "
                         f"{detail.get('category', audit['reason'])} | {e['audit_file']}:{audit['rowid']} |")
        lines += ["", "Every listed delivery denial matches a unique audit row inside the client send/receive interval, "
                  "and its delivery consent is present and unwithdrawn. Exact observations and neighboring responses "
                  "are retained in runs/hardening/results.json. These are genuine fail-closed availability costs, "
                  "not revocation successes or harness counting errors."]
    else:
        lines += ["No delivery false denial occurred in the separate rerun. Any cm_down events listed for analytics "
                  "or refresh are distinct from legitimate delivery denials and are not counted as delivery failures."]
    lines += ["", "No fetch timeout was observed in the diagnostic rerun; the conditional one-retry variant was not triggered. "
              "A forced stopped-service regression test can produce a connection timeout; that is controlled outage evidence, "
              "not a normal-condition campaign finding. No retry result is substituted for original H.", "",
              "The private processor audit now records exception type, a safe message, category, underlying cause types, "
              "numeric OS codes and HTTP status when available. Arbitrary exception text is omitted; only allowlisted "
              "messages are retained to exclude URLs, credentials, tokens, response bodies and local paths. "
              "A remote disconnect is not proof of a TCP reset, and HTTP service unavailable is not proof that the consent "
              "service was busy. Data denials and swallowed notify/admin refresh cm_down failures all retain details. "
              "Public responses retain the stable cm_down reason without exposing diagnostics.", ""]
    lines += [f"Matrix confirmation: the original campaign has {len(original_manifest['configurations'])} configurations, "
              f"with {original_manifest['reps']} repetitions each. B1 A12={b1_a12['result']}; "
              f"B1 A9={b1_a9['result']}. Source: original manifest and reports/attack_matrix.csv.", ""]
    lines += [f"Saved runtime context: versions={json.dumps(runtime['versions'], sort_keys=True)}; "
              f"HTTP client keepalive expiry seconds={runtime['httpx_keepalive_expiry_s']}; "
              f"server keepalive timeout seconds={runtime['uvicorn_keepalive_timeout_s']}. "
              "These defaults provide reproducibility context and do not prove why a specific connection was closed. "
              "Source: runs/hardening/runtime_context.json.", ""]
    lines += ["### Full-suite validation isolation", "",
              f"The initial full suite recorded {json.dumps(initial_validation, sort_keys=True)}. "
              "Its failure was the immutable-source guard rejecting the existing fixed outage-smoke directory after "
              "hardening changed source bytes. The failure record is retained in runs/hardening/initial_validation_failure. "
              "Existing test source, assertions and the manifest guard were not changed. The full suite was then run "
              f"from a byte-verified fresh source snapshot at {validation['snapshot']}, with separate run storage. "
              f"Its outage smoke completed {smoke['completed']} real trials at {smoke_manifest['window']} seconds each. "
              "These are integration-test observations, not replacements for the original outage campaign or diagnostic H reruns. "
              "Source: runs/hardening/validation_snapshot.json and the snapshot's outage smoke manifest/checkpoints.", ""]
    (ROOT / "reports" / "hardening.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("summaries", "category_counts", "exception_type_counts", "retry_variant_required")}, indent=2))
    return result


if __name__ == "__main__":
    build()
