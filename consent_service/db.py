"""A single writer lock plus atomic SQLite transactions protects consent evidence."""
import sqlite3
import threading
from contextlib import contextmanager

from consent_service.notices import seed_notices
from consent_service.status_list import LIST_ID, LIST_SIZE, StatusList

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(sid_hash TEXT PRIMARY KEY, principal_pid TEXT NOT NULL, exp INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS notices(purpose TEXT, version INTEGER, text TEXT, sha256 TEXT, PRIMARY KEY(purpose,version));
CREATE TABLE IF NOT EXISTS consent_events(event_id TEXT PRIMARY KEY, principal_pid TEXT, purpose TEXT, aud TEXT,
 categories TEXT, notice_version INTEGER, notice_sha256 TEXT, action TEXT, ts REAL, sid_hash TEXT,
 holder_pub TEXT, event_sha256 TEXT UNIQUE, receipt_sig TEXT, event_json TEXT);
CREATE TABLE IF NOT EXISTS tokens(jti TEXT PRIMARY KEY, event_id TEXT, status_index INTEGER UNIQUE, issued_at INTEGER,
 token_sha256 TEXT, event_sha256 TEXT);
CREATE TABLE IF NOT EXISTS withdrawals(event_id TEXT PRIMARY KEY, ts REAL, state TEXT, version INTEGER,
 legal_basis TEXT, provision TEXT, owner TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS withdrawal_transitions(event_id TEXT, ts REAL, state TEXT);
CREATE TABLE IF NOT EXISTS status_list(list_id TEXT PRIMARY KEY, version INTEGER, bits BLOB);
CREATE TABLE IF NOT EXISTS counters(name TEXT PRIMARY KEY, value INTEGER);
CREATE TABLE IF NOT EXISTS processors(proc_id TEXT PRIMARY KEY, notify_url TEXT);
CREATE TABLE IF NOT EXISTS acks(proc_id TEXT, version INTEGER, ts REAL);
CREATE TABLE IF NOT EXISTS ux_timings(action TEXT, steps INTEGER, seconds REAL);
"""


class Database:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.connection = sqlite3.connect(path, timeout=10, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=FULL")
        self.connection.executescript(SCHEMA)
        with self.transaction() as conn:
            conn.execute("INSERT OR IGNORE INTO counters VALUES ('status_index',0)")
            conn.execute("INSERT OR IGNORE INTO status_list VALUES (?,0,?)", (LIST_ID, bytes(LIST_SIZE // 8)))
            seed_notices(conn)

    @contextmanager
    def transaction(self):
        with self.lock:
            self.connection.execute("BEGIN IMMEDIATE")
            try:
                yield self.connection
                self.connection.commit()
            except BaseException:
                self.connection.rollback()
                raise

    def query(self, sql, params=()):
        with self.lock:
            return [dict(row) for row in self.connection.execute(sql, params).fetchall()]

    def next_status_index(self, conn=None):
        if conn is None:
            with self.transaction() as conn:
                return self.next_status_index(conn)
        value = conn.execute("SELECT value FROM counters WHERE name='status_index'").fetchone()[0]
        if value >= LIST_SIZE:
            raise ValueError("status_list_full")
        conn.execute("UPDATE counters SET value=value+1 WHERE name='status_index'")
        return value

    def status(self, conn=None):
        if conn is None:
            with self.lock:
                return self.status(self.connection)
        row = conn.execute("SELECT bits,version FROM status_list WHERE list_id=?", (LIST_ID,)).fetchone()
        return StatusList.from_bytes(row[0], row[1])

    def close(self):
        with self.lock:
            self.connection.close()
