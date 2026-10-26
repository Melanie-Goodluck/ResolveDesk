"""Local authentication foundation; no order/refund API operations yet."""
import sqlite3
from typing import Annotated
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
import auth_store


class HealthResponse(BaseModel):
    status: str
    service: str


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=1, max_length=128, repr=False)


app = FastAPI(title='ResolveDesk API', version='0.2.0',
              description='Local demo login and role checks. No order or refund operations exposed yet.')
bearer = HTTPBearer(auto_error=False)


@app.middleware('http')
async def prevent_auth_caching(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(('/api/auth/', '/api/staff/')):
        response.headers['Cache-Control'] = 'no-store'
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # FastAPI's default details may echo a submitted password in `input`.
    return JSONResponse(status_code=422, content={'detail': [
        {'loc': e['loc'], 'type': e['type'], 'msg': e['msg']} for e in exc.errors()]})


def store_call(fn, *args):
    try:
        return fn(*args)
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Authentication service unavailable.') from None


def current_user(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    user = store_call(auth_store.resolve_session, credentials.credentials) if credentials else None
    if user is None:
        raise HTTPException(401, 'Sign in required.', headers={'WWW-Authenticate': 'Bearer'})
    return user


def staff_user(user: Annotated[dict, Depends(current_user)]):
    if user['role'] != 'staff':
        raise HTTPException(403, 'Staff access required.')
    return user


@app.get('/api/health/live', response_model=HealthResponse, tags=['Health'])
def liveness():
    return HealthResponse(status='ok', service='ResolveDesk')


@app.post('/api/auth/login', tags=['Authentication'])
def login(payload: LoginRequest):
    try:
        return store_call(auth_store.login, payload.username, payload.password)
    except auth_store.InvalidCredentials:
        raise HTTPException(401, 'Invalid username or password.') from None
    except auth_store.LoginLimited:
        raise HTTPException(429, 'Too many attempts. Try again in one minute.',
                            headers={'Retry-After': '60'}) from None


@app.get('/api/auth/me', tags=['Authentication'])
def me(user: Annotated[dict, Depends(current_user)]):
    return user


@app.post('/api/auth/logout', tags=['Authentication'])
def logout(user: Annotated[dict, Depends(current_user)],
           credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)]):
    store_call(auth_store.logout, credentials.credentials)
    return {'ok': True, 'message': 'Signed out.'}


@app.get('/api/staff/access-check', tags=['Staff'])
def staff_access(user: Annotated[dict, Depends(staff_user)]):
    return {'ok': True, 'message': 'Staff access confirmed.', 'user_id': user['user_id']}
