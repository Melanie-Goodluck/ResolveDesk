# One structured recovery attempt after invalid model output

## Why

The last native tool-calling experiment still omitted a tool for the joke and added
an unexpected request field for an address change. Rather than accept extra fields
or relabel failures as successful refusals, this update lets the model try once
more using an explicit JSON schema. A schema defines the permitted fields and values.

This uses Ollama's local format parameter:
https://docs.ollama.com/capabilities/structured-outputs

## Request path

1. Missing or multiple order IDs use the existing deterministic prechecks, without a model call.
2. The normal native tool request runs unchanged, with the mixed-request prompt.
3. If the response is invalid, no order tool runs. A fresh model request is made
   with the original customer question and a constrained JSON schema. The rejected
   model output is not passed back or repaired by silently deleting fields.
4. The JSON must contain exactly action and order_id. Action must be lookup_order,
   check_refund or unsupported_request. The schema limits order_id to the one ID
   extracted from this question. Application validation checks it again.
5. Unknown actions, extra fields, duplicate JSON keys, wrong IDs, incorrect types,
   non-JSON prose, truncated responses and tool calls in the JSON response are rejected.
6. Only a validated route can call the existing scoped order/refund function.
   Customer identity always comes from the authenticated session. Unsupported
   requests do not read order records. No route submits or executes a refund.
7. There is no third attempt. A second invalid response returns the plain-language
   routing failure and model_request_rejected outcome. Transport errors are not retried.

Valid native requests still use one model call. Recovery costs additional time and
computation. Each call keeps the existing 120-second HTTP timeout; this is not an
overall request deadline. The API's single-investigation slot covers both calls.
The model can still choose the wrong action despite valid JSON. No accuracy gain
is claimed until real local evaluation completes.

## Measurement

The first native response remains in the existing requested_tools and tool-selection
metric. New routing_attempts and recovery_attempted fields record the second attempt
separately. Recovered tasks count only final outcomes that actually pass the expected
checks. A good final result does not erase a bad first attempt. Elapsed time includes
both calls. No expected outcomes or dataset contents have changed.

## Apply and verify

This package includes the uncommitted mixed-request changes as well as recovery.
Merge its files into ResolveDesk. No databases, passwords, model weights, dependencies,
fixtures or generated evaluation results are included.

```powershell
python -m unittest discover -s tests -v
python evaluate_agent.py --dataset data/evaluation/followup_cases.json
python evaluate_agent.py
```

The packaged version passed 200 Python tests in the development environment using
controlled model responses where appropriate. It has not been evaluated with your
local Qwen model. Keep Ollama running and avoid concurrent chat requests during
measurement. Each evaluation writes a new report folder using a disposable database.
Send both summaries and CSV files, including failures. Restart Uvicorn before browser
testing so it loads the update. The UI requires no changes.

## Files to stage after verifying real-model results

```powershell
git add support_service.py agent_evaluation.py evaluate_agent.py tests/test_support_routing.py tests/test_routing_failures.py tests/test_structured_recovery.py docs/support-api.md docs/agent-evaluation.md docs/mixed-request-routing.md docs/structured-routing-recovery.md
git --no-pager diff --cached --stat
```

Commit only after comparing both evaluations, including latency and any regressions.
