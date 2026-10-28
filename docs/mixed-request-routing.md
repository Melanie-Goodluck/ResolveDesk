# Mixed and unsupported request routing: prompt experiment

This document records the prompt-only experiment. The current service also has
one bounded structured recovery attempt, documented in structured-routing-recovery.md.

## Evidence prompting this change

The original 24-case evaluation passed 23 cases in each of three runs. The poetry
request repeatedly failed. The six follow-up questions passed 4/6: a joke produced
no tool call, and a mixed lookup/address-change request selected lookup_order and
ignored the unsupported part. These are development results, not unseen benchmarks.

## Changes

The routing prompt now checks the whole message and gives unsupported tasks priority
when combined with a supported task. It includes examples of creative requests,
mixed requests in either order, and a supported question that explicitly says not
to change an address. These examples illustrate intent; they are not keyword rules.
The model still chooses a tool. The application still checks its name, arguments,
order number and trusted customer identity before executing it.

The prompt examples use different order numbers from evaluation fixtures. A model
copying an example ID is rejected by the existing current-question validation.
A request to cancel/refund while bypassing approval is still routed only to eligibility
assessment. Nothing in this prompt can authorise submission, approval or execution.

Invalid model output now receives a plain-language explanation of the assistant's
capabilities and its inability to reliably understand the request. Its internal
outcome remains model_request_rejected. It is not relabelled unsupported_request,
and therefore remains a failed task in the existing evaluations.

## Limits

This is a candidate prompt improvement. Unit tests with controlled model responses
verify application protections and error wording; they cannot establish real Qwen
routing accuracy. At this prompt-only experiment stage, no retry, extra model call, keyword filter,
larger model, paid service or relaxed scoring was introduced. The later structured
recovery update adds one extra call only after invalid native output. The model may still misclassify requests.
The longer prompt can affect response time. Compare both correctness and latency.

## Apply and verify

Merge the ZIP into ResolveDesk. It updates support_service.py and adds this document
and tests/test_routing_failures.py. No database or evaluation questions are replaced.

Run from the activated ResolveDesk environment:

```powershell
python -m unittest discover -s tests -v
python evaluate_agent.py --dataset data/evaluation/followup_cases.json
python evaluate_agent.py
```

Keep Ollama running. Uvicorn is not required for evaluation. Avoid concurrent chat
requests during measurement. Reports use fresh folders and temporary databases.
Send both summaries and CSVs for comparison, even if a previous pass becomes a fail.
Restart Uvicorn before later browser testing so it loads the changed Python code.

All known evaluation cases now belong to development/regression testing. Later
verification must include additional wording not used to revise the prompt.

## Observed prompt-only result

The follow-up run passed 5/6, fixing the mixed request while the joke still produced
no tool call. The original set passed 23/24: poetry improved, but address-change
case U01 now included an extra request argument and was rejected. All 30 database
and ownership-evidence checks passed. The score alone hid this regression.
