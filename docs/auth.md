# User authentication

Status: **built** (migration `0005_auth`; tests in `backend/tests/test_auth.py`; jsdom smoke test `ui-smoke-auth.mjs` in the skill). Where this text and the code differ, the code wins; the differences are listed at the end.

## Rules

- Login with **username or email** + **password**.
- **No self-registration.** No public sign-up route exists. Only an admin creates accounts.
- **No email verification.** The email is a login identifier and a contact field. The app sends no mail.
- No password-reset by email. An admin sets a new password for a user.
- Only the `admin` flag decides who may manage users. There are no other roles.

## Data model (migration `0005_auth`, `data/migrations/postgres/`)

`users` is **unchanged** (`id, username, created_at`). Login data lives in new tables:

`user_auth` (1:1 with `users`: `user_id` is primary key AND foreign key, ON DELETE CASCADE):

| column | type | notes |
|---|---|---|
| `user_id` | PK, FK `users` | |
| `email` | TEXT NULL | UNIQUE, stored lowercase (CHECK), must contain `@`. |
| `password_hash` | TEXT NULL | `scrypt$N$r$p$salt_b64$hash_b64`. NULL = cannot log in. |
| `is_admin` | INTEGER 0/1 | default 0. |
| `is_active` | INTEGER 0/1 | default 1. 0 blocks login and ends sessions. |
| `must_change_password` | INTEGER 0/1 | default 0. Set to 1 whenever an admin sets the password. |
| `password_changed_at`, `last_login_at` | ms | nullable. |

`sessions(id, user_id FK cascade, token_hash UNIQUE, created_at, last_seen_at, expires_at, user_agent, ip)`: only the SHA-256 of the cookie token is stored.

`login_attempts(id, identifier, ip, ts, ok)` for throttling.

Rules:

- The migration gives every existing user a `user_auth` row; `admin` gets `is_admin=1` and a NULL hash until first-start setup (below). `seed_defaults()` repeats this on every start for users without a row (e.g. loaded by `init/`).
- The backend must keep at least one active admin: refuse to delete, deactivate or demote the last one.
- Deleting a user cascades to `user_auth` and sessions (the delete confirm says so).
- Do not hand-edit applied migrations. Run the test suite (`docker compose up tests`) after the migration.

## Password hashing

- `hashlib.scrypt` from the stdlib (no new dependency). Parameters in the hash string, so they can change later.
- Constant-time compare (`hmac.compare_digest`).
- Policy: minimum length is the setting `auth.password_min_len` (default 10). No composition rules.
- A login against an unknown user still runs one dummy hash, so timing does not reveal which usernames exist.

## First start (the admin password)

The app seeds only `admin`, so the first password has to come from somewhere:

1. If `admin` has no hash and env `ADMIN_PASSWORD` is set, hash it on start-up and set `must_change_password=1`.
2. If no hash and no env var, generate a random password once, print it to the backend log once, set `must_change_password=1`.

Never log a password after that. `ADMIN_PASSWORD` is the one allowed `.env` exception, next to the DB connection env.

## Sessions

- Login creates a random 32-byte token (`secrets.token_urlsafe`) and sets the cookie `th_session`: `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` when served over https.
- Sliding expiry: every request refreshes `last_seen_at`, at most once per minute. Idle timeout `auth.session_idle_h` (default 12). Absolute timeout `auth.session_max_days` (default 14).
- Logout deletes the session row and clears the cookie.
- Changing or resetting a password deletes **all other** sessions of that user.
- Deactivating or deleting a user kills all of their sessions at once.
- Expired sessions and old attempts are pruned on every successful login (the collector may be off).

## API

Public (no session needed): `POST /api/auth/login`, `GET /api/health` (new; the docker HEALTHCHECK uses it, the old `/api/state` needs a session now), the static frontend, `/docs`.
Everything else under `/api/` requires a valid session, else **401**. Admin-only routes return **403** to a normal user.

| route | who | body / result |
|---|---|---|
| `POST /api/auth/login` | public | `{login, password}`, where `login` is a username or an email. Sets the cookie. Returns `{user}`. |
| `POST /api/auth/logout` | session | Deletes the session. |
| `GET /api/auth/me` | session | `{id, username, email, is_admin, must_change_password}` |
| `POST /api/auth/password` | session | `{current_password, new_password}`. Clears `must_change_password`. |
| `GET /api/users` | admin | Users with email, flags and last login. Never returns hashes. |
| `POST /api/users` | admin | `{username, email, password, is_admin?}`. Sets `must_change_password=1`. |
| `PATCH /api/users/{id}` | admin | Edit username, email, `is_admin`, `is_active`. |
| `POST /api/users/{id}/password` | admin | `{new_password}`. Sets `must_change_password=1` and kills that user's sessions. |
| `DELETE /api/users/{id}` | admin | Cascades to the user's watchlists, accounts, credentials, reports and sessions. |

Errors:

- Login failure is always the same **401** `invalid credentials`, whether the user is unknown, the password is wrong, or the account is inactive. Inactive gets the same message to avoid leaking account state.
- Duplicate username or email gives **409**. Validation gives **400**.

### Throttling

- Count failures in `login_attempts` per `identifier` and per `ip`. After `auth.max_failures` (default 5) failures within `auth.lockout_window_s` (default 900), answer **429** with `Retry-After` until the window passes.
- A successful login does not clear other identifiers' counters.

### Current user replaces the "pick user" switch

- Today the UI picks the user in the `pickUser` modal and sends the id from the client. After this change the **server** takes the user from the session. Routes that carry `user_id` (watchlist, accounts, reports) ignore or reject a client-supplied id that differs.
- A normal user sees and edits **only their own** watchlists, accounts, credentials and reports. An admin sees their own by default. Cross-user access is an explicit admin route, if needed later.
- Exchanges, pairs, markets, settings, collector and database admin routes are admin-only. Normal users read dashboard, history and their own data.
- The collector runs with no user session and is unaffected.

## Backend layout (existing layers)

- `entity/` : user and session shapes.
- `dto/auth.py` : `LoginBody`, `PasswordBody`, `CreateUserBody`, `UpdateUserBody`.
- `repository/users.py` (extend), `repository/sessions.py` (new, one transaction per write).
- `service/auth.py` : hashing, login, throttling, session create/validate, bootstrap. `service/users.py` : admin operations and the last-admin guard.
- `controller/auth.py` : the router above. `controller/__init__.py` : the dependencies `require_user` and `require_admin` applied per router, not per route, so a new route cannot go public by accident.
- Settings (one `_s(...)` line each in `entity/setting.py`, read at use time): `auth.password_min_len`, `auth.session_idle_h`, `auth.session_max_days`, `auth.max_failures`, `auth.lockout_window_s`.

## Frontend

- New page `pages/login.js`: login field (username or email), password, a Button to sign in, an inline error. No "register" and no "forgot password" link. A small text says "Ask an admin for an account".
- `api/` layer: on **401** go to the login page. The live socket stops with the page (a 4401 close reloads it to the login).
- Forced password change: when `must_change_password` is true, show a modal that cannot be dismissed until the password changes.
- The sidebar shows the username and a **Logout** Button. The `pickUser` modal and its Button are removed.
- Admin > Users page (already exists): add email, admin and active toggles, **Create user** (username, email, password), **Set password**, delete. Delete confirms use `askConfirm` and name the cascade (watchlists, accounts, credentials, reports, sessions). Forms start empty.
- Admin-only sidebar entries are hidden for normal users. Hiding is cosmetic: the server enforces it.
- No native `alert/confirm/prompt`.

## Live connection (`/api/ws`)

- One websocket per browser tab, authenticated by the same `th_session` cookie. A websocket route cannot use the HTTP router dependencies, so `controller/ws.py` is public at the router level and `service/live.authenticate` does the checks itself: valid session, password change not pending, and the `Origin` header equal to `Host` (or the first `X-Forwarded-Host`; a request without Origin is accepted: only browsers can be tricked into sending the cookie).
- The socket is accepted first and then closed with a code the page can read: **4401** not logged in or session ended (the page reloads to the login), **4403** forbidden (bad origin, password change pending; no retry).
- While open the session is re-checked every `ws.recheck_s` (30 s). Logout, own password change (other sessions), admin password reset, deactivation and deletion close the user's sockets at once (`hub.drop_*`); expiry and a backup load are caught by the re-check.
- Per subscription: `dashboard` needs ownership (`access.scope`: a normal user only their own id, an administrator any); `state`, `book` and `changed` are readable by every logged-in user, like their REST twins.

## init/ and backups

- `init/data.json` holds users as configuration. It must **not** contain password hashes or sessions. Loaded users get a NULL hash, and the admin sets the passwords afterwards.
- Admin > Database **Clean up** resets to the first-start state: only `admin`, and the first-start password rule above applies again.
- The gzip JSON-lines Backup includes `password_hash` (needed for restore) and excludes `sessions` and `login_attempts`. Say this in the backup button's text, and treat the file as a secret.

## Tests (pytest, scratch postgres, `docker compose up tests`)

- Create user as admin, log in by username, log in by email (case-insensitive), wrong password gives 401.
- Unknown user and wrong password return the same response body.
- No route accepts a sign-up. `POST /api/users` without a session gives 401, and with a normal user gives 403.
- Throttle: failure N+1 gives 429, and passes again after the window.
- Session: idle expiry, absolute expiry, logout, password change kills other sessions, deactivate kills all sessions.
- Last-admin guard on delete, deactivate and demote.
- Every route in `test_app.py::ROUTES` is marked public, user or admin, and a test asserts that anything not public returns 401 without a cookie.
- A normal user cannot read or modify another user's watchlist, account or report.
- No API response contains `password_hash`, the token or the credentials.
- jsdom smoke: login page, 401 redirect, forced password modal, logout.

## Out of scope

Email sending or verification, password-reset links, OAuth/SSO, 2FA, API tokens, self-registration. Add them only on request.

## Open points for the user

1. Is a cookie session fine, or do you prefer a bearer token in the `Authorization` header? Cookie is the recommendation, since the browser UI is the only client.
2. Should normal users exist at all, or are all accounts admins? The spec assumes both.
3. Do you want `ADMIN_PASSWORD` in `docker/.env`, or only the generated one-time log password?

## As built (differences and details)

- `backend/app.py` is read-only (mode 444) and was NOT edited. Auth is declared on each `APIRouter(dependencies=[...])` in `controller/deps.py` (`user`, `admin_writes`, `admin`, `session_only`); errors are `HTTPException`s (401/403/429), so no new exception handlers were needed. The first-start password is created inside `repository.bootstrap.seed_defaults()`.
- Routers: `admin` = users, database. `admin_writes` (GET for any user, everything else admin only) = exchanges, pairs, markets, settings, collector (`/api/state` GET, `/api/collector`, `/api/refresh`). `user` = accounts, watchlist/dashboard/history, reports, `/api/info`.
- `must_change_password` is enforced by the server: every route except `/api/auth/*` answers 403 `password change required` until the user changes it.
- `POST /api/users` accepts a user without password (cannot log in until an admin sets one); the Admin UI form has the password field.
- `PATCH /api/users/{id}` returns the full user (was `{id, username}`).
- Ownership (`service/access.py`): a normal user naming another `user_id`, or an id (watch, account, report) of someone else gets 403; no `user_id` on a list means own data; an administrator names any user, and with none sees everyone's.
- Throttle address: the last value of `X-Forwarded-For` (nginx sets exactly one), else the socket peer. Failures of unknown names count too. A success clears that name's failures.
- Open point answers used: cookie session; both roles; `ADMIN_PASSWORD` is passed through `docker/docker-compose.yml` (empty = random password written once to the backend log, level WARNING).
- Admin > Database > Clean up returns `admin_password` when it had to generate one and the UI shows it once (the reset logs everybody out).
- Frontend: `pages/login.js` (login + forced change modal), `components/password-form.js`, Admin > Users (email, admin/active check boxes, create, set password, delete), Admin > "My login" for everyone. A normal user sees the nav entry "Account" with only Accounts and My login; controls the server refuses carry `.admin-only` (hidden by `body.non-admin`). The `pickUser` dialog and user switching are gone.
- Not run: the user's docker stack (the backend image needs a rebuild: new HEALTHCHECK URL and code), the real `arb.db` migration (the backend applies 0005 at start), layout in a real browser.
