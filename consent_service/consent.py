import json
import re
import secrets
import time

from common.crypto_utils import b64u, canon, jws_sign, jws_verify, pub_from_b64, sha256_hex
from config import PURPOSES
from consent_service.status_list import ISSUER, LIST_ID


class ConsentError(Exception):
    def __init__(self, reason, status=403):
        self.reason, self.status = reason, status


class ConsentService:
    def __init__(self, db, key, retention_days=180):
        self.db, self.key, self.retention_days = db, key, retention_days

    def login(self, pid):
        if not re.fullmatch(r"P\d{3}", pid) or not 1 <= int(pid[1:]) <= 120:
            raise ConsentError("unknown_principal", 400)
        sid = secrets.token_urlsafe(32)
        with self.db.transaction() as conn:
            conn.execute("INSERT INTO sessions VALUES (?,?,?)", (sha256_hex(sid.encode()), pid, int(time.time()) + 900))
        return sid

    def session(self, conn, sid):
        digest = sha256_hex(sid.encode())
        row = conn.execute("SELECT * FROM sessions WHERE sid_hash=? AND exp>?", (digest, time.time())).fetchone()
        if row is None:
            raise ConsentError("session", 401)
        return row

    def notice(self, purpose):
        rows = self.db.query("SELECT * FROM notices WHERE purpose=? ORDER BY version DESC LIMIT 1", (purpose,))
        if not rows:
            raise ConsentError("purpose", 400)
        return rows[0]

    def give(self, req):
        with self.db.transaction() as conn:
            session = self.session(conn, req["sid"])
            if req["action"] != "agree":
                raise ConsentError("no_affirmative_action")
            if req["purpose"] not in PURPOSES:
                raise ConsentError("purpose")
            aud, fields = PURPOSES[req["purpose"]]
            if req["aud"] != aud:
                raise ConsentError("aud")
            if not req["categories"] or not set(req["categories"]) <= set(fields):
                raise ConsentError("categories")
            try:
                pub_from_b64(req["holder_pub"])
            except ValueError as exc:
                raise ConsentError("holder_pub", 400) from exc
            notice = self.notice(req["purpose"])
            if req["notice_version"] != notice["version"]:
                raise ConsentError("stale_notice")
            now = int(time.time())
            event = {"event_id": secrets.token_hex(12), "pid": session["principal_pid"],
                     "purpose": req["purpose"], "aud": aud, "categories": sorted(set(req["categories"])),
                     "notice": {"version": notice["version"], "sha256": notice["sha256"]},
                     "action": "agree", "ts": now, "sid_hash": session["sid_hash"], "holder_pub": req["holder_pub"]}
            digest = sha256_hex(canon(event))
            receipt = b64u(self.key.sign(bytes.fromhex(digest)))
            conn.execute("INSERT INTO consent_events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (event["event_id"], event["pid"], event["purpose"], aud, json.dumps(event["categories"]),
                          notice["version"], notice["sha256"], "agree", now, session["sid_hash"],
                          req["holder_pub"], digest, receipt, canon(event).decode()))
            index = self.db.next_status_index(conn)
            token, claims = self._token(event, digest, index)
            conn.execute("INSERT INTO tokens VALUES (?,?,?,?,?,?)",
                         (claims["jti"], event["event_id"], index, now, sha256_hex(token.encode()), digest))
            return {"event": event, "event_hash": digest, "receipt": receipt, "token": token}

    def _token(self, event, digest, index):
        now = int(time.time())
        claims = {"iss": ISSUER, "sub": event["pid"], "aud": event["aud"], "purpose": event["purpose"],
                  "data_categories": event["categories"], "nbf": now, "exp": now + 180 * 86400,
                  "jti": secrets.token_hex(16), "consent_event": digest, "notice": event["notice"],
                  "cnf": {"x": event["holder_pub"]}, "status": {"list_id": LIST_ID, "index": index},
                  "retention": {"rule_id": "retention-default-1", "erase_after_days": self.retention_days}}
        return jws_sign(claims, self.key), claims

    def withdraw(self, event_id, sid):
        with self.db.transaction() as conn:
            session = self.session(conn, sid)
            event = conn.execute("SELECT * FROM consent_events WHERE event_id=?", (event_id,)).fetchone()
            if event is None or event["principal_pid"] != session["principal_pid"]:
                raise ConsentError("event_owner")
            existing = conn.execute("SELECT * FROM withdrawals WHERE event_id=?", (event_id,)).fetchone()
            if existing:
                return dict(existing)
            index = conn.execute("SELECT status_index FROM tokens WHERE event_id=?", (event_id,)).fetchone()[0]
            status = self.db.status(conn)
            status.revoke(index)
            conn.execute("UPDATE status_list SET bits=?,version=? WHERE list_id=?", (bytes(status.bits), status.version, LIST_ID))
            now = time.time()
            conn.execute("INSERT INTO withdrawals(event_id,ts,state,version) VALUES (?,?,?,?)",
                         (event_id, now, "propagation_pending", status.version))
            for state in ("withdrawn", "propagation_pending"):
                conn.execute("INSERT INTO withdrawal_transitions VALUES (?,?,?)", (event_id, now, state))
            return {"event_id": event_id, "ts": now, "state": "propagation_pending", "version": status.version}

    def acknowledge(self, proc_id, version):
        with self.db.transaction() as conn:
            if version < 0 or version > self.db.status(conn).version:
                raise ConsentError("ack_version", 400)
            now = time.time()
            conn.execute("INSERT INTO acks VALUES (?,?,?)", (proc_id, version, now))
            rows = conn.execute("SELECT w.event_id FROM withdrawals w JOIN consent_events e USING(event_id) WHERE e.aud=? AND w.version<=? AND w.state='propagation_pending'", (proc_id, version)).fetchall()
            for row in rows:
                conn.execute("UPDATE withdrawals SET state='consent_dependent_processing_denied' WHERE event_id=?", (row[0],))
                conn.execute("INSERT INTO withdrawal_transitions VALUES (?,?,?)", (row[0], now, "consent_dependent_processing_denied"))

    def legal_basis(self, event_id, reason, provision, owner):
        if not all(value.strip() for value in (reason, provision, owner)):
            raise ConsentError("legal_basis_details", 400)
        with self.db.transaction() as conn:
            count = conn.execute("UPDATE withdrawals SET state='continued_under_legal_basis',legal_basis=?,reason=?,provision=?,owner=? WHERE event_id=?",
                                 (reason, reason, provision, owner, event_id)).rowcount
            if not count:
                raise ConsentError("withdrawal_not_found", 404)
            conn.execute("INSERT INTO withdrawal_transitions VALUES (?,?,?)", (event_id, time.time(), "continued_under_legal_basis"))

    def audit_orphans(self):
        return self.db.query("SELECT t.jti,t.event_id,t.event_sha256 FROM tokens t LEFT JOIN consent_events e ON t.event_id=e.event_id AND t.event_sha256=e.event_sha256 WHERE e.event_id IS NULL")

    def check_token_has_event(self, token):
        claims = jws_verify(token, {"cs-key-1": self.key.public_key()})
        return bool(self.db.query("SELECT 1 FROM tokens t JOIN consent_events e ON t.event_id=e.event_id AND t.event_sha256=e.event_sha256 WHERE t.jti=? AND t.token_sha256=? AND e.event_sha256=?",
                                  (claims["jti"], sha256_hex(token.encode()), claims["consent_event"])))

    def mint_orphan(self, pid, purpose, aud, holder_pub):
        event = {"pid": pid, "purpose": purpose, "aud": aud, "categories": PURPOSES[purpose][1],
                 "holder_pub": holder_pub, "notice": {"version": 3, "sha256": self.notice(purpose)["sha256"]}}
        with self.db.transaction() as conn:
            index = self.db.next_status_index(conn)
            token, claims = self._token(event, "0" * 64, index)
            conn.execute("INSERT INTO tokens VALUES (?,?,?,?,?,?)", (claims["jti"], "orphan", index, int(time.time()), sha256_hex(token.encode()), claims["consent_event"]))
        return token
