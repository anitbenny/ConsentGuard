from dataclasses import dataclass


class Deny(Exception):
    def __init__(self, reason, detail=None):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail or {}


@dataclass
class Req:
    method: str
    path: str
    query: dict
    body: bytes
    path_pid: str
    ts: int
    nonce: str
    sig: str
    token: str
    purpose: str
    fields: list


@dataclass
class StatusView:
    list_id: str
    version: int
    body_sha256: str
    bits: bytes
    valid_until: int
    fetched_at: float
