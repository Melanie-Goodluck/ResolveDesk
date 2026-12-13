# Verification status — 10 December 2026

Evidence below describes observed checks, not a production-readiness certification. Owner-supplied terminal output and screenshots are distinguished from automated coverage. This update closes the routing comparison with known failures documented and native routing retained.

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
| Refund walkthrough after redesign | Owner screenshots show RD-1002 submission, saved approval without execution, separate £42 simulation, customer completion history and cancelled order with £42 refunded | Main success path passed; does not establish every rejection, retry or concurrency scenario |
| Case walkthrough after redesign | Owner screenshots show RD-1001 submission, staff reply and the same reply visible to customer1 with a resolution timestamp | Main success path passed; does not establish every error or duplicate scenario |

During Docker preparation, local regression results were recorded as 223 Python tests and 45 JavaScript tests passing. The later CI screenshot confirms successful jobs but does not itself expose those counts. Keep these distinct from model evaluation metrics.

## Model evaluation remains separate

The documented new-wording baseline at 67ba806 achieved 14/16 task completion, 10/11 native tool success for applicable cases, and 16/16 database/evidence checks. Two routing failures informed a subsequent prompt clarification. This historical result is not a current-commit score. See [routing findings](identity-and-shipping-routing.md) and [evaluation methodology](agent-evaluation.md).

The latest native runs on 10 December achieved 8/10 account/mixed tasks and 14/16 verification tasks: 22/26 combined observed cases. Database and owned-order evidence checks passed 26/26. Failures were M01, M03, N09 and N14. The earlier 15/16 run remains historical evidence.

Task-list v1 scored 6/10 and 13/16; v2 scored 6/10 and 12/16. Neither demonstrated an overall improvement across these suites. Native remains the browser/default route, with task-list v2 retained as an evaluation-only experiment. See [report references and limitations](account-mixed-routing.md). These cases informed development and are not an independent benchmark; a single run does not establish stable accuracy.

The owner supplied a successful Windows run of all 234 Python tests after installing v2. The latest evaluation summaries report no unavailable-model or runner errors. Application tests and model task completion remain separate measures. GitHub Actions run #11 passed on commit 854bf58. Raw report files and source/model hashes have not been independently inspected.

## Still to verify

- Systematic keyboard navigation, focus, labels, screen-reader behaviour and measured contrast.
- Loading, empty, unavailable-model and error states across the customer and staff pages.
- Archive the existing raw evaluation reports and their model/source metadata alongside the final commit reference; obtain independent cases before claiming generalisation.
- External backup/restore procedures if the project grows beyond disposable local demonstration use.

Use the [demo walkthrough](demo-walkthrough.md) to record the browser checks. Real payments and production hardening are outside the verified scope.

## Browser walkthrough evidence — 9 December 2026

RD-1002 was submitted at 22:18:55, approved at 22:26:59 and executed separately at 22:33:57, as displayed in the supplied screenshots. Customer tracking showed all three events; the order detail showed cancellation and exactly £42.00 refunded against the £42.00 original total.

RD-1001 was submitted at 22:44:11 and resolved at 22:52:12. The customer view displayed the original message and saved staff reply. The reply described the recorded depot disruption and did not claim a refund or courier contact had occurred.

Case pages previously used the browser's default date locale, which rendered these dates as month/day/year. Their shared date helper now explicitly uses en-GB, matching refund pages, while preserving the browser's local time zone. Stored timestamps are unchanged. JavaScript syntax, an existing case-controller test suite and a formatter spot check under an en-US default locale were checked for this update. The owner subsequently confirmed the rebuilt browser display uses UK dates. The supplied GitHub Actions screenshot for d6a61e2 shows Ubuntu, Windows and Docker build/smoke jobs passed.

## Public demo preparation — 10 December 2026

- 243 Python tests passed in a Linux Python 3.12 environment, including public visitor isolation, cross-workspace token rejection, role revocation, complete refund execution, support-case replies, expiry, capacity/AI limits, and hosted-adapter validation with mocked provider responses.
- All 45 existing JavaScript controller tests passed.
- Local Chromium browser checks passed for password-free customer/staff switching, returning to customer orders, refresh/session restoration, 390px mobile width without horizontal overflow, closed-menu inert state and Escape returning focus to the mobile menu button. No browser JavaScript errors were observed. A mobile screenshot was visually inspected.
- The Render Blueprint passed validation against Render's public JSON schema; platform-side validation has not been run.
- The previous routing milestone commit 854bf58 passed Ubuntu, Windows and Docker jobs, as shown in the owner's screenshot. The new public-demo changes still need their own pushed CI run.
- On 13 December 2026, the [public demo](https://resolvedesk-demo.onrender.com/) at f29d727 returned the expected delivery explanation for RD-1001 and eligibility response for RD-1002 using the Groq configuration. Neither check submitted a refund. Mocked adapter tests are not model-evaluation evidence. The historical local Qwen results must not be attributed to hosted GPT-OSS.
- The keyboard/mobile checks above are limited checks, not a complete accessibility audit.
