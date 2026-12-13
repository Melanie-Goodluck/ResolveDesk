# Public portfolio demo

[Live demo](https://resolvedesk-demo.onrender.com/) · Render Free · GPT-OSS 20B via Groq. Delivery and refund eligibility checks passed on 13 December 2026.

The public build uses a Render **Free** Python web service and, when configured, Groq's **Free** plan with `openai/gpt-oss-20b`. It does not run Ollama on Render or connect to the operator's computer. Keep both accounts on their free plans; do not enable paid usage. Provider quotas and availability can change.

## Visitor experience

Use **Try customer** to explore orders, submit a simulated refund request for RD-1002, or raise a support case for RD-1001. Use **Try staff** to review and confirm the corresponding action, then return to the customer view. No registration or shared password is needed.

Each visitor tab receives a random workspace capability and a separate SQLite database seeded with fictional records. Role switching revokes the prior role's sessions in that workspace. A duplicated browser tab can inherit session storage and therefore share its workspace; **Start a fresh demo** creates a separate workspace. Do not share workspace or session tokens.

Workspaces expire after one hour, or earlier when the server restarts. Render free services sleep after inactivity and have ephemeral storage, so a cold start can take time and previous demo progress may be lost. The regular native/Docker installation keeps its existing storage and account behavior unless `RESOLVEDESK_PUBLIC_DEMO=1` is explicitly enabled.

## Deploy

Commit and push this package before creating the service. `render.yaml` specifies a Free native Python web service, a liveness check, and one worker. The public database isolation relies on a single worker; do not add workers or replicas.

Settings for direct creation:

| Setting | Value |
| --- | --- |
| Repository | https://github.com/Melanie-Goodluck/ResolveDesk |
| Runtime | Python |
| Compute | Free |
| Build | `pip install -r requirements.txt` |
| Start | `python -m uvicorn api:app --host 0.0.0.0 --port $PORT --workers 1 --no-access-log` |
| Health path | `/api/health/live` |
| Environment | `PYTHON_VERSION=3.13.7`, `RESOLVEDESK_PUBLIC_DEMO=1` |
| Optional secret | `GROQ_API_KEY` |

Enter a Groq Free-plan API key privately in Render's Environment settings. Never put it in Git, browser JavaScript, a screenshot or chat. The app still supports the non-AI workflows without a key, and visibly reports that live AI is not configured. A key's presence is not evidence that live inference succeeds.

The Blueprint was checked against Render's public JSON schema. Do not attach a paid disk, database, worker, or custom domain purchase. Automatic deployments are disabled in the Blueprint so changes are reviewed before publishing.

## Hosted AI boundaries

Only the user's support question and routing instructions go to Groq. Model-selected tools and arguments pass through the existing application validation; trusted customer identity remains server-side. Database lookup results and refund actions remain application-controlled. Model prose is not displayed as authoritative order information.

The hosted GPT-OSS model has **not yet undergone a full evaluation**. Historical Qwen results in the README are local-only and must not be presented as hosted-model scores. Test normal lookup, refund assessment, ownership overrides, mixed unsupported requests and negation separately before claiming model reliability.

Requests are capped at 16 KB. Workspaces are limited to 60 active entries and 12 new starts per minute. Each workspace has a 120 API requests/minute limit and eight AI investigations per lifetime. Global AI limits are three investigations/minute and 100/day per process. One investigation can make up to two model requests. These application limits reset on restart and are not a provider billing control; remain on the provider's Free plan.

No real payments, customer information or courier integrations are used. This is a disposable portfolio demonstration, not a production commerce service.

## Local public-mode check (PowerShell)

```powershell
$env:RESOLVEDESK_PUBLIC_DEMO = "1"
python -m uvicorn api:app --host 127.0.0.1 --port 8002 --workers 1 --no-access-log
```

Open http://127.0.0.1:8002. Stop with Ctrl+C, then remove the flag before returning to normal local mode:

```powershell
Remove-Item Env:RESOLVEDESK_PUBLIC_DEMO
```

## Launch checklist

- [ ] Push the tested source and verify GitHub Actions.
- [x] Create the Free service in the confirmed Render workspace.
- [ ] Verify the deployed commit, health endpoint and HTTPS URL.
- [x] Enter the optional Groq key privately; verify live inference separately.
- [ ] Verify visitor isolation, mobile navigation, refund and support-case browser workflows on the hosted URL.
- [x] Add the live URL to the README.

References: [Render free services](https://render.com/docs/free), [Blueprint specification](https://render.com/docs/blueprint-spec), [Groq free limits](https://console.groq.com/docs/rate-limits), [Groq data policy](https://console.groq.com/docs/your-data).
