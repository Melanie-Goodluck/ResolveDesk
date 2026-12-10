"""Public-demo endpoints and request-scoped database isolation."""
import os
from contextlib import asynccontextmanager
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool
from database import REQUEST_DB_PATH
from public_demo import DemoStore, DemoExpired, DemoLimit


class RoleChoice(BaseModel):
    model_config = ConfigDict(extra='forbid')
    role: str


def configure(app):
    @asynccontextmanager
    async def lifespan(app):
        app.state.demo_store = await run_in_threadpool(DemoStore)
        try:
            yield
        finally:
            app.state.demo_store.close()
    app.router.lifespan_context = lifespan

    @app.middleware('http')
    async def workspace(request: Request, call_next):
        store = app.state.demo_store
        path = request.url.path
        token = request.headers.get('X-Demo-Workspace')
        acquired = False
        context = None
        if path.startswith('/api/'):
            if request.method not in ('GET', 'HEAD'):
                # Bound request bytes before JSON parsing, including chunked bodies.
                parts, size = [], 0
                async for part in request.stream():
                    size += len(part)
                    if size > 16000:
                        return JSONResponse({'detail': 'Request too large.'}, status_code=413)
                    parts.append(part)
                request._body = b''.join(parts)
            if path == '/api/auth/login':
                return JSONResponse({'detail': 'Use Try customer or Try staff in the demo toolbar.'}, status_code=403)
            if path not in ('/api/demo/meta', '/api/demo/start', '/api/health/live'):
                try:
                    db = store.acquire(token)
                    acquired = True
                    context = REQUEST_DB_PATH.set(db)
                except DemoLimit:
                    return JSONResponse({'detail': 'Too many demo requests. Please wait a minute.'}, status_code=429)
                except DemoExpired:
                    return JSONResponse({'detail': 'Demo workspace expired. Start a fresh demo from the toolbar.'}, status_code=401)
        try:
            response = await call_next(request)
            if path.startswith('/api/'):
                response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Content-Type-Options'] = 'nosniff'
            response.headers['Referrer-Policy'] = 'no-referrer'
            response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
            return response
        finally:
            if context is not None:
                REQUEST_DB_PATH.reset(context)
            if acquired:
                store.release(token)

    @app.get('/api/demo/meta', include_in_schema=False)
    def metadata():
        return {'public_demo': True, 'ai_available': bool(os.environ.get('GROQ_API_KEY')),
                'model': 'openai/gpt-oss-20b', 'provider': 'Groq', 'ttl_seconds': 3600}

    @app.post('/api/demo/start', include_in_schema=False)
    def start():
        try:
            token = app.state.demo_store.create()
        except DemoLimit:
            raise HTTPException(429, 'The free demo is busy. Please try again in a minute.') from None
        return {'workspace': token}

    @app.post('/api/demo/role', include_in_schema=False)
    def role(payload: RoleChoice):
        if payload.role not in ('customer', 'staff'):
            raise HTTPException(422, 'Choose customer or staff.')
        return app.state.demo_store.role_session(REQUEST_DB_PATH.get(), payload.role)
