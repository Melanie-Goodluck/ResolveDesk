# ResolveDesk local authentication

> Historical milestone document. For current installation and browser sign-in, see [local-setup.md](local-setup.md); for shared sessions, see [shared-session.md](shared-session.md). Test counts below describe this milestone, not the current suite.

## What this adds

Authentication checks an account's credentials. Authorization checks which operations that account may perform. This step adds local customer/staff accounts, login, logout, session expiry, and a staff-only access check. Order, proposal, approval and refund operations are not exposed through the API yet.

Passwords are hashed with Argon2id (19 MiB memory, two passes, one lane). Every password has a random salt. A salt makes the stored hashes different even when passwords match. Login returns an opaque bearer token made from 32 random bytes. Opaque means it contains no readable customer or role claims. The database stores only its SHA-256 hash. A bearer token is a secret: whoever possesses a valid token can use that session.

Sessions expire one hour after login. Logout deletes the current session. Each protected request loads the account's current role and active flag from the database. A client-supplied role, customer ID or X-Role header cannot grant staff access. There is no public registration route; only the local operator creates accounts.

## Install

Stop the server with Ctrl+C. Copy the update's api.py and requirements.txt over the existing versions. Add auth_store.py and manage_accounts.py beside them, tests/test_auth.py inside tests, and this document inside docs. Do not replace your database.

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Expected total: 76 passing tests. Tests use temporary databases and do not create accounts in your working database.

## Create local accounts

First add the tables. This makes a SQLite backup in data/backups and preserves existing orders, proposals, decisions and executions. Repeating it does not reset accounts or passwords.

```powershell
python manage_accounts.py init
python manage_accounts.py create customer1 --role customer --customer-id CUST-001
python manage_accounts.py create staff1 --role staff
```

For each account, choose and confirm a demo-only password of 15–128 characters. Terminal password entry intentionally displays no characters. Do not use an important personal password, paste it in chat, or put it in source files. Existing usernames are rejected rather than overwritten. Customer accounts must reference an existing demo customer. Staff accounts have no customer ID. These accounts prove possession of local credentials; they do not verify a real-world identity.

## Start and test with the documentation page

```powershell
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs . Refresh if the old endpoints are still displayed.

1. Expand POST /api/auth/login, click Try it out, and enter the username customer1 and the password you just chose in the JSON fields. Execute.
2. Expect HTTP 200 and user.role = customer. Copy only the access_token value, without quote marks.
3. Click Authorize near the top of the page. Paste the token (without the word Bearer), click Authorize, then Close. The page sends it in the Authorization header on protected requests.
4. Execute GET /api/auth/me. Expect HTTP 200 and customer_id = CUST-001.
5. Execute GET /api/staff/access-check. Expect HTTP 403: the customer is signed in but has no staff permission.
6. Execute POST /api/auth/logout. Expect HTTP 200. GET /api/auth/me with that same token now returns HTTP 401.
7. Use the documentation's Authorize dialog to clear the old token. Login as staff1 with its password, authorize with the new token, and repeat the staff check. Expect HTTP 200.

A browser address bar alone cannot send the bearer token. Use the documentation's Authorize button for this stage. No cookies or browser login UI are implemented yet. Refreshing/closing the page may require you to authorize again. Logout invalidates the server-side token even if the testing page still has it displayed.

Do not send screenshots or output containing passwords or access_token values. Share only test summaries, HTTP status codes and user roles.

## Responses

| Code | Meaning |
|---|---|
| 200 | Request succeeded. |
| 401 | Missing, invalid, expired or revoked session, or incorrect login credentials. |
| 403 | Signed in but lacks the required role. |
| 422 | Invalid request shape; do not send role or customer_id when logging in. |
| 429 | Too many failed attempts for that username. Wait one minute. |
| 503 | Authentication storage is unavailable or not initialized. |

Five failed attempts for a normalized username block subsequent logins until that one-minute window ends. Unknown usernames and incorrect passwords use the same error. Expired limiter entries and expired sessions are removed during later logins. Validation errors omit submitted input so they do not echo passwords. Auth responses use Cache-Control: no-store.

## Scope and limitations

This is a local learning/portfolio implementation, not a public production identity service. Keep the server bound to 127.0.0.1. Public hosting needs HTTPS, broader abuse protection (the per-username limit alone does not stop distributed or many-username attacks), operational monitoring, recovery/password reset and a security review. There is no MFA, password breach screening, idle timeout, refresh-token flow, password reset or account management UI yet. SQLite writes, including login checks, are serialized; this design is for small local use.

CLI commands remain trusted local-operator tools. Adding API authentication does not prevent someone with access to the project and database from using those commands. Never give the model a login password, session token, account-creation function, staff approval tool or execution tool.

Database files and backups now contain password hashes and session hashes. Keep them out of Git and shared demo archives. The package includes no database, passwords or live tokens. The test password in test_auth.py is only a synthetic test fixture.

## Evidence and next step

The 18 new tests cover login, server-owned identity, role restrictions, spoofed fields, invalid credentials, logout, expiry, disabled accounts, changed roles, rate limits, unavailable storage, hashed storage, non-destructive setup, duplicate accounts, customer links, validation privacy and independent session tokens. Business endpoint ownership checks remain a separate next step.

References consulted for implementation:
- https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
- https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html

These references guide individual controls; this project does not claim full OWASP compliance.
