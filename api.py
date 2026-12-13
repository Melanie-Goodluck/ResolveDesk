"""Local authenticated customer order lookup and role checks."""
import sqlite3
import os
from threading import BoundedSemaphore
from support_service import investigate_support, SupportUnavailable
from typing import Annotated
from fastapi import Depends, FastAPI, HTTPException, Request, Path, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path as FilePath
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
import auth_store
from shopping import Checkout, place_order, resolve_product, with_refund_status
from order_tools import get_order, list_customer_orders


class HealthResponse(BaseModel):
    status: str
    service: str


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=1, max_length=128, repr=False)


app = FastAPI(title='ResolveDesk API', version='0.9.0',
              description='Demo catalogue, customer-owned orders and purchase items. Customers can submit proposals for staff approval; no refunds are executed by these routes.')
bearer = HTTPBearer(auto_error=False)


@app.middleware('http')
async def prevent_auth_caching(request: Request, call_next):
    response = await call_next(request)
    if request.url.path in ('/api/orders', '/api/refund-requests') or request.url.path.startswith(('/api/auth/', '/api/staff/', '/api/orders/', '/api/support/')):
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


class OrderDetails(BaseModel):
    order_id: str
    order_status: str
    delivery_status: str
    delivery_note: str
    estimated_delivery_date: str | None
    currency: str
    total_pence: int
    refunded_pence: int


class OrderResponse(BaseModel):
    ok: bool
    snapshot_date: str
    order: OrderDetails


def customer_user(user: Annotated[dict, Depends(current_user)]):
    if user['role'] != 'customer' or not user['customer_id']:
        raise HTTPException(403, 'Customer access required.')
    return user


@app.post('/api/orders/checkout', tags=['Customer orders'])
def checkout(body: Checkout, user: Annotated[dict, Depends(customer_user)]):
    try:
        return place_order(body, user['customer_id'])
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Checkout unavailable. Check My orders before retrying.') from None


class Purchase(OrderDetails):
    products: list[str]


class OrderListResponse(BaseModel):
    orders: list[Purchase]
    total: int
    limit: int
    offset: int
    has_more: bool


@app.get('/api/orders', response_model=OrderListResponse, tags=['Customer orders'])
def read_customer_orders(
    user: Annotated[dict, Depends(customer_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    newest: bool = False,
):
    try:
        return list_customer_orders(user['customer_id'], limit=limit, offset=offset, newest=newest)
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Order service unavailable.') from None


@app.get('/api/orders/{order_id}', response_model=OrderResponse, tags=['Customer orders'])
def read_customer_order(
    order_id: Annotated[str, Path(pattern=r'^RD-[0-9]{4}$')],
    user: Annotated[dict, Depends(customer_user)],
):
    try:
        result = get_order(order_id, user['customer_id'])
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Order service unavailable.') from None
    if not result['ok']:
        raise HTTPException(404, 'Order not found.')
    return result


class Product(BaseModel):
    product_id: str
    name: str
    description: str
    category: str
    currency: str
    price_pence: int


class ProductList(BaseModel):
    products: list[Product]


class OrderItem(BaseModel):
    line_number: int
    product_id: str
    product_name: str
    quantity: int
    unit_price_pence: int
    line_total_pence: int


class OrderItemsResponse(BaseModel):
    ok: bool
    order_id: str
    currency: str
    items: list[OrderItem]
    total_pence: int


@app.get('/api/products', response_model=ProductList, tags=['Catalogue'])
def read_products():
    from catalogue_store import list_products
    try:
        return list_products()
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Catalogue service unavailable.') from None


@app.get('/api/orders/{order_id}/items', response_model=OrderItemsResponse, tags=['Customer orders'])
def read_customer_order_items(
    order_id: Annotated[str, Path(pattern=r'^RD-[0-9]{4}$')],
    user: Annotated[dict, Depends(customer_user)],
):
    from catalogue_store import get_order_items
    try:
        result = get_order_items(order_id, user['customer_id'])
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Order items unavailable.') from None
    if not result['ok']:
        raise HTTPException(404, 'Order not found.')
    return result


STATIC_DIR = FilePath(__file__).resolve().parent / 'static'
app.mount('/static', StaticFiles(directory=STATIC_DIR), name='static')


@app.get('/', include_in_schema=False)
def customer_home():
    return FileResponse(STATIC_DIR / 'index.html', headers={'Cache-Control': 'no-store'})


class SupportRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=2000)


class SupportResponse(BaseModel):
    answer: str
    outcome: str
    tool_used: str | None
    evidence: dict | None
    actions_performed: list[str]


# Single local worker: avoids overlapping CPU-heavy Ollama investigations.
_support_slot = BoundedSemaphore(1)


@app.post('/api/support/investigate', response_model=SupportResponse, tags=['Customer support'])
def support_investigate(request: Request, payload: SupportRequest, user: Annotated[dict, Depends(customer_user)]):
    if not _support_slot.acquire(blocking=False):
        raise HTTPException(503, 'Support is busy. Please try again shortly.', headers={'Retry-After': '5'})
    try:
        question, clarification = resolve_product(payload.question, user['customer_id'])
        if clarification:
            return clarification
        if hasattr(request.app.state, 'demo_store'):
            from hosted_model import HostedClient
            from public_demo import DemoLimit, DemoExpired
            if not os.environ.get('GROQ_API_KEY'):
                raise HTTPException(503, 'Hosted AI is not configured. You can still explore orders, refunds and support cases.')
            try:
                request.app.state.demo_store.allow_ai(request.headers.get('X-Demo-Workspace'))
            except DemoLimit:
                raise HTTPException(429, 'The free AI demo has reached its usage limit. Please try later or use the order pages.') from None
            except DemoExpired:
                raise HTTPException(401, 'Start a fresh demo from the toolbar.') from None
            response = investigate_support(question, user['customer_id'], model_client=HostedClient())
        else:
            response = investigate_support(question, user['customer_id'])
        if question != payload.question and response['tool_used'] == 'check_refund':
            oid = response['evidence'].get('order_id')
            if oid:
                response['answer'] = f'For the whole order {oid}: ' + response['answer']
        return with_refund_status(response, payload.question, user['customer_id'])
    except SupportUnavailable:
        if hasattr(request.app.state, 'demo_store'):
            raise HTTPException(503, 'Hosted AI is temporarily unavailable. Orders, refunds and support cases still work.') from None
        raise HTTPException(503, 'Local AI unavailable. Check that Ollama is running and qwen3:1.7b is installed.') from None
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Support data unavailable. Please try again later.') from None
    finally:
        _support_slot.release()


class ProposalConfirmation(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    confirmed: bool
    amount_pence: int = Field(gt=0)
    currency: str = Field(pattern=r'^GBP$')
    policy_version: str = Field(min_length=1, max_length=64)


@app.get('/api/orders/{order_id}/refund-assessment', tags=['Refund requests'])
def customer_refund_assessment(
    order_id: Annotated[str, Path(pattern=r'^RD-[0-9]{4}$')],
    user: Annotated[dict, Depends(customer_user)],
):
    from refund_rules import assess_refund
    try:
        result = assess_refund(order_id, user['customer_id'])
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Refund assessment unavailable.') from None
    if result['decision'] == 'order_unavailable':
        raise HTTPException(404, 'Order not found.')
    return result


@app.post('/api/orders/{order_id}/refund-proposals', tags=['Refund requests'])
def submit_customer_proposal(
    order_id: Annotated[str, Path(pattern=r'^RD-[0-9]{4}$')],
    payload: ProposalConfirmation,
    user: Annotated[dict, Depends(customer_user)],
):
    from approval_store import create_refund_proposal
    if not payload.confirmed:
        raise HTTPException(422, 'Explicit confirmation is required.')
    try:
        result = create_refund_proposal(order_id, user['customer_id'], expected_terms={
            'proposed_amount_pence': payload.amount_pence,
            'currency': payload.currency, 'policy_version': payload.policy_version})
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Submission could not be confirmed. Retry with the same order to check for an existing pending request.') from None
    if 'proposal' not in result:
        if result['assessment']['decision'] == 'order_unavailable':
            raise HTTPException(404, 'Order not found.')
        raise HTTPException(409, 'The assessment changed or the order is no longer eligible. Check eligibility again.')
    proposal = result['proposal']
    return {'created': result['created'], 'reason': result['reason'],
            'proposal': {key: proposal[key] for key in
                ('proposal_id', 'order_id', 'amount_pence', 'currency', 'status', 'created_at')},
            'refund_executed': False, 'order_cancelled': False}


@app.get('/staff', include_in_schema=False)
def staff_home():
    return FileResponse(STATIC_DIR / 'staff.html', headers={'Cache-Control': 'no-store'})


@app.get('/api/staff/proposals', tags=['Staff review'])
def staff_pending(user: Annotated[dict, Depends(staff_user)],
                  limit: Annotated[int, Query(ge=1, le=100)] = 20,
                  offset: Annotated[int, Query(ge=0)] = 0,
                  status: Annotated[str, Query(pattern=r"^(pending_approval|approved)$")] = "pending_approval"):
    from staff_workspace import pending_page
    try:
        return pending_page(limit, offset, status=status)
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Staff review data unavailable.') from None


@app.get('/api/staff/proposals/{proposal_id}', tags=['Staff review'])
def staff_detail(proposal_id: Annotated[str, Path(min_length=1, max_length=64)],
                 user: Annotated[dict, Depends(staff_user)]):
    from staff_workspace import review_detail
    try:
        result = review_detail(proposal_id)
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Staff review data unavailable.') from None
    if not result['ok']:
        raise HTTPException(404, 'Request not found.')
    return result


class StaffDecisionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)
    decision: str = Field(pattern=r'^(approved|rejected)$')
    reason: str = Field(min_length=1, max_length=1000)
    confirmed: bool


@app.post('/api/staff/proposals/{proposal_id}/decision', tags=['Staff review'])
def staff_decide(proposal_id: Annotated[str, Path(min_length=1, max_length=64)],
                 payload: StaffDecisionRequest,
                 user: Annotated[dict, Depends(staff_user)]):
    from staff_decisions import decide_proposal
    if not payload.confirmed:
        raise HTTPException(422, 'Explicit decision confirmation is required.')
    try:
        result = decide_proposal(proposal_id, payload.decision, user['user_id'], payload.reason)
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Decision could not be confirmed. Reload the request to check its saved status before trying again.') from None
    if not result['ok']:
        if result['error'] == 'proposal_not_found':
            raise HTTPException(404, 'Request not found.')
        if result['error'] == 'already_decided':
            raise HTTPException(409, 'A decision has already been recorded. Reload the request.')
        raise HTTPException(409, 'Eligibility or terms changed. Reload and review the current order before deciding.')
    return result


class StaffExecutionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    confirmed: bool
    order_id: str = Field(pattern=r'^RD-[0-9]{4}$')
    amount_pence: int = Field(gt=0)
    currency: str = Field(pattern=r'^GBP$')
    policy_version: str = Field(min_length=1, max_length=64)


@app.post('/api/staff/proposals/{proposal_id}/execute', tags=['Staff execution'])
def staff_execute(proposal_id: Annotated[str, Path(min_length=1, max_length=64)],
                  payload: StaffExecutionRequest,
                  user: Annotated[dict, Depends(staff_user)]):
    from refund_execution import execute_simulated_refund
    if not payload.confirmed:
        raise HTTPException(422, 'Explicit simulation confirmation is required.')
    try:
        result = execute_simulated_refund(proposal_id, user['user_id'],
            expected_terms=payload.model_dump(exclude={'confirmed'}))
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Execution outcome could not be confirmed. Reload this request to check its history before trying again.') from None
    if not result['ok']:
        if result['error'] == 'proposal_not_found':
            raise HTTPException(404, 'Request not found.')
        raise HTTPException(409, 'Execution blocked: approval, order eligibility or confirmed terms changed. Reload the request.')
    return result


@app.get('/api/refund-requests', tags=['Customer refund tracking'])
def customer_request_history(user: Annotated[dict, Depends(customer_user)],
                             limit: Annotated[int, Query(ge=1, le=100)] = 20,
                             offset: Annotated[int, Query(ge=0)] = 0):
    from customer_requests import list_customer_requests
    try:
        return list_customer_requests(user['customer_id'],limit,offset)
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Refund request history is unavailable. Please try again.') from None

# Human assessment is a separate workflow from refund approval and execution.
from uuid import UUID
from support_cases import create_case, list_cases, resolve_case, CaseError


class CaseSubmission(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)
    order_id: str = Field(pattern=r'^RD-\d{4}$')
    message: str = Field(min_length=1, max_length=2000)
    request_id: str = Field(min_length=36, max_length=36)
    confirmed: bool


class CaseResolution(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)
    reply: str = Field(min_length=1, max_length=2000)
    confirmed: bool


def case_call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except CaseError as exc:
        messages = {
            'order_unavailable': (404, 'No matching order was found for this customer.'),
            'case_not_found': (404, 'Support case not found.'),
            'assessment_not_required': (409, 'This order does not currently require staff assessment. Check its refund eligibility.'),
            'request_id_conflict': (409, 'This submission identifier was already used. Start a new submission.'),
            'already_resolved': (409, 'This case has already been resolved. Refresh the list.'),
        }
        status, message = messages.get(exc.code, (422, 'Invalid support case request.'))
        raise HTTPException(status, message) from None
    except (sqlite3.Error, RuntimeError):
        raise HTTPException(503, 'Support cases are temporarily unavailable.') from None


@app.get('/cases', include_in_schema=False)
def cases_page():
    return FileResponse(FilePath(__file__).parent / 'static' / 'cases.html', headers={'Cache-Control':'no-store'})


@app.get('/api/support/cases')
def customer_cases(user=Depends(customer_user), limit: int=Query(20,ge=1,le=100), offset: int=Query(0,ge=0)):
    return case_call(list_cases,user['customer_id'],limit=limit,offset=offset)


@app.post('/api/support/cases')
def submit_case(body: CaseSubmission, user=Depends(customer_user)):
    if not body.confirmed:
        raise HTTPException(422,'Please confirm submission to staff.')
    try:
        UUID(body.request_id)
    except ValueError:
        raise HTTPException(422,'Invalid submission identifier.') from None
    return case_call(create_case,body.order_id,user['customer_id'],body.message,body.request_id)


@app.get('/api/staff/cases')
def staff_cases(user=Depends(staff_user), status: str=Query('open',pattern='^(open|resolved)$'), limit: int=Query(20,ge=1,le=100), offset: int=Query(0,ge=0)):
    return case_call(list_cases,staff=True,status=status,limit=limit,offset=offset)


@app.post('/api/staff/cases/{case_id}/resolve')
def staff_resolve_case(case_id: str, body: CaseResolution, user=Depends(staff_user)):
    if not body.confirmed:
        raise HTTPException(422,'Please confirm this customer-visible reply.')
    return case_call(resolve_case,case_id,user['user_id'],body.reply)


@app.get('/api/products/{product_id}', tags=['Catalogue'])
def read_product(product_id: Annotated[str, Path(pattern=r'^PRD-[0-9]{3}$')]):
    from catalogue_store import get_product
    try:
        result = get_product(product_id)
    except (sqlite3.Error, RuntimeError, OSError, ValueError):
        raise HTTPException(503, 'Catalogue service unavailable.') from None
    if result is None:
        raise HTTPException(404, 'Product not found.')
    return result


if os.environ.get('RESOLVEDESK_PUBLIC_DEMO') == '1':
    from demo_api import configure
    configure(app)
else:
    @app.get('/api/demo/meta', include_in_schema=False)
    def demo_metadata():
        return {'public_demo': False}
