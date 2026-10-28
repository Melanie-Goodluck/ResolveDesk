# Authenticated support API

## Purpose

An API is the connection through which a page sends a request to Python and receives a response. POST /api/support/investigate accepts a customer question. A valid customer login is required. The server supplies the customer identity from the saved session; neither the model nor the submitted question can choose that identity.

This is the API stage. The existing catalogue and orders pages remain available. There is no chat box yet.

## Request and response

Request body:

```json
{"question":"Why is my order RD-1001 delayed?"}
```

The response includes answer, outcome, tool_used, evidence and actions_performed. Evidence is the returned order or policy data. actions_performed is always an empty list in this read-only stage. A tool lookup is a read, not a change to an order.

The model selects lookup_order or check_refund. Python validates the tool name and arguments, checks customer ownership through the existing stores, and formats the response from stored facts. It deliberately does not ask the model to rewrite those facts. This is a constrained tool-using agent, not general chat. The CLI agent is unchanged.

## Boundaries

- One order per request; include an ID such as RD-1001.
- Missing IDs or multiple IDs return clarification without calling the model.
- Model-provided order IDs must occur in the question.
- Only the two read-only tools are available. No arbitrary function execution.
- Extra JSON fields, including customer_id, are rejected.
- Unknown and other customers' orders return the same unavailable response.
- Refund eligibility does not save a proposal, cancel an order, issue a refund or notify staff.
- No conversation memory or escalation cases yet. Invalid native tool output gets at most one structured JSON recovery attempt before any tool executes. Transport errors are not retried. See structured-routing-recovery.md.
- One investigation at a time per Python process; overlapping requests receive HTTP 503 and Retry-After. Run one Uvicorn worker for this local demo. This is not a distributed rate limiter.
- Each model call has a 120-second HTTP timeout, not an overall request deadline or a guarantee of cancelling work already running inside Ollama. Recovery can add a second model call and increase total latency. The investigation slot remains held throughout.
- Model unavailability returns a generic 503. Database failures return a generic 503. Private responses use Cache-Control: no-store.
- The model can still select the wrong allowed tool. This needs task evaluation; passing mocked tests does not prove real-model accuracy.

## Install

Stop the running Python server with Ctrl+C. Copy api.py, support_service.py, tests/test_support_api.py and docs/support-api.md from this update into the existing ResolveDesk folder, replacing api.py. No database migration or new dependency is required.

```powershell
python -m unittest discover -s tests -v
python -m uvicorn api:app
```

129 automated tests passed in the development environment. Fourteen new tests use simulated model responses to exercise tool validation, account isolation, read-only behavior, authentication, input validation, failure handling and busy behavior. Live Qwen testing must be done against your local Ollama installation.

## Live check using the API documentation

1. Ensure Ollama is running and qwen3:1.7b is installed. Open http://127.0.0.1:8000/docs.
2. Expand POST /api/auth/login, click Try it out, enter your existing customer username and password, then Execute.
3. Copy only the access_token value from the successful response. Click Authorize near the top of the page, paste that token as the bearer value and confirm. Keep the token private; do not include it in screenshots or messages.
4. Expand POST /api/support/investigate, click Try it out, enter the example request above and Execute. The first call may take longer while the model loads.
5. Expect lookup_order and stored delayed-delivery facts. Try a question without an order ID; it should ask for an ID. Try RD-1003 as customer1; it must not reveal that other customer's order.
6. Try "Please refund RD-1002." Your existing database already records the earlier simulated refund, so expect already_refunded rather than a fresh eligible proposal. No additional refund should occur.
7. Use POST /api/auth/logout to revoke the session after testing, then clear Authorize in the docs. Clearing the Swagger authorization field alone does not revoke a server session.

Do not reset or re-import your database just to obtain an eligible refund example. Automated tests use temporary databases for those scenarios.

## Simple terminology

- Authentication: checking who signed in.
- Authorization: checking which records or operations that person may access.
- Tool calling: the model asks Python to run a specific permitted function.
- Validation: Python checks that a request has the expected fields and values.
- Concurrency limit: a limit on how many investigations run at the same time.
- Mock: a simulated model response used to test application behavior without waiting for a real model.

## Next stage

Connect the customer chat interface to this endpoint. Proposal submission will later use a separate authenticated confirmation step; staff approval and simulated execution remain distinct operations.
