# AGENTS.md: how to work in the KaamSaathi repo

Rules for any coding agent (Claude Code, Cursor, Codex, Copilot) working here. Read this whole file before writing code. If a rule here and the spec disagree, the spec wins; say so in your reply.

## 1. What this is

KaamSaathi is a voice-first copilot for Indian AC repair technicians: one cited step from the manual per turn, or an honest refusal. Solo hackathon build, about 4 hours.

- **Spec is the source of truth:** `kaamsaathi-mvp-spec.md` (repo root). Check the use case (UC-xx) and appendix before you build something. Do not invent endpoints, fields, files or constants that the spec does not list.
- **Stack:** FastAPI + Pydantic v2 (Python 3.11) in `backend/`; Next.js + React + TypeScript (Node 20) in `frontend/`; Chroma + `multilingual-e5-small` for retrieval; Groq for STT and LLMs; Tavily for web search.
- **File tree:** follow Part 1 of the spec exactly. Put code in the file the tree names. Ask before adding a new top-level folder.

## 2. Comments (required on every file you write)

**File header.** The first lines of every file are a 1-2 line comment that says what the file is and what it does.

```python
# Query rewrite step: turns the technician's message into English search keywords.
# Calls the small Groq model in JSON mode and falls back to the raw text on failure.
```

```ts
// Session store: keeps session_id and turns in sessionStorage.
// Trims history to HISTORY_MAX_TURNS / HISTORY_MAX_CHARS before each /chat call.
```

**Function summary.** Every function, method and React component gets a 1-2 line summary of what it does (not how). Python: a one or two line docstring as the first line of the body. TypeScript: a `/** ... */` comment directly above it.

```python
def rewrite_query(text: str, history: list[HistoryTurn], entities: Entities) -> RewriteResult:
    """Rewrite the technician's message into 1-25 English keywords for retrieval.
    Returns the original text as keywords if the LLM fails or times out."""
```

```ts
/** Send one chat turn and yield SSE events as they arrive. Aborts after CLIENT_CHAT_TIMEOUT. */
export async function* postChat(input: ChatRequest): AsyncGenerator<ChatEvent> {
```

- Keep both to 1-2 lines. No essays, no change logs, no commented-out code.
- Inside a function, comment only the *why* of something non-obvious (a threshold, a workaround). Do not narrate what the code plainly does.
- Files that cannot hold comments are exempt: `*.json` (locales, `demo_cache.json`, `package.json`, `tsconfig.json`), lockfiles, PDFs, generated files.
- When you change a file or function, update its header or summary if it is no longer true.

## 3. Size limits

- **Functions: at most 40 lines** (signature to last line, including the docstring). Aim for under 25. If a function grows past 40, split it into named helpers in the same file.
- **Files: aim for under 300 lines.** If a file gets bigger, the module is doing too much; split it along the lines the spec already uses (for example a helper module in `core/`).
- **Nesting: at most 3 levels** of `if`/`for`/`try`. Use early returns and guard clauses instead of deep nesting.
- **Parameters: at most 5.** Past that, pass a Pydantic model or a dataclass.
- React components follow the same 40-line rule for the component function; move logic into `lib/` or small hooks.

## 4. Clean, modular code

Readability for a human comes first. If a reader would have to stop and think, rewrite it.

- **Names say what things are.** `best_similarity`, not `bs`; `is_safety_topic()`, not `check()`. Functions are verbs, values are nouns, booleans read as yes/no (`is_`, `has_`, `should_`).
- **One job per function, one topic per file.** Each pipeline step (`stt`, `extract`, `rewrite`, `retrieve`, `web`, `draft`, `verify`, `safety`) is its own module with one main function. `orchestrator.py` only calls steps in order; it does not do their work.
- **Routes stay thin.** `routes/*.py` validates input, calls one pipeline or ingest function and returns the result. No business logic in routes.
- **Typed data between steps.** Pass the Pydantic models from `schemas.py` (Appendix C), not loose dicts. Mirror request, event and response shapes in `frontend/lib/types.ts`. Full type hints in Python; no `any` in TypeScript.
- **No duplication.** If you write the same logic twice, move it to `core/` (backend) or `lib/` (frontend). Use the existing helpers: `text_norm.normalise`, `messages.t`, `groq_client`, `chroma_store`, `sse.format_event`.
- **Simple over clever.** No one-liner tricks, nested comprehensions, or metaprogramming. Plain loops are fine.
- **Errors.** Raise `AppError(code, http_status, message_key)` with a code from the A.8 catalogue. Never swallow an exception silently; the only allowed "return empty on failure" cases are the ones the spec names (for example `web_search` returns `[]`).
- Remove unused imports, variables and dead code before you finish.

## 5. SOLID, where it helps

Apply these as far as they keep the code simpler, not further. No class hierarchies or abstract base classes "for the future".

- **Single responsibility:** see section 4. This is the rule that matters most.
- **Open/closed:** add a language by adding locale files; add a company by adding a slug. Code should not need edits for either.
- **Dependency inversion:** external services (Groq, Tavily, Chroma, the embedder) are reached only through their wrapper in `core/`, and passed in or looked up in one place, so tests can swap in `fake_groq` / `fake_tavily`. Pipeline code never imports the `groq` or `tavily` SDK directly.
- Prefer plain functions and small modules. Use a class only when it holds state (for example the embedder singleton).

## 6. Config values: never hardcode

- Every Part 0 constant (thresholds, limits, timeouts, model names, paths) lives in `backend/app/config.py`, and the ones the frontend needs are mirrored in `frontend/lib/config.ts`. Import them by their spec name (`TOP_K`, `MIN_CHUNK_SIM`, `TURN_DEADLINE`...).
- No magic numbers or strings in other files. If you need a new value, add it to the config file with a one-line comment and tell the user it is not in the spec.
- Secrets come only from env (`.env`, see `.env.example`). Never commit keys, never log them, never bake them into a Docker image.
- `DEMO_MODE` and `WEB_ENABLED` are computed once in `config.py`. Read the flags; do not re-check env vars elsewhere.

## 7. Fixed text: locale files and t()

- **No hardcoded user-facing strings.** UI labels, button text, errors, banners, the refusal and toasts all live in `frontend/locales/en.json` or `backend/app/locales/en.json`.
- Frontend: `t(key, vars?)` from `frontend/lib/i18n.ts`. Backend: `messages.t(key, locale, **vars)` from `core/messages.py`.
- Keys are dotted names (`chat.mic.recording`); error keys are `error.<CODE>` matching A.8. Placeholders use `{name}`.
- When you add a key in code, add it to `en.json` in the same change. `test_locales.py` fails otherwise.
- The step text the LLM writes is not fixed text; it follows the technician's language. The refusal is never LLM-generated.
- Log messages and code comments are English and do not go through `t()`.

## 8. Tests

- Backend tests live in `backend/tests/` and follow Appendix F. Use the `conftest.py` fixtures (`tmp_chroma`, `fake_groq`, `fake_tavily`, `client`, `read_sse`...).
- Tests need **no API keys and no network**. Never call real Groq or Tavily from a test.
- When you add or change backend behaviour, add or update the matching test file in the same change. Test names say the behaviour: `test_e_space_4_gives_E4`.
- Run tests before saying you are done: `make test`, or `docker compose run --rm backend pytest backend/tests`. Report failures honestly with the output. Never skip, delete or weaken a test to make it pass.
- The frontend is not unit-tested in the MVP; check it by hand with the Appendix H.3 list.

## 9. Docker and running

- Docker is the main path: `docker compose up --build`, then open `http://localhost:3000`. `make setup` and `make dev` are the no-Docker fallback. Keep both working.
- If you add a Python or npm dependency, add it to `backend/requirements.txt` or `frontend/package.json` and make sure the Dockerfile still builds. Ask before adding a new dependency the spec does not list.
- The app must start and work with no keys at all (DEMO_MODE). Do not break that.
- `data/chroma_db/` is committed on purpose. Do not add it to `.gitignore`.

## 10. How to work

- Build in the order of spec Part 4a. Make small, focused changes; one feature or fix at a time.
- Before writing a new helper, check whether `core/` or `lib/` already has it.
- If the spec is unclear or two rules conflict, ask instead of guessing. If you must guess to keep moving, say what you assumed.
- When you finish a task, say which files changed, what you tested and anything you skipped.
