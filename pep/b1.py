"""BASELINE ONLY: intentionally weak cached consent flags, fail-open."""
import threading
import time
import httpx
from pep.types import Deny


class FlagClient:
    def __init__(self, base):
        self.base, self.cache = base, {}
        self.lock = threading.Lock()
        self.client = httpx.Client(timeout=1, trust_env=False)

    def check(self, req):
        with self.lock:
            key = (req.path_pid, req.purpose)
            previous = self.cache.get(key)
            now = time.time()
            if previous is None or now - previous[1] >= 30:
                try:
                    response = self.client.get(f"{self.base}/flag/{req.path_pid}/{req.purpose}")
                    response.raise_for_status()
                    allowed = response.json()["granted"] is True
                    self.cache[key] = (allowed, now)
                except (httpx.HTTPError, ValueError, KeyError):
                    allowed = previous[0] if previous else True
            else:
                allowed = previous[0]
            if not allowed:
                raise Deny("flag")
            return {}

    def invalidate(self):
        with self.lock:
            # Keep the old value for the prescribed fail-open fallback.
            self.cache = {key: (value[0], 0) for key, value in self.cache.items()}

    def close(self):
        self.client.close()
