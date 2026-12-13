# ResolveDesk: current local setup

This is the current setup guide. Earlier milestone documents describe the application at the time those features were introduced; their test totals and references to missing pages may be historical.

ResolveDesk is a local portfolio demonstration: twelve fictional products, customer-owned demo orders, local AI support, staff assessment cases and simulated refunds. No real payments are taken. Checkout is simulated. There is no public sign-up.

## Requirements

- Python 3.13 (the version configured in this project's Windows and Ubuntu CI).
- Git to clone the repository.
- Node.js 24 to run the JavaScript tests; the application itself does not need a Node server or npm install.
- Ollama with `qwen3:1.7b` for live AI support only. Catalogue, authentication, cases and rule-based refund workflows can run without the model.

The Python package versions are in requirements.txt. These pin direct dependencies, not the full transitive dependency tree. No .env file or paid API key is required by the current application. A .venv folder contains Python packages; it is unrelated to a .env configuration file.

## First setup on Windows (PowerShell)

Use a new folder for a fresh installation. Existing users should keep their current database and accounts; do not delete data to follow this guide.

```powershell
git clone https://github.com/Melanie-Goodluck/ResolveDesk.git
cd ResolveDesk
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

These commands use the virtual environment's Python directly, so activation and PowerShell execution-policy changes are unnecessary.

Initialize in this order:

```powershell
.\.venv\Scripts\python.exe migrate_orders.py
.\.venv\Scripts\python.exe migrate_products.py
.\.venv\Scripts\python.exe manage_accounts.py init
.\.venv\Scripts\python.exe manage_accounts.py create customer1 --role customer --customer-id CUST-001
.\.venv\Scripts\python.exe manage_accounts.py create staff1 --role staff
```

Choose a separate demo-only password of 15–128 characters at each prompt. Password entry is hidden. Account creation refuses to overwrite existing usernames. On a fresh database, expect four orders, twelve products and six historical order-item lines. Migrations keep existing records and create backups when applicable. Remaining workflow tables are created by their stores when used.

Start the application:

```powershell
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Keep that terminal open. Visit http://127.0.0.1:8000 . Staff entry is at http://127.0.0.1:8000/staff and cases at http://127.0.0.1:8000/cases . Stop the server with Ctrl+C.

For macOS/Linux, create the environment with `python3 -m venv .venv` and replace `.\.venv\Scripts\python.exe` in these commands with `.venv/bin/python`. The same initialization order applies.

## AI support

The code currently connects to Ollama at `http://localhost:11434` and requests `qwen3:1.7b`. With Ollama installed and running, download that model using `ollama pull qwen3:1.7b`; check the installed models with `ollama list`. The download and inference require local disk space and computing resources. The support endpoint has a model-unavailable response if it cannot reach the model.

Model responses route read-only checks. They cannot create accounts, submit cases, approve refunds or execute refunds. Confirmed application forms and staff actions handle those operations separately.

## Sessions

Customer, staff and case pages share one session within a browser tab. Navigation and refresh preserve it until its original one-hour expiry or logout. Sign out before switching roles. Independently opened tabs may have separate sessions; this is not a permanent Remember me feature. The server checks identity, role and order ownership on protected requests.

## Verification

From an activated environment, run:

```powershell
python -m unittest discover -s tests -v
node --test tests/support_controller.test.cjs tests/refund_controller.test.cjs tests/staff_controller.test.cjs tests/request_history_controller.test.cjs tests/case_controller.test.cjs tests/auth_session.test.cjs
python verify_setup.py
```

The setup verifier copies Python modules, JSON seeds and static assets to a temporary folder, runs the actual initialization commands, creates random-password temporary accounts, and checks public product pages/images, protected API access and logout. It deletes that temporary folder afterward. It does not read your working database, use your accounts, install dependencies, call Ollama or automate a browser. A passing check is evidence for initialization with the installed dependencies, not proof of a fresh dependency installation or production readiness.

GitHub Actions runs the tests and setup verifier on Windows and Ubuntu. Live model evaluation is separate; see agent-evaluation.md and new-wording-evaluation.md. Do not replace earlier reported evaluation failures with unit-test success.

## Troubleshooting

- Missing database: run migrate_orders.py before the product and account initialization commands.
- Empty/missing catalogue: run migrate_products.py after orders exist.
- Existing username: use that account's password; the create command is not a password reset.
- Old visual styling after an update: hard-refresh once (Ctrl+F5).
- Repeated sign-in prompts: check expiry and use the same hostname and port throughout. `localhost` and `127.0.0.1` are different browser origins.
- AI unavailable: check Ollama is running and the exact model is installed.
- Port 8000 already in use: stop the old server or choose another port and use it consistently.

Keep SQLite files, backups, passwords and tokens out of Git and shared archives. Keep this local demo bound to 127.0.0.1. An optional Docker setup is documented in [docker-setup.md](docker-setup.md); its container execution checks are tracked separately. Public hosting remains unfinished.
