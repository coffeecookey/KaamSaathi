# KaamSaathi

A voice-first copilot for Indian AC repair technicians: one cited step from the manual per turn, or an honest refusal. Speak or type the problem in Hindi, Hinglish, Tamil or English; get back a single verified step with its source, never a guess.

Full behaviour spec: [`kaamsaathi-mvp-spec.md`](kaamsaathi-mvp-spec.md).

## Quick start (Docker, no keys needed)

```
git clone <repo-url> kaamsaathi && cd kaamsaathi
docker compose up --build      # first build ~5-10 min; then open http://localhost:3000
```

The repo ships a pre-built Chroma index (`data/chroma_db/`) and a recorded demo cache (`data/demo_cache.json`), so the chat page works immediately with no API keys: it starts in **DEMO MODE** and replays real, verified answers for the scripted demo questions shown as chips.

To use live voice/LLM answers, copy `.env.example` to `.env`, add `GROQ_API_KEY` (and optionally `TAVILY_API_KEY` for the web fallback), then `docker compose up --build` again.

## Quick start (no Docker)

```
git clone <repo-url> kaamsaathi && cd kaamsaathi
make setup     # python venv + pip install, npm install, .env, downloads the e5 model
make dev       # uvicorn on :8000 and next dev on :3000
```

Prerequisites: Python 3.11+, Node 20+, internet on first `make setup` (installs deps, downloads the ~470 MB embedding model).

Run the backend tests (no keys, no network): `make test`.

## What's in the box

- `backend/` — FastAPI + Pydantic v2. Three routes: `POST /chat` (SSE), `POST /ingest`, `POST /check-manual`.
- `frontend/` — Next.js + TypeScript chat UI, mic input, TTS, and the manual-upload page.
- `data/chroma_db/` — the committed, pre-built vector index for `company_demo` (Chroma + `multilingual-e5-small`).
- `data/manuals/demo/` — the sample manual the shipped index was built from.
- `data/demo_cache.json` — recorded live-pipeline answers for DEMO_MODE (see "Known limitations" below).
- `scripts/` — `download_model.py`, `build_index.py`, `build_demo_cache.py`, `smoke_test.sh`.

## Rebuilding the index and demo cache

```
make index         # rebuilds data/chroma_db from data/manuals/<company>/*.pdf
make demo-cache    # needs GROQ_API_KEY; re-records the scripted demo answers
```

Both are the same two commands with Docker: `make docker-up` first, then `docker compose run --rm backend python scripts/build_index.py --company demo --reset` / `...build_demo_cache.py`.

## curl examples

```
curl -N -X POST localhost:8000/chat -F text="E4 aa raha hai" -F session_id=$(uuidgen)

curl -X POST localhost:8000/ingest -F file=@manual.pdf -F company=demo -F models="AR18TY3QBUA"

curl -X POST localhost:8000/check-manual -H 'Content-Type: application/json' \
  -d '{"company":"demo","claim":"Check the indoor coil temperature sensor connection"}'
```

Or run all three against a running server: `scripts/smoke_test.sh`.

## Known limitations (this build)

- **No `TAVILY_API_KEY` was available for this build.** UC-05's web fallback code path is implemented and tested with fakes, but was never exercised against the real Tavily API, and the shipped demo cache has no `web_step` entry (one scripted demo turn was reworded to a follow-up/refusal instead, since the manual alone doesn't cover it). Add `TAVILY_API_KEY` to `.env` to enable it live.
- **The sample manual is synthetic**, not a real manufacturer PDF (none was available for this build). It's a written-from-scratch split-AC service manual covering the same shape of content (safety, error codes E1/E4/F0, maintenance) so every use case has something real to retrieve and cite.
- **The spec's named Groq models were unavailable on this build's account** (`llama-3.1-8b-instant`, `llama-3.3-70b-versatile` both 404). `GROQ_REWRITE_MODEL`/`GROQ_DRAFT_MODEL` default to `openai/gpt-oss-20b`/`openai/gpt-oss-120b` instead; override either via `.env` if your account has the original models.
- **Troubleshooting on a phone**, and the manual checklist in the spec's Appendix H, were not exercised in this build (no physical device available) — only verified in a desktop browser.

## Troubleshooting

- **Port already in use:** `PORT=8001 make dev`, and set `NEXT_PUBLIC_API_URL=http://localhost:8001`.
- **`data/chroma_db` shows as modified in git:** Chroma's SQLite file changes its own header/WAL on open; reset with `git checkout data/chroma_db`.
- **Phone testing:** USB (`adb reverse tcp:3000 tcp:3000`, `adb reverse tcp:8000 tcp:8000`) for Android, or an HTTPS tunnel (e.g. `cloudflared tunnel --url http://localhost:3000`) for any phone/iOS, since mic access needs a secure context.
