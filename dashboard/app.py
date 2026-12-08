"""Loopback-only browser application. No core enforcement changes or historical writes."""
import asyncio
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from dashboard.controller import ATTACKS, Controller, LabError
from dashboard.evidence import FILES, historical_summary

STATIC = Path(__file__).resolve().parent / 'static'
Purpose = Literal['delivery', 'analytics', 'order_status']


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Principal(Input):
    pid: str = Field(pattern=r'^P\d{3}$')

    @field_validator('pid')
    @classmethod
    def synthetic(cls, value):
        if not 1 <= int(value[1:]) <= 120:
            raise ValueError('Select a seeded synthetic customer')
        return value


class Access(Principal):
    purpose: Purpose


class Give(Access):
    notice_version: int = Field(ge=1)
    agree: Literal[True]


class Start(Input):
    design: Literal['h', 'b1', 'b2'] = 'h'
    ttl: Literal[0, 5, 30] = 0
    propagation: Literal['push', 'poll'] = 'push'
    fail_mode: Literal['closed', 'open'] = 'closed'


class Attack(Principal):
    attack: Literal['wrong_recipient', 'wrong_subject', 'tampered_request', 'field_escalation', 'stolen_token', 'replay']


class Service(Input):
    action: Literal['stop', 'restore']


def create_app(stack_id=170):
    controller, csrf = Controller(stack_id), secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            async with controller.lock:
                await controller.stop()

    app = FastAPI(title='ConsentGuard Evaluation Lab', lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.controller = controller
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost', 'testserver'])

    @app.middleware('http')
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Cache-Control'] = 'no-store'
        return response

    async def mutation(request: Request):
        supplied = request.headers.get('X-CSRF-Token', '')
        if not secrets.compare_digest(supplied, csrf):
            raise HTTPException(403, 'Open the dashboard and retry this action.')
        origin = request.headers.get('origin')
        if origin and (urlsplit(origin).scheme not in {'http', 'https'} or urlsplit(origin).netloc != request.url.netloc):
            raise HTTPException(403, 'Cross-origin actions are not allowed.')

    @app.exception_handler(LabError)
    async def lab_error(request, exc):
        return JSONResponse({'detail': exc.message}, status_code=exc.status)

    @app.exception_handler(httpx.HTTPError)
    async def upstream_error(request, exc):
        # No raw exception strings, tokens or upstream response bodies.
        return JSONResponse({'detail': 'The live service could not complete this action. Check service health and the selected notice.'}, status_code=502)

    @app.get('/', response_class=HTMLResponse)
    async def index():
        return HTMLResponse((STATIC / 'index.html').read_text(encoding='utf-8').replace('__CSRF__', csrf))

    @app.get('/assets/app.js')
    async def javascript():
        # Windows registry MIME mappings can label .js as text/plain; retain nosniff.
        return FileResponse(STATIC / 'app.js', media_type='text/javascript')

    @app.get('/assets/mark.svg')
    async def mark():
        return FileResponse(STATIC / 'mark.svg', media_type='image/svg+xml')

    app.mount('/assets', StaticFiles(directory=STATIC), name='assets')

    @app.get('/api/state')
    async def state(pid: str = Query('P001', pattern=r'^P\d{3}$')):
        try:
            principal = Principal(pid=pid)
        except ValueError:
            raise HTTPException(422, 'Select a seeded synthetic customer')
        async with controller.lock:
            return await controller.state(principal.pid)

    @app.post('/api/lab/start', dependencies=[Depends(mutation)])
    async def start(options: Start):
        async with controller.lock:
            return await controller.start(options)

    @app.post('/api/lab/stop', dependencies=[Depends(mutation)])
    async def stop():
        async with controller.lock:
            await controller.stop()
            return {'stopped': True}

    @app.get('/api/notices')
    async def notices():
        async with controller.lock:
            return await controller.notices()

    @app.post('/api/consent/give', dependencies=[Depends(mutation)])
    async def give(request: Give):
        async with controller.lock:
            return await controller.give(request)

    @app.post('/api/consent/withdraw', dependencies=[Depends(mutation)])
    async def withdraw(request: Access):
        async with controller.lock:
            return await controller.withdraw(request)

    @app.post('/api/access', dependencies=[Depends(mutation)])
    async def access(request: Access):
        async with controller.lock:
            return await controller.access(request)

    @app.post('/api/attack', dependencies=[Depends(mutation)])
    async def attack(request: Attack):
        async with controller.lock:
            return await controller.attack(request)

    @app.post('/api/service', dependencies=[Depends(mutation)])
    async def service(request: Service):
        async with controller.lock:
            return await controller.service(request.action)

    @app.get('/api/audit')
    async def audit(pid: str | None = Query(None, pattern=r'^P\d{3}$')):
        try:
            if pid is not None:
                Principal(pid=pid)
        except ValueError:
            raise HTTPException(422, 'Select a seeded synthetic customer')
        async with controller.lock:
            return {'rows': controller.audit(pid)}

    @app.get('/api/export')
    async def export():
        async with controller.lock:
            return JSONResponse(controller.export(), headers={'Content-Disposition': 'attachment; filename="consentguard-session.json"'})

    @app.get('/api/evidence')
    async def evidence():
        try:
            return await asyncio.to_thread(historical_summary)
        except (OSError, ValueError, KeyError):
            raise HTTPException(503, 'Historical evidence is missing or failed its integrity checks. No substitute results are displayed.')

    @app.get('/api/evidence/files/{name}')
    async def evidence_file(name: str):
        path = FILES.get(name)
        if path is None or not path.is_file():
            raise HTTPException(404, 'Evidence file not found')
        return FileResponse(path, media_type='image/png' if path.suffix == '.png' else 'text/plain',
                            filename=None if path.suffix == '.png' else path.name)

    return app
