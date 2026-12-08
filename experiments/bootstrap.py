import time
from dataclasses import dataclass

import httpx
from common.crypto_utils import load_or_create_sk, pub_b64
from common.request_sig import signed_headers
from config import PURPOSES


@dataclass
class Result:
    status: int | None
    body: dict
    t_send: float
    t_recv: float
    n_fields: int


class HolderClient:
    def __init__(self, world, name):
        self.world = world
        self.key = load_or_create_sk(world.stack.run_dir / "holders" / f"{name}.bin")
        self.tokens = {}

    async def call(self, proc_id, pid, purpose, fields, token=None, key=None, headers=None, query=None, path=None):
        path = path or f"/data/{pid}"
        query = query or {"purpose": purpose, "fields": ",".join(fields)}
        token = token if token is not None else self.tokens[(pid, purpose)]
        headers = headers if headers is not None else signed_headers(key or self.key, "GET", path, query, b"", token)
        sent = time.perf_counter()
        try:
            response = await self.world.client.get(self.world.stack.url(proc_id) + path, params=query, headers=headers)
            body = response.json()
            return Result(response.status_code, body, sent, time.perf_counter(), len(body.get("fields", {})))
        except httpx.HTTPError:
            return Result(None, {}, sent, time.perf_counter(), 0)


class World:
    def __init__(self, stack):
        self.stack = stack
        self.client = httpx.AsyncClient(timeout=3, trust_env=False)
        self.sessions, self.events = {}, {}
        self.delivery_client = HolderClient(self, "delivery")
        self.analytics_client = HolderClient(self, "analytics")
        self.agent = HolderClient(self, "agent")

    async def login(self, pid):
        response = await self.client.post(self.stack.consent_url + "/login", json={"pid": pid})
        response.raise_for_status()
        self.sessions[pid] = response.json()["sid"]
        return self.sessions[pid]

    async def give_consent(self, pid, purpose, holder=None):
        if pid not in self.sessions:
            await self.login(pid)
        holder = holder or {"delivery": self.delivery_client, "analytics": self.analytics_client, "order_status": self.agent}[purpose]
        aud, fields = PURPOSES[purpose]
        notice = await self.client.get(self.stack.consent_url + f"/notice/{purpose}")
        notice.raise_for_status()
        response = await self.client.post(self.stack.consent_url + "/consent", json={
            "sid": self.sessions[pid], "purpose": purpose, "aud": aud, "categories": fields,
            "notice_version": notice.json()["version"], "action": "agree", "holder_pub": pub_b64(holder.key)})
        response.raise_for_status()
        result = response.json()
        holder.tokens[(pid, purpose)] = result["token"]
        self.events[(pid, purpose)] = result["event"]["event_id"]
        return result

    async def prepare(self, pid="P001"):
        for purpose in PURPOSES:
            await self.give_consent(pid, purpose)
        return self

    async def withdraw(self, pid, event_id=None, purpose="analytics"):
        event_id = event_id or self.events[(pid, purpose)]
        response = await self.client.post(self.stack.consent_url + f"/consent/{event_id}/withdraw", json={"sid": self.sessions[pid]})
        response.raise_for_status()
        return response.json()

    async def admin(self, proc_id, action):
        response = await self.client.post(self.stack.url(proc_id) + f"/admin/{action}", headers={"X-Admin": self.stack.settings.admin_token})
        return response

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self.client.aclose()


def principal(rep):
    if not 0 <= rep < 120:
        raise ValueError("fresh synthetic principals exhausted")
    return f"P{rep + 1:03d}"
