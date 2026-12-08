"""Attribute the separate keepalive variant from raw observations and private audits."""
import json
import sqlite3
import statistics
import xml.etree.ElementTree as ET
from collections import Counter
from contextlib import closing

from config import ROOT
from docs.report_sources import read_csv, read_json
from experiments.evidence import atomic_json, file_hash
from experiments.keepalive_support import DIRECTORY, frozen_hardening, verify_preserved
from experiments.keepalive_variant import csv_path, verify_manifest


def collect(require_complete=True):
    manifest = read_json(DIRECTORY / "manifest.json")
    verify_manifest(manifest)
    if require_complete:
        complete = read_json(DIRECTORY / "complete.json")
        if complete["completed"] != complete["requested"]:
            raise ValueError("Incomplete keepalive experiment")
        verify_preserved(read_json(DIRECTORY / "before.json"))
    inputs, summaries, denied_delivery, cm_down, directories = {}, [], [], [], {}
    def preserve(path):
        inputs[path.relative_to(ROOT).as_posix()] = file_hash(path)
    for name in ("manifest.json", "before.json"):
        preserve(DIRECTORY / name)
    if require_complete:
        preserve(DIRECTORY / "complete.json")
        validation = read_json(DIRECTORY / "validation_snapshot.json")
        if validation.get("exit_code") != 0 or validation["tests_xml_sha256"] != file_hash(DIRECTORY / "tests.xml"):
            raise ValueError("No successful full-suite evidence for this variant")
        resume = read_json(DIRECTORY / "resume_check.json")
        if not resume["completed_csvs_unchanged"] or any(file_hash(ROOT / name) != digest for name, digest in resume["csv_sha256"].items()):
            raise ValueError("Completed CSV preservation check failed")
        if read_json(DIRECTORY / "process_check.json")["owned_uvicorn"]:
            raise ValueError("Variant processes remain running")
        for name in ("validation_snapshot.json", "tests.xml", "resume_check.json", "process_check.json"):
            preserve(DIRECTORY / name)
        server_environment = read_json(DIRECTORY / "server_environment.json")
        if server_environment["uvicorn_timeout_keep_alive_override"] is not None:
            raise ValueError("Unexpected server timeout override")
        preserve(DIRECTORY / "server_environment.json")
        smoke = ROOT / validation["snapshot"] / "runs" / "outage_smoke_stage9"
        for name in ("manifest.json", "complete.json"):
            preserve(smoke / name)
    for config in manifest["configs"]:
        path = csv_path(config["prop"])
        rows = read_csv(path) if path.exists() else []
        reps = [int(r["rep"]) for r in rows]
        if len(reps) != len(set(reps)) or not set(reps) <= set(range(manifest["reps"])):
            raise ValueError("Duplicate or unexpected variant repetition")
        if require_complete and set(reps) != set(range(manifest["reps"])):
            raise ValueError("Missing full variant repetitions")
        if rows:
            preserve(path)
        reason_counts = Counter()
        last_receives = []
        for row in rows:
            if (row["design"], row["prop"], float(row["ttl"]), row["cond"], float(row["window_s"])) != (
                    "h", config["prop"], config["ttl"], "normal", manifest["window"]):
                raise ValueError("Wrong variant configuration or window")
            raw = (ROOT / row["raw_file"]).resolve()
            if not raw.is_relative_to(ROOT / "runs") or file_hash(raw) != row["raw_sha256"]:
                raise ValueError("Variant raw data hash mismatch")
            preserve(raw)
            directories[raw.parent] = config
            metadata = read_json(raw.parent / "metadata.json")
            if (metadata["mode"], metadata["fail"], metadata["ttl"], metadata["prop"], metadata["drop"], metadata["processor_app"]) != (
                    "h", "closed", config["ttl"], config["prop"], 0, "experiments.keepalive_processor:app"):
                raise ValueError("Run metadata does not identify the declared variant")
            observations = read_json(raw)
            last_receives.append(max(o["recv_s"] for o in observations))
            delivery = [o for o in observations if o["processor"] == "delivery"]
            denials = [o for o in delivery if o["status"] in (401, 403)]
            if len(delivery) != int(row["total_delivery_requests"]) or len(denials) != int(row["false_denials"]):
                raise ValueError("Delivery counters disagree with raw responses")
            reason_counts.update(o["reason"] for o in denials)
            pid = f"P{int(row['rep']) + 1:03d}"
            for observed in denials:
                db = raw.parent / "delivery" / "pep.db"
                with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as conn:
                    conn.row_factory = sqlite3.Row
                    audit = [dict(r) for r in conn.execute(
                        "SELECT rowid,ts,reason,reason_detail FROM audit WHERE principal_pid=? AND purpose='delivery' "
                        "AND decision='deny' AND ts>=? AND ts<=?", (pid, float(row["t0_epoch"])+observed["send_s"],
                                                                   float(row["t0_epoch"])+observed["recv_s"]))]
                if len(audit) != 1 or audit[0]["reason"] != observed["reason"]:
                    raise ValueError("No unique audit match for denied delivery")
                audit[0]["reason_detail"] = json.loads(audit[0]["reason_detail"])
                with closing(sqlite3.connect((raw.parent / "consent_service.db").as_uri()+"?mode=ro", uri=True)) as conn:
                    consent = conn.execute("SELECT e.event_id,w.ts FROM consent_events e LEFT JOIN withdrawals w USING(event_id) "
                                           "WHERE e.principal_pid=? AND e.purpose='delivery'", (pid,)).fetchall()
                if not consent or any(r[1] is not None for r in consent):
                    raise ValueError("Denied delivery did not have active consent")
                denied_delivery.append(dict(config, rep=int(row["rep"]), pid=pid, observation=observed,
                                            raw_file=row["raw_file"], audit_file=db.relative_to(ROOT).as_posix(), audit=audit[0]))
        summary = dict(config, trials=len(rows), delivery_false_denial_reasons=dict(reason_counts))
        summary["last_receive_s_min"] = min(last_receives) if last_receives else None
        summary["last_receive_s_max"] = max(last_receives) if last_receives else None
        for key in ("total_delivery_requests", "false_denials", "delivery_unavailable", "agent_denials",
                    "agent_unavailable", "analytics_unavailable", "late_grants"):
            summary[key] = sum(int(r[key]) for r in rows)
        summary["censored"] = sum(r["censored"].lower() in {"true", "1"} for r in rows)
        for key in ("first_deny_s", "settled_s"):
            values = [float(r[key]) for r in rows if r[key]]
            summary[key+"_median"] = statistics.median(values) if values else None
        summaries.append(summary)
    effective = []
    for directory, config in directories.items():
        preserve(directory / "metadata.json")
        for processor in ("delivery", "analytics"):
            transport_file = directory / processor / "status_transport.json"
            transport = read_json(transport_file)
            for key in ("keepalive_expiry_s", "max_connections", "max_keepalive_connections", "retry_count"):
                if transport[key] != manifest[key]:
                    raise ValueError("Effective pool configuration changed")
            if set(transport["timeout"].values()) != {1.0}:
                raise ValueError("Status timeout changed")
            preserve(transport_file)
            effective.append(dict(config, processor=processor, **transport))
            db = directory / processor / "pep.db"
            with closing(sqlite3.connect(db.as_uri()+"?mode=ro", uri=True)) as conn:
                conn.row_factory = sqlite3.Row
                for item in conn.execute("SELECT rowid,ts,principal_pid,purpose,reason_detail FROM audit WHERE reason='cm_down'"):
                    event = dict(item)
                    event["reason_detail"] = json.loads(event["reason_detail"])
                    if not event["reason_detail"].get("exception_type") or not event["reason_detail"].get("message"):
                        raise ValueError("Missing cm_down diagnostic details")
                    cm_down.append(dict(config, processor=processor, audit_file=db.relative_to(ROOT).as_posix(), **event))
            if require_complete:
                preserve(db)
                if db.with_name(db.name+"-wal").exists():
                    preserve(db.with_name(db.name+"-wal"))
        if require_complete:
            preserve(directory / "consent_service.db")
            if (directory / "consent_service.db-wal").exists():
                preserve(directory / "consent_service.db-wal")
    for summary in summaries:
        events = [e for e in cm_down if e["prop"] == summary["prop"]]
        summary["cm_down_audit_count"] = len(events)
        summary["cm_down_exception_types"] = dict(Counter(e["reason_detail"]["exception_type"] for e in events))
        summary["cm_down_by_operation"] = dict(Counter(e["processor"]+":"+e["purpose"] for e in events))
    return dict(manifest=manifest, summaries=summaries, cm_down_events=cm_down, delivery_denials=denied_delivery,
                effective_transports=effective, inputs=inputs, original_data_preserved=require_complete)


def build():
    result = collect()
    baseline = frozen_hardening()
    baseline_runtime = read_json(ROOT / "runs" / "hardening" / "runtime_context.json")
    if baseline_runtime["httpx_keepalive_expiry_s"] != result["manifest"]["baseline_keepalive_expiry_s"]:
        raise ValueError("Historical expiry is not the declared comparator")
    result["baseline_summaries"] = baseline["summaries"]
    result["baseline_cm_down_events"] = baseline["cm_down_events"]
    from experiments.build_report_tables import test_counts
    result["tests"] = test_counts(DIRECTORY / "tests.xml")
    smoke_cases = [c for c in ET.parse(DIRECTORY / "tests.xml").iter("testcase")
                   if c.get("name") == "test_full_window_outage_smoke"]
    if len(smoke_cases) != 1:
        raise ValueError("No unique executed full-window outage test")
    result["outage_test_elapsed_s"] = float(smoke_cases[0].get("time"))
    atomic_json(DIRECTORY / "results.json", result)
    m = result["manifest"]
    lines = ["## Separate keep-alive expiry variant", "",
             "Sources: runs/keepalive_variant/manifest.json, runs/keepalive_variant/results.json, "
             "runs/rerun_keepalive_push.csv and runs/rerun_keepalive_poll.csv. This section is a separate experiment; "
             "no original row or baseline result is replaced or pooled.", "",
             f"Hypothesis: client keep-alive expiry ({m['baseline_keepalive_expiry_s']:g} s) at the server's idle timeout "
             f"({m['server_keepalive_timeout_s']:g} s) can race on status fetch. The explicit variant sets only the processor "
             f"status client's keepalive_expiry to {m['keepalive_expiry_s']:g} s. Effective pool settings were recorded "
             "inside both processor processes. Connection limits, request timeout, TTL, retry count, fail-closed behavior, "
             "request signing, replay/scope/status checks and the consent service remain unchanged.", "",
             f"Variant configurations={len(m['configs'])}; repetitions each={m['reps']}; nominal observation window={m['window']} s; "
             f"completed trials={sum(s['trials'] for s in result['summaries'])}. Warmup={m['warmup']}; "
             f"request-loop sleep={m['poll_ms']} ms. Separate concurrent workers use fresh synthetic principals and run directories. "
             "The ordinary processor entrypoint retains its default expiry; the shorter value is used only by the named variant. "
             "A targeted regression check overlapped opening trials; the full suite ran afterwards. "
             "Runs are neither paired nor randomized, and historical host load is not reproduced.", "",
             "| Separate dataset | Mode | TTL s | Client expiry s | Trials | Delivery requests | Delivery false denials | cm_down audit events | cm_down exception types |",
             "|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for dataset, rows, expiry, events in (("Historical diagnostic H", baseline["summaries"], m["baseline_keepalive_expiry_s"], baseline["cm_down_events"]),
                                         ("Keep-alive variant", result["summaries"], m["keepalive_expiry_s"], result["cm_down_events"])):
        for r in rows:
            selected = [e for e in events if e["prop"] == r["prop"]]
            counts = dict(Counter(e["reason_detail"]["exception_type"] for e in selected))
            requests = r.get("total_delivery_requests", r.get("delivery_requests"))
            lines.append(f"| {dataset} | {r['prop']} | {r['ttl']:g} | {expiry:g} | {r['trials']} | {requests} | "
                         f"{r['false_denials']} | {len(selected)} | {json.dumps(counts, sort_keys=True)} |")
    lines += ["", "cm_down counts include audit events across delivery, agent/order-status and analytics operations, "
              "including warmup or refresh where present. Delivery false denials retain the original definition: "
              "denied address requests with active delivery consent. These columns measure different populations.", "",
              "| Variant mode | Delivery unavailable | Agent denials | Agent unavailable | Analytics unavailable | Late analytics grants | Censored trials | cm_down by processor:operation |",
              "|---|---:|---:|---:|---:|---:|---:|---|"]
    for r in result["summaries"]:
        lines.append(f"| {r['prop']} | {r['delivery_unavailable']} | {r['agent_denials']} | {r['agent_unavailable']} | "
                     f"{r['analytics_unavailable']} | {r['late_grants']} | {r['censored']} | {json.dumps(r['cm_down_by_operation'], sort_keys=True)} |")
    lines += ["", "Variant last-response offsets (seconds after withdrawal initiation), computed from raw observations: " +
              "; ".join(f"{r['prop']} min={r['last_receive_s_min']:.6f}, max={r['last_receive_s_max']:.6f}" for r in result["summaries"]) +
              ". Requests begun before the nominal window ends can complete after it.", ""]
    failures = sum(r["false_denials"] for r in result["summaries"])
    fetch_errors = len(result["cm_down_events"])
    lines += ["", f"Variant observation: delivery false denials={failures}; cm_down audit events={fetch_errors}. " +
              ("No delivery false denial was observed in this finite variant run. This is consistent with the keep-alive "
               "race hypothesis, but does not prove that the race caused historical failures or establish a zero failure probability."
               if failures == 0 and fetch_errors == 0 else
               "No delivery false denial was observed, but cm_down events persist for other operations. "
               "The shorter expiry has not eliminated all recorded status-fetch failures; causality remains unproven."
               if failures == 0 else
               "Delivery false denials persist with the shorter connection expiry. The result does not establish the proposed "
               "expiry change as a complete remedy; recorded exception details identify the observed failure classes."), "",
              "The audit identifies transport failure classes, not the precise reason a peer or host closed a socket. "
              "No packet trace or randomized concurrent control was collected. A separate historical comparison cannot "
              "establish causality; successful runs cannot erase prior availability costs. The original zero-false-denial "
              "criterion remains **NOT MET**. Original campaign and historical diagnostic H results remain visible.", ""]
    if result["cm_down_events"]:
        lines += ["| Mode | Processor | Principal / purpose | Exception | Cause types | OS codes | Safe message | Audit row |",
                  "|---|---|---|---|---|---|---|---|"]
        for e in result["cm_down_events"]:
            d = e["reason_detail"]
            lines.append(f"| {e['prop']} | {e['processor']} | {e['principal_pid']} / {e['purpose']} | {d['exception_type']} | "
                         f"{', '.join(d['cause_types'])} | {json.dumps(d['os_error_codes'])} | {d['message']} | {e['audit_file']}:{e['rowid']} |")
    else:
        lines += ["No cm_down exception type was observed in the variant processor audits."]
    lines += ["", "Default connection limits and the request timeout were retained; no retry was added. "
              "The effective configuration records are stored beside each processor's audit database as status_transport.json. "
              "Original input hashes and before-task document snapshots are recorded in runs/keepalive_variant/before.json.", ""]
    validation = read_json(DIRECTORY / "validation_snapshot.json")
    smoke_dir = ROOT / validation["snapshot"] / "runs" / "outage_smoke_stage9"
    smoke, smoke_manifest = read_json(smoke_dir / "complete.json"), read_json(smoke_dir / "manifest.json")
    lines += [f"Full pytest result={json.dumps(result['tests'], sort_keys=True)}. Source: runs/keepalive_variant/tests.xml. "
              f"The unchanged existing suite plus new transport regressions ran in a byte-verified isolated source snapshot "
              f"at {validation['snapshot']}. Its integration outage smoke completed {smoke['completed']} trials with "
              f"configured nominal windows of {smoke_manifest['window']} seconds. The executed outage test's JUnit elapsed "
              f"time was {result['outage_test_elapsed_s']:.3f} seconds, exceeding its nominal observation schedule. "
              "The underlying reason for that validation overrun was not established. These integration observations "
              "are separate from the normal-condition variant and all historical campaign results. Historical full-suite XML, "
              "validation records, smoke files, campaign rows and diagnostic H records were preserved. "
              "The variant cleanup check found no owned uvicorn processes.", ""]
    (ROOT / "reports" / "keepalive_variant.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(dict(summaries=result["summaries"], cm_down_events=len(result["cm_down_events"])), indent=2))
    return result


if __name__ == "__main__":
    build()
