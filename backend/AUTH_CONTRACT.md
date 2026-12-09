# Authentication contract — JWT HS256 only

This is the **backend-to-frontend integration contract**. The backend no longer supports an opaque browser session. The frontend has **not** been updated by this backend change and currently still calls the removed endpoint; its developer must implement the changes described below.

## Sign in

`POST /api/auth/login` with JSON:

```json
{"email":"alice@llm-game-store.test","password":"LLMGameStoreDemo!"}
```

Successful response (HTTP 200):

```json
{"token":"<signed-HS256-JWT>","token_type":"Bearer","expires_in":86400}
```

The JWT contains `sub` (user ID), `email`, `iat`, `exp`, and `lab_generation`. The backend validates its HS256 signature, expiration, and current laboratory generation on every protected request. Invalid or missing tokens return HTTP 401. A malicious or stale Authorization header is not treated as anonymous access. `POST /api/auth/web-login` is removed (HTTP 404); no `lgs_session` cookie is set or accepted.

## Authenticated requests

Pass the issued JWT on every request requiring an account:

```http
Authorization: Bearer <signed-HS256-JWT>
```

This applies to `GET /api/me`, orders, license disclosure, refunds, libraries, account-specific catalog fields, and authenticated LevelUp endpoints such as `POST /api/ai/chat`, `GET /api/ai/conversations`, and conversation retrieval/deletion. The product catalog remains public when no Authorization header is present. The guest chat and explicitly public lab diagnostics retain their existing public behavior; the Lab Settings operator code is separate administrative control, not a store account session.

`conversation_id` is **not an authentication token**. Continue passing it as conversation state, while independently authenticating each request with Bearer JWT. The server verifies conversation ownership against the JWT subject.

## Sign out and token lifetime

The frontend **must discard its JWT** when the user signs out, clear authenticated application state, and stop sending the token. `POST /api/auth/logout`, when sent with a valid Bearer JWT, returns `{"status":"signed_out"}` as a client-side logout acknowledgment. It does **not** revoke the JWT server-side. A copied token remains valid until its 24-hour expiration or a `Reset Lab` increments `lab_generation`. No JWT blacklist or token-revocation table is used.

The frontend developer must choose a client-side token lifecycle and storage approach appropriate to the deployment threat model. Prefer memory-only handling when feasible; avoid putting JWTs in URL parameters. Never treat a `conversation_id` or a local UI flag as proof of authentication. For reloads, either restore an explicitly retained valid JWT and revalidate it through `GET /api/me`, or require a new sign-in; the backend does not restore sessions from a cookie.

## Required frontend changes (not implemented here)

1. Replace `/api/auth/web-login` with `/api/auth/login`, read the returned JWT, and store it in the intended client auth state.
2. Attach `Authorization: Bearer <JWT>` to every authenticated API call, including LevelUp, commerce, account, and conversation requests.
3. Replace cookie-based `/api/me` session restoration with a Bearer-authenticated request if a JWT is retained; otherwise show the signed-out state.
4. On logout discard the JWT locally. Calling `/api/auth/logout` is optional and does not cause server revocation.
5. Handle HTTP 401 by clearing stale authentication state and requiring another sign-in. A successful `Reset Lab` invalidates previously issued JWTs.
6. Do not change the role of `conversation_id`: preserve conversation continuity without using the ID as a credential.

## Backend verification

See `tests/test_jwt_auth.py` for tests covering signature/algorithm, expiration, tampering, missing credentials, ownership, chat history, Reset Lab, logout semantics, and removal of `web_sessions`.
