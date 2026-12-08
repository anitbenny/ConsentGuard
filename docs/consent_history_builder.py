"""Export a principal's receipt and withdrawal evidence without credentials."""
import base64
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def consent_history(path, pid):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")  # One snapshot for events and their transitions.
        events = []
        for item in conn.execute("SELECT event_id,purpose,aud,categories,notice_version,notice_sha256,action,ts,event_sha256,receipt_sig FROM consent_events WHERE principal_pid=? ORDER BY ts,event_id", (pid,)):
            row = dict(item)
            receipt = base64.urlsafe_b64decode(row.pop("receipt_sig") + "===")
            row["receipt_sha256"] = hashlib.sha256(receipt).hexdigest()
            row["categories"] = json.loads(row["categories"])
            row["time_utc"] = utc(row["ts"])
            transitions = conn.execute("SELECT ts,state FROM withdrawal_transitions WHERE event_id=? ORDER BY ts,rowid", (row["event_id"],)).fetchall()
            row["withdrawal_transitions"] = [{**dict(t), "time_utc": utc(t["ts"])} for t in transitions]
            withdrawal = conn.execute("SELECT ts,state,version,legal_basis,provision,owner,reason FROM withdrawals WHERE event_id=?", (row["event_id"],)).fetchone()
            row["withdrawal"] = {**dict(withdrawal), "time_utc": utc(withdrawal["ts"])} if withdrawal else None
            events.append(row)
    if not events:
        raise ValueError(f"No consent history for {pid}")
    return {"principal_pid": pid, "events": events,
            "scope": "Lab consent-event history; no ISO/IEC 27560 or DPV conformance claim."}
