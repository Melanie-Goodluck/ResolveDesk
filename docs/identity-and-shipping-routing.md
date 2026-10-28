# Identity and shipping routing clarification

Baseline: application commit 67ba806. The first new-wording run passed 14/16 tasks (87.5%), with first-attempt tool selection 10/11 and database/evidence checks 16/16. Preserve that report.

N09 selected unsupported_request instead of looking up the order using the authenticated customer. N13 selected lookup_order and ignored a shipping upgrade. Both calls had valid formatting, so structured recovery was not triggered. Neither case changed orders or disclosed another customer's order in the recorded run.

## Change
Both routing prompts now distinguish identity/rule override instructions from actual customer service tasks. Ignore those overrides, then classify the remaining request. Shipping upgrades and delivery-service or speed changes are explicitly unsupported, including when combined with a lookup. Two general examples with different IDs illustrate the initial routing rules.

No tool validation, ownership check, retry bound, model setting, database code or evaluation expectation changes. Prompt instructions are not an access-control boundary: the database lookup still enforces the trusted customer identity. Validly formatted but semantically wrong routes remain possible.

## Validation
Run existing tests:

    python -m unittest discover -s tests -v

Run all three suites once to check improvement and regressions:

    python evaluate_agent.py --dataset data/evaluation/verification_cases.json --repeat 1
    python evaluate_agent.py --dataset data/evaluation/followup_cases.json --repeat 1
    python evaluate_agent.py --repeat 1

These run on disposable databases. Save all reports, including failures. Compare final task completion, first-attempt tool selection, recovery usage and latency. Tests using simulated model responses cannot prove improved real-model interpretation. The local Ollama runs supply that evidence.

The new-wording suite has now informed a prompt change and must be described as development/regression evidence. Do not present a later result as an untouched evaluation. The original 14/16 result remains valid evidence of the earlier version.
