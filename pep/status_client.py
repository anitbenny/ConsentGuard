import sqlite3
import inspect
import math
import threading
import time

import httpx
from common.storage import connect

from consent_service.status_list import LIST_ID, body_sha256, decode_bits, verify_status
from pep.types import Deny, StatusView
from pep.diagnostics import fetch_failure_detail


class StatusClient:
    def __init__(self, base_url, cs_pub, hwm_path, ttl=5, fail_mode="closed", proc_id=None, processor_token="", timeout=1.0,
                 *, keepalive_expiry=None):
        options = {}
        if keepalive_expiry is not None:
            if not math.isfinite(keepalive_expiry) or keepalive_expiry < 0:
                raise ValueError("invalid keepalive expiry")
            defaults = inspect.signature(httpx.Client).parameters["limits"].default
            options["limits"] = httpx.Limits(max_connections=defaults.max_connections,
                                            max_keepalive_connections=defaults.max_keepalive_connections,
                                            keepalive_expiry=keepalive_expiry)
        self.base, self.cs_pub, self.hwm_path = base_url, cs_pub, hwm_path
        self.ttl, self.fail_mode, self.timeout = ttl, fail_mode, timeout
        self.proc_id, self.processor_token = proc_id, processor_token
        self.list_id, self.cache = LIST_ID, None
        self.lock = threading.RLock()
        self.client = httpx.Client(timeout=timeout, trust_env=False, **options)
        with connect(hwm_path) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("CREATE TABLE IF NOT EXISTS status_hwm(list_id TEXT PRIMARY KEY,version INTEGER,body_sha256 TEXT)")

    def persisted(self):
        with connect(self.hwm_path) as conn:
            row = conn.execute("SELECT version,body_sha256 FROM status_hwm WHERE list_id=?", (self.list_id,)).fetchone()
            return tuple(row) if row else (-1, None)

    def _accept(self, view):
        # The check and high-water update are atomic, even across client instances.
        with connect(self.hwm_path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT version,body_sha256 FROM status_hwm WHERE list_id=?", (self.list_id,)).fetchone()
            if row and view.version < row[0]:
                raise Deny("rollback")
            if row and view.version == row[0] and view.body_sha256 != row[1]:
                raise Deny("status_fork")
            conn.execute("INSERT OR REPLACE INTO status_hwm VALUES (?,?,?)", (self.list_id, view.version, view.body_sha256))

    def _fetch(self, now):
        response = self.client.get(f"{self.base}/status/{self.list_id}")
        response.raise_for_status()
        body = verify_status(response.json(), self.cs_pub)
        if body["valid_until"] < now:
            raise Deny("status_stale")
        return StatusView(body["list_id"], body["version"], body_sha256(body), decode_bits(body), body["valid_until"], time.time())

    def get(self, now, force=False):
        with self.lock:
            cache = self.cache
            if not force and cache and self.ttl > 0 and 0 <= now - cache.fetched_at <= self.ttl and cache.valid_until >= now:
                return cache
            try:
                view = self._fetch(now)
            except Deny:
                raise
            except (httpx.HTTPError, OSError) as exc:
                if self.fail_mode == "closed":
                    raise Deny("cm_down", fetch_failure_detail(exc)) from exc
                return None
            except Exception as exc:
                raise Deny("status_sig") from exc
            self._accept(view)
            self.cache = view
            if self.proc_id:
                try:
                    self.client.post(f"{self.base}/ack", json={"proc_id": self.proc_id, "version": view.version},
                                     headers={"X-Processor-Token": self.processor_token}).raise_for_status()
                except httpx.HTTPError:
                    pass
            return view

    def close(self):
        self.client.close()
