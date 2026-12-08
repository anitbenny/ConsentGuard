"""BASELINE ONLY: periodic status, no possession/replay/rollback protection."""
import json
import random
import threading
import time

import httpx
from cryptography.exceptions import InvalidSignature
from common.crypto_utils import canon
from consent_service.status_list import LIST_ID, StatusList, decode_bits, verify_status
from pep.hardened import scope_checks, token_checks
from pep.types import Deny


class PeriodicStatus:
    def __init__(self, base, key, path, refresh_s=10):
        self.base, self.key, self.path, self.refresh_s = base, key, path, refresh_s
        self.bits = None
        self.lock, self.stopped = threading.Lock(), threading.Event()
        self.client = httpx.Client(timeout=1, trust_env=False)
        if path.exists():
            # Deliberately accepts an old signed snapshot after reconnect.
            self.bits = decode_bits(verify_status(json.loads(path.read_text()), key))
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def start(self):
        self.thread.start()

    def refresh(self):
        with self.lock:
            response = self.client.get(f"{self.base}/status/{LIST_ID}")
            response.raise_for_status()
            signed = response.json()
            body = verify_status(signed, self.key)
            if body["valid_until"] < time.time():
                raise ValueError("status_stale")
            bits = decode_bits(body)
            temp = self.path.with_suffix(".tmp")
            temp.write_bytes(canon(signed))
            temp.replace(self.path)
            self.bits = bits

    def _loop(self):
        if self.stopped.wait(random.uniform(0, self.refresh_s)):
            return
        while not self.stopped.is_set():
            try:
                self.refresh()
            except (httpx.HTTPError, ValueError, KeyError, InvalidSignature, OSError):
                pass
            if self.stopped.wait(self.refresh_s):
                return

    def close(self):
        self.stopped.set()
        if self.thread.is_alive():
            self.thread.join(timeout=3)
        self.client.close()


def b2_check(token, req, now, ctx):
    try:
        c = token_checks(token, req, now, ctx)
        scope_checks(c, req)
        if c["status"]["list_id"] != LIST_ID:
            raise Deny("status_list")
        bits = ctx.periodic.bits
        if bits is not None and StatusList.is_revoked(bits, c["status"]["index"]):
            raise Deny("revoked")
        return c
    except Deny:
        raise
    except Exception as exc:
        raise Deny("error") from exc
