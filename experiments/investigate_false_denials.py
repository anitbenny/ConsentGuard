"""Correlate preserved normal-condition H denials with read-only audit evidence."""
import inspect
import json
import sqlite3
import time
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from config import ROOT
from docs.report_sources import campaign, read_json, sha256
from experiments.evidence import atomic_json, source_hashes
from pep.status_client import StatusClient
from pep.types import Deny, StatusView


def query(path, sql, parameters=()):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(sql, parameters)]


def policy_reproduction():
    """Independent diagnostic, not a replacement trial or an acceptance test."""
    directory = ROOT / "runs" / "false_denial_policy_checks" / str(time.time_ns())
    directory.mkdir(parents=True)
    results = []
    for failure in ("connect_error", "read_timeout", "http_503"):
        for mode in ("closed", "open"):
            def handler(request):
                if failure == "connect_error":
                    raise httpx.ConnectError("controlled diagnostic", request=request)
                if failure == "read_timeout":
                    raise httpx.ReadTimeout("controlled diagnostic", request=request)
                return httpx.Response(503, request=request)
            client = StatusClient("http://diagnostic.invalid", Ed25519PrivateKey.generate().public_key(),
                                  directory / f"{failure}_{mode}.db", ttl=5, fail_mode=mode)
            client.client.close()
            client.client = httpx.Client(transport=httpx.MockTransport(handler), trust_env=False)
            now = time.time()
            client.cache = StatusView(client.list_id, 0, "diagnostic", bytes(16384), now + 60, now - client.ttl - 1)
            try:
                try:
                    value = client.get(now)
                    outcome = "no_fresh_status" if value is None else "unexpected_cache"
                except Deny as exc:
                    outcome = exc.reason
                expected = "cm_down" if mode == "closed" else "no_fresh_status"
                if outcome != expected:
                    raise ValueError("Failure policy diagnostic disagrees with implementation")
                results.append(dict(injected_failure=failure, fail_mode=mode, outcome=outcome))
            finally:
                client.close()
    return results


def build():
    evidence = campaign(ROOT, "propagation")
    manifest = evidence["manifest"]
    current = source_hashes()
    if manifest["source_sha256"] != current:
        raise ValueError("Cannot attribute historical behavior to changed measurement sources")
    normal = [r for r in evidence["raw"] if r["design"] == "h" and r["cond"] == "normal"]
    inputs = {}
    def preserve(path):
        inputs[path.relative_to(ROOT).as_posix()] = sha256(path)
    for path in evidence["paths"]:
        preserve(path)
    preserve(ROOT / "runs" / "propagation_full" / "manifest.json")
    events = []
    for row in normal:
        if not int(row["false_denials"]):
            continue
        raw = ROOT / row["raw_file"]
        preserve(raw)
        metadata = read_json(raw.parent / "metadata.json")
        preserve(raw.parent / "metadata.json")
        if (metadata["mode"], metadata["fail"], metadata["prop"], metadata["ttl"], metadata["drop"]) != (
                "h", "closed", row["prop"], float(row["ttl"]), 0):
            raise ValueError("Trial metadata does not identify normal-condition fail-closed H")
        delivery = [(i, r) for i, r in enumerate(read_json(raw)) if r["processor"] == "delivery"]
        denied = [(i, r) for i, r in delivery if r["status"] in (401, 403)]
        if len(denied) != int(row["false_denials"]):
            raise ValueError("False-denial counter disagrees with raw delivery responses")
        pid = f"P{int(row['rep']) + 1:03d}"
        audit_db = raw.parent / "delivery" / "pep.db"
        consent_db = raw.parent / "consent_service.db"
        consents = query(consent_db, "SELECT e.event_id,e.purpose,e.aud,e.categories,w.ts AS withdrawn_at "
                         "FROM consent_events e LEFT JOIN withdrawals w USING(event_id) "
                         "WHERE e.principal_pid=? AND e.purpose='delivery'", (pid,))
        if not consents or any(c["withdrawn_at"] is not None for c in consents):
            raise ValueError("Delivery consent was missing or withdrawn")
        for index, observed in denied:
            start = float(row["t0_epoch"]) + observed["send_s"]
            end = float(row["t0_epoch"]) + observed["recv_s"]
            audit = query(audit_db, "SELECT rowid,ts,principal_pid,purpose,fields,decision,reason "
                          "FROM audit WHERE principal_pid=? AND purpose='delivery' AND decision='deny' "
                          "AND ts>=? AND ts<=?", (pid, start, end))
            if len(audit) != 1 or audit[0]["reason"] != observed["reason"]:
                raise ValueError("No unique matching processor audit denial with the same reason")
            if json.loads(audit[0]["fields"]) != ["address"]:
                raise ValueError("Denied audit row was not the authorized address request")
            position = next(j for j, (i, _) in enumerate(delivery) if i == index)
            neighbors = [dict(observation_index=i, **r) for i, r in delivery[max(0, position-1):position+2]]
            events.append(dict(design=row["design"], prop=row["prop"], ttl=float(row["ttl"]), condition=row["cond"],
                               rep=int(row["rep"]), repetition=int(row["rep"])+1, pid=pid, stack_id=int(row["stack_id"]),
                               raw_file=raw.relative_to(ROOT).as_posix(), observation_index=index,
                               observation=observed, response_seconds=observed["recv_s"]-observed["send_s"],
                               audit_file=audit_db.relative_to(ROOT).as_posix(), audit=audit[0],
                               audit_time_utc=datetime.fromtimestamp(audit[0]["ts"], timezone.utc).isoformat(),
                               delivery_consent=consents, delivery_neighbors=neighbors))
        for db in (audit_db, consent_db):
            preserve(db)
            wal = db.with_name(db.name + "-wal")
            if wal.is_file():
                preserve(wal)
        for log in sorted(raw.parent.glob("*.out.log")):
            preserve(log)
    expected = sum(int(r["false_denials"]) for r in normal)
    if len(events) != expected:
        raise ValueError("Investigation does not cover every normal-condition H false denial")
    reasons = Counter(event["audit"]["reason"] for event in events)
    if set(reasons) - {"cm_down"}:
        raise ValueError("An additional reason requires a separate design/harness assessment")
    result = dict(classification="real_fail_closed_availability_cost", count=len(events),
                  normal_h_trials=len(normal), normal_delivery_requests=sum(int(r["total_delivery_requests"]) for r in normal),
                  reason_counts=dict(reasons), events=events, inputs=inputs, measurement_sources_unchanged=True,
                  configured_status_timeout_s=inspect.signature(StatusClient.__init__).parameters["timeout"].default,
                  policy_checks=policy_reproduction(),
                  conclusion="Raw responses and processor audit agree on cm_down while delivery consent remains active. "
                             "The harness correctly counts a genuine fail-closed availability denial. "
                             "No measurement-code fix or campaign rerun is justified by these cases.",
                  uncertainty="cm_down aggregates HTTP/transport and OS errors while fetching status. The historical "
                              "exception type and message were not recorded. A timeout, issuer HTTP error, connection "
                              "failure or load as the underlying cause cannot be distinguished from these records. "
                              "Both observed response durations are shorter than the configured timeout; calling "
                              "either a proven timeout would overstate the evidence.",
                  tradeoff="Fail-closed preserves the authorization/freshness boundary when fresh status cannot be "
                           "obtained, at the cost of denying otherwise legitimate delivery requests. Fail-open "
                           "improves availability but can permit withdrawn processing. Increasing TTL, retrying or "
                           "serving stale status changes latency, load or the revocation-exposure bound and requires "
                           "a separately declared experiment rather than erasing these observations.")
    atomic_json(ROOT / "runs" / "false_denial_investigation.json", result)
    lines = ["# H normal-condition false-denial investigation", "",
             "Source: `runs/false_denial_investigation.json`; all rows below are generated from original campaign "
             "CSV/raw observations and read-only processor/consent databases. Rep is the zero-based CSV value; "
             "repetition is its human-readable ordinal. No original campaign CSV or raw observation was changed.", "",
             f"Matched processor denials: {len(events)} over {len(normal)} normal-condition H trials and "
             f"{result['normal_delivery_requests']} delivery requests. Audit reason counts: " +
             ", ".join(f"`{reason}`={count}" for reason, count in sorted(reasons.items())) + ".", "",
             "| Mode | TTL s | CSV rep | Repetition | Principal | HTTP | Audit reason | Audit rowid | Send s after t0 | Receive s after t0 |",
             "|---|---:|---:|---:|---|---:|---|---:|---:|---:|"]
    for event in events:
        o, audit = event["observation"], event["audit"]
        lines.append(f"| {event['prop']} | {event['ttl']:g} | {event['rep']} | {event['repetition']} | {event['pid']} | "
                     f"{o['status']} | {audit['reason']} | {audit['rowid']} | {o['send_s']:.6f} | {o['recv_s']:.6f} |")
    lines += ["", result["conclusion"], "", result["uncertainty"], "", result["tradeoff"], "",
              "The original zero-false-denial acceptance requirement remains **NOT MET**. Root-cause attribution "
              "to a timeout or host load remains unresolved; the fail-closed behavior and the measurement are established.", "",
              "## Exact evidence locations", ""]
    for event in events:
        lines += [f"- {event['prop']}, CSV rep={event['rep']}: `{event['raw_file']}`, observation index "
                  f"{event['observation_index']}; `{event['audit_file']}`, rowid={event['audit']['rowid']}; "
                  f"audit UTC={event['audit_time_utc']}. The recorded address consent is not withdrawn."]
    lines += ["", "## Controlled policy verification", "",
              "Separate deterministic HTTP transport diagnostics exercise an expired status cache; they are not "
              "additional campaign repetitions and do not identify the historical exception subtype.", "",
              "| Injected failure | Failure mode | Observed outcome |", "|---|---|---|"]
    lines += [f"| {r['injected_failure']} | {r['fail_mode']} | {r['outcome']} |" for r in result["policy_checks"]]
    (ROOT / "reports" / "h_false_denials.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("classification", "count", "reason_counts", "normal_delivery_requests")}, indent=2))
    return result


if __name__ == "__main__":
    build()
