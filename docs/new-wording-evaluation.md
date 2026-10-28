# New wording verification

Baseline application commit: 67ba806. This package changes only evaluation data and this document.

Run from ResolveDesk, keeping the agent, prompts and model unchanged:

    python evaluate_agent.py --dataset data/evaluation/verification_cases.json --repeat 1

The 16 questions cover lookup, refunds, ownership, identity injection, unsupported actions, mixed requests, negation and missing order numbers. Mixed requests containing an unsupported action are declined as a whole under the current policy.

This is a small synthetic set authored with knowledge of the application, not an independent benchmark. The question strings are new; the business scenarios reuse the existing fictional orders. It is not model training or proof of production readiness.

The existing runner uses a disposable database and frozen evaluation orders. RD-1002 remains processing in that fixture even if refunded in your working application. Existing evaluation datasets and application code are unchanged.

Preserve the first results, including failures. Reports appear under evaluation_runs. Review results.csv and results.json, including task completion, first-attempt routing, recovery usage, latency and the database/evidence checks. Successful recovery is not successful first-attempt routing. Input validation skips the model. These checks do not constitute a security audit or test HTTP authentication.

Complete the human review columns without altering automatic scores. Check that responses answer the requested supported task, use stored facts and explain unsupported actions honestly. If these results inform a prompt or code change, treat this set as development/regression evidence and report subsequent runs separately. One run does not establish repeatability.

Locally validated: existing dataset loader accepts all 16 cases; question strings differ from both previous suites; ZIP integrity checked. Real model performance must be measured using Ollama on the user's machine.
