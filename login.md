# Technician accounts: signup, login, logout, onboarding, profile

## Context

KaamSaathi today has no notion of a person. `session_id` is a client-generated UUID in
`sessionStorage` that the backend echoes back and never stores; the backend is stateless and
anyone can hit `/chat`. We want technicians to have real accounts: sign up, log in, log out,
answer a short onboarding questionnaire (name, age, preferred language, other languages they
read/write), and see a basic profile. Chat becomes login-gated. The preferred language feeds
the draft LLM as a hint so a technician who usually writes Hinglish gets Hinglish back when
their message is ambiguous.

### Spec deviations — read this first

`AGENTS.md:3` requires flagging where this departs from `kaamsaathi-mvp-spec.md`. It departs in
four places, all deliberate:

1. **"There are exactly three routes... we add nothing else"** (spec:1863). We add `/auth/signup`,
   `/auth/login`, `/auth/logout`, and `GET`/`PUT /auth/me`.
2. **"the backend is stateless"** (spec:63). It gains a user store. The *chat* turn stays
   stateless — history still arrives from the client on every call; only identity is persisted.
3. **Login is explicitly out of MVP scope** (spec:1153 "anyone; no login in the MVP", spec:1219)
   and filed under future work (spec:2150, which scopes it to *company* accounts, not individual
   technicians).
4. **`age` and "other languages" have no spec basis at all** — no constant, model, UC or consumer.
   `preferred_language` does have one: Part 0's "Language tags" list (spec:61) and
   `LangTag` (spec:1801).

What the spec *does* sanction, and we follow: spec:89 — *"Later, with login. When registration and
login arrive, the user profile gets a `ui_locale` field."* We store the languages on the profile
exactly as that line anticipates, but **UI text stays English** (`SUPPORTED_LOCALES = ["en"]`), so
we do not build the unimplemented `locale` request-field plumbing. Preferred language becomes an
answer-language *hint*, never an override — spec:775/814/1044 insist the reply follows the
**latest** message's language and that mid-session switching keeps working.

### The one real risk, and its mitigation

Gating chat strictly collides with two hard rules: manual check H.3 item 1 (*"Fresh clone,
`docker compose up --build`, no `.env`: DEMO MODE badge shows and all 10 demo chips replay"*) and
`AGENTS.md:103` (*"The app must start and work with no keys at all. Do not break that."*). Auth
needs no API keys, so DEMO_MODE itself is unaffected — but a judge would hit a login wall.

Mitigation: **seed a demo technician at startup** (already onboarded) and put a "Use demo account"
button on the login page that fills both fields. H.3 item 1 becomes two taps instead of zero. The
credentials go in the README. This is the reason the seeding step below is not optional.

---

## Step 1: write this plan to `login.md`

Copy this file to `/Users/tanishaojha/Desktop/KaamSaathi/login.md` (repo root, as requested) so the
plan lives with the code. Markdown is exempt from the comment-header rule.

---

## Step 2: backend — config and errors

### `backend/app/config.py` — new `# --- accounts ---` section

Every value below is new and **not in the spec** (per `AGENTS.md:78`), except
`SUPPORTED_LANGUAGES`, which codifies the spec:61 language-tag list for the first time.

```python
USERS_DB_PATH = str(Path(__file__).resolve().parent.parent.parent / "data" / "users.db")
EMAIL_MAX_CHARS = 254                  # RFC 5321 practical maximum
EMAIL_PATTERN = r"^[^@\s]+@[^@\s.]+\.[^@\s]{2,}$"
PASSWORD_MIN_CHARS = 8
PASSWORD_MAX_CHARS = 128               # bounds the PBKDF2 work an attacker can force
PBKDF2_ITERATIONS = 200_000
PBKDF2_SALT_BYTES = 16
SESSION_TOKEN_BYTES = 32               # 256 bits of secrets.token_urlsafe entropy
SESSION_TTL_DAYS = 30
NAME_MAX_CHARS = 60
AGE_MIN = 16
AGE_MAX = 80
OTHER_LANGUAGES_MAX = 5
SUPPORTED_LANGUAGES = ["hi", "hi-Latn", "en", "bn", "ta", "te", "mr", "kn", "ml", "gu", "pa", "or", "other"]
DEMO_TECHNICIAN_EMAIL = "demo@kaamsaathi.in"   # seeded at startup so H.3 item 1 still works
DEMO_TECHNICIAN_PASSWORD = "demo1234"
```

No new secret is needed: session tokens are opaque random strings looked up in the DB, not signed
JWTs, so there is no `JWT_SECRET` and `.env.example` is untouched.

### `backend/app/core/errors.py` — append to `ERROR_CATALOGUE`

```python
"INVALID_EMAIL": (400, False),
"WEAK_PASSWORD": (400, False),
"EMAIL_TAKEN": (409, False),
"INVALID_CREDENTIALS": (401, False),
"UNAUTHORIZED": (401, False),
"INVALID_PROFILE": (400, False),
"USER_WRITE_FAILED": (500, True),
```

401 and 409 are new status classes for this codebase. `INVALID_CREDENTIALS` is returned for both
an unknown email and a wrong password, so login does not enumerate accounts. (Signup's
`EMAIL_TAKEN` does enumerate — unavoidable for a usable signup form; noted, not fixed.)

### `backend/app/locales/en.json` — one `error.<CODE>` key per code above

Required in the same change or `tests/test_locales.py` fails — it regex-scans for
`AppError("CODE", <status>, "error.X")`. Match the existing flat dotted style.

---

## Step 3: backend — storage and auth core

### `backend/app/core/passwords.py` (new, ~40 lines)

Stdlib only — no new dependency. `hash_password(plain) -> str` and
`verify_password(plain, stored) -> bool` over `hashlib.pbkdf2_hmac("sha256", ...)` with
`PBKDF2_ITERATIONS`/`PBKDF2_SALT_BYTES`. Store as
`pbkdf2_sha256$<iterations>$<salt_hex>$<hash_hex>` so iterations can rise later without
invalidating old hashes. Compare with `hmac.compare_digest`.

### `backend/app/core/user_store.py` (new, ~160 lines)

The persistence layer, `sqlite3` from the stdlib. Mirror `chroma_store.py`'s shape: a
`@lru_cache(maxsize=1)` `_connect()` returning a `sqlite3.Connection` opened on
`config.USERS_DB_PATH` with `check_same_thread=False`, `row_factory = sqlite3.Row`, and a
`threading.Lock` guarding writes (uvicorn serves requests on a thread pool). `init_db()` runs
`CREATE TABLE IF NOT EXISTS`:

```sql
CREATE TABLE IF NOT EXISTS technicians (
  id TEXT PRIMARY KEY,                 -- uuid4
  email TEXT NOT NULL UNIQUE,          -- lowercased, trimmed
  password_hash TEXT NOT NULL,
  name TEXT, age INTEGER,
  preferred_language TEXT,
  other_languages TEXT,                -- JSON array of language tags
  onboarded_at TEXT,                   -- ISO 8601; NULL until onboarding is submitted
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,         -- sha256 of the token; the raw token is never stored
  technician_id TEXT NOT NULL REFERENCES technicians(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL, expires_at TEXT NOT NULL
);
```

Storing only the token *hash* means a leaked `users.db` cannot be replayed as a live session.

Functions, each one job: `init_db`, `create_technician`, `find_by_email`, `get_by_id`,
`update_profile`, `insert_session`, `find_session`, `delete_session`, `purge_expired_sessions`.
Wrap `sqlite3.Error` in `AppError("USER_WRITE_FAILED", 500, ...)`; let the `UNIQUE` violation on
`email` surface as `EMAIL_TAKEN` from the route. Rows convert to the `Technician` schema model —
no loose dicts escape this module.

Add `data/users.db*` to `.gitignore` (the glob covers `-wal`/`-shm`). **Do not** touch the
`data/chroma_db` exclusion — `AGENTS.md:104` requires it stay committed. `data/` is already
bind-mounted in `docker-compose.yml:14`, so the DB survives container restarts.

### `backend/app/core/auth.py` (new, ~110 lines)

Pure session logic plus the one FastAPI dependency, kept together because authentication is a
single job: `create_session(technician_id) -> tuple[str, str]` (raw token + ISO expiry, via
`secrets.token_urlsafe`), `resolve_token(token) -> Technician | None` (hash, look up, reject
expired), `revoke_session(token)`, and
`require_technician(authorization: str | None = Header(None)) -> Technician`, which parses the
`Bearer <token>` header and raises `AppError("UNAUTHORIZED", 401, "error.UNAUTHORIZED")`.

### `backend/app/schemas.py` — new models

Follow the file's conventions: `from __future__ import annotations` is already there, `X | None`
optionals, `Literal` not `enum`, a docstring on every class.

- `LangTag = Literal["hi", "hi-Latn", "en", "bn", "ta", "te", "mr", "kn", "ml", "gu", "pa", "or", "other"]`
  — finally codifies spec:1801.
- `SignupRequest` / `LoginRequest`: `email: str`, `password: str`
- `ProfileUpdateRequest`: `name: str`, `age: int`, `preferred_language: LangTag`,
  `other_languages: list[LangTag]`
- `Technician`: `id`, `email`, `name`, `age`, `preferred_language`, `other_languages`,
  `onboarded: bool` — the client-safe shape, **never** carrying `password_hash`
- `AuthResponse`: `token`, `expires_at`, `technician: Technician`, `demo_mode: bool`
  (spec:1577 requires `demo_mode` on every JSON response)
- `LogoutResponse`: `ok: bool`, `demo_mode: bool`
- Extend `ChatRequest` with `preferred_language: LangTag | None = None`

---

## Step 4: backend — routes

### `backend/app/routes/auth.py` (new, ~120 lines)

Thin per `AGENTS.md:57` — validate, call core, return. JSON bodies (not multipart), following
`check_manual.py` as the template since it is the existing JSON endpoint.

| Endpoint | Auth | Behaviour |
|---|---|---|
| `POST /auth/signup` | none | Normalise + validate email (`EMAIL_PATTERN`, `EMAIL_MAX_CHARS`) and password length; hash; insert; mint session. Returns `AuthResponse` with `onboarded: false`. Duplicate email → `EMAIL_TAKEN`. |
| `POST /auth/login` | none | Look up by normalised email, `verify_password`, mint session. Either failure → `INVALID_CREDENTIALS`. |
| `POST /auth/logout` | Bearer | `revoke_session`. Idempotent: an unknown or expired token still returns 200, so a stale client can always reach a clean logged-out state. |
| `GET /auth/me` | Bearer | Returns the `Technician`. |
| `PUT /auth/me` | Bearer | Validates `ProfileUpdateRequest` against `NAME_MAX_CHARS`, `AGE_MIN`/`AGE_MAX`, `SUPPORTED_LANGUAGES`, `OTHER_LANGUAGES_MAX`; rejects `preferred_language` appearing in `other_languages`; sets `onboarded_at` on first save. Bad input → `INVALID_PROFILE`. |

Validation helpers stay private (`_validate_email`, `_validate_password`, `_validate_profile`),
matching `chat.py`'s `_validate_*` pattern. Keep every function under 40 lines.

### `backend/app/routes/chat.py` — gate the turn

Add `technician: Technician = Depends(require_technician)` to the `chat()` signature and pass
`preferred_language=technician.preferred_language` into the `ChatRequest` construction. Nothing
else in the route changes. `/ingest` and `/check-manual` stay **open** — spec:1153 and spec:1284
state outright that anyone may use them, and that is a design value, not an oversight.

### `backend/app/main.py`

- `from app.routes.auth import router as auth_router` + `app.include_router(auth_router)`.
- New `@app.on_event("startup")` hooks: `user_store.init_db()` and `seed_demo_technician()` —
  the latter creates `DEMO_TECHNICIAN_EMAIL` (already onboarded: name "Demo Technician",
  `preferred_language: "hi-Latn"`) when it is absent, then logs the credentials in the startup
  banner next to the MODE/WEB lines.
- CORS needs no change: we use an `Authorization` header, not cookies, so the existing
  `allow_origins=["*"]` (which is incompatible with `allow_credentials=True`) still works.

### `backend/app/pipeline/draft.py` + `orchestrator.py` — the language hint

`draft_steps(question, history, sources)` gains a 4th parameter
`preferred_language: str | None = None`. In `_build_user_prompt`, append one line **only when the
hint is set**:

```
Technician's preferred language (use ONLY if the latest message's language is unclear): hi-Latn
```

`prompts/draft.txt` is **not** changed — its line 5 rule ("reply in the same language and script
as the technician's LATEST message") must keep winning. `orchestrator.py:106` becomes
`draft.draft_steps(transcript, request.history, sources, request.preferred_language)`; nothing
else in the orchestrator moves, since it already receives the whole `request`.

TTS needs no change — `lib/tts.ts` picks its voice from the `language` the LLM returns.

---

## Step 5: backend tests

### `backend/tests/conftest.py` — three changes that keep 63 existing `/chat` calls working

1. New autouse `tmp_users` fixture mirroring `tmp_chroma` (conftest.py:107): point
   `config.USERS_DB_PATH` at `tmp_path`, clear `user_store._connect`'s `lru_cache`, run
   `init_db()`. Every test then gets a throwaway user DB.
2. **Change the `client` fixture** (conftest.py:234) to sign up a test technician, then set
   `client.headers["Authorization"] = f"Bearer {token}"`. This is the key move: all ten
   `test_chat_*.py` / `test_demo_mode.py` files (63 `/chat` calls) keep passing **untouched**.
3. New `anon_client` fixture returning a bare `TestClient(app)` for the 401 and signup/login tests.

### `backend/tests/test_auth.py` (new)

Signup happy path returns a token and `onboarded: false`; duplicate email → `EMAIL_TAKEN`; bad
email → `INVALID_EMAIL`; short password → `WEAK_PASSWORD`; login with the right and wrong
password; unknown email and wrong password give the *same* code; `GET /auth/me` with no, malformed
and expired tokens → `UNAUTHORIZED`; logout revokes (a second `/auth/me` with the same token
fails) and is idempotent; `PUT /auth/me` happy path sets `onboarded: true`; age out of range,
unsupported language tag, overlapping `preferred_language`, and too many `other_languages` →
`INVALID_PROFILE`; the password hash never appears in any response body.

### `backend/tests/test_chat_auth.py` (new)

`anon_client.post("/chat", ...)` → 401 `UNAUTHORIZED` with the A.5 error shape; the authenticated
`client` still streams; a technician with `preferred_language` set gets the hint line in the draft
prompt (assert via `fake_draft.calls`), and a technician without one gets no such line.

Run with `make test` (or `docker compose run --rm backend pytest backend/tests`) and report real
output. Frontend stays manually checked, per spec:1972.

---

## Step 6: frontend — lib layer

### `frontend/lib/config.ts` — mirror the new constants

`EMAIL_PATTERN`, `PASSWORD_MIN_CHARS`, `NAME_MAX_CHARS`, `AGE_MIN`, `AGE_MAX`,
`SUPPORTED_LANGUAGES`, `OTHER_LANGUAGES_MAX`, `AUTH_TOKEN_KEY = "ks_auth_token"`,
`AUTH_PROFILE_KEY = "ks_auth_profile"`, `AUTH_CLIENT_TIMEOUT_S`. Keep the file's existing
"keep in sync by hand" convention.

### `frontend/lib/auth.ts` (new)

Auth-token store. Use **`localStorage`**, not `sessionStorage` — a login should survive closing a
tab, and `lib/tts.ts` already sets the `localStorage` precedent for durable preferences. Exports
`getToken`, `getProfile`, `saveAuth`, `saveProfile`, `clearAuth`, each `typeof window === "undefined"`
guarded exactly like `lib/session.ts`.

**Naming discipline:** `lib/session.ts` already owns the word "session" for the *conversation*.
This module never uses it. Note that `clearSession()` is wired to "+ New problem" — logout must
call *both* `clearAuth()` and `clearSession()`, but the two must not be merged.

### `frontend/lib/api.ts` — extend

Add `postSignup`, `postLogin`, `postLogout`, `getMe`, `putMe` (JSON, `AbortController` timeout, and
the existing `{error: {code, message, retryable}}` unwrapping). Add a private
`authHeaders()` helper and attach it to `postChat`'s fetch. Reuse the `IngestError` pattern for an
`AuthError` carrying `code`.

### `frontend/lib/types.ts` — mirror the new schemas

`LangTag`, `Technician`, `AuthResponse`, `SignupInput`, `LoginInput`, `ProfileUpdateInput`. The
file header already says it mirrors `schemas.py` by hand.

### `frontend/lib/useAuthGuard.ts` (new)

Client hook: `{ profile, ready }`. On mount, redirect to `/login` when there is no token, and to
`/onboarding` when `profile.onboarded === false`. **Must** use the `mounted` flag pattern from
`TtsToggle.tsx:16` before reading `localStorage`, or SSR hydration mismatches. Also exposes
`logout()` = `clearAuth()` + `clearSession()` + `router.replace("/login")`.

### `frontend/lib/useChatTurn.ts`

On an `UNAUTHORIZED` error event, call `clearAuth()` and redirect to `/login` — so an expired
token logs the technician out instead of showing a dead toast.

---

## Step 7: frontend — pages and components

Four new pages, all `"use client"`. Use `app/upload/page.tsx` as the structural template: local
`useState` per field, no form library, one derived `valid` boolean, a
`type Status = "idle" | "submitting" | "error"` state machine, `<label>`-wraps-`<input>` fields with
text from `t()`, and sub-components in the same file to respect the 40-line component limit.

| Path | Contents |
|---|---|
| `app/signup/page.tsx` | Email, password (with show/hide), confirm. On success saves the token and routes to `/onboarding`. Link to `/login`. |
| `app/login/page.tsx` | Email, password, submit. Plus a **"Use demo account"** button that fills both fields from the seeded credentials — this is what keeps H.3 item 1 quick. Routes to `/` (or `/onboarding` if `onboarded` is false). Link to `/signup`. |
| `app/onboarding/page.tsx` | Name, age, preferred language (single select), other languages (multi-select checkboxes, max `OTHER_LANGUAGES_MAX`, excluding the preferred one). `PUT /auth/me`, then route to `/`. Not skippable — the guard sends an un-onboarded technician straight back. |
| `app/profile/page.tsx` | Read-only summary of all four fields plus the email, an "Edit" route back to `/onboarding` prefilled, and the logout button. |

New components:

- `components/AuthField.tsx` — labelled text/password/number input with an inline field error.
  The app has no field-level error display today (errors are page-level toasts only), so this is
  the one genuinely new primitive.
- `components/LanguageSelect.tsx` — single `<select>` over `SUPPORTED_LANGUAGES`. The spec's
  `CompanySelect.tsx` was never built, so there is no dropdown to copy; this becomes the first.
- `components/LanguagePicker.tsx` — the checkbox group for `other_languages`.
- `components/LogoutButton.tsx` — pill button in the `.new-problem-button` style, calls
  `logout()` from `useAuthGuard`.

`ErrorToast.tsx` is reused as-is for submit failures.

### `frontend/app/page.tsx` (chat)

Call `useAuthGuard()`; render nothing until `ready` (avoids a flash of chat before redirect). Add a
profile link showing the technician's first name into the existing `.chat-topbar__right` (page.tsx:62),
beside `DemoBadge` and `TtsToggle`. Keep `ChatPageInner` under 40 lines by extracting the topbar.

### `frontend/locales/en.json` — all new strings

No inline user-facing text (`AGENTS.md:84`). Namespaces following the existing
`<screen>.<element>.<variant>` convention: `auth.login.*`, `auth.signup.*`, `auth.field.*`,
`auth.logout.*`, `onboarding.*`, `profile.*`, `lang.<tag>` (13 English language names for the
pickers), and `error.<CODE>` for each of the seven new codes.

### `frontend/app/globals.css`

Append one `/* Accounts: signup, login, onboarding, profile ---- */` section, following the
existing sectioning. Reuse the `.upload-page` container (480px, centred) and the
`.upload-form__*` field and submit styles — they already give 48px tap targets. New classes needed
only for the field-level error text, the checkbox group, and the profile summary rows. Existing
design tokens only; no new colours.

---

## Step 8: docs and scripts

- **`README.md`**: change "Three routes" (README.md:32) to list the auth paths; add an
  **Accounts** section with the seeded demo credentials; update the curl examples to log in and
  pass `-H "Authorization: Bearer $TOKEN"`; record the spec deviation under the existing
  "Known limitations" section, which already documents three others.
- **`scripts/smoke_test.sh`**: `curl` `/auth/login` for the demo account first, extract the token,
  pass it to the `/chat` call. Without this the script breaks.
- **`.gitignore`**: add `data/users.db*`. Leave `data/chroma_db` committed.
- **`AGENTS.md:9`** points at `docs/kaamsaathi-mvp-spec.md`, which does not exist — the spec is at
  the repo root. One-line fix, worth taking while we are here.

---

## Verification

**Backend, automated:**
```
make test          # or: docker compose run --rm backend pytest backend/tests
```
All existing tests must still pass unchanged (the pre-authenticated `client` fixture is what makes
that true), plus the new `test_auth.py` and `test_chat_auth.py`. `test_locales.py` is the guard
that every new error code has its `en.json` key.

**Backend, by hand** against `make dev` or `docker compose up --build`:
```
curl -s localhost:8000/chat -F session_id=$(uuidgen) -F text=hello          # expect 401 UNAUTHORIZED
curl -s localhost:8000/auth/signup -H 'Content-Type: application/json' \
  -d '{"email":"a@b.co","password":"password1"}'                           # expect token, onboarded:false
TOKEN=...                                                                   # from the response
curl -s localhost:8000/auth/me -H "Authorization: Bearer $TOKEN"
curl -s -X PUT localhost:8000/auth/me -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Ramesh","age":31,"preferred_language":"hi-Latn","other_languages":["en","hi"]}'
curl -s localhost:8000/chat -H "Authorization: Bearer $TOKEN" \
  -F session_id=$(uuidgen) -F text='E4 error aa raha hai'                   # expect the SSE stream
curl -s -X POST localhost:8000/auth/logout -H "Authorization: Bearer $TOKEN"
curl -s localhost:8000/auth/me -H "Authorization: Bearer $TOKEN"            # expect 401
bash scripts/smoke_test.sh                                                  # must pass end to end
```

**Frontend, by hand** (spec:1972 — the frontend is not unit-tested in the MVP). Add these to the
H.3 checklist in the spec:
1. Fresh `docker compose up --build` with no `.env` → `/` redirects to `/login`; "Use demo account"
   then logs in and all demo chips replay. **This is the H.3 item 1 regression check.**
2. Sign up a new account → lands on `/onboarding`, cannot reach `/` until it is submitted.
3. Submit onboarding → lands on chat; `/profile` shows name, age, both language fields, email.
4. Reload the page → still logged in (`localStorage`). Open a second tab → still logged in.
5. Logout → redirected to `/login`; the back button does not reveal the chat.
6. Ask a question in ambiguous Hinglish with `preferred_language: hi-Latn` → reply comes back in
   Hinglish. Then send a clearly Tamil message → reply switches to Tamil, proving the hint did not
   override spec:814's mid-session switching.
7. `/upload` still works with no account at all (spec:1153).
8. `npm run typecheck` in `frontend/` is clean.

---

## As built: differences from the plan above

The plan held, with these adjustments made while implementing:

- **Extra frontend modules, to respect the 40-line component limit.** The plan put the login,
  signup and onboarding forms in their page files; each came out at 50–60 lines. Shared pieces were
  extracted instead: `lib/useAuthForm.ts` (submit/in-flight/error state for all three forms),
  `components/AuthSubmit.tsx` (submit button + error panel), `components/OnboardingForm.tsx` and
  `lib/useOnboardingFields.ts` (the four answers and their prefill), and
  `components/ChatTopBar.tsx`. The chat page's `ChatPageInner` was already 64 lines before this
  work; extracting the top bar brought it to 63 rather than under 40 — reducing it further would
  mean refactoring pre-existing chat code beyond this feature's scope.
- **`user_store.find_password_hash`** replaced the planned `find_by_email`. It returns only
  `(id, password_hash)` and is the single place a stored hash is read, which keeps hashes from
  flowing anywhere near a response.
- **`email_exists`** was added for the startup seeding check.
- **No `ui_locale` field**, as decided: preferred language is an answer-language hint only, and
  the UI stays English. The spec's `locale` request-field plumbing remains unbuilt.
- **An unsupported language tag returns 422, not `INVALID_PROFILE`** — Pydantic rejects it against
  `LangTag` before the route's own validation runs. Valid tags are the only ones the UI offers.
- **`AGENTS.md`'s spec path was corrected** from `docs/kaamsaathi-mvp-spec.md` to the repo root.

### Verification actually run

- `pytest backend/tests` — **169 passed** (136 pre-existing, unchanged, plus 33 new in
  `test_auth.py` and `test_chat_auth.py`). The pre-authenticated `client` fixture meant none of the
  ten existing chat test files needed an edit.
- `npm run typecheck` and `npm run build` — both clean; all six routes prerender.
- `scripts/smoke_test.sh` — passes, including from a deleted `data/users.db`, which exercises the
  demo-account seeding path.
- Live `curl` against a running server: signup (201, email lowercased), duplicate →
  `EMAIL_TAKEN`, bad email → `INVALID_EMAIL`, short password → `WEAK_PASSWORD`, wrong password and
  unknown email → byte-identical `INVALID_CREDENTIALS`, onboarding saves and trims, the three
  invalid profiles → `INVALID_PROFILE`, `/chat` streams with a token and 401s without one, logout
  revokes and is idempotent, and `/upload` + `/check-manual` stay open.
- All six pages serve 200 from `next dev`, with no console or server errors.

**Not verified:** the interactive browser flow (redirects, the language pickers, logout round trip)
— the Chrome extension was not connected in this session, so the frontend items in the checklist
above still need a manual pass, as does anything on a real phone.
