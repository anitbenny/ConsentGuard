"""Short SQLite transactions that always close their connection."""
import sqlite3
from contextlib import contextmanager


@contextmanager
def connect(path, timeout=10):
    conn = sqlite3.connect(path, timeout=timeout)
    try:
        with conn:
            yield conn
    finally:
        conn.close()
