"""Render an incident drill only after real detection, containment and recovery."""
import argparse
from datetime import datetime, timezone
from pathlib import Path

from docs.report_sources import ROOT, read_json, sha256


def utc(ts):
    return datetime.fromtimestamp(float(ts), timezone.utc).isoformat()


def render(raw, source):
    stages = [event["stage"] for event in raw["timeline"]]
    if stages != ["Detect", "Triage", "Contain", "Notify", "Recover", "Close"]:
        raise ValueError("Incomplete incident timeline")
    times = [float(event["ts"]) for event in raw["timeline"]]
    if times != sorted(times):
        raise ValueError("Incident timeline is not chronological")
    grants = raw["post_withdrawal_grants"]
    if not grants or any(row["decision"] != "allow" or row["purpose"] != "analytics"
                         or row["principal_pid"] != raw["pid"] or row["ts"] < raw["withdraw_ts"] for row in grants):
        raise ValueError("No valid post-withdrawal grant evidence")
    recovery = raw["recovery"]
    duration = recovery["end_epoch"] - recovery["start_epoch"]
    if duration < recovery["requested_window_s"] or not recovery["observations"]:
        raise ValueError("Incomplete recovery observation window")
    if raw["containment_observation"]["status"] != 403 or any(row["status"] != 403 for row in recovery["observations"]):
        raise ValueError("Recovery did not establish uninterrupted policy denials")
    for row in recovery["observations"]:
        if not recovery["start_epoch"] <= row["send_epoch"] <= recovery["end_epoch"]:
            raise ValueError("Recovery observation outside recorded window")
    fields = sum(len(row["fields"]) for row in grants)
    lines = ["# Incident drill: post-withdrawal analytics access", "",
             f"Source: `{source}`. Stack evidence: `{raw['run_dir']}`. Design: {raw['design']}.", "",
             "Owner: incident lead. Technical containment: service owner. Control remediation: security lead. "
             "Purpose, legal-basis and notification assessment: DPO. These are assigned lab roles.", "",
             "| Stage | Recorded UTC time | Observation or action |", "|---|---|---|"]
    lines += [f"| {row['stage']} | {utc(row['ts'])} | {row['detail']} |" for row in raw["timeline"]]
    lines += ["", f"Withdrawal recorded at {utc(raw['withdraw_ts'])}. Processor: analytics; "
              f"pseudonymous principal: {raw['pid']}. Observed post-withdrawal grants: {len(grants)}; "
              f"fields exposed: {fields}. First/last audited grant: {utc(min(row['ts'] for row in grants))} "
              f"through {utc(max(row['ts'] for row in grants))}.", "",
              f"Forced stale-cache fallback used: {raw['forced_stale']}. The containment check returned "
              f"HTTP {raw['containment_observation']['status']}. Recovery observed "
              f"{len(recovery['observations'])} further denied requests over {duration:.4f} seconds "
              f"(requested window: {recovery['requested_window_s']:g} seconds).", "",
              "Notification is an internal drill record addressed to the DPO; no external message or "
              "regulatory notification is sent by this script. The recipient processor belongs to the same "
              "fiduciary in the lab, but that role alone would not resolve a real breach assessment. "
              "The data is synthetic. This is an educational late-enforcement incident assessment, "
              "not a determination that real post-withdrawal access is exempt from breach obligations.", "",
              f"Root cause: {raw['root_cause']}. Closure owner: incident lead. "
              "The service owner must review the measured cache/failure policy; the security lead must "
              "preserve scope controls; the DPO must review any proposed legal exception.", "",
              "Remaining uncertainty: audit timestamps record server-side completion, whereas campaign "
              "metrics classify requests by client send time. In-flight responses can cross the withdrawal "
              "boundary. Finite recovery observations do not prove permanent cessation. This lab does "
              "not measure adversarial host compromise or off-platform copies.", ""]
    return "\n".join(lines)


def build(source=None, root=ROOT):
    source = source or root / "runs" / "ir_drill.json"
    source = source.resolve()
    if not source.is_relative_to((root / "runs").resolve()):
        raise ValueError("Drill evidence must be under runs/")
    raw = read_json(source)
    result = render(raw, source.relative_to(root).as_posix())
    result += f"\nRaw evidence SHA-256: `{sha256(source)}`.\n"
    (root / "docs" / "ir_drill_record.md").write_text(result, encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    build(args.source)
