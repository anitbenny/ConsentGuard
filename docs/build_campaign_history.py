"""Generate an interruption ledger without treating interrupted attempts as trials."""
import argparse
from datetime import datetime, timezone
from pathlib import Path

from docs.report_sources import ROOT, read_csv, read_json, sha256


def collect(directory, root=ROOT):
    manifest = read_json(directory / "manifest.json")
    records = []
    for path in sorted((directory / "interruptions").glob("*/record.json")):
        record = read_json(path)
        counts = 0
        for item in record["files"]:
            archived = (root / item["archive"]).resolve()
            source = (root / item["source"]).resolve()
            if not archived.is_relative_to(directory.resolve()) or not source.is_relative_to(root.resolve()):
                raise ValueError("Interruption evidence escapes the workspace")
            if archived.stat().st_size != item["bytes"] or sha256(archived) != item["sha256"]:
                raise ValueError("Interruption archive changed")
            if archived.suffix == ".csv":
                # Completed rows must survive each later resume byte for byte.
                if not source.read_bytes().startswith(archived.read_bytes()):
                    raise ValueError("Previously saved rows were changed or removed")
                counts += len(read_csv(archived))
        if counts != record["completed_repetitions_preserved"]:
            raise ValueError("Interruption trial count disagrees with archived CSVs")
        failures = record.get("worker_failures", [])
        reasons = [line for failure in failures for line in failure.get("exception_lines", [])]
        if not failures:
            for item in record["files"]:
                archived = root / item["archive"]
                if archived.name.startswith("worker_") and archived.suffix == ".log":
                    reasons += [line for line in archived.read_text(encoding="utf-8", errors="replace").splitlines()
                                if line.startswith(("RuntimeError:", "httpx.", "ValueError:"))]
            reasons = sorted(set(reasons))
        if not reasons and any(failure["read_timeout"] for failure in failures):
            reasons = ["Withdrawal-response ReadTimeout in the newly archived log segment"]
        records.append({"record": path.relative_to(root).as_posix(), "time": record["recorded_at"],
                        "completed": counts, "reason": "; ".join(reasons) or "No exception recorded; cause undetermined"})
    return manifest, records


def build(directory=None, root=ROOT):
    directory = (directory or root / "runs" / "propagation_full").resolve()
    manifest, records = collect(directory, root)
    lines = ["# Campaign interruptions and resumes", "",
             f"Campaign source: `{directory.relative_to(root).as_posix()}/manifest.json`. "
             f"Requested configurations: {len(manifest['configurations'])}; "
             f"repetitions per configuration: {manifest['reps']}.", "",
             "| Archive time (UTC) | Completed repetitions preserved | Recorded cause | Evidence |",
             "|---|---:|---|---|"]
    for row in records:
        timestamp = datetime.fromtimestamp(row["time"], timezone.utc).isoformat()
        lines.append(f"| {timestamp} | {row['completed']} | {row['reason']} | `{row['record']}` |")
    lines += ["", f"Archived interruptions: {len(records)}. Counts in successive rows are cumulative; "
              "they must not be summed as independent trials.", "",
              "Every archived CSV is verified as an unchanged prefix of the current CSV. "
              "Interrupted attempts lack a completed-trial row and are rerun in a fresh stack. "
              "Their logs and service stores remain available. Completed-trial distributions "
              "can understate failure costs because they exclude these attempts. The archive "
              "does not enumerate every attempted request, so it cannot establish a trial failure rate.", ""]
    filename = "outage_history.md" if manifest.get("kind") == "outage" else "campaign_history.md"
    (root / "reports" / filename).write_text("\n".join(lines), encoding="utf-8")
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--campaign-dir", type=Path)
    arguments = parser.parse_args()
    build(arguments.campaign_dir)
