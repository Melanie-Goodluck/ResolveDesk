# Customer support chat

This update connects the customer web interface to the existing authenticated support API. An API is the route the browser uses to ask the Python application for information.

## How it works

1. The customer signs in and opens Support.
2. The browser sends their question and existing session token to POST /api/support/investigate.
3. The server identifies the customer from the session. The model selects a permitted lookup or refund-assessment tool.
4. Python checks the tool request, reads customer-owned records, and formats the response from stored facts.
5. The page displays the returned answer.

This page only checks information. It does not submit proposals, cancel orders, issue refunds or notify staff. Existing command-line approval workflows remain separate.

Each question is independent. Include a product name or an order number. Name matches are restricted to your purchases. If several orders match, repeat the question with the relevant order number. Earlier messages are displayed for convenience but are not sent to the model as conversation memory. The page keeps at most 20 message bubbles in memory; signing out or refreshing clears them.

## Install this update

Stop the local web server with Ctrl+C. Extract the update ZIP into a temporary folder. Copy its static, tests and docs folders into your existing ResolveDesk folder, merging folders and replacing matching files. Keep all other project files. No database migration or new Python dependency is required.

Run from your activated ResolveDesk environment:

```powershell
python -m unittest discover -s tests -v
python -m uvicorn api:app
```

Open http://127.0.0.1:8000 and press Ctrl+F5 to reload changed scripts. Keep Ollama running. Sign in with your existing customer account and select Support.

## Manual checks on your computer

- Ask: My order RD-1001 has not arrived. Can you check it? Expect stored delivery information.
- Ask without a product name or order number. Expect a clarification.
- As CUST-001, ask about RD-1003. Expect an unavailable-order response without another customer's information.
- Ask about refunding RD-1002. The answer should reflect its current status without changing the order.
- While a question is pending, Send is disabled to prevent duplicate requests.
- Sign out during a request, then sign in again. The previous conversation and late reply must not appear in the new session.
- If Ollama is unavailable, expect an error and the ability to retry manually. Requests are not retried automatically.

## Verification

The prepared update passed 129 Python tests and eight JavaScript controller tests. The Python suite includes support API authentication, ownership, tool validation and failure handling checks. Tests use test doubles for model responses; they do not measure real-model accuracy.

The JavaScript tests check input validation, duplicate sends, failed requests, session changes and late responses. Developers with Node.js installed can run:

```powershell
node --test tests/support_controller.test.cjs
```

Node.js is not required to run ResolveDesk. A separate static preview was inspected for desktop layout; authenticated browser-to-Ollama interaction still needs the manual checks above.

## Files

- static/index.html: Support page structure and navigation.
- static/styles.css: chat layout and responsive styling.
- static/app.js: connects the page to the API and renders messages as text.
- static/support-controller.js: handles pending requests and discards replies from old sessions.
- tests/test_customer_web.py: checks that the new script is served.
- tests/support_controller.test.cjs: eight request-lifecycle tests.

A session is a signed-in visit. A late response is a reply arriving after the customer has signed out or cleared that conversation. A controller is code that coordinates these events. These safeguards stop an old reply from appearing in another customer's session.

### Tracking a refund

Ask “Has my Mechanical Keyboard been refunded?” or give the order number if several purchases match. After the model routes the question to an order lookup or refund check, the app reads the signed-in customer's refund history. Approval alone leaves the order unchanged. Staff must separately review and execute the simulated refund. Chat never executes it.
