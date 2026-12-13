# ResolveDesk remaining work

The core local demonstration is implemented: account roles, owned orders and catalogue, read-only AI support, confirmed refund proposals, staff decisions, simulated execution, customer tracking, evaluation tooling and GitHub Actions.

## Current milestone — staff assessment handoff

- [x] Customer-confirmed cases for orders requiring staff review.
- [x] Staff queue and immutable customer-visible replies.
- [x] Customer-owned case tracking and duplicate prevention.
- [x] Automated backend and session-controller checks.
- [x] Local customer → staff → customer browser walkthrough (before redesign).
- [x] Commit, push and verify GitHub Actions for this milestone (1a7f382).

## Interface redesign and review

The visual redesign is implemented. The remaining items concern systematic interaction and accessibility review.

- [x] Agree typography, colours, spacing, navigation and reusable components.
- [x] Redesign sign-in and account entry. Public sign-up is not currently implemented; adding registration would be a separate functional decision.
- [x] Redesign catalogue, product presentation, orders and order details.
- [x] Redesign support conversation, refund submission, request tracking and assessment cases.
- [x] Redesign staff review, decisions and simulation history.
- [x] Owner-reviewed customer and staff mobile layouts and shared-session navigation/refresh/logout (see verification-status.md).
- [ ] Complete systematic keyboard navigation, focus, labels, contrast, and loading/empty/error-state review.
- [x] Recheck the main post-redesign refund and support-case customer → staff → customer workflows (9 December 2026; see verification-status.md).
- [x] Set support-case timestamps to UK formatting, matching refund pages; owner confirmed the rebuilt UK date display.

## Product browsing

- [x] Clickable product images, names and detail links.
- [x] Public product detail pages with features, information and current prices.
- [x] Expand from six to twelve demo products while preserving order history.
- [x] Check migration, API, images and desktop browsing.
- [x] Review a consistent AI-generated product image direction; add twelve local assets and explain why fictional products use generated imagery.
- [x] Add a cart, simulated checkout, product names in order history and customer-scoped name matching in Support.

## Final packaging

- [x] Current local setup guide and disposable first-run database/API verifier.
- [x] Docker configuration and isolated persistent database option prepared (docs/docker-setup.md).
- [x] Confirm Docker image build/CI, Windows container persistence and live host Ollama connectivity (86e771f; see verification-status.md).
- [x] README explaining architecture, setup, screenshot, historical evaluation results and known limits.
- [x] Demo walkthrough and project explanation guide authored; main refund and support-case walkthroughs recorded.
- [x] Deploy a free demo with hosted inference separate from local Qwen.

This is a local demonstration with simulated refunds. Passing tests does not mean every possible commerce feature or production requirement is implemented. Preserve the evaluation failures and development history when describing model performance.

## Routing evaluation milestone — 10 December 2026

- [x] Compare native routing with two task-list candidates using disposable evaluation databases.
- [x] Record latest native results: 8/10 account/mixed and 14/16 verification tasks.
- [x] Preserve failures and earlier results, including the unsuccessful task-list experiments.
- [x] Retain native browser/default routing and keep task-list routing evaluation-only.
- [x] Owner confirmed 234 Python tests pass on Windows.
- [x] Commit the evaluation work and verify the new GitHub Actions run (854bf58; owner-provided screenshot, all three jobs passed).
- [ ] Archive raw reports with source/model metadata and final commit reference.

This closes the current comparison, not the known mixed-request and identity-override limitations. Further model comparisons or independent evaluation are future work; no more prompt changes are planned in this milestone.

## Public portfolio deployment

- [x] Prepare disposable visitor workspaces and password-free demo roles.
- [x] Prepare a separate hosted-model adapter with bounded usage.
- [x] Prepare a Free Render service configuration and deployment guide.
- [x] Deploy and verify the [public demo](https://resolvedesk-demo.onrender.com/).
- [ ] Evaluate the hosted model independently from local Qwen.
