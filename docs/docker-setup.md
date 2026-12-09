# ResolveDesk with Docker Desktop

This optional local packaging runs the same app in a Linux container. Keep Docker Desktop running with its Linux engine. The app runs as an unprivileged user. This is not a public production deployment.

## What stays where

- Existing Python app: http://127.0.0.1:8000 and its existing data/resolvedesk.sqlite3.
- Docker app: http://127.0.0.1:8001, accessible from this computer only.
- Docker database and migration backups: named volume resolvedesk_resolvedesk_data, mounted at /var/lib/resolvedesk.
- Existing local accounts/history are not imported. Create separate demo accounts below.
- Ollama stays on Windows; the container calls http://host.docker.internal:11434. No model is downloaded into the app image.
- The build includes Python sources, dependencies, static assets and three JSON seeds. It excludes local databases, backups, .venv, credentials and Git history.

## First run (PowerShell from the ResolveDesk folder)

Run each step and stop if it fails. You do not need to activate .venv for Docker commands.

```powershell
docker compose config
docker compose build
```

The first build downloads a Python image and installs dependencies. It may take several minutes. The base image uses a Python 3.13 tag and direct dependencies are pinned; this is not a fully locked, byte-identical build.

Initialize the separate Docker database explicitly:

```powershell
docker compose run --rm app python migrate_orders.py
docker compose run --rm app python migrate_products.py
docker compose run --rm app python manage_accounts.py init
```

These migrations preserve existing rows and make backups when appropriate. They do not run automatically on every startup.

Create accounts with prompted demo-only passwords of 15–128 characters. Password entry is hidden. Do not put passwords into commands or source files.

```powershell
docker compose run --rm app python manage_accounts.py create customer1 --role customer --customer-id CUST-001
docker compose run --rm app python manage_accounts.py create staff1 --role staff
```

Start and check:

```powershell
docker compose up -d
docker compose ps
docker compose logs --tail 50 app
```

Open http://127.0.0.1:8001. Sign in using the newly created accounts. The container health check only checks API liveness; it does not certify database setup or model availability.

## Check Ollama separately

Start your usual Ollama application on Windows, then run:

```powershell
docker compose exec app python check_ollama.py
```

If the model is missing, run `ollama pull qwen3:1.7b` on Windows, then repeat the check. A PASS checks connectivity and model listing, not inference. Test a real customer question such as "Where is RD-1001?" in the Docker app too.

If connectivity fails, share the output before changing network/firewall settings. Windows Ollama may be listening only on loopback; do not broadly expose its unauthenticated API as a quick workaround. Catalogue, orders and staff pages can work while the model is unavailable.

## Persistence check

After signing in successfully, run:

```powershell
docker compose down
docker compose up -d
```

Sign in again and confirm the account and records remain. A normal `down` preserves the named volume. Do not add `--volumes` or `-v` unless you intentionally want to delete the Docker database and its backups. This volume is separate from your original Windows database. Container removal is not a backup strategy; preserve an external database backup before any destructive volume maintenance.

## Verification and routine use

```powershell
docker compose run --rm app python verify_setup.py
docker compose stop
docker compose start
```

The verifier checks a disposable copy, clearing the Docker database override before initialization. It never verifies or modifies the persistent app database. After code updates, use `docker compose up -d --build`; use explicit migrations only when the update instructs you to do so.

## Configuration

- RESOLVEDESK_DB_PATH: optional database file override. Native default remains data/resolvedesk.sqlite3.
- RESOLVEDESK_OLLAMA_URL: optional server URL. Native default remains http://localhost:11434. The model remains qwen3:1.7b, matching the existing evaluation setup.
- Port 8001 is set in compose.yaml. Do not run another app on that same port.

## Verification limits

Python regression checks cover an external database across fresh processes, preservation through migration reruns, native/model URL selection, and isolation of the disposable verifier from an inherited database override. The added Linux CI job builds the image, initializes its volume, runs the disposable verifier, checks public HTTP endpoints and checks product availability after container recreation. The owner supplied a passing CI run for 86e771f and confirmed Windows Docker execution, persistence after container recreation, host Ollama connectivity and one live order query on 9 December 2026. This does not constitute a complete browser workflow or model evaluation run. See [verification status](verification-status.md) for the evidence and remaining checks.

References: [Docker Desktop networking](https://docs.docker.com/desktop/features/networking/networking-how-tos/), [port publishing](https://docs.docker.com/engine/network/port-publishing/), [volumes](https://docs.docker.com/engine/storage/volumes/).
