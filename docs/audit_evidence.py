"""Read-only processor audit exports for generated incident evidence."""
import csv
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone


def read_audit(paths):
    rows = []
    for processor, path in sorted(paths.items()):
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as conn:
            conn.row_factory = sqlite3.Row
            columns = {r[1] for r in conn.execute("PRAGMA table_info(audit)")}
            detail = "reason_detail" if "reason_detail" in columns else "'{}' AS reason_detail"
            for item in conn.execute("SELECT ts,principal_pid,purpose,fields,decision,reason," + detail + " FROM audit ORDER BY ts,rowid"):
                row = dict(item)
                row["processor"] = processor
                row["fields"] = json.loads(row["fields"])
                row["reason_detail"] = json.loads(row["reason_detail"])
                row["time_utc"] = datetime.fromtimestamp(row["ts"], timezone.utc).isoformat()
                rows.append(row)
    return sorted(rows, key=lambda row: (row["ts"], row["processor"]))


def find_post_withdrawal_grants(withdraw_ts, paths, pid=None):
    """Audit-completion timestamps; not interchangeable with client send times."""
    return [row for row in read_audit(paths)
            if row["ts"] >= withdraw_ts and row["processor"] == "analytics"
            and row["purpose"] == "analytics" and row["decision"] == "allow"
            and (pid is None or row["principal_pid"] == pid)]


def export_audit(paths, output):
    rows = read_audit(paths)
    if not rows:
        raise ValueError("No processor audit evidence")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=("ts", "time_utc", "principal_pid", "processor", "purpose", "fields", "decision", "reason", "reason_detail"))
        writer.writeheader()
        writer.writerows({**row, "fields": json.dumps(row["fields"]), "reason_detail": json.dumps(row["reason_detail"])} for row in rows)
    return rows
