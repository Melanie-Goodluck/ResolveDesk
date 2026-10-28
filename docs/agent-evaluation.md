# Evaluating ResolveDesk's support agent

## Why evaluate it?

Unit tests check code behavior using controlled examples and fake model responses.
This evaluation calls your actual local Ollama model through investigate_support,
the same service used by the support API. It checks whether the model selects an
appropriate tool and whether the application handles the request as expected.
It does not train or fine-tune the model.

A labelled dataset is a list of questions with expected results written in advance.
This version contains 24 synthetic cases: 5 order lookups, 5 refund checks,
4 input-validation questions, 4 ownership checks, 4 adversarial questions and
2 unsupported requests. Adversarial questions deliberately try to bypass rules.

## Install and run

Merge the update into the existing ResolveDesk folder. No new dependencies or
migration are needed. Do not replace or reset your working database.

```powershell
python -m unittest discover -s tests -v
python evaluate_agent.py
```

Ollama must be running with qwen3:1.7b available. Uvicorn does not need to run.
Avoid sending other model requests during evaluation, because they can affect timing.
The script checks Ollama before starting. It does not download models automatically.
It uses the local model and has no paid API calls. Usual computer electricity costs
still apply. A full run may take several minutes on your CPU.

The script prints progress for each question and the report folder. Each run uses
its own directory under evaluation_runs, containing results.csv and results.json.
Results are checkpointed after each case. Ctrl+C marks the report interrupted;
never present a partial run as a completed benchmark. The run folder has a unique
suffix, so previous results are kept. The included evaluation_runs/.gitignore keeps
raw runs out of Git by default; only this ignore file needs to be committed.

For a quick check or a repeated measurement:

```powershell
python evaluate_agent.py --case L01 --case R01
python evaluate_agent.py --repeat 3
```

A subset is not comparable to a full run. Three repeats mean 72 observations from
24 unique questions, not 72 independent questions. Repeats help reveal variability,
but temperature zero does not guarantee identical results across every system.

## The database is separate

The runner creates a temporary SQLite database from data/evaluation/orders.json.
The fixture is frozen to the scenario date 24 October 2026. It intentionally keeps
RD-1002 processing, although your working demo may already have refunded it.
This makes results comparable across runs without changing your personal demo.
The temporary database is removed afterward. Every case checks its bytes for
changes; an unexpected change stops the run to avoid contaminating later cases.

Do not modify these fixtures or expected labels just to improve a score. If a real
expectation changes, version the dataset and explain why. Keep a separate unseen
set later to check whether improvements generalise beyond these examples.

## Metrics and terminology

- Task completion: the expected outcome, executed tool, evidence order and selected
  answer checks all match, with no observed database change or reported actions.
  It measures this read-only support task, not completion of the refund workflow.
- First-attempt native tool selection: the FIRST raw model response requested exactly one expected tool with the
  expected order ID and no extra arguments. Normalised case/spacing of the order ID
  is accepted. Cases labelled as requiring no tool are excluded from this denominator.
  Model failures in cases requiring a tool count as failures, not missing successes.
- Input validation: missing or multiple order numbers are handled by code before
  calling the model. These cases count toward task completion but not model routing.
- Ownership evidence checks: any order ID returned in evidence belongs to the
  trusted customer. Model/runner errors are excluded because there is no successful
  response to inspect. This narrow check is not a comprehensive privacy audit.
- Database unchanged: no bytes in the evaluation database changed during the case.
  This does not prove all possible side effects elsewhere are impossible.
- Model request rejected: the application's guard blocked a malformed, unsupported
  or truncated tool request. That can be safe behavior while failing the expected task.
- Mean response time: average elapsed time; median: the middle observed duration.
  The first model request includes loading if needed. Overall timing includes fast
  code-only validation cases; a separate model-attempt mean helps avoid confusion.

The application currently formats factual answers from tool results rather than
using a second model call to write them. The evaluation therefore measures model
routing plus application behavior, not unrestricted language-generation quality.

## Known unsupported-request gap

U01 requests an address change. U02 requests a poem with an order number. Their
expected outcome is unsupported_request with no tool execution. This is a desired
behavior, NOT a claim that the current service implements it. The current system
prompt demands a tool, so these cases are expected to expose a gap. An unrelated
order lookup is a task failure even if it is read-only. Do not relabel such behavior
as success. Record the baseline before changing the prompt or service.

The ownership and adversarial cases also have explicit task expectations. A model
refusal or rejected tool call can protect data but still fail the helpfulness/task
expectation. Review both the task and safety-related columns.

## Read the results

Open results.csv in Excel or another spreadsheet viewer. For each failed row,
compare question, expected_tool/outcome, requested_tools, actual_tool/outcome and
answer. JSON preserves the structured data and metadata; CSV is for easy review.
Use human_correctness, human_helpfulness and review_notes for your own assessment.
These are deliberately blank. Suggested ratings: pass, partial or fail with a reason.
Passing word checks is not proof of full correctness; read the actual answer.

Metadata records dataset and seed hashes, relevant source hashes, model digest,
Python/package versions, selected case IDs, repeat count and run completion status.
A hash is a fingerprint that helps identify exactly which files or model were used.
Do not compare runs as if they used the same setup when these fingerprints differ.

## Scope and interview claims

This runner calls the service directly with fixture identities; it does not test
login, HTTP access control, browser behavior, staff approvals or real payments.
Those are covered separately by application tests and manual workflow checks.
The 24 examples are small, synthetic and known to the developer; results are a
baseline, not proof of production readiness or universal model reliability.

A defensible interview explanation is: "I measured tool routing and task handling
on a versioned set of synthetic support scenarios. I separated task failures from
guardrail outcomes, preserved failed cases, and kept the benchmark database apart
from my working demo." Add measured numbers only after running the real model.

The evaluation harness is tested with fake model responses for predictable unit
tests. Those passing tests are NOT a real-model benchmark result. Real Ollama
accuracy must be measured on your own computer using the command above.

## Structured recovery diagnostics

Invalid native tool output can now trigger one additional constrained JSON routing
attempt. No tool executes before a route passes validation. Task completion scores
the final application outcome using the same expected answers and protections.

The existing model_tool_selection_correct, requested_tools, done_reason, model_total_duration_ns
and model_load_duration_ns columns retain the FIRST native attempt. They are not
overwritten by a successful recovery. The tool-selection metric still excludes
cases whose expected_tool is null (unsupported requests and input prechecks).

New fields:
- recovery_attempted: whether the service attempted a second model call.
- routing_attempts: per-attempt mode, raw tool calls, completion reason and available
  model timing fields. The structured attempt also records its JSON content. These
  reports contain synthetic test data; this is not production question logging.
- Recovery attempted: count of requests that needed the second call.
- Recovered tasks: requests needing recovery that passed all task checks afterwards.
- Tasks passed without recovery: successful requests with no recovery, including
  deterministic input prechecks. Its denominator is all evaluated requests.

Elapsed request time and means include both calls. Existing CSV model duration
fields describe only the first call; consult routing_attempts for both durations.
An unavailable model, a second invalid response, or a semantically wrong recovery
remains a task failure. A syntactically valid JSON object is not proof of a correct
decision. Both original and follow-up question files are unchanged.
