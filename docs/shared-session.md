# Shared browser-tab sign-in

Customer, staff and case pages use one bearer session in sessionStorage. Navigation and refresh preserve the token and its original expiry time. Each page calls /api/auth/me to obtain the current server-validated identity and role before loading private data. No password, saved role or customer ID is used as browser-side authorization evidence.

Signing in through the customer or staff entry routes to the appropriate workspace. Cases accept either role and load the corresponding protected queue. Sign-out revokes the server session and removes the tab's saved token. A failed sign-out is shown as an error rather than claiming success. Expired or revoked tokens require sign-in. Back/forward cache restoration reloads the page to validate the session again.

This is per browser tab, not a permanent Remember me feature. Independently opened tabs can have separate sessions. Browser tab duplication/restoration can copy sessionStorage; the server still enforces expiry and revocation. A revoked copied token will fail its next protected request. Chat messages and unsent form content are not persisted.

## Security scope

The existing bearer API and server-side role/ownership checks remain unchanged. sessionStorage is readable by same-origin JavaScript, so it is not protection against an injected script. This is a deliberate local-demo tradeoff. A production deployment should separately review an HttpOnly cookie session design, CSRF protection and HTTPS rather than treating this change as production hardening.

## Tests

The JavaScript session tests cover restoration across separate page instances, current role lookup, unchanged expiry, revocation, logout during restoration, changed accounts, malformed storage and network failures. Existing Python tests cover backend expiry, revocation, roles and ownership.

## Local walkthrough

1. Sign in as customer1. Open My orders, Support cases, then My orders again. No additional login should be needed.
2. Refresh on each page; the same account should remain signed in until expiry.
3. Sign out on Cases. Return to My orders: it must require sign-in. Test browser Back too.
4. Sign in as staff1. Move between /staff and /cases, then refresh. Both must retain the staff session.
5. Sign out and switch to a customer. Staff APIs must remain inaccessible; visiting /staff redirects to the customer workspace.
6. Sign out before switching roles in the same tab. Use a separate browser window/profile for simultaneous independent accounts.

No database migration or dependency installation is required.
