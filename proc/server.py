import asyncio
import json
import os
import random
import sqlite3
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import JSONResponse
from nacl.public import PrivateKey, SealedBox

from common.crypto_utils import b64u, pub_from_b64
from common.storage import connect
from config import Settings
from consent_service.app import require_secret
from pep.b1 import FlagClient
from pep.b2 import PeriodicStatus, b2_check
from pep.hardened import hardened_check
from pep.nonce_store import NonceStore
from pep.status_client import StatusClient
from pep.types import Deny, Req


def create_app(settings=None, processor_id=None, status_factory=None):
    @asynccontextmanager
    async def lifespan(app):
        cfg = settings or Settings.from_env()
        pid = processor_id or os.environ.get("PROC_ID", "delivery")
        if pid not in cfg.proc_ports:
            raise ValueError("PROC_ID")
        directory = cfg.run_dir / pid
        directory.mkdir(parents=True, exist_ok=True)
        key_path = directory / "x25519_sk.bin"
        if not key_path.exists():
            with key_path.open("xb") as stream:
                stream.write(bytes(PrivateKey.generate()))
        key = PrivateKey(key_path.read_bytes())
        (directory / "x25519_pub.b64").write_text(b64u(bytes(key.public_key)), encoding="ascii")
        pep_path = directory / "pep.db"
        with connect(pep_path) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("CREATE TABLE IF NOT EXISTS audit(ts REAL,principal_pid TEXT,purpose TEXT,fields TEXT,decision TEXT,reason TEXT,token_jti TEXT)")
            if "reason_detail" not in {row[1] for row in conn.execute("PRAGMA table_info(audit)")}:
                conn.execute("ALTER TABLE audit ADD COLUMN reason_detail TEXT NOT NULL DEFAULT '{}'")
        with connect(directory / "records.db") as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("CREATE TABLE IF NOT EXISTS records(pid TEXT,field TEXT,ciphertext BLOB,PRIMARY KEY(pid,field))")
        async with httpx.AsyncClient(timeout=1, trust_env=False) as client:
            deadline = time.monotonic() + 10
            while True:
                try:
                    response = await client.get(cfg.consent_url + "/.well-known/jwks.json")
                    response.raise_for_status()
                    trusted = {kid: pub_from_b64(pub) for kid, pub in response.json()["keys"].items()}
                    response = await client.post(cfg.consent_url + "/register_processor",
                                                json={"proc_id": pid, "notify_url": cfg.proc_url(pid) + "/notify"},
                                                headers={"X-Processor-Token": cfg.processor_tokens[pid]})
                    response.raise_for_status()
                    break
                except httpx.HTTPError:
                    if time.monotonic() >= deadline:
                        raise
                    await asyncio.sleep(0.1)
        context = SimpleNamespace(processor_id=pid, trusted_keys=trusted, nonces=NonceStore(pep_path))
        resource = None
        if cfg.pep_mode == "h":
            resource = context.status = (status_factory or StatusClient)(cfg.consent_url, trusted["cs-key-1"], pep_path,
                                                     cfg.cache_ttl, cfg.fail_mode, pid, cfg.processor_tokens[pid])
        elif cfg.pep_mode == "b2":
            resource = context.periodic = PeriodicStatus(cfg.consent_url, trusted["cs-key-1"], directory / "b2_list.json", cfg.refresh_s)
            resource.start()
        else:
            resource = context.flag = FlagClient(cfg.consent_url)
        app.state.cfg, app.state.context = cfg, context
        app.state.directory, app.state.box = directory, SealedBox(key)
        app.state.blocked = False
        try:
            yield
        finally:
            resource.close()

    app = FastAPI(title="ConsentGuard processor", lifespan=lifespan)

    @app.middleware("http")
    async def latency(request, call_next):
        cfg = app.state.cfg
        if cfg.latency_mean_ms > 0:
            await asyncio.sleep(max(0, random.gauss(cfg.latency_mean_ms, cfg.latency_sd_ms)) / 1000)
        return await call_next(request)

    @app.get("/health")
    def health():
        return {"ok": True, "proc_id": app.state.context.processor_id, "mode": app.state.cfg.pep_mode}

    async def raw_body(request: Request):
        return await request.body()

    def audit(pid, purpose, fields, decision, reason, jti, detail=None):
        with connect(app.state.directory / "pep.db") as conn:
            conn.execute("INSERT INTO audit(ts,principal_pid,purpose,fields,decision,reason,token_jti,reason_detail) VALUES (?,?,?,?,?,?,?,?)",
                         (time.time(), pid, purpose, json.dumps(fields), decision, reason, jti, json.dumps(detail or {})))

    @app.get("/data/{pid}")
    def data(pid: str, request: Request, body: bytes = Depends(raw_body)):
        cfg, ctx = app.state.cfg, app.state.context
        purpose = request.query_params.get("purpose", "")
        fields = request.query_params.get("fields", "").split(",")
        claims, allowed, reason, response = {}, False, "error", None
        detail = {}
        try:
            if app.state.blocked:
                raise Deny("blocked")
            items = list(request.query_params.multi_items())
            if len(items) != len(dict(items)):
                raise Deny("ambiguous_query")
            auth = request.headers.get("Authorization", "")
            token = auth[7:] if auth.startswith("Bearer ") else ""
            if cfg.pep_mode != "b1" and not token:
                reason = "no_token"
                response = JSONResponse({"error": reason}, status_code=401)
                return response
            req = Req(request.method, request.url.path, dict(items), body, pid,
                      int(request.headers.get("X-Ts", "0")) if cfg.pep_mode == "h" else 0,
                      request.headers.get("X-Nonce", ""), request.headers.get("X-Req-Sig", ""), token, purpose, fields)
            if cfg.pep_mode == "h":
                claims = hardened_check(token, req, time.time(), ctx)
            elif cfg.pep_mode == "b2":
                claims = b2_check(token, req, time.time(), ctx)
            else:
                claims = ctx.flag.check(req)
            values = {}
            with connect(app.state.directory / "records.db") as conn:
                for field in fields:
                    row = conn.execute("SELECT ciphertext FROM records WHERE pid=? AND field=?", (pid, field)).fetchone()
                    if row is None:
                        reason = "not_found"
                        return JSONResponse({"error": reason}, status_code=404)
                    record = json.loads(app.state.box.decrypt(row[0]))
                    if record["field"] != field:
                        raise Deny("record_integrity")
                    values[field] = record["value"]
            allowed, reason = True, "allowed"
            return {"pid": pid, "fields": values}
        except Deny as exc:
            reason = exc.reason
            detail = exc.detail
            return JSONResponse({"error": reason}, status_code=403)
        except Exception:
            reason = "error"
            return JSONResponse({"error": reason}, status_code=403)
        finally:
            audit(pid, purpose, fields, "allow" if allowed else "deny", reason, claims.get("jti"), detail)

    def refresh():
        ctx, cfg = app.state.context, app.state.cfg
        if cfg.pep_mode == "h":
            ctx.status.get(time.time(), force=True)
        elif cfg.pep_mode == "b2":
            ctx.periodic.refresh()
        else:
            ctx.flag.invalidate()

    @app.post("/notify")
    def notify(x_processor_token: str = Header(default="")):
        cfg = app.state.cfg
        require_secret(x_processor_token, cfg.processor_tokens[app.state.context.processor_id])
        if random.random() < cfg.drop_rate:
            return {"dropped": True}
        if cfg.pep_mode == "b1" or (cfg.pep_mode == "h" and cfg.propagation == "push"):
            try:
                refresh()
            except (Deny, httpx.HTTPError) as exc:
                if isinstance(exc, Deny) and exc.reason == "cm_down":
                    audit("", "status_refresh:notify", [], "deny", exc.reason, None, exc.detail)
        return {"ok": True}

    @app.post("/admin/{action}")
    def admin(action: str, x_admin: str = Header(default="")):
        require_secret(x_admin, app.state.cfg.admin_token)
        if action == "block":
            app.state.blocked = True
        elif action == "unblock":
            app.state.blocked = False
        elif action == "refresh":
            try:
                refresh()
            except (Deny, httpx.HTTPError, ValueError) as exc:
                if isinstance(exc, Deny) and exc.reason == "cm_down":
                    audit("", "status_refresh:admin", [], "deny", exc.reason, None, exc.detail)
                return JSONResponse({"error": getattr(exc, "reason", "refresh_failed")}, status_code=403)
        else:
            return JSONResponse({"error": "action"}, status_code=404)
        return {"ok": True}

    return app


app = create_app()
