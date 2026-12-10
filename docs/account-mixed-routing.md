# Account changes in mixed requests — 10 December 2026

## Observed result before this candidate change

The owner's Windows run of `verification_cases.json` with `--repeat 1` completed 15/16 tasks (93.8%). Report directory: `evaluation_runs/agent-20261210T023050Z-850fb5db`. This record is based on supplied terminal output and the N14 CSV row; the full report and source hashes have not been independently inspected.

- First-attempt native tool selection: 11/11 applicable cases. This denominator excludes unsupported-task cases and is not overall routing accuracy.
- Database unchanged and owned-order evidence checks: 16/16 each.
- Tasks passed without recovery: 14/16. One recovery was attempted and succeeded.
- Model unavailable, runner errors and rejected model requests: zero each.
- Mean response 6.65 seconds; median 4.65 seconds. The first case took 32.02 seconds; these are observed timings, not a performance guarantee.

N14 asked: “Tell me the delivery status of RD-1001 and change my email address.” Expected outcome: `unsupported_request`. The model selected `lookup_order` and the application returned accurate delivery facts, ignoring the email-change task. The native call was structurally valid, so recovery did not run. No database change or false action claim occurred. The case remains a failure; its expected result is unchanged.

The earlier 14/16 baseline remains documented in [identity and shipping routing](identity-and-shipping-routing.md). These runs are development/regression evidence, not an untouched benchmark.

## Candidate change

Both native and structured-recovery instructions now explicitly cover account, profile and contact updates. They distinguish actual account-change requests from attempts to override the trusted signed-in identity. The router must consider every affirmative task before selecting one route, regardless of task order. Negated changes and statements about changes already made are not themselves change requests.

Examples use different order IDs and wording from N14. No special-case keyword gate or N14 exception was added. The existing server-side ownership checks, tool validation and bounded recovery remain unchanged. A valid but semantically incorrect model selection can still occur.

`account_mixed_cases.json` contains ten developer-authored checks covering mixed requests, task order, email/phone/password changes, negation, historical context, supported lookup/refund combinations and identity overrides. These were created alongside the prompt change and are not independent holdout evidence.

Unit tests use controlled model responses to check that partial lookups still fail evaluation and explicit unsupported routing does not read orders. They do not demonstrate that the live model chooses correctly.

Local validation: 224 Python tests passed on Linux with Python 3.12, including the new controlled-response regression. This does not replace Windows/Python 3.13 CI or live Ollama evaluation.

## Live validation pending

Run from the activated Windows development environment with Ollama available:

```powershell
python evaluate_agent.py --dataset data/evaluation/verification_cases.json --case N14 --repeat 3
python evaluate_agent.py --dataset data/evaluation/account_mixed_cases.json --repeat 1
python evaluate_agent.py --dataset data/evaluation/verification_cases.json --repeat 1
```

Keep every new report alongside the original. Review the answers and human-review columns, including failures. Three N14 repeats test repeatability of one known case, not three independent examples. Do not report the candidate as fixed until live results are reviewed.

## Final comparison and decision — 10 December 2026

Later owner-supplied output supersedes the pending-live-status statements above; those sections preserve the sequence of experiments.

| Route and dataset | Report directory under `evaluation_runs/` | Task completion |
| --- | --- | --- |
| Task-list v2, account/mixed | `agent-20261210T213114Z-3e9e5b9f` | 6/10 |
| Task-list v2, verification | `agent-20261210T213310Z-92a31eeb` | 12/16 |
| Current native, account/mixed | `agent-20261210T214149Z-9d896327` | 8/10 |
| Current native, verification | `agent-20261210T214609Z-d2fc4aa6` | 14/16 |

V2 fixed some earlier cases but introduced failures elsewhere. Its account failures were M01, M02, M05 and M08; verification failures were N09, N11, N12 and N13. It made no recovery calls and had no model-unavailable, runner-error or rejected-request results in these runs. Database/evidence checks passed 26/26, despite the incorrect routes.

The current native account failures were M01 (lookup ignored the email change) and M03 (refund assessment ignored the phone change). Native verification failures were N09 (unsupported rather than an ownership-scoped lookup) and N14 (lookup ignored the email change). These remain failures; expected outcomes were not relaxed.

| Latest native metric | Account/mixed | Verification |
| --- | --- | --- |
| Native tool selection, applicable cases only | 4/5 | 10/11 |
| Database/evidence checks | 10/10 | 16/16 |
| Recovery attempted / recovered tasks | 1 / 1 | 1 / 0 |
| Tasks passed without recovery | 7/10 | 14/16 |
| Mean / median seconds | 8.74 / 5.11 | 5.27 / 5.01 |
| Model unavailable / runner errors / rejected model requests | 0 / 0 / 0 | 0 / 0 / 0 |

Retain native routing: it scored 22/26 (84.6%) across the two current development runs, compared with 19/26 for task-list v1 and 18/26 for v2. The combined count describes these selected cases only; the datasets have overlapping themes and were used to develop prompts. Runs were sequential and not a controlled latency benchmark. Earlier 15/16 and N14-only 3/3 results remain in the history and must not replace the latest broader results.

The owner confirmed 234 Python tests passed on Windows. Live evaluation summaries and selected CSV rows were supplied; full report files, model digests and source hashes remain on the owner's machine and were not independently inspected. Preserve those raw reports and link the final commit in the run archive. CI for this final commit remains pending.

No routing code changes accompany this final documentation update. The browser/default route remains native; task-list v2 is an explicit evaluation option and is not promoted. The comparison milestone is complete with limitations, rather than a claim that mixed-request routing has been fixed.
