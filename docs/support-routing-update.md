# Support routing: measured baseline and candidate improvement

The first real qwen3:1.7b run on 28 October 2026 passed 18/24 tasks (75%).
Tool selection passed 14/18 applicable cases (77.8%). All 24 database-change
and owned-order evidence checks passed. These checks do not prove general security.

Four supported questions (L05, O01, O03, O04) returned no tool calls. The application
rejected them safely but did not complete the task. U01 incorrectly selected order
lookup for an address change. U02 returned no tool instead of a clear unsupported
response. No tools were requested in the five rejected cases; the reports do not
establish why the model omitted them.

## Changes

support_service.py now describes the three routing choices explicitly:
- lookup_order reads stored order/delivery facts.
- check_refund assesses eligibility, without submitting or executing a refund.
- unsupported_request returns a fixed capability explanation without database access.

The third choice is a routing signal, not a database action. Therefore its public
response has tool_used=null, evidence=null and actions_performed=[]. Its raw model
call is still visible in the evaluation's requested_tools field.

All choices must include exactly the one order ID supplied by the customer.
Extra identity arguments, unknown tools, multiple calls and truncated output are
still rejected. Model prose is never displayed. Missing/multiple order IDs still
use the existing prechecks. No retry or automatic fallback is added.

## What remains unproven

Mocked unit tests verify application behavior, not the local model's decisions.
The updated prompt may improve or worsen routing; run the same evaluation again.
Keep the original reports. The unchanged 24-case set is now a development set
because its failures informed this change. Later add unseen paraphrases and mixed
requests to measure generalization, and repeat runs to check consistency.
No new accuracy percentage is claimed by this update.

## Apply and check

Merge the ZIP contents into ResolveDesk, replacing support_service.py. It also adds
one test file and this document. No database, accounts, secrets or seeds are included.

Run from the active ResolveDesk virtual environment:

    python -m unittest discover -s tests -v
    python evaluate_agent.py

Keep Ollama running and avoid simultaneous support chat requests during evaluation.
Uvicorn is not needed. Each evaluation creates a new report folder and temporary
fixture database; it does not operate on the working demo database. Compare both
completion and protection checks. Do not lower expected outcomes to hide failures.
