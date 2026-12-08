import sqlite3
import threading
import time
from common.storage import connect


class NonceStore:
    def __init__(self, path):
        self.path, self.lock = path, threading.Lock()
        with connect(path) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("CREATE TABLE IF NOT EXISTS nonces(nonce TEXT PRIMARY KEY,seen_at REAL)")

    def seen_or_add(self, nonce):
        now = time.time()
        with self.lock, connect(self.path) as conn:
            conn.execute("DELETE FROM nonces WHERE seen_at<?", (now - 125,))
            try:
                conn.execute("INSERT INTO nonces VALUES (?,?)", (nonce, now))
                return False
            except sqlite3.IntegrityError:
                return True
