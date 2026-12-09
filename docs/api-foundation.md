# ResolveDesk API foundation

> Historical milestone document. For current installation and browser sign-in, see [local-setup.md](local-setup.md); for shared sessions, see [shared-session.md](shared-session.md). Test counts below describe this milestone, not the current suite.

An API receives requests from other software and sends responses. An endpoint is an address for a particular operation. FastAPI defines the operations; Uvicorn runs the web server.

## Install

Copy api.py and requirements.txt into the project root, tests/test_api.py into tests, and this document into docs. This update replaces the earlier requirements.txt containing only ollama. It does not replace your database or existing application modules.

From your active ResolveDesk virtual environment:

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Expect 58 tests: the previous 56 and two API tests. The tests send requests to the application in memory; no running server or Ollama model is needed for them.

The requirements file records the direct package versions used for this step. It is not a complete dependency lockfile: indirect dependency versions may still vary.

## Run

```powershell
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

api:app means load the app object from api.py. The address 127.0.0.1 is your own computer. Keep the terminal running while you use the API. Press Ctrl+C to stop it. If another application uses port 8000, stop that application's server or choose a different port.

Open http://127.0.0.1:8000/api/health/live in your browser. Expected response:

```json
{"status":"ok","service":"ResolveDesk"}
```

Open http://127.0.0.1:8000/docs for the interactive endpoint documentation. Expand GET /api/health/live, select Try it out, then Execute.

## What this confirms

This is a liveness check: the web server can respond. It does not establish database readiness, model availability or correctness of the full workflow. GET reads information. A POST to this endpoint is rejected with HTTP 405 (method not allowed).

This stage has no login, customer records, staff decisions or refund execution endpoints. Existing CLI commands continue to work separately. Authentication and permission checks will be added before business operations are exposed through the API. There is no custom browser interface yet; /docs is a developer testing page.
