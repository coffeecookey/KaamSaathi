# KaamSaathi - RAG based saathi, easy troubleshooting for technicians

[![RAG](https://img.shields.io/badge/RAG-Chroma%20%2B%20e5--small-5A4FCF?style=flat-square)](#retrieval-augmented-and-verified)
[![tests](https://img.shields.io/badge/tests-169%20passing-brightgreen?style=flat-square&logo=pytest&logoColor=white)](#development)
[![no keys needed](https://img.shields.io/badge/runs%20with-no%20API%20keys-success?style=flat-square)](#quick-start)
[![Docker](https://img.shields.io/badge/Docker-compose%20up-2496ED?style=flat-square&logo=docker&logoColor=white)](#quick-start)

![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-14-000000?style=flat-square&logo=nextdotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-5.5-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Chroma](https://img.shields.io/badge/Chroma-0.5.23-FFCA28?style=flat-square)
![e5-small](https://img.shields.io/badge/e5--small-384%20dim-FFD21E?style=flat-square&logo=huggingface&logoColor=black)
![Groq](https://img.shields.io/badge/Groq-STT%20%2B%20LLM-F55036?style=flat-square)

A voice-first repair copilot for Indian AC technicians. Speak or type the problem in Hindi,
Hinglish, Tamil or English, and get back exactly one repair step, retrieved from the manual and
quote-verified against it, or an honest refusal. Never a guess.

Full behaviour spec: [`kaamsaathi-mvp-spec.md`](kaamsaathi-mvp-spec.md).
Accounts design notes: [`login.md`](login.md).

```
docker compose up --build        # then open http://localhost:3000
```

## Overview

A technician on a service call has a phone, one free hand, and a unit showing `E4`. The manual is a
400-page PDF they will never scroll. KaamSaathi turns that PDF into a conversation.

The product rule is grounding over fluency. Every step shown to a technician carries a quote, and
that quote is checked in code against the source text it claims to come from. A step whose quote
cannot be found is dropped before it is ever streamed, even if the language model was confident.
When nothing survives that check, the app refuses and says so. The refusal text is a fixed string
from a locale file, never model output, so it cannot hallucinate.

### Retrieval augmented, and verified

Answers are produced by a retrieval-augmented generation pipeline over the company's own manuals.
All three RAG stages are explicit modules:

- **Retrieve.** At upload time (`app/ingest/`) a PDF becomes 900-character chunks with 150
  characters of overlap, each tagged with its model numbers, error codes, section title and page,
  embedded with `multilingual-e5-small` and upserted into a Chroma collection for that company. At
  query time (`pipeline/retrieve.py`) the turn is embedded and matched against that collection:
  top 5, anything below 0.70 cosine similarity discarded.
- **Augment.** `pipeline/draft.py` labels the surviving chunks `M1` to `M5` (and any web results
  `W1` to `W3`) and injects their full text into the prompt under a `Sources:` block.
- **Generate.** `prompts/draft.txt` instructs the model to answer "using ONLY the numbered sources
  given to you below. Do not use outside knowledge, even if you know the answer."

Three things make this stricter than a standard RAG setup:

- **Grounding is verified after generation, not assumed.** Most pipelines stop at generation and
  trust the model stayed faithful to its context. Here every step must carry a 20 to 250 character
  quote copied verbatim from its cited source plus a `source_id`. `pipeline/verify.py` then
  re-checks that quote against the real chunk text with `rapidfuzz.partial_ratio >= 90`. A step
  that fails is discarded, which is why the model drafts up to three candidates as backups. If all
  of them fail, the technician gets the refusal rather than an unsourced answer.
- **Retrieval is hybrid, not purely semantic.** Vector search is combined with Chroma metadata
  pre-filtering on the model number and error code pulled out by regex, narrowing from
  `model+code` to `code` to `model` to unfiltered. Embeddings alone are weak at telling `E4` from
  `E1`, so the extracted code does that part.
- **A second corpus backs up the first.** When the best manual chunk is below 0.80 similarity,
  Tavily retrieves up to 3 web results that enter the same labelled-source and verification
  pipeline, flagged in the UI as not from the official manual.

Queries are embedded with the `query: ` prefix and chunks with `passage: `, as e5 requires; the
two are not interchangeable.

Two further decisions shape the rest of the system:

- **One step per turn.** A technician with greasy hands cannot follow a numbered list of nine, so
  of the candidates that survive verification only the first reaches the screen.
- **It runs with no API keys.** With `GROQ_API_KEY` unset the app boots into DEMO MODE and replays
  recorded answers for the scripted demo questions, so a fresh clone is immediately demonstrable.
  That path bypasses retrieval entirely (`core/demo_mode.py` fuzzy-matches the question against
  the recorded set), which is the one place an answer does not come from the RAG pipeline.

Language is handled in two separate layers. Fixed text (labels, errors, banners, the refusal) is
English and lives in locale files. The answer language follows whatever the technician's most
recent message was written in, including script, so switching from Hinglish to Tamil mid-session
switches the replies from that turn onward.

**Stack.** FastAPI and Pydantic v2 on Python 3.11. Next.js 14 (App Router), React 18 and
TypeScript on Node 20. Chroma as the vector store with `intfloat/multilingual-e5-small` (384-dim)
for embeddings. Groq for speech-to-text and both language model calls. Tavily for the web
fallback corpus. PyMuPDF for PDF parsing and rapidfuzz for quote verification. There is no RAG
framework in between: retrieval is roughly 110 lines in `pipeline/retrieve.py`, talking to the
Chroma and embedding wrappers in `app/core/` directly.

## Architecture

```
                 ┌──────────────────────────────────────────┐
                 │  Browser: Next.js 14, App Router         │
                 ├──────────────────────────────────────────┤
                 │  /login   /signup   /onboarding          │
                 │  /profile                                │
                 │  /         chat screen: mic, SSE, TTS    │
                 │  /upload   manual upload (no login)      │
                 └─────────────────────┬────────────────────┘
                                       │
                    multipart POST + Authorization: Bearer
                                       │
                 ┌─────────────────────v────────────────────┐
                 │  FastAPI on :8000                        │
                 ├──────────────────────────────────────────┤
                 │  /auth/*          accounts, sessions     │
                 │  /chat            SSE event stream       │
                 │  /ingest          PDF to vector index    │
                 │  /check-manual    audit a claim          │
                 └─────────────────────┬────────────────────┘
                                       │
             ┌─────────────────────────┼───────────────────────────┐
             │                         │                           │
  ┌──────────v─────────┐   ┌───────────v──────────┐   ┌────────────v───────────┐
  │  data/users.db     │   │  data/chroma_db      │   │  External services     │
  ├────────────────────┤   ├──────────────────────┤   ├────────────────────────┤
  │  SQLite            │   │  Chroma, committed   │   │                        │
  │                    │   │                      │   │  Groq    whisper-v3    │
  │  technicians       │   │  one collection      │   │          rewrite LLM   │
  │  sessions          │   │  per company slug    │   │          draft LLM     │
  │                    │   │  e5-small, 384-dim   │   │  Tavily  web search    │
  └────────────────────┘   └──────────────────────┘   └────────────────────────┘
```

### The RAG pipeline, one chat turn

Steps 4 and 5 retrieve, step 6 augments and generates, step 7 verifies the result is grounded.
`pipeline/orchestrator.py` runs these in order and yields SSE events as it goes. Everything
external is reached through a wrapper in `core/`, so tests swap in fakes and never touch the
network. A single `TURN_DEADLINE` stopwatch covers the whole turn, because the per-call timeouts
would otherwise add up past a minute.

```
  audio or text in
        │
   [1]  stt         Whisper large-v3; detects silence and hallucinated output   (voice only)
   [2]  extract     loose regex for model number and error code: "E 4", "e-4", "ई 4"
   [3]  rewrite     the message becomes English search keywords (small LLM, JSON mode)
   [4]  retrieve    Chroma top-5, metadata-filtered first, unfiltered if that returns nothing
   [5]  web         Tavily, up to 3 results, only when best similarity < 0.80
   [6]  draft       up to 3 candidate steps, each citing a quote from one labelled source
   [7]  verify      rapidfuzz partial_ratio >= 90 against the real source text, or drop the step
   [8]  safety      keyword scan adds the warning banner; restricts web steps on safety topics
   [9]  stream      meta, meta_update, step or followup or refusal or resolved, done
        │
        v
  one cited step, or an honest refusal
```

Retrieval thresholds and limits live in `backend/app/config.py` and are mirrored by hand in
`frontend/lib/config.ts`. The main ones: `TOP_K` 5, `MIN_CHUNK_SIM` 0.70, `WEAK_SIM_THRESHOLD`
0.80, `QUOTE_FUZZY_MIN_RATIO` 90, `MAX_DRAFT_CANDIDATES` 3, `MAX_STEPS_PER_TURN` 1,
`CHUNK_CHARS` 900 with `CHUNK_OVERLAP` 150, `HISTORY_MAX_TURNS` 6.

### State

The chat turn is stateless. The browser keeps the conversation (a `session_id` and its turns) in
`sessionStorage` and sends the last six turns with every request. Only identity is persisted
server-side: `data/users.db` holds technicians and their session tokens.

## Folder structure

```
kaamsaathi/
├── backend/
│   ├── app/
│   │   ├── main.py              FastAPI app, CORS, error handler, startup hooks
│   │   ├── config.py            every threshold, limit, model name and env flag
│   │   ├── schemas.py           all Pydantic models: requests, pipeline, SSE events
│   │   ├── routes/
│   │   │   ├── auth.py          signup, login, logout, profile read and write
│   │   │   ├── chat.py          POST /chat, validates then streams the orchestrator
│   │   │   ├── ingest.py        POST /ingest, validates the PDF upload
│   │   │   └── check_manual.py  POST /check-manual
│   │   ├── pipeline/            one module per turn step, see the diagram above
│   │   │   ├── orchestrator.py  runs steps 1 to 9 and yields SSE events
│   │   │   ├── stt.py           extract.py    rewrite.py   retrieve.py
│   │   │   ├── web.py           draft.py      verify.py    safety.py
│   │   ├── ingest/
│   │   │   ├── parser.py        PyMuPDF text extraction, scanned and corrupt detection
│   │   │   ├── chunker.py       900-char chunks, 150 overlap, never crossing a page
│   │   │   ├── metadata.py      model numbers, error codes and sections per chunk
│   │   │   └── indexer.py       hash, dedupe, embed, upsert, per-collection lock
│   │   ├── core/                every external service and shared helper
│   │   │   ├── auth.py          session tokens, the require_technician dependency
│   │   │   ├── user_store.py    SQLite accounts and sessions
│   │   │   ├── passwords.py     PBKDF2-SHA256 hashing, standard library only
│   │   │   ├── chroma_store.py  embeddings.py   groq_client.py   tavily_client.py
│   │   │   ├── demo_mode.py     sse.py          messages.py      errors.py
│   │   │   └── text_norm.py     NFKC, case, whitespace, Devanagari digits to ASCII
│   │   ├── locales/en.json      backend fixed text: errors, refusal, banners
│   │   └── prompts/             rewrite.txt and draft.txt system prompts
│   ├── tests/                   25 files, no API keys and no network required
│   │   ├── conftest.py          temp Chroma, temp users.db, fake Groq and Tavily
│   │   └── fixtures/            three generated PDFs: tiny, scanned, corrupt
│   └── requirements.txt
├── frontend/
│   ├── app/
│   │   ├── page.tsx             chat screen
│   │   ├── login/  signup/  onboarding/  profile/
│   │   ├── upload/              manual upload, open to anyone
│   │   └── globals.css          the whole design system, mobile-first, 48px targets
│   ├── components/              22 components, each under 40 lines
│   ├── lib/
│   │   ├── api.ts               chat, ingest and auth calls
│   │   ├── sse.ts               parses text/event-stream from a fetch body
│   │   ├── auth.ts              token and cached profile in localStorage
│   │   ├── session.ts           conversation session in sessionStorage
│   │   ├── useChatTurn.ts       folds SSE events into renderable state
│   │   ├── useAuthGuard.ts      route guard and logout
│   │   ├── recorder.ts          tts.ts        i18n.ts      config.ts      types.ts
│   └── locales/en.json          UI labels and client-only messages
├── data/
│   ├── chroma_db/               committed pre-built index for company_demo
│   ├── manuals/demo/            the sample manual the index was built from
│   ├── demo_cache.json          recorded answers for DEMO_MODE
│   ├── safety_keywords.json     English, Hinglish and Devanagari safety terms
│   └── users.db                 accounts, gitignored, created on first start
├── scripts/
│   ├── build_index.py           rebuilds data/chroma_db from the manuals
│   ├── build_demo_cache.py      re-records the scripted demo answers
│   ├── download_model.py        pre-downloads the e5 model
│   └── smoke_test.sh            curl checks against a running server
├── docker-compose.yml           the main way to run
├── Makefile                     the no-Docker path
└── kaamsaathi-mvp-spec.md       the source of truth
```

Two conventions worth knowing before editing. Every function and React component stays under 40
lines, so anything bigger has been split into named helpers in the same file (files aim for under
300, which `schemas.py` exceeds as the one shared type module). And no user-facing string is
written inline; it goes in a locale file under a dotted key, with
`backend/tests/test_locales.py` failing the build if a key used in code is missing from `en.json`.

## Features

The 19 use cases the spec defines, all implemented.

| ID | Feature | What it does |
|---|---|---|
| UC-01 | Ask by voice | Record up to 30 seconds and have Whisper large-v3 transcribe it as the turn's question. |
| UC-02 | Ask by typed text | Type the problem instead, for when voice fails or is not wanted. Capped at 500 characters. |
| UC-03 | Extract model and error code | Loose regex pulls the AC model and error code out of the question to build a metadata filter. Handles `E 4`, `e-4`, `E four` and `ई 4`. |
| UC-04 | Retrieve manual chunks | The question becomes English keywords, then Chroma returns the top 5 chunks, metadata-filtered first and unfiltered if that comes back empty. |
| UC-05 | Web search fallback | When the best chunk is below 0.80 similarity, Tavily adds up to 3 web results. |
| UC-06 | Draft and verify a cited step | The model drafts candidates in the technician's language using only retrieved text. Code then drops any step whose quote is not actually in its source. |
| UC-07 | Safety layer | Safety keywords attach a fixed warning banner. A web-sourced step on a safety topic is replaced with advice to verify against the manual or a supervisor. |
| UC-08 | Stream the step with its source | Verified steps arrive over SSE, each with a manual citation card (name, page, section, quote) or a flagged web source card. |
| UC-09 | Hear the step read aloud | Browser speech synthesis reads each step, picking a voice to match the reply language. |
| UC-10 | Report back and continue | The technician says what happened ("ho gaya", "abhi bhi E4 aa raha hai") and the agent uses the earlier steps to give the next one. |
| UC-11 | One follow-up question | If the model number or error code is missing, the agent asks exactly one question before giving steps, and never two in a row. |
| UC-12 | Honest refusal | When neither manual nor web yields a grounded, verified answer, the app says so instead of guessing. Fixed text, never generated. |
| UC-13 | Upload a manual PDF | Anyone can pick a text-based PDF and a company slug and send it to `/ingest`. No login. |
| UC-14 | Parse, chunk, tag and index | PyMuPDF extracts text per page. Chunks get model, error-code, section and page metadata, then are embedded and stored in the company's collection. |
| UC-15 | Audit a claim | `/check-manual` reports whether a given step or claim is supported by the manual, with the citation, so any answer can be independently checked. |
| UC-16 | Run with no Groq key | The app starts, `/chat` serves recorded answers for the scripted questions, and the UI shows a DEMO MODE badge. |
| UC-17 | Run with no Tavily key | The web fallback is skipped and the rest of the pipeline works unchanged. |
| UC-18 | Set up from a fresh clone | One `docker compose up --build`, or `make setup` and `make dev`, gives a working app with the committed index and no keys. |
| UC-19 | Rebuild index and demo cache | Scripts regenerate `data/chroma_db/` from the sample manuals and re-record `data/demo_cache.json`. |

### Accounts and onboarding

Technicians sign up with an email and password, then answer four onboarding questions: name, age,
the language they prefer answers in, and any other languages they read or write. A profile screen
shows all of it and holds the logout button.

The preferred language is passed to the drafting model as a **hint only**. The reply still follows
the language of the latest message, so a technician who normally writes Hinglish still gets Tamil
back the moment they type in Tamil.

Passwords are PBKDF2-SHA256 with 200,000 iterations. Session tokens are opaque random strings and
only their SHA-256 is stored, so a leaked database file cannot be replayed as a live session.
Tokens last 30 days. There is no signing secret to configure, and no new dependency was added for
any of it.

`POST /chat` and the chat screen require a signed-in technician. `/upload` and `/check-manual`
stay open, as the spec intends.

This is a deliberate extension past the spec, which describes a stateless backend with "exactly
three routes" and puts login out of MVP scope. [`login.md`](login.md) lists every deviation and
the reasoning.

## Quick start

### Docker, no keys needed

```
git clone https://github.com/coffeecookey/KaamSaathi.git kaamsaathi && cd kaamsaathi
docker compose up --build        # first build takes 5 to 10 minutes
```

Open http://localhost:3000. The repo ships the pre-built Chroma index and a recorded demo cache,
so the app works immediately with no API keys: it starts in DEMO MODE and replays real verified
answers for the demo questions shown as chips.

For live voice and model answers, copy `.env.example` to `.env`, add `GROQ_API_KEY` (and optionally
`TAVILY_API_KEY` for the web fallback), then rebuild.

### Without Docker

```
make setup     # venv, pip install, npm install, .env, downloads the e5 model
make dev       # uvicorn on :8000 and next dev on :3000
```

Needs Python 3.11+, Node 20+, and internet on the first `make setup` for the roughly 470 MB
embedding model.

## Accounts

The chat needs an account. A demo technician is seeded on every start, so a fresh clone needs no
signup:

```
email:    demo@kaamsaathi.in
password: demo1234
```

On the login page, use the "Use demo account" button to fill both fields.

These credentials are public and exist on every clone. They are fine locally, but if you deploy
this anywhere public, gate the seeding in `main.py:seed_demo_technician` behind `DEMO_MODE` first.

## API

Nine operations across eight paths, served by FastAPI on `http://localhost:8000`. Every JSON
response and every `meta` and `done` event carries a `demo_mode` boolean.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/auth/signup` | none | Create an account and sign in. Returns a token. |
| POST | `/auth/login` | none | Sign in. Returns a token. |
| POST | `/auth/logout` | Bearer | Revoke the session. Idempotent. |
| GET | `/auth/me` | Bearer | Read the profile. |
| PUT | `/auth/me` | Bearer | Save the onboarding answers. |
| POST | `/chat` | Bearer | One turn. Returns `text/event-stream`. |
| POST | `/ingest` | none | Upload and index a manual PDF. |
| POST | `/check-manual` | none | Check whether a claim is supported by the manual. |
| GET | `/health` | none | Liveness probe. |

```
TOKEN=$(curl -s -X POST localhost:8000/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"demo@kaamsaathi.in","password":"demo1234"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')

curl -N -X POST localhost:8000/chat -H "Authorization: Bearer $TOKEN" \
  -F text="E4 aa raha hai" -F session_id=$(uuidgen)

curl -X POST localhost:8000/ingest -F file=@manual.pdf -F company=demo -F models="AR18TY3QBUA"

curl -X POST localhost:8000/check-manual -H 'Content-Type: application/json' \
  -d '{"company":"demo","claim":"Check the indoor coil temperature sensor connection"}'
```

Or run them all against a running server with `scripts/smoke_test.sh`.

## Development

```
make test          # pytest, no keys and no network
make index         # rebuild data/chroma_db from data/manuals/<company>/*.pdf
make demo-cache    # needs GROQ_API_KEY; re-records the scripted demo answers
make docker-up     # docker compose up --build
make docker-test   # the test suite inside the container
```

The frontend is checked by hand rather than unit-tested, per the spec. `cd frontend && npm run
typecheck` and `npm run build` cover the type and build surface.

Both rebuild scripts also work through Docker: `make docker-up`, then
`docker compose run --rm backend python scripts/build_index.py --company demo --reset`.

## Known limitations

- **No `TAVILY_API_KEY` was available for this build.** The UC-05 web fallback is implemented and
  tested with fakes, but was never exercised against the real Tavily API, and the shipped demo
  cache has no web-sourced entry. Add the key to `.env` to enable it live.
- **The sample manual is synthetic.** No real manufacturer PDF was available, so it is a
  written-from-scratch split-AC service manual covering the same shape of content (safety, error
  codes E1, E4 and F0, maintenance) to give every use case something real to retrieve and cite.
- **The spec's named Groq models were unavailable on this account.** Both `llama-3.1-8b-instant`
  and `llama-3.3-70b-versatile` return 404, so `GROQ_REWRITE_MODEL` and `GROQ_DRAFT_MODEL` default
  to `openai/gpt-oss-20b` and `openai/gpt-oss-120b`. Override either through `.env`.
- **Not tested on a physical phone.** The spec's Appendix H checklist was only run in a desktop
  browser, since no device was available.
- **Technician accounts extend the spec.** See [`login.md`](login.md). Notably this adds a login
  step in front of the first-run demo, which the seeded demo account is there to keep quick.

## Troubleshooting

- **Port already in use.** `PORT=8001 make dev`, and set `NEXT_PUBLIC_API_URL=http://localhost:8001`.
- **`data/chroma_db` shows as modified in git.** Chroma rewrites its own SQLite header and WAL on
  open. Reset with `git checkout data/chroma_db`.
- **Login returns `USER_WRITE_FAILED`.** The accounts database is missing or was replaced while the
  server held it open. Restart the backend; the tables and demo account are recreated at startup.
- **Phone testing.** Use USB for Android (`adb reverse tcp:3000 tcp:3000` and
  `adb reverse tcp:8000 tcp:8000`), or an HTTPS tunnel for any phone
  (`cloudflared tunnel --url http://localhost:3000`), since microphone access needs a secure
  context.
