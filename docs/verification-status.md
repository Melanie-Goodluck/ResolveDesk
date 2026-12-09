# Verification status — 9 December 2026

Evidence below describes observed checks, not a production-readiness certification. Owner-supplied terminal output and screenshots are distinguished from automated coverage. No new application tests were run for the README/documentation-only update.

| Area | Evidence | Scope and limits |
| --- | --- | --- |
| CI at 86e771f | Owner-provided GitHub Actions screenshot: Ubuntu, Windows and Docker build/smoke jobs passed | Job success observed; not a live model benchmark or full browser test |
| Docker image | Owner's Windows Docker build completed successfully | First build downloaded dependencies and base image |
| Database initialization | Four orders, twelve products, six order-item rows and auth tables initialized | Separate Docker volume, not imported native history |
| Account access | Customer/staff accounts created; owner confirmed sign-in | Does not establish every authorization boundary manually |
| Persistence | Container removed/recreated with ordinary down/up; owner showed accessible account/orders afterward | Named volume retained; not an external backup/restore exercise |
| Runtime health | compose ps reported healthy on 127.0.0.1:8001 | Liveness only; not database/model readiness certification |
| Disposable setup | verify_setup.py passed inside Docker | Fresh temporary database, product pages/images, customer/staff API access and logout; excludes browser and inference |
| Host Ollama | check_ollama.py passed and listed qwen3:1.7b | Connectivity/model listing only |
| Live support | Owner screenshot: RD-1001 delivery query returned stored shipped/delayed facts | One successful query; not a complete evaluation run |
| Responsive interface | Owner reviewed customer and staff mobile simulations, navigation and shared-session behaviour | Not physical-device coverage, screen-reader testing or measured accessibility compliance |
| Earlier workflow | Customer → staff → customer case walkthrough recorded before redesign | Complete post-redesign mutation walkthrough remains to be recorded |

During Docker preparation, local regression results were recorded as 223 Python tests and 45 JavaScript tests passing. The later CI screenshot confirms successful jobs but does not itself expose those counts. Keep these distinct from model evaluation metrics.

## Model evaluation remains separate

The documented new-wording baseline at 67ba806 achieved 14/16 task completion, 10/11 native tool success for applicable cases, and 16/16 database/evidence checks. Two routing failures informed a subsequent prompt clarification. This historical result is not a current-commit score. See [routing findings](identity-and-shipping-routing.md) and [evaluation methodology](agent-evaluation.md).

A full live rerun after that clarification and Docker packaging has not been supplied. Once evaluation examples inform changes, describe their later results as development/regression evidence.

## Still to verify

- Complete post-redesign refund submission, staff decision, separate execution and customer tracking in the browser.
- Complete post-redesign case submission, staff reply and customer tracking.
- Systematic keyboard navigation, focus, labels, screen-reader behaviour and measured contrast.
- Loading, empty, unavailable-model and error states across the customer and staff pages.
- A reproducible live model evaluation with raw reports, model identity, commit and limitations recorded.
- External backup/restore procedures if the project grows beyond disposable local demonstration use.

Use the [demo walkthrough](demo-walkthrough.md) to record the browser checks. Public deployment, real payments and production hardening are outside the verified scope.
