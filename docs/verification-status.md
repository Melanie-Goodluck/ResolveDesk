# Verification status — 8 December 2026

## User-reported browser checks

After the interface redesign and AI image update, the project owner reviewed the catalogue and product detail pages in a mobile simulator. Screenshots show stacked panels, readable product information and the mobile menu. The owner reported that the customer checks worked.

The owner subsequently confirmed the staff checks worked: opening existing approved requests, moving between refund and assessment workspaces, retaining sign-in across navigation and refresh, and requiring sign-in after logout. These are manual, user-reported results, not an automated browser run or physical-device certification.

The open select menu extending outside the simulator frame was observed; no application overflow defect was established from that screenshot alone.

## Automated evidence

- User's GitHub Actions screenshot for commit 813ba35 shows Windows and Ubuntu jobs succeeded.
- The disposable setup verifier was run locally with Python 3.12 and the existing QA environment: four seed orders, twelve products, six item lines, all twelve product detail API responses and PNG assets, customer/staff access checks and token rejection after logout passed.
- The verifier uses the real API and database stores in a temporary project copy. It does not exercise JavaScript navigation or live model inference.
- The new CI step must pass on the user's pushed commit before claiming Windows/Python 3.13 verification of that step.

## Still open

- Systematic keyboard and screen-reader review; measured contrast checks.
- Complete loading, empty and error-state review across pages.
- Full confirmed refund and support-case mutation walkthrough after redesign (navigation checks alone do not establish this).
- Clean dependency installation outside existing QA/CI, Docker packaging, and live model reevaluation.
- Production security, concurrency, real commerce and hosting are outside the completed local-demo scope.

## Docker preparation — 9 December 2026

Owner confirmed Docker Desktop Client and Server and Compose on Windows. Container packaging is now prepared with a separate persistent volume and loopback-only port 8001. Agent checks: 223 Python tests and 45 JavaScript tests pass, including database override isolation and persistence across Python processes. YAML parses successfully. This environment has no Docker executable, so no local image build or container execution is claimed. The new CI Docker job, owner Windows container recreation check and live Ollama connectivity/inference remain pending. See docker-setup.md.
