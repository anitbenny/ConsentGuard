import secrets
from contextlib import asynccontextmanager

import httpx
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from common.crypto_utils import load_or_create_sk, pub_b64
from config import Settings
from consent_service.consent import ConsentError, ConsentService
from consent_service.db import Database
from consent_service.status_list import LIST_ID


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Login(Input):
    pid: str = Field(max_length=4)


class Consent(Input):
    sid: str = Field(default="", max_length=128)
    purpose: str = Field(max_length=32)
    aud: str = Field(max_length=32)
    categories: list[str] = Field(max_length=8)
    notice_version: int
    action: str = Field(max_length=16)
    holder_pub: str = Field(max_length=64)


class Withdraw(Input):
    sid: str = Field(default="", max_length=128)


class Registration(Input):
    proc_id: str
    notify_url: str


class Ack(Input):
    proc_id: str
    version: int


class LegalBasis(Input):
    reason: str = Field(min_length=1, max_length=1000)
    provision: str = Field(min_length=1, max_length=1000)
    owner: str = Field(min_length=1, max_length=100)


class UX(Input):
    action: str
    steps: int = Field(ge=0)
    seconds: float = Field(ge=0, allow_inf_nan=False)


def require_secret(supplied, expected):
    if not expected or not secrets.compare_digest(supplied or "", expected):
        raise HTTPException(403, "unauthorized")


def create_app(settings=None):
    @asynccontextmanager
    async def lifespan(app):
        cfg = settings or Settings.from_env()
        db = Database(cfg.run_dir / "consent_service.db")
        key = load_or_create_sk(cfg.run_dir / "cs_key.bin")
        app.state.settings, app.state.db = cfg, db
        app.state.service = ConsentService(db, key, cfg.retention_days)
        app.state.status_fetches = 0
        app.state.snapshots = {}
        app.state.serve_version = None
        (cfg.run_dir / "consent_service.log").touch(exist_ok=True)
        try:
            yield
        finally:
            db.close()

    app = FastAPI(title="ConsentGuard consent service", lifespan=lifespan)

    @app.exception_handler(ConsentError)
    async def error_handler(request, exc):
        return JSONResponse({"error": exc.reason}, status_code=exc.status)

    def admin(value):
        require_secret(value, app.state.settings.admin_token)

    def processor(proc_id, value):
        require_secret(value, app.state.settings.processor_tokens.get(proc_id, ""))

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.post("/login")
    def login(req: Login):
        return {"sid": app.state.service.login(req.pid)}

    @app.get("/notice/{purpose}")
    def notice(purpose: str):
        return app.state.service.notice(purpose)

    @app.post("/consent")
    def consent(req: Consent):
        return app.state.service.give(req.model_dump())

    async def notify():
        async with httpx.AsyncClient(timeout=1, trust_env=False) as client:
            for row in app.state.db.query("SELECT * FROM processors"):
                try:
                    await client.post(row["notify_url"], headers={"X-Processor-Token": app.state.settings.processor_tokens[row["proc_id"]]})
                except httpx.HTTPError:
                    pass  # Polling recovers dropped push notifications.

    @app.post("/consent/{event_id}/withdraw")
    def withdraw(event_id: str, req: Withdraw, background: BackgroundTasks):
        result = app.state.service.withdraw(event_id, req.sid)
        background.add_task(notify)
        return result

    @app.get("/status/{list_id}")
    def status(list_id: str):
        if list_id != LIST_ID:
            raise HTTPException(404, "status_list")
        with app.state.db.lock:
            app.state.status_fetches += 1
            if app.state.serve_version is not None:
                return app.state.snapshots[app.state.serve_version]
            signed = app.state.db.status().publish(app.state.service.key)
            if app.state.settings.test_hooks:
                app.state.snapshots[signed["body"]["version"]] = signed
            return signed

    @app.get("/.well-known/jwks.json")
    def keys():
        return {"keys": {"cs-key-1": pub_b64(app.state.service.key)}}

    @app.post("/register_processor")
    def register(req: Registration, x_processor_token: str = Header(default="")):
        processor(req.proc_id, x_processor_token)
        if req.notify_url != app.state.settings.proc_url(req.proc_id) + "/notify":
            raise HTTPException(400, "notify_url")
        with app.state.db.transaction() as conn:
            conn.execute("INSERT OR REPLACE INTO processors VALUES (?,?)", (req.proc_id, req.notify_url))
        return {"ok": True}

    @app.post("/ack")
    def ack(req: Ack, x_processor_token: str = Header(default="")):
        processor(req.proc_id, x_processor_token)
        app.state.service.acknowledge(req.proc_id, req.version)
        return {"ok": True}

    @app.post("/withdrawals/{event_id}/legal_basis")
    def legal_basis(event_id: str, req: LegalBasis, x_admin: str = Header(default="")):
        admin(x_admin)
        app.state.service.legal_basis(event_id, **req.model_dump())
        return {"state": "continued_under_legal_basis"}

    @app.get("/flag/{pid}/{purpose}")
    def flag(pid: str, purpose: str):
        # BASELINE ONLY: intentionally weak, unauthenticated plain flag.
        rows = app.state.db.query("SELECT 1 FROM consent_events e LEFT JOIN withdrawals w USING(event_id) WHERE e.principal_pid=? AND e.purpose=? AND w.event_id IS NULL LIMIT 1", (pid, purpose))
        return {"granted": bool(rows)}

    @app.get("/metrics")
    def metrics():
        return {"status_fetches": app.state.status_fetches}

    @app.post("/ux/log")
    def ux(req: UX):
        if req.action not in {"give", "withdraw"}:
            raise HTTPException(400, "action")
        with app.state.db.transaction() as conn:
            conn.execute("INSERT INTO ux_timings VALUES (?,?,?)", (req.action, req.steps, req.seconds))
        return {"ok": True}

    @app.post("/test/serve_version")
    def serve_version(req: dict, x_admin: str = Header(default="")):
        if not app.state.settings.test_hooks:
            raise HTTPException(404)
        admin(x_admin)
        version = req.get("version")
        if version is not None and (type(version) is not int or version not in app.state.snapshots):
            raise HTTPException(400, "unknown_snapshot")
        app.state.serve_version = version
        return {"ok": True}

    @app.post("/test/mint_orphan")
    def orphan(req: dict, x_admin: str = Header(default="")):
        if not app.state.settings.test_hooks:
            raise HTTPException(404)
        admin(x_admin)
        return {"token": app.state.service.mint_orphan(**req)}

    return app


app = create_app()
