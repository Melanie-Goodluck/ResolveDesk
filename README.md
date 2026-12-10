# ResolveDesk

ResolveDesk is a local customer-support portfolio application for a fictional desk-accessories shop. Customers can browse products, check their own orders, ask a local AI assistant about delivery or refund eligibility, and submit requests for staff review.

The project demonstrates a complete support workflow: the model helps route a question, application code checks records and rules, and explicitly confirmed staff actions record simulated outcomes. No real payments, refunds or courier actions take place.

![ResolveDesk customer support showing an answer grounded in a fictional order record](docs/images/order-support.webp)

## What you can do

- Browse twelve fictional products, search and filter the catalogue, and open individual product pages.
- Sign in as a customer to view owned orders and recorded delivery information.
- Ask about one order at a time through a local Ollama model.
- Check cancellation/refund eligibility and explicitly submit a request for staff approval.
- Review requests as staff, record a decision, and separately execute an approved refund simulation.
- Track request outcomes and submit an order assessment case with a customer-visible staff reply.
- Use the responsive customer and staff interfaces with a shared session across pages in the same browser tab.

Product images are AI-generated because ResolveDesk uses fictional products. They provide a consistent, realistic catalogue for demonstrating the application without representing actual stock. [Image disclosure and provenance](docs/ai-product-images.md) explain this choice.

## Architecture

```mermaid
flowchart TD
    Browser["Browser"] --> API["FastAPI"]
    API --> Auth["Access checks"]
    Auth --> Support["Read-only support"]
    Auth --> Workflow["Workflow actions"]
    Support <--> Model["Ollama"]
    Support --> DB[("SQLite")]
    Workflow --> DB
```

Customers and staff use the browser interface. Access checks validate sessions, roles and order ownership before requests reach the read-only support service or confirmed workflow actions. Ollama runs the local model; SQLite stores application records.

The support service validates model-selected tools and arguments before looking up records or checking eligibility. Customer identity comes from the authenticated session. Application code formats the factual response; the model does not receive unrestricted database or refund execution access.

An invalid native tool response can trigger one structured-JSON recovery attempt. A valid but semantically incorrect route can still fail. This is tool-based routing, not retrieval-augmented generation, fine-tuning or an autonomous payment agent.

| Area | Implementation |
| --- | --- |
| Web API | Python and FastAPI |
| Interface | HTML, CSS and JavaScript |
| Persistence | SQLite with explicit migrations and backups |
| Local model | Ollama, `qwen3:1.7b` |
| Authentication | Argon2 password hashes, server-side token records, role and ownership checks |
| Packaging | Native Python or Docker Compose with a separate persistent volume |
| CI | Python/JavaScript tests on Ubuntu and Windows; Docker build and smoke check |

Useful entry points include [api.py](api.py), [support_service.py](support_service.py), [auth_store.py](auth_store.py), [refund_rules.py](refund_rules.py), [refund_execution.py](refund_execution.py) and [support_cases.py](support_cases.py).

## Public demo

A free hosted portfolio build is prepared with isolated, disposable visitor workspaces and customer/staff role controls. Deployment and hosted-model verification are pending; the live URL will be added after verification. See [public deployment guide](docs/public-demo.md).

Public mode uses Groq-hosted GPT-OSS 20B when configured. The Qwen evaluation results below describe the local Ollama version only. Visitors can try the order, refund and case workflows without an AI key; the interface clearly reports when live AI is unavailable.

## Run locally

Choose one setup route. Accounts are created by the operator; there is no public registration or built-in shared password.

| Route | Guide | Application address |
| --- | --- | --- |
| Native Python | [Local setup](docs/local-setup.md) | http://127.0.0.1:8000 |
| Docker Desktop | [Docker setup](docs/docker-setup.md) | http://127.0.0.1:8001 |

Both guides cover dependencies, explicit database initialization, account creation and startup. Docker stores its database separately from the native installation; existing native accounts are not automatically imported.

For AI support, run Ollama and download `qwen3:1.7b` as described in the setup guide. Catalogue browsing and the non-AI workflows do not require live inference. No paid model API key is required; local hardware, storage and electricity are still needed.

After completing Docker first-run initialization, routine startup is:

```powershell
docker compose up -d
docker compose ps
```

A normal `docker compose down` preserves the database volume. Adding `-v` deletes it. Do not use volume deletion to replay a demonstration.

## Workflow boundaries

Refund eligibility, customer confirmation, staff approval and execution are separate steps. Approval records permission; it does not execute the simulation. Execution records the fictional cancellation/refund transaction and history, with safeguards against repeated execution. Support cases provide staff assessment and do not themselves authorize a refund.

Sessions are shared across application pages within one browser tab and expire after one hour. Browser session storage is not an HttpOnly cookie and remains an XSS tradeoff. Server-side authorization and logout revocation remain necessary. See [session design](docs/shared-session.md) and [authentication](docs/authentication.md).

## Tests and verification

From an activated development environment with dependencies and Node installed:

```powershell
python -m unittest discover -s tests -v
node --test tests/support_controller.test.cjs tests/refund_controller.test.cjs tests/staff_controller.test.cjs tests/request_history_controller.test.cjs tests/case_controller.test.cjs tests/auth_session.test.cjs
python verify_setup.py
```

The setup verifier initializes a disposable database and checks product pages/images and customer/staff API access. It does not exercise live model inference or browser interactions.

For commit `86e771f`, the owner supplied successful GitHub Actions results for Ubuntu, Windows and Docker build/smoke jobs. The Windows Docker walkthrough also confirmed a healthy container, account access, persistence after container recreation, Ollama connectivity and one successful live order query. These observations do not establish that every workflow or model input passes. [Verification status](docs/verification-status.md) records the scope and remaining checks.

## Model evaluation

Application tests and model evaluation answer different questions. The evaluation harness checks expected routing, answer evidence and database preservation against synthetic cases in a disposable database.

Native routing remains the default. The latest owner-run development evaluations on 10 December 2026 produced:

| Evaluation set | Task completion | Database/evidence checks |
| --- | --- | --- |
| Account/mixed requests | 8/10 (80.0%) | 10/10 |
| Sixteen-case verification | 14/16 (87.5%) | 16/16 |
| Combined observed cases | 22/26 (84.6%) | 26/26 |

M01, M03 and N14 partially answered mixed requests while ignoring unsupported tasks. N09 rejected an identity-override request rather than checking the order against the signed-in customer. Passing database/evidence checks does not make these responses correct or establish general security.

Two experimental task-list versions scored 6/10 and 13/16, then 6/10 and 12/16 respectively. They did not demonstrate an overall improvement and remain available only through the evaluation option `--routing-mode task_list`; the browser uses native routing. These are single development runs, not a statistical comparison or an independent benchmark. The earlier 15/16 result is retained as historical evidence, not the latest score.

[Routing findings and report references](docs/account-mixed-routing.md) preserve the failures and iteration history. Full report files remain on the owner's machine; the documented results were supplied as terminal output and selected CSV rows. No further prompt revision is part of this milestone.

To run the sixteen-case set with Ollama available:

```powershell
python evaluate_agent.py --dataset data/evaluation/verification_cases.json --repeat 1
```

See [evaluation methodology](docs/agent-evaluation.md), [new-wording cases](docs/new-wording-evaluation.md) and [structured recovery](docs/structured-routing-recovery.md). Repeating cases measures repeatability; it does not create additional independent examples.

## Scope and remaining work

This is a local demonstration, not a production commerce service. There is no cart, checkout, real stock, real payment integration, email notification or public account registration. Hosting is not configured. Seed delivery dates are historical examples, not live promises.

Remaining work includes a systematic keyboard/accessibility and loading/error-state review, and independent model evaluation beyond these development cases. The owner completed the main post-redesign refund and support-case browser walkthroughs on 9 December 2026; see the verification notes for their scope. Direct dependencies are pinned, but the build is not fully locked transitively. Passing CI does not certify production security or accessibility.

## Explore the project

- [Demo walkthrough and project explanation](docs/demo-walkthrough.md)
- [Current setup](docs/local-setup.md) and [Docker setup](docs/docker-setup.md)
- [Verification evidence](docs/verification-status.md) and [roadmap](docs/project-roadmap.md)
- [Product pages](docs/product-detail-pages.md) and [AI image prompts](docs/product-image-prompts.json)
- [Refund execution](docs/refund-execution.md) and [workflow history](docs/workflow-history.md)

Some milestone documents preserve earlier implementation details. Use the current setup and shared-session guides for present-day startup and session behaviour.
