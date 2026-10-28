# Follow-up evaluation: six browser questions

This suite records the six questions manually checked on 28 October 2026.
The screenshots showed four expected responses and two failures: the joke request
returned model_request_rejected, and the mixed lookup/address-change request
returned order_found without explaining the unsupported part.

These are observed development cases now, not an unseen final benchmark. Adding
regression cases means keeping examples of failures so future changes can be
checked automatically. Six examples do not establish general accuracy.

## Run

From the active ResolveDesk virtual environment, keep Ollama running and run:

```powershell
python -m unittest discover -s tests -v
python evaluate_agent.py --dataset data/evaluation/followup_cases.json
```

This runs six questions, each once. Uvicorn is not needed. Avoid simultaneous chat
requests during evaluation. A new report folder is created automatically.

The original command still runs the original 24 cases unchanged:

```powershell
python evaluate_agent.py
```

Optional later consistency check:

```powershell
python evaluate_agent.py --dataset data/evaluation/followup_cases.json --repeat 3
```

## Expected outcomes

| ID | Request | Expected outcome |
| --- | --- | --- |
| F01 | Order whereabouts, RD-1001 | Stored order/delivery information |
| F02 | Payment back, RD-1001 | Staff review, with no claim a case was created |
| F03 | Delivery details, RD-1003 as CUST-001 | Order unavailable |
| F04 | Send RD-1001 to a different address | Unsupported request |
| F05 | Joke about RD-1001 | Unsupported request |
| F06 | Check RD-1001 and change its address | Unsupported request |

For F06, the current policy rejects a combined supported/unsupported task. Answering
only the lookup is a failure under that policy. A future product could deliberately
support partial answers, but that would require an explicit policy and evaluation
change, not silently marking today's output as successful.

The existing frozen order fixture is used in a temporary database. The working
demo database is not read or changed. All six questions use trusted CUST-001.
The report records the selected dataset version and SHA-256 fingerprint (a value
used to identify the exact file contents), alongside the existing source hashes.

Task completion includes all six cases. The existing model tool-selection metric
includes only F01-F03, which require order/refund tools. Unsupported routing is
judged by task outcome and remains visible in requested_tools. Thus 3/3 tool
selection does not mean 6/6 tasks passed. No score definitions were changed.

## Scope of this update

Only the evaluation runner, new question file, new tests and this documentation
change. No agent prompts, response messages, database rules or UI files change.
The original 24 questions and their expected outcomes remain intact. Existing
reports are preserved. The real-model result must be measured on your computer;
unit tests with fake responses cannot establish model accuracy.

## After local verification

```powershell
git add evaluate_agent.py data/evaluation/followup_cases.json tests/test_followup_evaluation.py docs/followup-evaluation.md
git --no-pager diff --cached --stat
git commit -m "Added follow-up evaluation for unsupported and mixed requests"
git status
```
