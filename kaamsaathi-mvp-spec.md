# KaamSaathi MVP: Spec-Driven Build Plan

Single source of truth for the Wispr x Scaler hackathon build (solo, ~4 hours, due 30 Nov 2026, 11:59 PM IST).

**Revision 2 (29 Nov):** added Part 0b (data-flow traces for every Part 0 value), Docker as the main setup (Appendix G), Pydantic models (Appendix C), route design (Appendix D), async and waiting times (Appendix E), test plan (Appendix F) and phone testing (Appendix H). Rev 2b: all fixed UI and system text is English by default and lives in locale files (Localisation in Part 0). Fixed: company slug may not start or end with `_`; ingest lock is a `threading.Lock`; demo cache matching guards; named web snippet limits.

KaamSaathi is a voice-first copilot for Indian AC repair technicians. The technician speaks the problem in their own language, gets ONE cited step from the manufacturer's manual, reports back what happened, and gets the next step, until the AC is fixed or the system honestly says the manual does not cover it.

---

## Part 0: Global decisions (referenced by every use case)

These values are decisions. Every use case uses them by name. They live in `backend/app/config.py` (backend) and `frontend/lib/config.ts` (frontend).

| Constant | Value | Meaning |
|---|---|---|
| `GROQ_STT_MODEL` | `whisper-large-v3` | Speech-to-text: OpenAI's open Whisper model, hosted by **Groq** (the inference company, spelled with a q; not xAI's Grok). See 0b.11 |
| `GROQ_REWRITE_MODEL` | `llama-3.1-8b-instant` | Query rewrite to English keywords (fast, cheap) |
| `GROQ_DRAFT_MODEL` | `llama-3.3-70b-versatile` | Drafts steps in the technician's language. Swappable to `qwen/qwen3-32b` via env `GROQ_DRAFT_MODEL` |
| `EMBED_MODEL` | `intfloat/multilingual-e5-small` | Local embeddings (384-dim). Queries prefixed `query: `, chunks prefixed `passage: ` |
| `CHROMA_PATH` | `data/chroma_db` | Persisted Chroma directory, committed to git |
| `CHROMA_DISTANCE` | `cosine` | Collection metadata `{"hnsw:space": "cosine"}`. Chroma returns cosine **distance**; we convert to cosine **similarity** = `1 - distance`. Every threshold here is a similarity (higher = closer). See 0b.1 |
| `COLLECTION_PREFIX` | `company_` | Collection name = `company_<slug>`. Needed because Chroma rejects names under 3 chars (a slug like `lg`), and it marks which collections are companies. See 0b.2 |
| `DEFAULT_COMPANY` | `demo` | Slug used when a request names no company; `company_demo` ships pre-built. A company is just a slug string, not a stored record. See 0b.2 |
| `TOP_K` | `5` | Chunks retrieved per query. See 0b.1 |
| `MIN_CHUNK_SIM` | `0.70` | Chunks below this similarity are discarded before drafting |
| `WEAK_SIM_THRESHOLD` | `0.80` | If the best chunk similarity is below this, retrieval is "weak" and Tavily is called |
| `TAVILY_MAX_RESULTS` | `3` | Web results requested |
| `WEB_CONTENT_MIN_CHARS` / `WEB_CONTENT_MAX_CHARS` | `80` / `1500` | Tavily snippets shorter than 80 chars are dropped; longer than 1500 are cut. See 0b.5 |
| `QUOTE_MATCH_MIN` | `90` | `rapidfuzz.fuzz.partial_ratio` score (0–100) the LLM's quote must reach against its cited source text, or the step is dropped. See 0b.3 |
| `QUOTE_MIN_CHARS` / `QUOTE_MAX_CHARS` | `20` / `250` | Allowed length of the LLM's quote after normalisation; also at least 4 words. See 0b.3 |
| `MAX_CANDIDATE_STEPS` | `3` | Candidate steps the LLM drafts per turn (backups if the first fails verification) |
| `MAX_STEPS_PER_TURN` | `1` | Verified steps shown per turn (the "ONE cited step" rule). Streaming code handles N |
| `HISTORY_MAX_TURNS` | `6` | Most recent conversation turns the browser sends back with each `/chat` call (not web or PDF data). See 0b.4 |
| `HISTORY_MAX_CHARS` | `4000` | Hard cap on that history as JSON; oldest turns dropped first. See 0b.4 |
| `MAX_TEXT_CHARS` | `500` | Limit on the technician's typed message (not web data). See 0b.5 |
| `MAX_AUDIO_SECONDS` | `30` | Recorder auto-stops at 30 s (frontend) |
| `MAX_AUDIO_BYTES` | `5 MB` | Backend rejects larger audio. See 0b.6 |
| `AUDIO_MIME_ALLOWED` | `audio/webm`, `audio/ogg`, `audio/wav`, `audio/mp4`, `audio/mpeg` | `audio/mp4` covers iOS Safari |
| `MAX_PDF_BYTES` | `20 MB` | Upload limit |
| `MAX_PDF_PAGES` | `400` | Upload limit |
| `MIN_TEXT_CHARS_PER_PAGE` | `50` | Pages with less extracted text count as "image-only" |
| `SCANNED_PAGE_RATIO` | `0.8` | If ≥ 80% of pages are image-only, the PDF is rejected as scanned |
| `CHUNK_CHARS` / `CHUNK_OVERLAP` | `900` / `150` | At upload, each page is cut into pieces of ≤ 900 chars; each piece repeats the last 150 chars of the previous one. Never crosses a page boundary. See 0b.7 |
| `TIMEOUT_STT` / `TIMEOUT_LLM` / `TIMEOUT_TAVILY` | `15 s` / `20 s` / `6 s` | Per-call timeouts |
| `TURN_DEADLINE` | `35 s` | One stopwatch for the whole `/chat` turn, because the per-call timeouts add up to over a minute. See 0b.8 |
| `CLIENT_CHAT_TIMEOUT` | `40 s` | Frontend aborts a `/chat` fetch that never answers (deadline + 5 s) |
| `SSE_HEARTBEAT` | `10 s` | After 10 s with no event, the server writes a `: ping` comment so the open stream is not closed as idle. See 0b.9 |
| `GROQ_429_RETRY` | 1 retry, wait `min(retry-after, 3 s)` | Then fail with `RATE_LIMITED` |
| `DEFAULT_LOCALE` / `SUPPORTED_LOCALES` | `en` / `["en"]` | Language of all fixed UI and system text. Add a locale by adding its JSON files (Localisation, below) |
| `DEMO_MATCH_MIN` | `85` | `rapidfuzz.fuzz.token_set_ratio` needed to replay a cached demo answer. See 0b.10 |
| `DEMO_MIN_SHARED_WORDS` | `3` | Typed text and a cached phrase must share ≥ 3 words, and any error code must match the entry's `code`. See 0b.10 |

**Mode flags (computed once at startup in `config.py`):**

- `DEMO_MODE = not GROQ_API_KEY` (key missing or empty string). `DEMO_MODE=1` in env also forces it on, for rehearsing.
- `WEB_ENABLED = bool(TAVILY_API_KEY)`.

**Latency targets (live mode, Groq, laptop on Wi-Fi):** first `step` event ≤ 4 s p50 for typed input, ≤ 6 s p50 for voice. Demo mode: full answer ≤ 1 s.

**Language tags** used in API fields: `hi` (Hindi, Devanagari), `hi-Latn` (Hinglish in Roman script), `en`, `bn`, `ta`, `te`, `mr`, `kn`, `ml`, `gu`, `pa`, `or`, `other`. The draft LLM returns the tag; the reply is written in the same language AND script as the technician's latest message.

**Session model:** the backend is stateless. The frontend keeps the session (a `session_id` UUID plus a list of turns) in React state and `sessionStorage`, and sends the last `HISTORY_MAX_TURNS` turns with every `/chat` call. A "New problem" button clears it.

**Fixed text used in many places** (English defaults; stored in the locale files described below under the key in the first column):

| Key | Text |
|---|---|
| `SAFETY_BANNER` | `⚠ Safety first: switch OFF mains before work. Capacitor, gas or live-wire work only by a trained technician.` |
| `WEB_LABEL` | `⚠ Not in official manual` |
| `WEB_SAFETY_TEXT` | `⚠ Web suggestion on a safety topic. Verify with the manual or a supervisor.` |
| `DEMO_BADGE` | `DEMO MODE` (amber pill, top bar) |
| `REFUSAL_TEXT` (`en`) | `This is not in the manual, and no reliable answer was found on the web. I will not guess. Please talk to your supervisor.` |

All fixed text (UI labels, errors, the refusal, banners) is English by default and lives in locale files, never inline in code. See **Localisation** below. The refusal is never LLM-generated, so it can never hallucinate.

**Localisation (decision: English now, swappable later):**

Two different "languages" exist in KaamSaathi, and they are handled separately:

1. **Fixed text** (UI labels, button text, errors, the safety banner, refusal, resolved and follow-up texts). This is **English by default** and is never written inline in code. Every string lives in a locale file under a key, for example `"chat.mic.recording": "Listening... (tap to send)"` or `"error.AUDIO_TOO_LARGE": "Recording is too long. Keep it under 30 seconds."`.
2. **The answer language** (the step text the draft LLM writes). This still follows the language the technician speaks or types, because that is the core of the product. Only fixed text defaults to English.

How the fixed text works:

- **Files.** `frontend/locales/en.json` holds UI labels and client-only messages (mic states, typing indicator, upload page, toasts). `backend/app/locales/en.json` holds everything the backend sends in a `message` or `text` field (error messages, `REFUSAL_TEXT`, `WEB_SAFETY_TEXT`, `SAFETY_BANNER`, resolved and follow-up texts). Keys are dotted names; error keys are `error.<CODE>` so they line up with the A.8 catalogue.
- **Lookup.** Frontend: `t(key, vars?)` in `frontend/lib/i18n.ts`. Backend: `messages.t(key, locale, **vars)` in `core/messages.py`. Both fall back to `en` when a key is missing in another locale, and `{name}` placeholders fill in values (for example `"{n} pages had no text (images) and were skipped."`).
- **Choosing the locale.** `DEFAULT_LOCALE = "en"` and `SUPPORTED_LOCALES = ["en"]` in `config.py` and `lib/config.ts`. Every request (`/chat`, `/ingest`, `/check-manual`) accepts an optional `locale` field, default `en`. An unknown value falls back to `en`. The frontend sends its current locale, which today is always `en`.
- **Later, with login.** When registration and login arrive, the user profile gets a `ui_locale` field. The frontend reads it after login, loads that locale file and sends it as `locale`. Nothing else changes.
- **Adding a language later** means adding `frontend/locales/hi.json` and `backend/app/locales/hi.json` and appending `"hi"` to `SUPPORTED_LOCALES`. No component or pipeline code changes.
- **Guard test.** `test_locales.py` checks that every key used in code exists in `en.json`, and that every other locale file has the same keys as `en.json`.
- **Speech.** TTS picks its voice from the text's language: fixed English text uses an `en-IN` voice, and LLM steps use the reply language (UC-09).

Cost: about 10–15 minutes extra, because every string has to be written once anyway; it just goes in a JSON file instead of inline. If time runs out, the fallback is to keep the `en.json` files and the `t()` helpers but skip the `locale` request field, which can be added later without touching the strings.

---

## Part 0b: How the Part 0 values move through the system

Each section below follows one piece of data. It says where the data comes from, where each value acts on it, and what happens to it next. Section numbers are referenced from the Part 0 table.

### 0b.1 Similarity values: `CHROMA_DISTANCE`, `TOP_K`, `MIN_CHUNK_SIM`, `WEAK_SIM_THRESHOLD`, `TAVILY_MAX_RESULTS`

**Short answer:** yes, we measure closeness with **cosine similarity**. Chroma stores and returns it as **cosine distance**, which is `1 − cosine similarity`, so `retrieve.py` converts it back. Every threshold in this spec is a similarity, where higher means closer.

**Trace:**

1. **Ingest (UC-14).** A manual page is cut into chunks. Each chunk, for example `passage: E4: Indoor coil sensor fault. Check the connection of the indoor coil temperature sensor...`, goes through e5-small and becomes a list of 384 numbers (a vector). The vector is scaled to length 1 (`normalize_embeddings=True`). It is stored in the collection `company_demo`, which was created with `{"hnsw:space": "cosine"}` (`CHROMA_DISTANCE`). That setting tells Chroma to compare vectors by the angle between them.
2. **Question (UC-04).** The technician says `AC mein E4 aa raha hai`. The rewrite LLM turns it into `E4 error indoor coil sensor fault check`. `retrieve.py` embeds `query: E4 error indoor coil sensor fault check E4` into another 384-number vector.
3. **Search.** Chroma compares the question vector with every chunk vector in that collection and returns the `TOP_K` = 5 closest chunks, each with a `distance`. Because both vectors have length 1, cosine similarity is simply their dot product, and `distance = 1 − similarity`.
4. **Convert.** `retrieve.py` computes `similarity = 1 − distance`. A distance of `0.12` becomes a similarity of `0.88`.
5. **Floor (`MIN_CHUNK_SIM` = 0.70).** Chunks under 0.70 are thrown away. They never reach the LLM. The rest are labelled `M1..M5`.
6. **Weak check (`WEAK_SIM_THRESHOLD` = 0.80).** If no chunk is left, or the best one is under 0.80, retrieval is "weak". The orchestrator then calls `web.py`, which asks Tavily for up to `TAVILY_MAX_RESULTS` = 3 results, labelled `W1..W3`. Web results are added next to the manual chunks; they never replace them.
7. **Draft (UC-06).** The draft LLM receives `M1..M5` and `W1..W3` as its only allowed sources. `best_sim` also goes into the `meta_update` event, so the debug row can show it.

**Calibration note (important):** the e5 model card says its cosine scores usually fall between about 0.7 and 1.0, even for unrelated text. So 0.70 only removes clearly unrelated chunks, and 0.80 is where the real decision happens. In build block 1:10–1:30, run the 10 demo questions (Part 4b), print `best_sim` for each, and move `WEAK_SIM_THRESHOLD` so that questions the manual answers land above it and the web/refusal questions land below it. Write the final number back into Part 0.

### 0b.2 Company values: `COLLECTION_PREFIX`, `DEFAULT_COMPANY`

**Short answer:** a "company" is only a short text slug such as `demo` or `bluestar`. There is no company table, dictionary or JSON file. The Chroma collection named `company_<slug>` *is* the company record. `COLLECTION_PREFIX` is the fixed text put in front of the slug to build that collection name, and `DEFAULT_COMPANY` is the slug used when a request does not name one.

**Where the slug comes from:**

- Chat page: the `CompanySelect` dropdown. Its options come from the env var `NEXT_PUBLIC_COMPANIES` (comma list, default `demo`). After an upload, the `?company=<slug>` link preselects it.
- Upload page: the company field the uploader types (`bluestar_test`).
- `/check-manual`: the `company` field in the JSON body.
- Scripts: `build_index.py --company <slug>`.

**Trace:**

1. The frontend sends `company=demo` as a plain form or JSON field. If it is missing, every route uses `DEFAULT_COMPANY` (`demo`).
2. The route checks the slug against `^[a-z0-9][a-z0-9_]{0,38}[a-z0-9]$` (2–40 chars, starts and ends with a letter or digit). A bad slug returns `400 INVALID_COMPANY`.
3. `chroma_store.collection_name(slug)` returns `COLLECTION_PREFIX + slug`, so `demo` becomes `company_demo`.
4. `/chat` and `/check-manual` call `get_collection("company_demo")`. If it does not exist, they return `404 UNKNOWN_COMPANY`. `/ingest` calls `get_or_create_collection`, so uploading to a new slug creates the company.
5. Facts about the company live in that collection's metadata: `models` (comma string of known model numbers, used by UC-03), `manual_count`, and one `manual_<manual_id>` JSON summary per manual (used for duplicate replies). Each chunk also carries `company` in its own metadata.

**Why the prefix exists:**

- Chroma rejects collection names shorter than 3 characters or names that start or end with `_`. A two-letter brand slug like `lg` is a valid company but an invalid collection name. `company_lg` is always valid.
- It marks which collections are companies. The startup banner lists only collections that start with `company_`, so any future non-company collection (for example a test collection) in the same `chroma_db` folder is never shown or searched as a company.

**Where `DEFAULT_COMPANY` is used:** the default for the `company` field on all three routes, the default option in `CompanySelect` and the upload form, the default for `build_index.py --company`, and the `company` field in `demo_cache.json`. The repo ships with `company_demo` already built, which is why a fresh clone works with no upload.

### 0b.3 Quote check: `QUOTE_MATCH_MIN`, `QUOTE_MIN_CHARS`, `QUOTE_MAX_CHARS`, `MAX_CANDIDATE_STEPS`

**What they are:** when the draft LLM writes a step, it must also copy a short **quote** from the source that supports the step. `verify.py` checks the quote really is in that source. `QUOTE_MIN_CHARS` / `QUOTE_MAX_CHARS` (20 / 250) are the allowed quote lengths. `QUOTE_MATCH_MIN` (90) is how close, from 0 to 100, the quote must be to the source text to pass.

**Trace (one real example, scores measured with rapidfuzz):**

1. `M1` (from 0b.1 step 5) has the text: `E4: Indoor coil sensor fault. Check the connection of the indoor coil temperature sensor on the PCB (CN7). Replace the sensor if resistance is out of range.`
2. The draft LLM returns up to `MAX_CANDIDATE_STEPS` = 3 candidates. Candidate 1: `{"text": "Indoor unit ka coil temperature sensor PCB par theek se laga hai ya nahi, check karein.", "quote": "Check the connection of the indoor coil temperature sensor", "source_id": "M1"}`.
3. `verify.py` looks up `M1` (an unknown id fails as `unknown_source`).
4. Both quote and source go through `normalise()`: lowercase, NFKC, unify quotes and dashes, join hyphenated line breaks, collapse whitespace.
5. **Length check.** The normalised quote is 58 chars and 9 words, inside 20–250 and ≥ 4 words, so it continues. A quote like `check the sensor` (16 chars) fails here, because a quote that short appears almost anywhere and proves nothing. Quotes over 250 chars fail too, because long copies are where the LLM drifts, and the citation card only shows about 3 lines.
6. **Fuzzy check.** `rapidfuzz.fuzz.partial_ratio(quote, source)` slides the quote along the source, finds the best-matching window of the same length, and scores it 0–100. Score ≥ 90 passes.

| Quote from the LLM | Score | Result |
|---|---|---|
| `check the connection of the indoor coil temperature sensor` (exact copy) | 100 | pass |
| `check the connections of the indoor coil temp sensor` (two small edits) | 88 | fail |
| `check the indoor sensor wiring connection` (paraphrase) | 56 | fail |
| `clean the air filter every two weeks` (not in this chunk) | 50 | fail |

7. **Pass.** `partial_ratio_alignment` gives the exact matching substring from the source. That substring, not the LLM's copy, becomes `quote` in the `step` event, so the citation card always shows the manual's own words.
8. **Fail.** The candidate is dropped and logged, and the next candidate is tried. If all 3 fail, the turn becomes a refusal (UC-12). The technician never sees a failed candidate.

The same normaliser, length limits and 90 threshold are used by `/check-manual` (UC-15) when a client sends a `quote`.

### 0b.4 Conversation history: `HISTORY_MAX_TURNS`, `HISTORY_MAX_CHARS`

**Short answer:** these limit the **conversation history** that the phone sends back with every question. They have nothing to do with web search, Tavily or PDFs.

**Trace:**

1. **Created in the browser.** When a turn ends (`done`), `lib/session.ts` saves one `HistoryTurn` in `sessionStorage`: `{turn_id, question, entities, outcome, step_text, source_ids, demo_entry_id}`. Example: question `Mera split AC E4 error dikha raha hai`, step_text `Indoor unit ka coil temperature sensor...`, outcome `step`. One turn is usually 300–600 chars of JSON.
2. **Trimmed before sending.** On the next question, `buildHistory()` takes the last `HISTORY_MAX_TURNS` = 6 turns, turns them into JSON, and drops the oldest turn until the JSON is ≤ `HISTORY_MAX_CHARS` = 4000 chars.
3. **Sent.** It goes in the `history` form field of `POST /chat`.
4. **Checked on the server.** `routes/chat.py` parses it into `list[HistoryTurn]` (Appendix C). The server applies the same 6 / 4000 trim itself in case a client sends more. Broken JSON becomes `[]` and is logged; it never fails the turn.
5. **Used in three places:**
   - `extract.py` (UC-03): if this message has no error code or model, it takes them from the most recent history turn. That is how `abhi bhi aa raha hai` still searches for `E4`.
   - `rewrite.py` (UC-04): uses only the last 2 turns, to write keywords like `E4 persists after filter cleaning next check`.
   - `draft.py` (UC-06): puts all sent turns in the prompt, so the LLM does not repeat a step already given and can tell when the technician says it is fixed.
6. **Why limit it:** the history goes into an LLM prompt on every turn. A bigger prompt is slower on Groq and uses up Groq's per-minute token limits faster. Devanagari text also uses roughly 2–3 times more tokens per character than English. 4000 chars keeps the history at roughly 1,000–2,000 tokens.

### 0b.5 Typed input and web text sizes: `MAX_TEXT_CHARS`, `WEB_CONTENT_MIN_CHARS`, `WEB_CONTENT_MAX_CHARS`

**Short answer:** `MAX_TEXT_CHARS` (500) limits only what the **technician types**. Nothing in the MVP scrapes web pages. Tavily returns short text snippets, and those have their own two limits (`WEB_CONTENT_MIN_CHARS` = 80, `WEB_CONTENT_MAX_CHARS` = 1500), which were numbers written inside UC-05 and are now named constants.

**Trace for typed text:**

1. `TextInput.tsx` stops input at 500 chars (`maxLength`) and shows a counter after 400.
2. `routes/chat.py` rejects anything over 500 with `400 TEXT_TOO_LONG` (for direct API calls).
3. The text is normalised and becomes the turn's `transcript`, then flows into UC-03 (regex), UC-04 (rewrite) and UC-06 (draft prompt).
4. Voice does not need this check: 30 s of speech is about 75–100 words, which is roughly 500 chars anyway.

**Trace for web text (only on weak retrieval, 0b.1 step 6):**

1. `web.py` calls Tavily with `search_depth="basic"`, `include_raw_content=False`. Tavily returns, for each result, a `title`, `url` and a `content` snippet it extracted. We never download the page ourselves.
2. Results whose `content` is under 80 chars are dropped (nothing to quote from).
3. Each `content` is cut to 1500 chars, so 3 results add at most 4,500 chars to the prompt, the same size as 5 manual chunks.
4. They become `W1..W3` in the draft prompt (UC-06), and quotes from them are checked exactly like manual quotes (0b.3).

**Whole draft prompt budget (worst case):** system prompt ~2,000 + history ≤ 4,000 + 5 chunks ≤ 4,500 + 3 web ≤ 4,500 + question ≤ 500 = about 15,500 chars, roughly 4,000–6,000 tokens.

### 0b.6 Audio: `MAX_AUDIO_SECONDS`, `MAX_AUDIO_BYTES`, `AUDIO_MIME_ALLOWED`

1. `lib/recorder.ts` records with `MediaRecorder` and stops itself at `MAX_AUDIO_SECONDS` = 30. Clips under 0.5 s are discarded on the phone.
2. The blob is posted as the `audio` field. Typical sizes for 30 s: webm/opus ~0.1–0.3 MB (Chrome, Android), mp4/aac ~0.2–0.5 MB (iOS Safari), wav ~1–3 MB.
3. `routes/chat.py` reads at most `MAX_AUDIO_BYTES` + 1 bytes. Over 5 MB returns `413 AUDIO_TOO_LARGE`. This protects the server from someone posting a huge file directly, since a real 30 s recording is far smaller.
4. The MIME type (with `;codecs=...` removed) must be in `AUDIO_MIME_ALLOWED`, else `415 UNSUPPORTED_AUDIO`.
5. The bytes go to Groq Whisper (`stt.py`) and are never written to disk.

### 0b.7 Chunks: `CHUNK_CHARS`, `CHUNK_OVERLAP`

**What they are:** a manual is too long to search or to send to an LLM whole, so at upload time it is cut into small pieces called **chunks**. `CHUNK_CHARS` = 900 is the maximum size of one piece. `CHUNK_OVERLAP` = 150 means each new piece starts by repeating the last 150 chars of the piece before it.

**Trace:**

1. **Upload (UC-13/14).** `parser.py` extracts the text of each PDF page.
2. `chunker.py` works one page at a time (a chunk never spans two pages, so every citation has one page number). It splits the page into paragraphs and packs them into chunks of up to 900 chars.
3. Overlap, with numbers: a page with 2,000 chars of text becomes chunk 0 = chars 0–900, chunk 1 = chars 750–1650, chunk 2 = chars 1500–2000. A sentence cut at char 900 still appears whole at the start of chunk 1.
4. Each chunk is tagged (`page`, `section`, `ec_E4`...), embedded (0b.1 step 1) and stored with id `<manual_id>:<page>:<chunk_index>`.
5. At question time, the 5 best chunks (≤ 4,500 chars) go to the draft LLM as `M1..M5`, and the LLM copies its quote from one of them (0b.3).

**Why these numbers:** 900 chars fits a whole error-code entry with its fix steps (typically 300–800 chars) and stays well under e5-small's 512-token input limit (about 1,500–2,000 English chars), so nothing is cut off silently when embedding. Smaller chunks also keep each search hit focused and the prompt small. The 150-char overlap means any quote up to 150 chars that sits on a chunk boundary is still fully inside one chunk, so it can pass the quote check.

### 0b.8 Time limits: `TIMEOUT_STT`, `TIMEOUT_LLM`, `TIMEOUT_TAVILY`, `TURN_DEADLINE`, `CLIENT_CHAT_TIMEOUT`

**What `TURN_DEADLINE` is:** the per-call timeouts stop any single outside call from hanging, but they add up. Whisper 15 s + rewrite 20 s + Tavily 6 s + draft 20 s, plus up to 3 s for each 429 retry, is more than a minute. No technician on a ladder waits a minute. `TURN_DEADLINE` = 35 s is one stopwatch for the whole `/chat` turn.

**Trace:**

1. `routes/chat.py` notes the start time when the request arrives.
2. `orchestrator.run_chat_turn()` runs inside `asyncio.timeout(TURN_DEADLINE)` (Python 3.11). Each outside call inside it also has its own timeout (15 / 20 / 6 s).
3. If 35 s pass before a `step`, `followup`, `refusal` or `resolved` event has been sent, the running call is cancelled and the stream sends `error` with code `TIMEOUT` (`This took too long. Try again.`, retryable). If one of those events was already sent, the stream just sends `done`.
4. The frontend has its own `CLIENT_CHAT_TIMEOUT` = 40 s (deadline + 5 s). If the server never answers at all, `api.ts` aborts the fetch and shows the network-drop toast.

### 0b.9 Stream keep-alive: `SSE_HEARTBEAT`

**What SSE is:** Server-Sent Events. The `/chat` response is one HTTP response that stays open. The server writes small text blocks into it as things happen (`event: meta`, then later `event: step`...), and the browser reads them as they arrive. That is how a step appears before the whole turn is finished.

**What the heartbeat is:** a line that starts with `:` is a comment in SSE. Readers must ignore it. Every `SSE_HEARTBEAT` = 10 s with no other event, the server writes `: ping` followed by a blank line.

**Why:** while Whisper or the LLM is working, nothing is written for several seconds. Proxies, Wi-Fi routers and mobile networks may close a connection that looks idle, and some proxies hold data back until enough arrives. A small write every 10 s keeps the connection alive, and if the phone has gone away, the failed write tells the server to stop work early.

**Trace:**

1. The orchestrator puts each event on an `asyncio.Queue`.
2. The response generator in `sse.py` waits up to 10 s for the next item. If one arrives, it writes it. If 10 s pass, it writes `: ping\n\n` and waits again.
3. `lib/sse.ts` on the phone sees a line starting with `:` and skips it. Nothing appears on screen.

### 0b.10 Demo cache matching: `DEMO_MATCH_MIN`, `DEMO_MIN_SHARED_WORDS`

**What it is:** with no Groq key (DEMO_MODE, UC-16) there is no LLM, so `/chat` can only replay answers recorded earlier for the scripted questions (Part 4b). `DEMO_MATCH_MIN` = 85 decides how similar the typed text must be to a recorded question to replay its answer.

**Trace:**

1. The judge taps a demo chip or types text. It reaches `core/demo_mode.match_demo(text, history)`.
2. The text is normalised. For each cache entry, the score is the best `rapidfuzz.fuzz.token_set_ratio` against that entry's 3–5 `match_phrases`. `token_set_ratio` compares the sets of words and ignores word order and repeats, so `mera ac e4 error de raha hai` scores 94 against `mera split ac e4 error dikha raha hai`.
3. **Guards (new, found by testing the scores):** `token_set_ratio` gives 100 whenever every typed word appears in the phrase, so typing just `ac` scored 100 against every entry, and `ac mein e1 aa raha hai` scored 90 against the E4 entry. Two guards fix this:
   - The typed text and the phrase must share at least `DEMO_MIN_SHARED_WORDS` = 3 words.
   - If the typed text contains an error code (UC-03 regex), it must equal the entry's `code` field (Appendix B). `E1` can never replay an `E4` answer.
4. Entries that pass both guards with score ≥ 85 are candidates. The `after` rule (UC-16 step 5) picks the right turn of a multi-turn conversation.
5. **Hit:** the recorded events are replayed with a new `turn_id`. **Miss:** the `demo_not_cached` refusal.

Typos are not automatically safe: `e4 error aa rha h` scored only 64–67. So each entry should list the spellings people actually type as extra `match_phrases`, and the chips stay the main way to drive the demo.

### 0b.11 Who does speech-to-text

It is **Groq** (with a q), not Grok. Groq is a company that runs open models on its own fast chips and sells API access. Grok (with a k) is xAI's chatbot, and we do not use it. The speech model is **Whisper large-v3**, OpenAI's open speech-recognition model, running on Groq's servers. Groq also runs the two Llama models used for the rewrite and draft steps. That is why one key, `GROQ_API_KEY`, turns on voice, rewrite and drafting together.

---

## Part 1: File structure

```
kaamsaathi/
├── README.md                          # What it is, 3-command setup, demo script, curl examples for all 3 endpoints
├── .env.example                       # GROQ_API_KEY=, TAVILY_API_KEY=, GROQ_DRAFT_MODEL=, DEMO_MODE=, NEXT_PUBLIC_API_URL=http://localhost:8000
├── .gitignore                         # .env, node_modules, .venv, __pycache__, .next (does NOT ignore data/chroma_db)
├── .gitattributes                     # * text=auto eol=lf (shell scripts keep LF on Windows clones)
├── .dockerignore                      # .git, .env, node_modules, .next, .venv, __pycache__ (keys never enter an image)
├── docker-compose.yml                 # backend + frontend services; MAIN way to run (Appendix G)
├── Makefile                           # no-Docker path: setup, dev, test, index, demo-cache; plus docker-up, docker-test aliases
├── backend/
│   ├── Dockerfile                     # python:3.11-slim, CPU torch, e5 model baked in, uvicorn on :8000 (Appendix G)
│   ├── requirements.txt               # fastapi, uvicorn, python-multipart, groq, tavily-python, chromadb, sentence-transformers, pymupdf, rapidfuzz, pydantic, httpx, pytest
│   ├── app/
│   │   ├── __init__.py                # package marker
│   │   ├── main.py                    # FastAPI app, CORS (localhost:3000 + *.vercel.app), mounts the 3 routers, warms embedder on startup
│   │   ├── config.py                  # All Part 0 constants, env loading, DEMO_MODE / WEB_ENABLED flags
│   │   ├── schemas.py                 # All Pydantic models: requests, internal pipeline data, responses, SSE events (Appendix C)
│   │   ├── routes/
│   │   │   ├── chat.py                # POST /chat: validates input, picks demo or live path, returns StreamingResponse (text/event-stream)
│   │   │   ├── ingest.py              # POST /ingest: validates PDF upload, calls ingest.indexer.ingest_pdf, returns JSON
│   │   │   └── check_manual.py        # POST /check-manual: calls pipeline.verify.check_claim, returns JSON
│   │   ├── pipeline/
│   │   │   ├── orchestrator.py        # run_chat_turn(): runs steps 1–9 in order and yields SSE events
│   │   │   ├── stt.py                 # transcribe(audio_bytes, mime) -> Transcript via Groq Whisper; empty/hallucination detection
│   │   │   ├── extract.py             # extract_entities(text) -> {model, error_code}; loose regex incl. "E 4", "e-4", "E four", "ई 4"
│   │   │   ├── rewrite.py             # rewrite_query(text, history, entities) -> English keyword string (LLM, JSON mode)
│   │   │   ├── retrieve.py            # retrieve(company, keywords, entities) -> RetrievalResult (filtered then unfiltered)
│   │   │   ├── web.py                 # web_search(keywords) -> list[WebResult] via Tavily; returns [] on any failure
│   │   │   ├── draft.py               # draft_steps(question, history, chunks, web) -> DraftResult (LLM, JSON mode)
│   │   │   ├── verify.py              # verify_step(step, sources) and check_claim(company, claim, quote); fuzzy quote check
│   │   │   ├── safety.py              # is_safety_topic(text) and apply_safety(step) using data/safety_keywords.json
│   │   │   └── sse.py                 # format_event(name, payload) -> "event: ...\ndata: ...\n\n"; heartbeat helper
│   │   ├── ingest/
│   │   │   ├── parser.py              # parse_pdf(bytes) -> pages[] with text, toc; scanned/corrupt/encrypted detection (PyMuPDF)
│   │   │   ├── chunker.py             # chunk_pages(pages) -> chunks (900 chars, 150 overlap, per page, section-aware)
│   │   │   ├── metadata.py            # model numbers, error codes, section titles per chunk -> Chroma metadata dict
│   │   │   └── indexer.py             # ingest_pdf(): hash, duplicate check, embed, upsert into company collection, per-collection lock
│   │   ├── core/
│   │   │   ├── embeddings.py          # Singleton SentenceTransformer for e5-small; embed_query / embed_passages
│   │   │   ├── chroma_store.py        # PersistentClient singleton, get_or_create_collection(company), slug validation
│   │   │   ├── groq_client.py         # Groq client wrapper with timeouts, 429 retry, typed errors
│   │   │   ├── demo_mode.py           # Loads data/demo_cache.json, match_demo(text, history) -> cached turn or None
│   │   │   ├── text_norm.py           # normalise(text): NFKC, lowercase, collapse whitespace, unify quotes/dashes, Devanagari digits -> ASCII
│   │   │   ├── messages.py            # t(key, locale, **vars): looks up fixed text in app/locales/<locale>.json, falls back to en
│   │   │   └── errors.py              # AppError(code, http_status, message_key) and exception handlers
│   │   ├── locales/
│   │   │   └── en.json                # Backend fixed text: errors, refusal, banners, resolved/follow-up texts (key -> English)
│   │   └── prompts/
│   │       ├── rewrite.txt            # System prompt for query rewrite (output: {"keywords": "..."})
│   │       └── draft.txt              # System prompt for step drafting (output schema in Appendix A.4)
│   └── tests/
│       ├── conftest.py                # pytest fixtures: temp Chroma dir, fixture PDF bytes, indexed test company, fake Groq/Tavily, TestClient, SSE reader (Appendix F)
│       ├── test_extract.py            # Regex cases for model and error code (UC-03)
│       ├── test_verify.py             # Quote normalisation and fuzzy threshold (UC-06, UC-15)
│       ├── test_safety.py             # Keyword hits incl. Hinglish/Devanagari (UC-07)
│       ├── test_retrieve.py           # Filtered -> unfiltered fallback, weak threshold (UC-04)
│       ├── test_ingest.py             # Happy path, duplicate, scanned, corrupt, oversize (UC-13, UC-14)
│       ├── test_chat_stream.py        # SSE event order, refusal, follow-up, errors with fakes (UC-08, UC-10..12)
│       ├── test_demo_mode.py          # No-key startup, cache hits/misses and match guards, badge flag (UC-16)
│       ├── test_check_manual.py       # exact_quote / related / none, validation (UC-15)
│       ├── test_locales.py            # every key used in code exists in en.json; other locales have the same keys
│       └── fixtures/
│           ├── make_fixtures.py       # Generates the 3 PDFs below with PyMuPDF (outputs committed)
│           ├── tiny_manual.pdf        # 3-page text PDF with E4 and E1 entries
│           ├── scanned.pdf            # Image-only PDF for rejection test
│           └── corrupt.pdf            # Truncated bytes
├── frontend/
│   ├── Dockerfile                     # node:20-slim, next build + next start on :3000 (Appendix G)
│   ├── package.json                   # next, react, typescript; scripts dev/build/start
│   ├── next.config.js                 # Uses NEXT_PUBLIC_KEYS_MODE if set (Docker build arg), else derives it from the root .env
│   ├── tsconfig.json                  # TS config
│   ├── app/
│   │   ├── layout.tsx                 # Root layout, mobile viewport meta, top bar with app name + DemoBadge
│   │   ├── globals.css                # Mobile-first styles, big touch targets (min 48 px)
│   │   ├── page.tsx                   # Chat screen: CompanySelect, conversation list, SafetyBanner, input bar
│   │   └── upload/page.tsx            # Upload screen: company slug, model numbers, PDF picker, result panel
│   ├── components/
│   │   ├── MicButton.tsx              # Hold-to-talk / tap-to-toggle recorder with 30 s countdown ring
│   │   ├── TextInput.tsx              # Typed fallback input + "Send" send button
│   │   ├── TranscriptBubble.tsx       # Technician's message (transcript or typed text)
│   │   ├── StepCard.tsx               # One step: text, source tag, speaker button, child source card
│   │   ├── CitationCard.tsx           # Manual source: manual name, page, section, exact quote
│   │   ├── WebSourceCard.tsx          # Web source: ⚠ label, site name, URL, quote
│   │   ├── SafetyBanner.tsx           # Fixed SAFETY_BANNER, red, sticky above the step
│   │   ├── FollowupBubble.tsx         # The single follow-up question from the agent
│   │   ├── RefusalCard.tsx            # Honest "not covered" message
│   │   ├── ErrorToast.tsx             # Error message + "Try again" retry button (text from the locale file)
│   │   ├── DemoBadge.tsx              # Amber "DEMO MODE" pill
│   │   ├── DemoChips.tsx              # Tappable scripted demo questions on the empty chat screen
│   │   ├── CompanySelect.tsx          # Dropdown of company slugs from NEXT_PUBLIC_COMPANIES (default "demo")
│   │   └── NewProblemButton.tsx       # Clears session history
│   ├── locales/
│   │   └── en.json                    # UI labels and client-only messages (key -> English)
│   ├── lib/
│   │   ├── i18n.ts                    # t(key, vars) lookup, locale from config/profile, falls back to en
│   │   ├── config.ts                  # API_URL (default http://localhost:8000), limits mirrored from Part 0
│   │   ├── types.ts                   # TS types mirroring Appendix A
│   │   ├── api.ts                     # postChat (fetch + stream), postIngest, postCheckManual
│   │   ├── sse.ts                     # Parses text/event-stream chunks from fetch ReadableStream into events
│   │   ├── recorder.ts                # MediaRecorder wrapper, mime negotiation, 30 s auto-stop, min 0.5 s
│   │   ├── tts.ts                     # speechSynthesis wrapper, voice pick by language tag, cancel on new turn
│   │   └── session.ts                 # session_id + turns in sessionStorage, history trimming to 6 turns / 4000 chars
│   └── public/
│       └── favicon.ico                # App icon
├── data/
│   ├── chroma_db/                     # COMMITTED pre-built Chroma index (collection company_demo)
│   ├── manuals/
│   │   └── demo/
│   │       └── <sample_ac_manual>.pdf # 1–2 text-based split-AC service manuals used to build the shipped index
│   ├── demo_cache.json                # DEMO_MODE cached answers for the scripted demo questions (Appendix B schema)
│   └── safety_keywords.json           # Safety keyword list (English, Hinglish, Devanagari)
└── scripts/
    ├── download_model.py              # Pre-downloads multilingual-e5-small into the HF cache (run by make setup)
    ├── build_index.py                 # Rebuilds data/chroma_db from data/manuals/<company>/*.pdf
    ├── build_demo_cache.py            # Runs the live pipeline (needs GROQ_API_KEY) on demo questions, writes demo_cache.json
    └── smoke_test.sh                  # curl checks for /chat, /ingest, /check-manual against a running server
```

**The 3-command setup (README), with Docker (main path):**

```
git clone <repo-url> kaamsaathi && cd kaamsaathi
cp .env.example .env           # optional: only if you want to add API keys
docker compose up --build      # first build ~5–10 min; then open http://localhost:3000
```

Prerequisite: Docker Desktop (macOS, Windows) or Docker Engine + Compose v2 (Linux), and internet on the first build.

**Without Docker (fallback):**

```
git clone <repo-url> kaamsaathi && cd kaamsaathi
make setup     # python venv + pip install, npm install, cp .env.example .env (if missing), download e5 model
make dev       # uvicorn on :8000 and next dev on :3000; open http://localhost:3000
```

Prerequisites for the fallback: Python 3.11, Node 20, `make`, internet on first setup (model download, ~470 MB).

---

## Part 2: Use case inventory

**Total: 19 use cases** (12 technician-facing, 3 uploader-facing, 4 system/operational). Mid-session language switching, network drops, 429s and long sessions are handled as edge cases inside these, not as separate use cases.

| ID | Name | Actor | One-line summary |
|---|---|---|---|
| UC-01 | Ask by voice | Technician | Record up to 30 s of speech and get it transcribed by Whisper large-v3 as the turn's question. |
| UC-02 | Ask by typed text | Technician | Type the problem instead of speaking when voice fails or is not wanted. |
| UC-03 | Extract model number and error code | System | Loose regex pulls the AC model and error code from the question to build a Chroma metadata filter. |
| UC-04 | Retrieve manual chunks | System | LLM rewrites the question into English keywords; Chroma returns top-5 chunks, filtered first, unfiltered if empty. |
| UC-05 | Fall back to web search | System | When the best chunk is weaker than 0.80 similarity, Tavily adds up to 3 web results. |
| UC-06 | Draft and verify a cited step | System | LLM drafts candidate steps in the technician's language using only retrieved text; code drops any step whose quote is not in its source. |
| UC-07 | Apply safety layer | System | Safety keywords add the fixed warning banner; web steps on safety topics are replaced by "verify with the manual or a supervisor". |
| UC-08 | Stream the step with its source | Technician | Verified steps stream over SSE one by one, each with a citation card or a ⚠ web source card. |
| UC-09 | Hear the step read aloud | Technician | Browser speechSynthesis reads each step in the technician's language. |
| UC-10 | Report the result and get the next step | Technician | Technician says what happened ("ho gaya", "abhi bhi E4 aa raha hai"); the agent uses earlier steps to give the next one. |
| UC-11 | Answer one follow-up question | Technician | If model or error code is missing, the agent asks exactly ONE question before giving steps. |
| UC-12 | Receive an honest refusal | Technician | If neither manual nor web gives a grounded, verified answer, the system says so instead of guessing. |
| UC-13 | Upload a manual PDF | Uploader | Anyone picks a text-based PDF and a company slug on the upload page and sends it to `/ingest`. |
| UC-14 | Parse, chunk, tag and index a manual | System | PyMuPDF extracts text per page; chunks get model, error-code, section and page metadata, are embedded and stored in the company collection. |
| UC-15 | Check whether a claim is in the manual | API client | `/check-manual` returns whether a step or claim is supported by the manual, with the citation. |
| UC-16 | Run in DEMO_MODE without GROQ_API_KEY | Operator / Technician | With no Groq key the app starts, `/chat` serves cached answers for the scripted questions and the UI shows the DEMO MODE badge. |
| UC-17 | Run without TAVILY_API_KEY | Operator | With no Tavily key the web fallback is skipped and the rest of the pipeline works unchanged. |
| UC-18 | Set up from a fresh clone | Developer / Judge | `git clone` then `docker compose up --build` (or `make setup` + `make dev` without Docker) starts a working app with the committed Chroma index and no keys. |
| UC-19 | Rebuild the shipped index and demo cache | Developer | Scripts rebuild `data/chroma_db/` from sample manuals and regenerate `data/demo_cache.json` from live answers. |

---

## Part 3: Use case specs

## UC-01: Ask by voice

**Actor:** Technician

**Description:** The technician taps the mic, speaks the problem in Hindi, Hinglish or any Indian language, and taps again to send. The audio goes to `/chat`, where Groq Whisper large-v3 turns it into a transcript that becomes the question for this turn. This is the hero input of the demo: technicians often have dirty hands and are on a ladder, so speaking beats typing. The transcript is shown back to them so they can see what was heard.

**Constraints / preconditions:**
- The chat page (`frontend/app/page.tsx`) is open in a browser that supports `MediaRecorder` (Chrome Android, Safari iOS 14.5+, desktop Chrome/Edge/Firefox).
- Page is served from `localhost` or HTTPS (browsers block the mic on plain HTTP).
- Mic permission granted by the user.
- `GROQ_API_KEY` is set (voice transcription needs Groq). In DEMO_MODE, see UC-16: voice is disabled.
- Backend reachable at `NEXT_PUBLIC_API_URL`.
- No other `/chat` request from this tab is in flight (the input bar is disabled while streaming).

**Trigger:** Technician taps `MicButton` (start), then taps it again (stop) or the 30 s limit is reached.

**Inputs:**
- `audio`: one file, MIME in `AUDIO_MIME_ALLOWED`, duration 0.5–30 s (enforced by `recorder.ts`), size ≤ 5 MB (enforced by backend).
- `session_id`: UUID v4 string.
- `company`: slug, regex `^[a-z0-9][a-z0-9_]{0,38}[a-z0-9]$`, default `demo`.
- `history`: JSON string, array of turns (Appendix A.1), ≤ 6 turns, ≤ 4000 chars.
- Sent as `multipart/form-data` to `POST /chat`. `text` must be absent or empty.

**Main flow:**
1. `MicButton.tsx` calls `recorder.start()` in `lib/recorder.ts`, which requests `getUserMedia({audio: true})` and picks the first supported MIME of `audio/webm;codecs=opus`, `audio/mp4`, `audio/ogg`.
2. UI shows the recording state: button turns red, label `Listening... (tap to send)`, countdown ring from 30 s.
3. On stop (tap or 30 s), `recorder.stop()` returns a `Blob`. If shorter than 0.5 s, it is discarded (edge case 1).
4. `lib/api.ts` `postChat({audio, session_id, company, history})` POSTs multipart to `/chat`.
5. `routes/chat.py` validates size, MIME and company (errors before streaming return JSON, Appendix A.5).
6. `pipeline/orchestrator.py` `run_chat_turn()` calls `pipeline/stt.py` `transcribe(audio_bytes, mime)`: Groq `audio.transcriptions.create(model="whisper-large-v3", response_format="verbose_json", temperature=0, prompt="AC repair. Error codes like E4, E1, F0, H6, CH05. Compressor, PCB, capacitor, gas, indoor unit, outdoor unit.")`, timeout 15 s. No language is forced.
7. `stt.py` normalises the transcript (`core/text_norm.py`) and runs empty/hallucination checks (edge cases 2–3).
8. Orchestrator emits the `meta` SSE event with `transcript` and `stt_language`, then continues with UC-03.
9. Frontend renders a `TranscriptBubble` with the transcript as the technician's message.

**Expected behaviour:**
- While recording: red `MicButton`, label `Listening... (tap to send)`, 30 s countdown.
- After stop: button shows a spinner, label `Transcribing...`, input bar disabled.
- Within 2.5 s p50 of stop, the `meta` event arrives and a right-aligned `TranscriptBubble` shows the transcript text with a small mic icon.
- Response: HTTP `200`, `Content-Type: text/event-stream`, first event `meta` (Appendix A.2).
- Total latency to first `step` event ≤ 6 s p50.

**Acceptance criteria:**
- [ ] Given mic permission is granted, when I tap the mic, speak "AC mein E4 error aa raha hai" and tap again, then a transcript bubble containing "E4" (or "E 4") appears within 3 s.
- [ ] Given I speak for 30 s, then recording stops automatically at 30 s and the audio is sent.
- [ ] Given a 6 MB audio file is POSTed directly, then `/chat` returns `413` with code `AUDIO_TOO_LARGE` and no stream.
- [ ] Given a `.txt` file is POSTed as `audio`, then `/chat` returns `415` `UNSUPPORTED_AUDIO`.
- [ ] Given Whisper returns an empty string, then the stream emits `error` with code `EMPTY_TRANSCRIPT` and no step.
- [ ] Given iOS Safari, then the recorder uses `audio/mp4` and transcription succeeds.

**Edge cases:**
1. **Tap and release under 0.5 s (accidental tap).** Blob discarded on the client, nothing sent. Toast: `Too short. Tap the mic and speak.`
2. **Empty transcript or silence.** Whisper returns `""` or only punctuation, or average `no_speech_prob` > 0.6. Stream emits `error` `EMPTY_TRANSCRIPT`. UI: `Couldn't hear that clearly. Speak again or type.` and focuses `TextInput`.
3. **Whisper hallucination on noise** ("Thank you for watching", "Subtitles by...", "धन्यवाद" alone). `stt.py` checks the normalised transcript against `HALLUCINATION_PHRASES` (list in `stt.py`); a full match counts as empty → same as edge case 2.
4. **Noisy site audio (compressor running, traffic).** No denoising. If a transcript comes back, it is used as is and shown in the bubble, so the technician can see a mishearing and retype. If it is empty, edge case 2.
5. **Misheard error code ("E four", "ई 4", "e-4").** Transcript is passed unchanged; UC-03 regex canonicalises it to `E4`. The bubble shows the raw transcript.
6. **Code-mixed Hinglish in Devanagari or Roman script.** No forced language, so Whisper may return either script. Accepted as is; `stt_language` is informational only. The reply language follows the draft LLM's detection (UC-06).
7. **Mic permission denied or no mic.** `getUserMedia` throws. `MicButton` becomes grey with a slash; toast `Microphone permission was denied. Type your question instead.`; `TextInput` gets focus. No request sent.
8. **Groq 429 on Whisper.** `groq_client.py` retries once after `min(retry-after, 3 s)`. Second 429: `error` event `RATE_LIMITED`, message `Server is busy. Try again in 10 seconds.`, `retryable: true`. Retry button resends the same audio blob (kept in memory until the turn succeeds).
9. **Whisper timeout (> 15 s) or 5xx.** `error` event `STT_FAILED`: `Couldn't convert speech to text. Speak again or type.`, retryable.
10. **Network drop during upload.** `fetch` rejects before any event. ErrorToast `No network. Check your connection and send again.` with retry; blob kept.
11. **Tap mic while a previous answer is streaming.** Mic is disabled (`aria-disabled`) until `done` or `error` arrives. Any TTS playing is cancelled when a new recording starts.

**Error states:**

| Situation | HTTP | Code | User-facing message |
|---|---|---|---|
| Audio > 5 MB | 413 | `AUDIO_TOO_LARGE` | `Recording is too long. Keep it under 30 seconds.` |
| Wrong MIME | 415 | `UNSUPPORTED_AUDIO` | `This audio format is not supported. Type your question instead.` |
| Both `audio` and `text` empty | 400 | `EMPTY_INPUT` | `Nothing was said or typed.` |
| Empty / hallucinated transcript | 200 (SSE `error`) | `EMPTY_TRANSCRIPT` | `Couldn't hear that clearly. Speak again or type.` |
| Whisper failed / timeout | 200 (SSE `error`) | `STT_FAILED` | `Couldn't convert speech to text. Speak again or type.` |
| Groq rate limited | 200 (SSE `error`) | `RATE_LIMITED` | `Server is busy. Try again in 10 seconds.` |
| Voice in DEMO_MODE | 200 (SSE `error`) | `STT_UNAVAILABLE` | `Voice is off in demo mode. Tap a demo question below or type.` |
| Mic denied (client only) | n/a | n/a | `Microphone permission was denied. Type your question instead.` |

**Dependencies:** Groq Whisper API; UC-03 onward (the transcript feeds the pipeline); UC-08 (stream); UC-16 (DEMO_MODE disables voice).

**Out of scope for this use case:** Noise suppression, voice activity detection, wake words, streaming (partial) transcription, speaker identification, storing audio on the server (audio is never written to disk).

---

## UC-02: Ask by typed text

**Actor:** Technician

**Description:** The technician types the problem into the text box and sends it. This is the fallback when the mic is denied, the site is too noisy, voice fails, or the technician prefers typing. It is also the only input in DEMO_MODE. Typed input skips Whisper and enters the same pipeline at UC-03.

**Constraints / preconditions:**
- Chat page open; backend reachable.
- `GROQ_API_KEY` set, OR DEMO_MODE active (then UC-16 handles the turn).
- No `/chat` request in flight from this tab.

**Trigger:** Technician taps `Send` in `TextInput`, or presses Enter.

**Inputs:**
- `text`: UTF-8 string, 1–500 chars after trimming, any script.
- `session_id`, `company`, `history`: as UC-01.
- Sent as `multipart/form-data` to `POST /chat` with `audio` absent.

**Main flow:**
1. `TextInput.tsx` trims the text; if empty, the send button stays disabled.
2. The client caps input at 500 chars (`maxLength`), with a counter shown after 400.
3. `lib/api.ts` `postChat({text, session_id, company, history})`.
4. `routes/chat.py` validates: `text` non-empty, ≤ 500 chars, `audio` absent.
5. `orchestrator.run_chat_turn()` skips `stt.py`, sets `transcript = normalise(text)` and `input_mode = "text"`, emits `meta`, continues with UC-03.
6. Frontend renders `TranscriptBubble` immediately (optimistic) with a keyboard icon.

**Expected behaviour:**
- Bubble appears instantly on send; input clears and is disabled until `done`/`error`.
- HTTP `200` `text/event-stream`; `meta.input_mode = "text"`, `meta.transcript` equals the trimmed text.
- First `step` event ≤ 4 s p50.

**Acceptance criteria:**
- [ ] Given I type "E4 error aa raha hai" and tap Send, then my bubble shows immediately and a step streams within 4 s.
- [ ] Given I type only spaces, then Send stays disabled.
- [ ] Given a 501-char `text` is POSTed directly, then `/chat` returns `400` `TEXT_TOO_LONG`.
- [ ] Given both `audio` and `text` are sent, then `/chat` returns `400` `AMBIGUOUS_INPUT`.
- [ ] Given Devanagari input "एसी में ई4 एरर", then the reply is in Devanagari Hindi.

**Edge cases:**
1. **Only an error code typed ("E4").** Valid. UC-03 extracts `E4`; if model is missing the pipeline still answers when retrieval is strong, or asks ONE follow-up (UC-11).
2. **Emoji or punctuation only ("??", "🙏").** After normalisation no letters/digits remain → `400` `EMPTY_INPUT`: `Nothing was said or typed.`
3. **Paste of 2000 chars (e.g. whole manual paragraph).** Client truncates at 500 by `maxLength`; direct API call gets `400` `TEXT_TOO_LONG`: `Keep your question under 500 characters.`
4. **Roman-script Tamil / Telugu ("AC la E1 error varudhu").** Accepted; draft LLM detects language and replies in the same script.
5. **Double-tap send.** Button disabled on first tap; only one request.
6. **Network drop before stream starts.** ErrorToast `No network. Check your connection and send again.` with retry; typed text is restored in the input box.
7. **HTML/script injection (`<script>`).** Rendered as plain text by React (no `dangerouslySetInnerHTML` anywhere). Backend treats it as text.

**Error states:**

| Situation | HTTP | Code | User-facing message |
|---|---|---|---|
| Empty after trim | 400 | `EMPTY_INPUT` | `Nothing was said or typed.` |
| > 500 chars | 400 | `TEXT_TOO_LONG` | `Keep your question under 500 characters.` |
| Both audio and text | 400 | `AMBIGUOUS_INPUT` | `Either speak or type, not both.` |
| Network error | n/a | n/a | `No network. Check your connection and send again.` |

**Dependencies:** UC-03 to UC-08; UC-16 in DEMO_MODE.

**Out of scope for this use case:** Autocomplete, spell correction, transliteration keyboards, message editing after send.

---

## UC-03: Extract model number and error code

**Actor:** System

**Description:** Before searching, `pipeline/extract.py` pulls the AC model number and the error code out of the question with deliberately loose regexes. These become a Chroma metadata filter so retrieval lands on the exact error-code section of the right manual. Speech-to-text and typing are messy ("E 4", "e-4", "E four", "ई 4"), so the regex canonicalises all of them to `E4`. Extraction never blocks the pipeline: a miss just means an unfiltered search.

**Constraints / preconditions:**
- A transcript or typed text exists for this turn (UC-01 or UC-02).
- The active company collection exists (so known models can be read from its collection metadata `models`).

**Trigger:** `orchestrator.run_chat_turn()` calls `extract_entities(text, history, company)` right after `meta` is built.

**Inputs:**
- `text`: normalised transcript (≤ 500 chars).
- `history`: earlier turns (used to carry forward a model/code mentioned earlier).
- `known_models`: list from the collection metadata `models` (comma-separated string set at ingest, UC-14).

**Main flow:**
1. `text_norm.normalise()` maps Devanagari digits (०–९) to ASCII and Devanagari letter names to Latin: `ई`/`इ`→`E`, `एफ`→`F`, `एच`→`H`, `पी`→`P`, `यू`→`U`, `सीएच`→`CH`, `एल`→`L`.
2. Number words are mapped to digits only when they directly follow a code letter: English `zero..twenty`, Hindi `ek, do, teen, char/chaar, paanch, chhe/chhah, saat, aath, nau, das` and Devanagari `एक, दो, तीन, चार, पांच/पाँच, छह, सात, आठ, नौ, दस`.
3. Error code regex (case-insensitive): `(?<![A-Za-z])(CH|EC|E|F|H|P|U|L)[\s\-\.:]*0*(\d{1,2})(?!\d)`. Canonical form: uppercase letters + integer without leading zeros (`e-04` → `E4`, `ch 05` → `CH5`). The same canonicaliser is used at ingest (UC-14) so both sides match.
4. If several codes match, pick the one preceded within 15 chars by `error|code|err|एरर|कोड|aa raha|dikha|blink`; else the last one in the text.
5. Model regex on the uppercased text: tokens of 5–20 chars from `[A-Z0-9\-/]` that contain at least one letter and one digit, excluding units (`\d+(V|HZ|W|TON|KW|A)$`, `R\d{2,3}A?`) and anything matching the error-code pattern.
6. A model candidate is "known" if `rapidfuzz.fuzz.ratio` (after stripping `-` and `/`) against any `known_models` entry is ≥ 85; it is then replaced by the known spelling.
7. If no code/model in this turn, take the most recent `entities` from `history` (carry-forward), so "abhi bhi aa raha hai" still filters on `E4`.
8. Build the Chroma `where` filter: `{"ec_E4": true}`, `{"m_<MODELSLUG>": true}` (only for known models), or `{"$and": [both]}`. `MODELSLUG` = known model with non-alphanumerics removed.
9. Return `Entities{model: str|null, model_known: bool, error_code: str|null, source: "turn"|"history"|"none", where: dict|null}`; values are added to the `meta` event.

**Expected behaviour:**
- Runs in < 5 ms; no network.
- `meta` event contains `"entities": {"model": "AR18TY3QBUA", "model_known": true, "error_code": "E4", "source": "turn"}`.
- The UI shows two small chips under the transcript bubble when present: `Model: AR18TY3QBUA` and `Error: E4`.

**Acceptance criteria:**
- [ ] `extract("E 4 aa raha hai")`, `("e-4")`, `("E four")`, `("ई 4")`, `("E04")`, `("error code e4")` all return `error_code == "E4"`.
- [ ] `extract("CH 05 blink kar raha")` returns `CH5`.
- [ ] `extract("230V supply hai, 1.5 ton AC")` returns no model and no code.
- [ ] `extract("model AR18-TY3 E1")` with known model `AR18TY3QBUA` (fuzzy) returns that known model; with no known match returns `model_known: false` and the filter excludes the model.
- [ ] Given history entity `E4` and current text "abhi bhi aa raha hai", then `error_code == "E4"`, `source == "history"`.

**Edge cases:**
1. **"E four" vs "E for" vs "ek"** (Whisper writes "E for"). `for` is in the English number map as `4` only after a code letter. `extract("E for")` → `E4`. Plain "for" elsewhere is untouched.
2. **False positive from ordinary words** ("PCB 2 baar check kiya", "H2O"). `PCB` is not a code-letter group because of the `(?<![A-Za-z])` lookbehind plus a lookahead requiring the letter group to stand alone; `H2O` has a trailing letter so `(?!\d)` passes but a post-filter rejects codes followed directly by a letter. Unit tests cover both.
3. **Two codes in one sentence** ("pehle E1 tha ab E4"). Rule 4: the last code wins (`E4`) unless an earlier one is preceded by a trigger word. `meta.entities.all_codes` lists both for debugging.
4. **Unknown model** (not in collection). `model_known: false`; filter uses only the error code; the model is still passed to the draft LLM as context. No error shown.
5. **Code exists but is not in any chunk metadata** (manual uses "E-04" in a table PyMuPDF flattened oddly). Filtered search returns 0 → unfiltered fallback (UC-04). `meta.filter_used = "unfiltered_fallback"`.
6. **Language switch mid-session** (turn 1 Hinglish "E4", turn 2 Tamil without a code). Carry-forward from history still gives `E4`.
7. **Number without letter** ("error 4 aa raha hai"). Not extracted as a code (too ambiguous). `error_code: null`; if retrieval is weak, UC-11 asks `What is the full code on the display? For example E4 or F1.`

**Error states:** None user-facing. Any exception inside `extract_entities` is logged and treated as "no entities" (unfiltered search). It never fails the turn.

**Dependencies:** UC-01/UC-02 (text); UC-14 (same canonicaliser, `ec_*`/`m_*` metadata, collection `models`).

**Out of scope for this use case:** Reading codes from photos, a model-number database outside the ingested manuals, LLM-based entity extraction.

---

## UC-04: Retrieve manual chunks

**Actor:** System

**Description:** The technician's words are turned into short English search keywords by the LLM (no separate translation step), embedded locally with multilingual-e5-small, and searched in the company's Chroma collection. The metadata filter from UC-03 is tried first; if it returns nothing, the same search runs unfiltered. Chunks below 0.70 similarity are dropped, and the best score decides whether retrieval is weak (< 0.80) and needs the web fallback.

**Constraints / preconditions:**
- At least one manual is ingested into `company_<company>` (the shipped `company_demo` satisfies this on a fresh clone).
- `core/embeddings.py` model is loaded (warmed at startup in `main.py`).
- For keyword rewrite: `GROQ_API_KEY` set. Without it the live pipeline does not run (DEMO_MODE, UC-16).

**Trigger:** `orchestrator.run_chat_turn()` after UC-03.

**Inputs:**
- `text` (normalised transcript), `history` (last 6 turns), `entities` (UC-03), `company` slug.

**Main flow:**
1. `rewrite.py` `rewrite_query()` calls `GROQ_REWRITE_MODEL` with `prompts/rewrite.txt`, JSON mode, `temperature=0`, `max_tokens=60`, timeout 20 s. Input: current text, entities, and the last 2 turns' questions and step texts. Output: `{"keywords": "<= 12 English words"}`. Example: "abhi bhi E4 aa raha hai, filter saaf kar diya" → `"E4 error persists after cleaning filter next check indoor fan sensor"`.
2. If rewrite fails (timeout, invalid JSON, 5xx after one retry), use the original text as the query (e5 is multilingual) and set `meta.rewrite_fallback = true`.
3. Query string = `"query: " + keywords + (" " + error_code if present)`; `embeddings.embed_query()` returns a normalised 384-dim vector.
4. `chroma_store.get_collection(company)`; if missing → `UNKNOWN_COMPANY` error.
5. If `entities.where` is set: `collection.query(query_embeddings=[v], n_results=5, where=where, include=["documents","metadatas","distances"])`. `filter_used` = `"model+code"`, `"code"` or `"model"`.
6. If the filtered query returns 0 chunks (or no filter existed), run the same query without `where`. `filter_used` = `"unfiltered_fallback"` or `"none"`.
7. Convert distance to similarity `1 - d`; drop chunks with similarity < `MIN_CHUNK_SIM` (0.70).
8. `weak = (no chunks left) or (best similarity < WEAK_SIM_THRESHOLD 0.80)`.
9. Return `RetrievalResult{keywords, chunks: [{id, text, manual_name, page, section, similarity}], best_sim, weak, filter_used}`; `meta` gets `keywords`, `filter_used`, `best_sim`.

**Expected behaviour:**
- Embedding + Chroma query < 150 ms on a laptop CPU; rewrite < 700 ms p50.
- Nothing visible to the technician except the meta chips; in dev builds a collapsible `Debug` row under the bubble shows `keywords · filter_used · best_sim`.

**Acceptance criteria:**
- [ ] Given the demo manual has an E4 section and the question "E4 aa raha hai", then the top chunk has metadata `ec_E4 = true` and similarity ≥ 0.80.
- [ ] Given entities `E99` that no chunk has, then the filtered query returns 0, the unfiltered query runs, and `filter_used == "unfiltered_fallback"`.
- [ ] Given the rewrite LLM times out, then retrieval still runs on the original text and `meta.rewrite_fallback == true`.
- [ ] Given `company = "nosuch"`, then `/chat` returns `404` `UNKNOWN_COMPANY` before streaming.
- [ ] Given all chunks score below 0.70, then `chunks == []` and `weak == true`.

**Edge cases:**
1. **No chunks found at all** (question unrelated to the manual). `chunks = []`, `weak = true` → UC-05 web fallback; if that also gives nothing, UC-12 refusal.
2. **Code-mixed Hinglish with slang** ("thanda nahi kar raha, gas khatam lag rahi"). Rewrite produces `"AC not cooling low refrigerant gas check"`; safety terms are kept so UC-07 still fires.
3. **Rewrite LLM returns a non-English or empty string.** If `keywords` is empty or > 25 words, fall back to original text (step 2).
4. **Collection exists but is empty** (a company created with a failed ingest). Treated as no chunks → web fallback / refusal. `meta.collection_count = 0` for debugging.
5. **Concurrent `/chat` requests during an `/ingest` on the same collection.** Chroma `PersistentClient` is a process-wide singleton and is safe for concurrent reads; ingest holds a per-collection `threading.Lock` only around `upsert` (a thread lock, because ingest runs in a worker thread). A query during upsert sees either the old or new state; it never errors.
6. **Model filter excludes the right manual** (technician gave the wrong model). Filtered results are weak but non-empty, so no fallback is triggered. Mitigation decision: if the filtered best similarity < 0.80 AND the filter included a model, re-run with code-only filter, then unfiltered, and keep whichever set has the higher best similarity.
7. **Very long session** (turn 15). Only the last 2 turns feed the rewrite, so the prompt stays small.

**Error states:**

| Situation | HTTP | Code | User-facing message |
|---|---|---|---|
| Company slug invalid | 400 | `INVALID_COMPANY` | `Invalid company name.` |
| Company collection missing | 404 | `UNKNOWN_COMPANY` | `No manual found for this company. Upload a manual first.` |
| Chroma read error (corrupt `chroma_db`) | 200 (SSE `error`) | `INDEX_UNAVAILABLE` | `The manual index could not be loaded. Tell your admin.` |

**Dependencies:** UC-03; UC-14 (index contents); Groq (rewrite); local e5 model; Chroma.

**Out of scope for this use case:** Re-ranking models, hybrid BM25 search, query expansion beyond the single rewrite, cross-company search.

---

## UC-05: Fall back to web search

**Actor:** System

**Description:** When the manual retrieval is weak (best similarity < 0.80 or nothing left after the 0.70 floor), the pipeline asks Tavily for up to 3 web results using the English keywords. Web results are added as extra sources alongside any manual chunks, never replacing them. Every step later drafted from a web source is labelled `⚠ Not in official manual` with source name and URL. If Tavily is unavailable for any reason, the step is skipped silently and the pipeline continues.

**Constraints / preconditions:**
- UC-04 returned `weak == true`.
- `WEB_ENABLED` (`TAVILY_API_KEY` set). Otherwise UC-17 applies.
- Live mode (not DEMO_MODE).

**Trigger:** `orchestrator.run_chat_turn()` sees `retrieval.weak == true`.

**Inputs:** `keywords` (from UC-04), `error_code`, `model`.

**Main flow:**
1. `web.py` `web_search()` builds the query: `f"{keywords} air conditioner {model or ''} {error_code or ''} troubleshooting"` (collapsed whitespace, ≤ 400 chars).
2. Calls `TavilyClient.search(query, search_depth="basic", max_results=3, include_answer=False, include_raw_content=False)` in a thread with a 6 s timeout.
3. Drops results with empty `content` or `content` < `WEB_CONTENT_MIN_CHARS` (80); truncates `content` to `WEB_CONTENT_MAX_CHARS` (1500). No page is ever fetched or scraped (0b.5).
4. Each kept result becomes `WebResult{id: "W1".."W3", title, url, domain, content}`; `domain` is `urlparse(url).netloc` without `www.`.
5. Sets `meta.web_used = true` (sent in a second `meta_update` event, Appendix A.2) and passes results to UC-06.
6. On ANY exception (timeout, 401, 429, 432 plan limit, 5xx, DNS), log `web_search_failed` with status and return `[]`, `meta.web_used = false`, `meta.web_error = "<code>"`.

**Expected behaviour:**
- Adds ≤ 6 s worst case, ~1.5 s typical.
- No UI change until a web-sourced step streams; then that step shows `WebSourceCard` (UC-08).

**Acceptance criteria:**
- [ ] Given best similarity 0.65 and a valid Tavily key, then Tavily is called once with `max_results=3`.
- [ ] Given best similarity 0.86, then Tavily is NOT called.
- [ ] Given Tavily raises a timeout, then the turn continues and the result is the same as having no web results.
- [ ] Given Tavily returns 3 results, then the draft prompt contains sources `W1`, `W2`, `W3` with their URLs.

**Edge cases:**
1. **Tavily out of credits (HTTP 432) or rate limited (429).** Return `[]`; continue. If there are no manual chunks either, UC-12 refusal. Technician sees only the refusal, never a Tavily error.
2. **Tavily down / timeout > 6 s.** Same as 1.
3. **Results are forum posts with unsafe advice** ("bypass the thermal fuse", "short the capacitor with a screwdriver"). Drafting may use them, but UC-07 safety layer replaces the step with `WEB_SAFETY_TEXT`; the instruction text is not shown.
4. **Results are for a different brand/appliance.** Allowed as sources; the draft prompt instructs the LLM to ignore sources not about AC units. Any step still carries the ⚠ label, so the technician knows it is not the manual.
5. **Results in Hindi or other languages.** Accepted; the quote is copied from that text and verified the same way.
6. **Duplicate URLs.** Deduplicated by URL before numbering.
7. **Manual chunks exist but are weak (0.72) and web is strong.** Both are passed; the draft prompt says manual sources take priority when they answer the question.

**Error states:** None user-facing. Web failure is never shown as an error; its effect is at most a refusal (UC-12).

**Dependencies:** UC-04; Tavily API; UC-17 when the key is missing; UC-06, UC-07.

**Out of scope for this use case:** Scraping full pages, domain allow-lists, ranking web sources, caching web results.

---

## UC-06: Draft and verify a cited step

**Actor:** System

**Description:** The draft LLM writes up to 3 candidate steps in the technician's own language and script, using ONLY the retrieved manual chunks and web results. Every candidate must carry a short quote copied from one source and the id of that source. Code in `verify.py` then checks that the quote really appears in that source's text (normalised, fuzzy ≥ 90); a candidate that fails is dropped and never shown. The first verified candidate becomes this turn's step (`MAX_STEPS_PER_TURN = 1`); the others are backups.

**Constraints / preconditions:**
- `GROQ_API_KEY` set (live mode).
- UC-04 (and UC-05 if weak) produced at least one source. If zero sources: skip drafting and go to UC-12 refusal.

**Trigger:** `orchestrator.run_chat_turn()` after retrieval (and web fallback) completes.

**Inputs:**
- `question` (normalised transcript), `history` (≤ 6 turns: question, shown step text, source ids, technician's report), `entities`, `chunks` labelled `M1..M5` (text, manual_name, page, section), `web` labelled `W1..W3` (title, url, content).

**Main flow:**
1. `draft.py` builds messages from `prompts/draft.txt`. Key rules in the system prompt:
   - Use ONLY the numbered sources. Do not use outside knowledge.
   - Reply in the same language and script as the technician's LATEST message; return its tag in `language`.
   - Each step is ONE physical action, ≤ 300 chars, no numbering.
   - Each step has `quote`: 20–250 chars copied character-for-character from the cited source (in the source's language, usually English) and `source_id` (`M1`…`W3`).
   - Prefer manual sources; use web only if no manual source covers it.
   - Do not repeat a step already given in history unless the technician says they could not do it.
   - If the technician reports the problem is fixed, return `resolved: true` and no steps.
   - If the error code AND model are both unknown and sources do not clearly match, return `needs_followup: true` and ONE `followup_question` (UC-11).
   - If sources do not answer the question, return `steps: []`.
2. Call `GROQ_DRAFT_MODEL`, JSON mode (`response_format={"type":"json_object"}`), `temperature=0.2`, `max_tokens=700`, timeout 20 s. Parse into `DraftResult` (Appendix A.4). On invalid JSON: one retry with an appended "Return valid JSON only" message; second failure → `LLM_FAILED`.
3. For each candidate in order, `verify.verify_step(step, sources)`:
   - `source_id` must exist in the turn's sources, else fail `unknown_source`.
   - `nq = normalise(quote)`, `ns = normalise(source.text)`. `normalise` = NFKC, lowercase, curly quotes → straight, all dashes → `-`, remove soft hyphens and `-\n` line-break hyphenation, collapse all whitespace to one space, strip bullets (`•▪●◦-` at line start).
   - Length check: 20 ≤ len(nq) ≤ 250 and ≥ 4 words, else fail `quote_length`.
   - `rapidfuzz.fuzz.partial_ratio(nq, ns) >= 90`, else fail `quote_mismatch`.
   - Pass → attach source metadata (manual name, page, section, chunk id, or web title/url/domain) and the exact matched substring from the source (via `rapidfuzz.fuzz.partial_ratio_alignment`) as `quote_display`.
4. Each passed step goes to UC-07, then is streamed (UC-08) immediately; stop after `MAX_STEPS_PER_TURN` streamed steps.
5. Count failures in `done.dropped_steps` and log each failure reason with the quote and source id.
6. If every candidate fails and `needs_followup`/`resolved` are false → UC-12 refusal with `reason = "all_steps_unverified"`.

**Expected behaviour:**
- Draft call ≤ 2.5 s p50 on Groq.
- What streams is a `step` event (Appendix A.2) whose `quote` is the substring actually found in the source, so the citation card shows real manual text.
- The technician never sees a dropped step or any sign of verification internals.

**Acceptance criteria:**
- [ ] Given a candidate whose quote is copied exactly from M1, then it passes and its step event has `source.type == "manual"` and the M1 page number.
- [ ] Given a quote that differs only in case, whitespace, curly quotes or a line-break hyphen, then it passes.
- [ ] Given a quote paraphrased ("clean the air filter monthly" vs source "Clean the air filters every two weeks"), then it fails with `quote_mismatch`.
- [ ] Given candidate 1 fails and candidate 2 passes, then exactly one step is streamed (candidate 2) and `done.dropped_steps == 1`.
- [ ] Given all 3 fail, then a `refusal` event with `reason == "all_steps_unverified"` is emitted and no `step`.
- [ ] Given the technician wrote in Devanagari, then `step.text` is in Devanagari and `meta_update.language == "hi"`.

**Edge cases:**
1. **Quote verification fails on all steps.** Refusal (UC-12) with the standard refusal text. No partial or unverified content shown.
2. **LLM cites `M4` but only 3 chunks exist.** Fails `unknown_source`; dropped.
3. **LLM translates the quote into Hindi** (source is English). Fuzzy score is low → dropped. The prompt says "quote stays in the source's language"; this is the most likely failure, hence 3 candidates.
4. **Quote spans two chunks** (overlap boundary). Chunks overlap by 150 chars, so most quotes fit in one; if not, it fails and a backup candidate is used.
5. **Groq 429 on the draft call.** One retry after `min(retry-after, 3 s)`; then `error` event `RATE_LIMITED` (`Server is busy. Try again in 10 seconds.`), retryable. Nothing else is shown for the turn.
6. **Draft timeout (> 20 s) or 5xx.** `error` event `LLM_FAILED`: `Something went wrong while preparing the answer. Try again.`
7. **Technician switches language mid-session** (Hinglish → Tamil). The prompt keys on the LATEST message only, so the reply switches to Tamil from that turn; earlier steps stay as they were.
8. **Source text is a table flattened oddly by PyMuPDF** ("E4 Indoor coil sensor error Check sensor"). The LLM copies a fragment; partial_ratio handles extra/missing spaces after normalisation.
9. **LLM output contains steps beyond the sources (hallucinated "check the gas pressure at 150 psi").** Its quote will not match any source → dropped.

**Error states:**

| Situation | HTTP | Code | User-facing message |
|---|---|---|---|
| Draft rate limited | 200 (SSE `error`) | `RATE_LIMITED` | `Server is busy. Try again in 10 seconds.` |
| Draft failed / invalid JSON twice / timeout | 200 (SSE `error`) | `LLM_FAILED` | `Something went wrong while preparing the answer. Try again.` |
| Whole turn > 35 s | 200 (SSE `error`) | `TIMEOUT` | `This took too long. Try again.` |

**Dependencies:** UC-04, UC-05 (sources); Groq; UC-07 (safety on each passed step); UC-08 (streaming); UC-11, UC-12.

**Out of scope for this use case:** Checking that the step TEXT faithfully paraphrases the quote (only the quote is verified), multi-step plans per turn beyond `MAX_STEPS_PER_TURN`, LLM self-critique loops.

---

## UC-07: Apply safety layer

**Actor:** System

**Description:** AC repair involves mains voltage, charged capacitors and pressurised refrigerant, so every verified step is checked against a fixed safety keyword list. A hit on any step (or on the technician's question) shows the fixed `SAFETY_BANNER` above the answer. If a WEB-sourced step touches a safety topic, its instruction is NOT shown: the card shows only `WEB_SAFETY_TEXT` plus the source, so unverified web advice on dangerous work never reaches the technician as an instruction. Manual-sourced safety steps are shown normally with the banner.

**Constraints / preconditions:**
- `data/safety_keywords.json` loaded at startup (missing file = startup failure, see error states).
- A verified step exists (UC-06), or the question text is available.

**Trigger:** `orchestrator.run_chat_turn()` calls `safety.apply_safety(step, question)` for each verified step before streaming it.

**Inputs:**
- `step.text`, `step.quote_display`, `step.source.type`, and the turn's `question` text.
- Keyword list (decision, stored in `safety_keywords.json`, matched on normalised text, whole-word for Latin terms, substring for Devanagari):
  - English: `high voltage`, `voltage`, `230v`, `240v`, `mains`, `live wire`, `live`, `capacitor`, `discharge`, `refrigerant`, `gas`, `r32`, `r410a`, `r22`, `r290`, `gas charging`, `leak`, `brazing`, `welding`, `compressor terminal`, `electric shock`, `earthing`, `pcb`, `short circuit`, `fuse bypass`, `pressure`
  - Hinglish: `current`, `karant`, `bijli`, `jhatka`, `gas bharna`, `gas khatam`, `taar`, `nanga taar`
  - Devanagari: `करंट`, `बिजली`, `झटका`, `गैस`, `कैपेसिटर`, `वोल्टेज`, `तार`

**Main flow:**
1. `safety.is_safety_topic(text)` returns the list of matched keywords on `normalise(step.text + " " + step.quote_display)`.
2. If any keyword matches in the step OR the question: set `turn.safety = true`. The first time this happens in a turn, emit `warning` event `{type: "safety", text: SAFETY_BANNER, keywords: [...]}` BEFORE the step event.
3. If the step's source is `web` and it matched: set `step.safety_restricted = true`, replace `step.text` with `WEB_SAFETY_TEXT` (from the locale catalogue, Localisation in Part 0), keep source title/URL, and drop the quote from display.
4. Manual steps: unchanged, `safety_restricted = false`.
5. Return the possibly modified step to the stream (UC-08).

**Expected behaviour:**
- `SafetyBanner` component: red background, white text, ⚠ icon, sticky at the top of that answer block, text exactly `SAFETY_BANNER`. Shown once per turn.
- A restricted web step shows a `StepCard` with amber border, text `⚠ Web suggestion on a safety topic. Verify with the manual or a supervisor.` and a `WebSourceCard` with the site name and URL. TTS reads only that text.
- Adds < 2 ms per step.

**Acceptance criteria:**
- [ ] Given a manual step "Discharge the capacitor before touching the PCB", then a `warning` event precedes the `step` event and the step text is shown unchanged.
- [ ] Given a web step mentioning "refrigerant", then the streamed `step.text` equals `WEB_SAFETY_TEXT` and `safety_restricted == true`.
- [ ] Given a web step "Clean the indoor filter", then no warning and the text is shown.
- [ ] Given the question "gas khatam ho gayi kya?" and a non-safety manual step, then the banner still shows (question matched).
- [ ] Given two safety steps in one turn, then exactly one `warning` event is sent.

**Edge cases:**
1. **"live" false positives** ("live demo", "delivery"). Whole-word matching means "delivery" does not match; "live demo" does match. Decision: accept the false positive (an extra banner is harmless).
2. **Unsafe web advice** ("short the capacitor terminals with a screwdriver to discharge"). Matches `capacitor` → restricted; the instruction is never displayed or spoken.
3. **Safety step in Devanagari** ("कैपेसिटर को डिस्चार्ज करें"). Devanagari substring list matches; banner shown.
4. **Refusal turn on a safety topic** (no step). The banner is still shown above the refusal if the question matched, because the technician is about to try something risky alone.
5. **Follow-up question turn** (UC-11) on a safety topic. Banner shown if the question matched.
6. **DEMO_MODE** cached answers already contain their `warning` events (UC-16); the safety layer is not re-run.

**Error states:**

| Situation | HTTP | Code | User-facing message |
|---|---|---|---|
| `safety_keywords.json` missing or invalid at startup | n/a (server fails to start) | n/a | Console: `FATAL: data/safety_keywords.json missing or invalid` |

The safety layer has no runtime user-facing errors; any exception during matching is treated as a match (fail safe: show the banner, restrict web steps).

**Dependencies:** UC-06 (verified steps); UC-08 (stream order); `messages.py` for `WEB_SAFETY_TEXT`.

**Out of scope for this use case:** LLM-based safety classification, blocking manual steps, per-step lockout/tagout checklists, regional electrical code checks.

---

## UC-08: Stream the step with its source

**Actor:** Technician

**Description:** The backend streams each turn as Server-Sent Events over the `/chat` response, so the technician sees progress immediately and each verified step appears as soon as it passes verification. Every manual step carries a `CitationCard` (manual name, page, section, exact quote); every web step carries a `WebSourceCard` with `⚠ Not in official manual`, site name and URL. This source tag on each step replaces any separate "is this in the manual?" button.

**Constraints / preconditions:**
- A `/chat` request has passed validation (UC-01/UC-02).
- The browser supports `fetch` streaming (`ReadableStream`), which all target browsers do. `EventSource` is NOT used because it cannot POST.

**Trigger:** `routes/chat.py` returns `StreamingResponse(orchestrator.run_chat_turn(...), media_type="text/event-stream")`.

**Inputs:** The async generator of events from `orchestrator.py` (event names and payloads in Appendix A.2).

**Main flow:**
1. Response headers: `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`, `Connection: keep-alive`.
2. Event order for a normal turn: `meta` → (`meta_update`) → (`warning`) → `step` (×1) → `done`. Alternatives: `followup`, `refusal`, `resolved` or `error` replace `step`; `done` is always last, except after `error`, which ends the stream.
3. `sse.py` `format_event(name, payload)` writes `event: <name>\ndata: <json>\n\n` (JSON on one line, `ensure_ascii=False`). Every event payload includes `turn_id`.
4. `sse.py` heartbeat task sends `: ping\n\n` every 10 s while the turn runs.
5. `lib/sse.ts` reads `response.body.getReader()`, splits on blank lines, parses `event:`/`data:`, ignores `:` comments, and dispatches to `page.tsx` handlers.
6. `page.tsx` renders per event: `meta` → entity chips; `warning` → `SafetyBanner`; `step` → `StepCard` with `CitationCard` or `WebSourceCard`, then triggers TTS (UC-09); `followup` → `FollowupBubble`; `refusal` → `RefusalCard`; `resolved` → green bubble; `error` → `ErrorToast`; `done` → re-enable input.
7. The step is appended to the session turn in `lib/session.ts` (`{question, step_text, source_ids, entities}`) so the next turn can send it as history.

**Expected behaviour:**
- `StepCard`: step text in 18 px, a source tag pill at top-right: `📘 Manual · p. 23` (manual) or `⚠ Web` (web), and a 🔊 speaker button.
- `CitationCard` (manual): line 1 `<manual_name>`, line 2 `Page <page> · <section>`, then the quote in a grey block with quote marks, max 3 lines with `Show more`.
- `WebSourceCard` (web): amber header `⚠ Not in official manual`, line `<title> · <domain>`, tappable URL (opens a new tab), quote block.
- While waiting for the first step: a typing indicator with text `Checking the manual...`; if `meta_update.web_used` arrives: `Not much in the manual, checking the web...`.
- `done` event: `{turn_id, steps_shown, dropped_steps, latency_ms, demo_mode}`.

**Acceptance criteria:**
- [ ] Given a normal turn, then events arrive in the order `meta`, `step`, `done` and every payload has the same `turn_id`.
- [ ] Given a manual step, then the UI shows a CitationCard with manual name, page number and the quote text from the event.
- [ ] Given a web step, then the UI shows `⚠ Not in official manual`, the domain and a working link.
- [ ] Given a turn longer than 10 s, then at least one `: ping` comment is received and ignored by the parser.
- [ ] Given the stream ends without `done` or `error`, then the UI shows the network-drop toast (edge case 1) within 1 s of the stream closing.

**Edge cases:**
1. **Network drop mid-stream.** `reader.read()` rejects or the stream ends without `done`/`error`. Steps already rendered stay. ErrorToast: `Connection lost. Try again.` with a retry button that re-sends the same question (same text, or same audio blob) with a NEW `turn_id`; the partial turn is not saved to history.
2. **Proxy buffering (deployed behind Vercel/NGINX).** `X-Accel-Buffering: no` and the heartbeat avoid buffering. The README notes running the backend directly (not via a Next.js API proxy) for the demo.
3. **Malformed event JSON** (should not happen). `sse.ts` skips the event and logs to the console; the stream continues.
4. **User taps "New problem" mid-stream.** The `AbortController` aborts the fetch; the backend sees the client disconnect (`request.is_disconnected()`) and stops before the next LLM call. No toast.
5. **Two tabs streaming at once (concurrent requests).** Each request is independent (stateless backend). Each has its own `turn_id`; no shared state collides.
6. **Very long step text from the LLM (> 300 chars).** `draft.py` truncates at the last sentence boundary before 300 chars and appends `…`.
7. **Quote with special characters / Devanagari.** Sent as UTF-8 (`ensure_ascii=False`), rendered as text.

**Error states:**

| Situation | HTTP | Code | User-facing message |
|---|---|---|---|
| Stream closed early (client-detected) | n/a | n/a | `Connection lost. Try again.` |
| Any pipeline error after stream start | 200 (SSE `error`) | per UC | per UC (shown in `ErrorToast`) |
| Unhandled server exception | 200 (SSE `error`) | `INTERNAL` | `Something went wrong. Try again.` |

**Dependencies:** UC-06, UC-07 (what is streamed); UC-09 (TTS on each step); `lib/session.ts` for history (UC-10).

**Out of scope for this use case:** Resuming a dropped stream from the last event (`Last-Event-ID`), WebSockets, push notifications, storing conversations server-side.

---

## UC-09: Hear the step read aloud

**Actor:** Technician

**Description:** Each step is spoken by the browser's built-in `speechSynthesis` as soon as it renders, so the technician can keep their eyes and hands on the AC. The voice is chosen to match the reply language (`hi-IN` for Hindi and Hinglish, `ta-IN` for Tamil, etc.). Only the step text is read, never the quote or the URL, to keep it short. The technician can replay or stop it with the speaker button.

**Constraints / preconditions:**
- Browser exposes `window.speechSynthesis`.
- The page has had a user gesture (tap on mic or send), which browsers require before audio.
- Auto-play setting `ks_tts_auto` in `localStorage` is `true` (default `true`; toggle 🔊/🔇 in the top bar).

**Trigger:** A `step`, `followup`, `refusal` or `resolved` event is rendered; or the technician taps 🔊 on a `StepCard`.

**Inputs:** `text` (string ≤ 300 chars), `language` tag from `meta_update.language`.

**Main flow:**
1. `lib/tts.ts` `speak(text, language)` calls `speechSynthesis.cancel()` to stop anything already speaking.
2. Maps language tag to BCP-47: `hi`/`hi-Latn` → `hi-IN`, `en` → `en-IN`, `ta` → `ta-IN`, `te` → `te-IN`, `bn` → `bn-IN`, `mr` → `mr-IN`, `kn` → `kn-IN`, `ml` → `ml-IN`, `gu` → `gu-IN`, `pa` → `pa-IN`, else `en-IN`.
3. Picks the first voice from `speechSynthesis.getVoices()` whose `lang` starts with that tag; if none, the first `hi-IN` voice; if none, the browser default.
4. Creates `SpeechSynthesisUtterance` with `rate = 0.95`, `pitch = 1`, and speaks.
5. The `StepCard` speaker button shows ⏹ while speaking; tapping it calls `cancel()`.

**Expected behaviour:**
- Speech starts within 300 ms of the step rendering.
- 🔊 on each `StepCard`: tap to replay, ⏹ while playing.
- Top-bar toggle switches auto-play on/off and remembers the choice.

**Acceptance criteria:**
- [ ] Given auto-play on and a Hinglish step, then the step is spoken with a `hi-IN` voice if available.
- [ ] Given I tap 🔊 on an earlier step, then the current speech stops and that step is spoken.
- [ ] Given I start a new recording, then any speech stops immediately.
- [ ] Given auto-play off, then nothing is spoken until I tap 🔊.

**Edge cases:**
1. **No voice for the language (e.g. Odia on most phones).** Falls back to `hi-IN`, then default. No error shown.
2. **`getVoices()` returns empty on first call (Chrome loads voices async).** `tts.ts` waits for `voiceschanged` up to 1 s, then speaks with the default voice.
3. **Hinglish in Roman script read by a `hi-IN` voice** sounds slightly off. Accepted for the MVP.
4. **`speechSynthesis` unavailable** (some in-app browsers). 🔊 buttons hidden; no error.
5. **iOS silent switch on.** Speech is muted by the OS; nothing the app can do. Text is always on screen.
6. **Restricted web safety step** (UC-07). Only `WEB_SAFETY_TEXT` is read.

**Error states:** No HTTP calls. If `speak()` throws, it is caught silently and the 🔊 button shows a tooltip `Could not play audio`.

**Dependencies:** UC-08 (step rendered); `meta_update.language` from UC-06.

**Out of scope for this use case:** Server-side TTS, custom voices, reading citations or URLs, speed controls.

---

## UC-10: Report the result and get the next step

**Actor:** Technician

**Description:** After trying a step, the technician says or types what happened ("ho gaya", "abhi bhi E4 aa raha hai", "filter saaf kar diya, ab bhi thanda nahi"). This is a normal `/chat` turn whose `history` carries the earlier questions, shown steps and their sources. The draft LLM uses that history to give the NEXT step (not a repeat), to close the session if it is fixed, or to refuse if the manual has nothing further. This loop is the core of the demo.

**Constraints / preconditions:**
- At least one earlier turn in this session with a shown step (otherwise it is just a first question).
- Same preconditions as UC-01/UC-02 for input.
- `history` is held client-side in `lib/session.ts` under the current `session_id`.

**Trigger:** The technician sends a new voice or text message in a session that already has a step.

**Inputs:**
- `history`: array of ≤ 6 most recent turns, each `{turn_id, question, entities, step_text, source_ids, outcome}` where `outcome` is `"step"|"followup"|"refusal"|"resolved"`; serialised ≤ 4000 chars.
- Plus the normal `/chat` inputs.

**Main flow:**
1. `lib/session.ts` `buildHistory()` takes the last 6 turns and drops the oldest until the JSON is ≤ 4000 chars.
2. `postChat` sends it as the `history` form field.
3. `routes/chat.py` parses and validates it against `HistoryTurn` (Appendix A.1); invalid history is replaced with `[]` and logged (never fails the turn).
4. UC-03 carries forward entities from history if the new message has none.
5. UC-04 rewrite uses the last 2 turns to build context-aware keywords (e.g. "E4 persists after filter cleaning next check").
6. UC-06 draft prompt includes the history with the rule: do not repeat steps already given unless the technician could not do them; if the technician says it is fixed, return `resolved: true`.
7. If `resolved`: emit `resolved` event with fixed text from `messages.py` (`Great, the problem is fixed. For a new problem, tap "New problem".` in the default `en` locale) and `done`.
8. Otherwise UC-06/07/08 as normal; the new step is appended to the session.

**Expected behaviour:**
- The conversation shows alternating technician bubbles and step cards in one scrolling thread.
- The next step differs from all previous steps' text in the session.
- `resolved` renders a green `✓` bubble with the fixed text; the input stays enabled.
- A `NewProblemButton` (`+ New problem`) in the top bar clears `session_id`, history and the screen (no confirm dialog).

**Acceptance criteria:**
- [ ] Given turn 1 gave "Clean the air filter" and I say "filter saaf kar diya, abhi bhi E4", then turn 2's step is a different action and still filtered on `E4`.
- [ ] Given I say "ho gaya, ab theek chal raha hai", then a `resolved` event is emitted and no step.
- [ ] Given 8 earlier turns, then the request carries only the last 6 and ≤ 4000 chars of history.
- [ ] Given malformed `history` JSON, then the turn still works as a fresh question.
- [ ] Given I tap `+ New problem`, then the screen and history clear and the next request has a new `session_id`.

**Edge cases:**
1. **Manual has no further step for this fault** (all relevant steps already given). The draft returns `steps: []` → UC-12 refusal: the system says plainly the manual does not cover more and suggests a supervisor.
2. **Ambiguous report ("haan")**. Treated as "did the step, problem persists" only if the previous turn was a step; the prompt instructs asking ONE follow-up (`Is the same error still showing?`) when the outcome is unclear (UC-11).
3. **Technician switches language mid-session.** The reply follows the latest message's language; history stays in its original languages (the LLM reads both).
4. **Technician reports a NEW error code ("ab E1 aa raha hai")**. UC-03 extracts `E1` from the current turn, which overrides the history `E4`; retrieval filters on `E1`.
5. **Very long session (20+ turns).** Only the last 6 turns are sent, so latency stays flat; steps from earlier turns could repeat. Accepted for the MVP.
6. **Page refresh mid-session.** `sessionStorage` restores `session_id` and turns; the conversation re-renders from stored turns.
7. **Technician says the step could not be done ("capacitor nahi mil raha").** Prompt allows re-explaining the same step or giving a step that locates the part, still cited.

**Error states:** Same as UC-01/UC-02/UC-06. History problems never produce a user-facing error.

**Dependencies:** UC-01/UC-02, UC-03–UC-08, UC-11, UC-12; `lib/session.ts`.

**Out of scope for this use case:** Server-side session storage, cross-device sessions, summarising long sessions, "worked / didn't work" rating buttons (feedback loop is Future).

---

## UC-11: Answer one follow-up question

**Actor:** Technician

**Description:** When the technician's question lacks the model number or the error code and the retrieved sources do not clearly point to one fault, the agent asks exactly ONE short follow-up question instead of guessing. The technician answers it as a normal turn, and the pipeline continues with the new information. This keeps steps grounded without turning the chat into a form.

**Constraints / preconditions:**
- Live mode turn in progress (UC-06 draft call made).
- `entities.error_code` is null OR `entities.model` is null (after history carry-forward).
- The previous turn's outcome was NOT `followup` (never two follow-ups in a row).

**Trigger:** The draft LLM returns `needs_followup: true` with `followup_question`, or the orchestrator rule in step 2 below fires.

**Inputs:** `DraftResult.needs_followup`, `DraftResult.followup_question` (≤ 150 chars), `entities`, previous turn outcome.

**Main flow:**
1. UC-06 draft returns `needs_followup: true`.
2. Orchestrator rule (deterministic, overrides the LLM): if both `error_code` and `model` are null AND `retrieval.best_sim < 0.80` AND the previous outcome was not `followup`, emit a follow-up even if the LLM did not ask; use the fixed question from `messages.py`: `What error code is on the AC display? And what is the AC model number (on the indoor unit sticker)?`
3. If the previous outcome WAS `followup`, ignore `needs_followup` and proceed with the best available steps or refusal.
4. Emit `followup` event `{turn_id, question}` (LLM's question if provided and ≤ 150 chars, else the fixed one), then `done`. No step is shown in this turn.
5. The session stores the turn with `outcome = "followup"`; the technician's next message (e.g. "E4, model AR18") is a normal turn (UC-10 flow).

**Expected behaviour:**
- `FollowupBubble`: left-aligned bubble with a `?` icon and the question text; spoken by TTS.
- Input bar placeholder changes to `Speak or type your answer...` for the next turn.

**Acceptance criteria:**
- [ ] Given "AC kaam nahi kar raha" (no code, no model) and weak retrieval, then a `followup` event is emitted and no `step`.
- [ ] Given the previous turn was a follow-up and the technician answered vaguely, then the next turn does NOT emit another follow-up.
- [ ] Given "E4 aa raha hai" with strong retrieval (≥ 0.80), then no follow-up is asked even though the model is missing.
- [ ] Given the follow-up answer "E4", then the next turn extracts `E4` and streams a cited step.

**Edge cases:**
1. **Technician answers with only a model number.** Turn proceeds with the model filter; no second follow-up even if the code is missing.
2. **Technician ignores the question and asks something else.** Treated as a new question; normal flow.
3. **LLM returns `needs_followup` AND steps.** Steps win if any pass verification; the follow-up is dropped.
4. **LLM's follow-up is two questions or > 150 chars.** Replaced with the fixed question.
5. **Language of the fixed question.** Taken from the locale catalogue in the active locale (default `en`), like all fixed text.
6. **Safety topic in the question.** Banner still shown above the follow-up (UC-07).

**Error states:** None of its own; inherits UC-06 errors.

**Dependencies:** UC-03, UC-04, UC-06, UC-08, UC-10.

**Out of scope for this use case:** Multi-question forms, dropdown pickers for model/code, photo of the nameplate (Future).

---

## UC-12: Receive an honest refusal

**Actor:** Technician

**Description:** When neither the manual nor the web gives a grounded, verified step, the system says so plainly instead of guessing. The refusal text is a fixed string from the locale catalogue (never LLM-written), so the refusal itself cannot hallucinate. This is a deliberate demo moment: it shows the technician that KaamSaathi does not make things up. The safety banner can still appear above it.

**Constraints / preconditions:**
- A live turn reached the drafting stage, or retrieval produced zero sources.

**Trigger:** Any of: (a) zero manual chunks AND zero web results; (b) draft returned `steps: []` without `resolved`/`needs_followup`; (c) all candidate steps failed verification; (d) DEMO_MODE with no cached match (UC-16, different text).

**Inputs:** `reason` ∈ `"no_sources"`, `"no_grounded_answer"`, `"all_steps_unverified"`, `"demo_not_cached"`; turn `language`.

**Main flow:**
1. Orchestrator determines the reason.
2. `messages.refusal(language, reason)` returns the fixed text; for the first three reasons it is `REFUSAL_TEXT` in the active locale (default `en`).
3. Emit `refusal` event `{turn_id, reason, text, web_checked: bool}` then `done` with `steps_shown: 0`.
4. Session stores `outcome = "refusal"`.

**Expected behaviour:**
- `RefusalCard`: grey card with an ℹ icon, the refusal text, and a subline `Checked: manual${web_checked ? " · web" : ""}` so the technician knows what was searched.
- Spoken by TTS.
- No step, no citation, no partial content.

**Acceptance criteria:**
- [ ] Given a question about something not in the manual and Tavily returning nothing, then a `refusal` event with `reason == "no_sources"` is emitted and no `step`.
- [ ] Given all candidates fail verification, then `reason == "all_steps_unverified"` and the text is identical to the `no_sources` text.
- [ ] Given a refusal, then the text matches `messages.py` exactly (not LLM output).
- [ ] Given no Tavily key, then the subline shows only `Checked: manual`.

**Edge cases:**
1. **Tavily down and manual has nothing.** Refusal with `web_checked: false`.
2. **Question entirely off-topic ("aaj cricket score kya hai").** Retrieval weak, web results not about AC, draft returns no steps → refusal. Decision: no special off-topic message.
3. **Refusal on a safety question.** Banner above the refusal (UC-07 edge case 4).
4. **Refusal after several good steps (UC-10 edge case 1).** Same text; the earlier steps stay on screen.
5. **Language unknown (draft never ran).** No effect: fixed text uses the active locale (default `en`), not the reply language.

**Error states:** Not an error: HTTP 200 SSE with a `refusal` event.

**Dependencies:** UC-04, UC-05, UC-06; `messages.py`.

**Out of scope for this use case:** Escalation to a human, logging "manual gaps" to a dashboard (Future), suggesting alternative questions.

---

## UC-13: Upload a manual PDF

**Actor:** Uploader (anyone; no login in the MVP)

**Description:** On the `/upload` page, anyone can choose a company slug, optionally type the AC model numbers the manual covers, pick a text-based PDF and upload it to `/ingest`. When indexing finishes, the page shows how many pages and chunks were indexed and which error codes were found, so the uploader can see the manual is now searchable. This is how new manuals get into KaamSaathi beyond the shipped demo collection.

**Constraints / preconditions:**
- Backend reachable. No API keys needed (parsing and embeddings are local).
- The e5 model is downloaded (done by `make setup`).
- Disk is writable at `data/chroma_db/`.

**Trigger:** Uploader taps `Upload` on `frontend/app/upload/page.tsx`.

**Inputs (multipart/form-data to `POST /ingest`, Appendix A.6):**
- `file`: PDF, `application/pdf`, ≤ 20 MB, ≤ 400 pages, text-based, not encrypted.
- `company`: slug `^[a-z0-9][a-z0-9_]{0,38}[a-z0-9]$` (input lowercases and replaces spaces with `_` as you type). Default `demo`.
- `models`: optional, comma-separated model numbers, each 3–20 chars `[A-Za-z0-9\-/]`, max 30 models.
- `manual_name`: optional display name ≤ 80 chars; default = PDF title metadata, else filename without `.pdf`.

**Main flow:**
1. `upload/page.tsx` validates on the client: extension `.pdf`, size ≤ 20 MB, company slug regex. The button stays disabled until valid.
2. `lib/api.ts` `postIngest(formData)` POSTs to `/ingest` with a 120 s client timeout.
3. UI shows a progress state: spinner + `Reading the manual... large manuals can take 1–2 minutes.` (no percentage; the request is synchronous).
4. `routes/ingest.py` checks `Content-Length` ≤ 20 MB before reading, reads the bytes, checks the `%PDF-` magic header, then calls `ingest.indexer.ingest_pdf(...)` (UC-14) in a threadpool (`run_in_threadpool`).
5. On success, the page shows a green result panel.

**Expected behaviour:**
- HTTP `201` for a new manual, `200` for a duplicate (Appendix A.6).
- Result panel (green): `✓ Manual indexed`, then rows `Manual: <manual_name>`, `Company: <company>`, `Pages: <pages>`, `Chunks: <chunks>`, `Models: <models or "none found">`, `Error codes found: E1, E4, F0...` (first 20), and a link `Ask a question →` to `/` with `?company=<company>`.
- Warnings (amber) listed if any, e.g. `12 pages had no text (images) and were skipped.`
- Target: 100-page text manual indexed in ≤ 45 s on a laptop CPU.

**Acceptance criteria:**
- [ ] Given a 3-page text PDF and company `demo`, then `/ingest` returns `201` with `pages == 3`, `chunks > 0` and the result panel appears.
- [ ] Given the same file again, then `/ingest` returns `200` with `status == "duplicate"` and no new chunks are added.
- [ ] Given a 25 MB file, then the client blocks it; a direct API call gets `413` `PDF_TOO_LARGE`.
- [ ] Given a `.docx` renamed to `.pdf`, then `415` `NOT_A_PDF`.
- [ ] Given a new company slug `bluestar_test`, then collection `company_bluestar_test` is created and chat with that company works.

**Edge cases:**
1. **Duplicate PDF upload** (same bytes). SHA-256 matches an existing `manual_id` in that collection → `200`, `status: "duplicate"`, panel shows `This manual is already indexed.` with the existing counts. Same file to a DIFFERENT company is indexed again (collections are separate).
2. **Scanned / image-only PDF.** `422` `SCANNED_PDF`: `This looks like a scanned PDF (no text found). Only text-based PDFs are supported for now.`
3. **Huge PDF (25 MB or 900 pages).** `413` `PDF_TOO_LARGE` or `422` `TOO_MANY_PAGES`: `The PDF has more than 400 pages.`
4. **Corrupt / truncated file.** PyMuPDF raises → `422` `CORRUPT_PDF`: `The PDF couldn't be opened. The file may be damaged.`
5. **Password-protected PDF.** `doc.needs_pass` → `422` `ENCRYPTED_PDF`: `The PDF is password-protected. Upload one without a password.`
6. **Non-AC manual (e.g. a washing machine manual).** Fewer than 3 distinct AC terms found (`air conditioner, split, inverter, compressor, refrigerant, indoor unit, outdoor unit, cooling, btu, tonnage, evaporator, condenser`) → `422` `NOT_AC_MANUAL`: `This doesn't look like an AC manual. Only AC manuals can be uploaded.`
7. **Two uploads to the same company at once (concurrent).** Per-collection `threading.Lock` in `indexer.py` serialises the upserts; both succeed. The second waits.
8. **Network drop or tab closed during upload.** If the server already received the file, indexing completes; a re-upload is then reported as a duplicate. Client shows `The upload didn't finish. Try again.`
9. **Client timeout at 120 s on a slow machine.** Same message as 8; the README notes using `scripts/build_index.py` for very large manuals.

**Error states:**

| Situation | HTTP | Code | User-facing message |
|---|---|---|---|
| No file | 400 | `NO_FILE` | `Choose a PDF file.` |
| Bad company slug | 400 | `INVALID_COMPANY` | `Invalid company name. Use a-z, 0-9 and _ (2–40 characters, not starting or ending with _).` |
| Bad models field | 400 | `INVALID_MODELS` | `Separate model numbers with commas (for example AR18TY3, AR24TY3).` |
| > 20 MB | 413 | `PDF_TOO_LARGE` | `The PDF is larger than 20 MB.` |
| Not a PDF | 415 | `NOT_A_PDF` | `Only PDF files can be uploaded.` |
| Corrupt | 422 | `CORRUPT_PDF` | `The PDF couldn't be opened. The file may be damaged.` |
| Encrypted | 422 | `ENCRYPTED_PDF` | `The PDF is password-protected. Upload one without a password.` |
| Scanned | 422 | `SCANNED_PDF` | `This looks like a scanned PDF (no text found). Only text-based PDFs are supported for now.` |
| > 400 pages | 422 | `TOO_MANY_PAGES` | `The PDF has more than 400 pages.` |
| Not an AC manual | 422 | `NOT_AC_MANUAL` | `This doesn't look like an AC manual. Only AC manuals can be uploaded.` |
| Disk / Chroma write error | 500 | `INDEX_WRITE_FAILED` | `The manual couldn't be saved. Try again.` |

**Dependencies:** UC-14; local e5 model; Chroma.

**Out of scope for this use case:** Login, company admin roles, deleting or replacing manuals, upload progress percentage, OCR, table parsing, multiple files per upload.

---

## UC-14: Parse, chunk, tag and index a manual

**Actor:** System

**Description:** `ingest/indexer.py` turns an uploaded PDF into searchable, citable chunks. PyMuPDF extracts text page by page, the chunker splits it into ~900-character pieces that never cross a page boundary (so every citation has one exact page), and each chunk is tagged with the manual's models, the error codes it mentions, its section heading and page number. Chunks are embedded locally with e5-small (`passage: ` prefix) and upserted into `company_<company>`. The same code is used by the upload endpoint and by `scripts/build_index.py`.

**Constraints / preconditions:**
- PDF bytes passed validation in UC-13 (size, magic header) or come from `data/manuals/<company>/` via UC-19.
- e5 model loaded; Chroma writable.

**Trigger:** `ingest_pdf(pdf_bytes, company, models, manual_name)` called by `routes/ingest.py` or `scripts/build_index.py`.

**Inputs:** `pdf_bytes`, `company` slug, `models: list[str]` (may be empty), `manual_name: str | None`.

**Main flow:**
1. `manual_id = sha256(pdf_bytes).hexdigest()[:16]`.
2. `chroma_store.get_or_create_collection(company)` with metadata `{"hnsw:space": "cosine", "models": "", "manual_count": 0}`.
3. Duplicate check: `collection.get(where={"manual_id": manual_id}, limit=1)`; if found, return `status: "duplicate"` with the stored counts (from collection metadata key `manual_<manual_id>` = JSON summary).
4. `parser.parse_pdf(bytes)` with `fitz.open(stream=bytes, filetype="pdf")`: reject `needs_pass` (`ENCRYPTED_PDF`), page count > 400 (`TOO_MANY_PAGES`). For each page, `page.get_text("text", sort=True)`. Pages with < 50 chars are "image-only". If ≥ 80% of pages are image-only → `SCANNED_PDF`. Also read `doc.get_toc()` → list of `(level, title, page)`.
5. AC check: count distinct AC terms (UC-13 edge case 6) in the full text; < 3 → `NOT_AC_MANUAL`.
6. `metadata.py`: models = user-supplied `models` ∪ model-regex hits (UC-03 model regex) from the first 3 pages, deduplicated, max 30. Section for each page = the latest TOC entry whose page ≤ this page; if no TOC, the last line on the page (or earlier page) that is ≤ 60 chars, ALL CAPS or Title Case, and not a sentence; else `""`.
7. `chunker.chunk_pages()`: per page, split on blank lines into paragraphs, then pack paragraphs into chunks of ≤ 900 chars with 150-char overlap; paragraphs longer than 900 chars are split on sentence boundaries, then hard-split. Chunks < 40 chars are merged with the previous chunk on the same page.
8. For each chunk, metadata: `{manual_id, manual_name, company, page (1-based int), section, chunk_index, models (comma string), source: "manual"}` plus `ec_<CODE>: true` for every error code found in the chunk text using the UC-03 canonicaliser, plus `m_<MODELSLUG>: true` for every manual model. Chunk id: `f"{manual_id}:{page}:{chunk_index}"`.
9. `embeddings.embed_passages(["passage: " + text for ...])`, batch size 32, `normalize_embeddings=True`.
10. Under the per-collection lock: `collection.upsert(ids, embeddings, documents, metadatas)` in batches of 256; then update collection metadata `models` (union, comma string) and `manual_<manual_id>` summary JSON.
11. Return `IngestResult` (Appendix A.6).

**Expected behaviour:**
- Throughput ≥ 15 chunks/s on a laptop CPU (≈ 300 chunks for a 100-page manual in ≤ 20 s embed time).
- Every chunk has exactly one page number and a non-null `manual_name`.
- Response as in UC-13.

**Acceptance criteria:**
- [ ] Given `tiny_manual.pdf` (3 pages, page 2 contains "E4: Indoor coil sensor fault"), then a chunk with `page == 2` and `ec_E4 == true` exists.
- [ ] Given any chunk, then its text is fully contained in a single page's extracted text.
- [ ] Given a PDF with a TOC, then chunks on pages under "Troubleshooting" have `section == "Troubleshooting"`.
- [ ] Given `scanned.pdf`, then `SCANNED_PDF` is raised and the collection is unchanged.
- [ ] Given the same PDF ingested twice, then the chunk count is unchanged after the second call.
- [ ] Given a failure mid-upsert, then a retry of the same file completes (upsert is idempotent by chunk id).

**Edge cases:**
1. **Mixed PDF: some pages scanned (< 80%).** Text pages are indexed; `warnings` contains `"<n> pages had no text (images) and were skipped."`
2. **Tables (error-code tables).** Out of scope for table parsing; `sort=True` keeps row text roughly in reading order. Error codes in the flattened text still get `ec_*` tags, which is what the filter needs.
3. **Multi-column layouts.** `sort=True` reads blocks top-to-bottom, left-to-right; columns may interleave. Accepted; quote verification protects against bad citations.
4. **Hindi/bilingual manual.** Indexed as is; e5 is multilingual.
5. **Huge PDF near the limits (400 pages, 20 MB).** May take ~60–90 s; `/ingest` runs it in a threadpool so `/chat` stays responsive.
6. **Ligatures and odd characters ("ﬁlter").** `text_norm.normalise` applies NFKC at verify time, so a quote "filter" still matches "ﬁlter".
7. **Error code false positives in page footers ("P 12" as page labels).** Footer lines matching `^(page|p\.?)\s*\d+` are stripped before tagging; any remaining false `ec_P12` tag only widens a filter, which is harmless.

**Error states:** As listed in UC-13 (same codes; this use case raises them as `AppError`).

**Dependencies:** PyMuPDF, e5-small, Chroma; UC-03 canonicaliser (shared in `extract.py`).

**Out of scope for this use case:** OCR, table structure extraction, image/diagram extraction, deleting or versioning manuals, re-chunking strategies per manufacturer.

---

## UC-15: Check whether a claim is in the manual

**Actor:** API client (judges or the developer via curl/README; tests; the same `verify.py` logic powers UC-06). There is NO button for it in the UI: the source tag on every step does that job.

**Description:** `POST /check-manual` takes a step or claim (and optionally a quote) and returns whether it is supported by the company's manual, with the citation if so. It reuses the chat pipeline's retrieval and exact-quote verification, so it works with no API keys. It exists so anyone can independently audit a step ("is this really in the manual?") and so the verification logic has a directly testable endpoint.

**Constraints / preconditions:**
- Collection `company_<company>` exists and is non-empty.
- e5 model loaded. No keys needed.

**Trigger:** An HTTP `POST /check-manual` with a JSON body.

**Inputs (JSON, Appendix A.7):**
- `company`: slug, default `demo`.
- `claim`: string, 10–500 chars, any language.
- `quote`: optional string, 20–250 chars (the exact text the client believes is in the manual).

**Main flow:**
1. `routes/check_manual.py` validates the body with `CheckManualRequest`.
2. `verify.check_claim(company, claim, quote)`: run UC-03 extraction on `claim` for a filter; retrieve top-5 with `"query: " + claim` (filtered, then unfiltered), no LLM rewrite.
3. Text to verify `t = quote or claim`. For each chunk, `partial_ratio(normalise(t), normalise(chunk))`.
4. If best score ≥ 90 → `supported: true`, `match_type: "exact_quote"`, `citation` = that chunk (manual_name, page, section, matched substring as `quote`, similarity, match_score).
5. Else if best similarity ≥ 0.80 → `supported: false`, `match_type: "related"`, `citation` = closest chunk (so the client can read the nearest passage).
6. Else → `supported: false`, `match_type: "none"`, `citation: null`.
7. Return `200` with `CheckManualResponse`, including `candidates` (top 3 chunks, each with page and similarity).

**Expected behaviour:**
- `200` JSON (Appendix A.7) in ≤ 300 ms.
- Example: claim `"Check the indoor coil temperature sensor connection"` against a manual containing that sentence → `{"supported": true, "match_type": "exact_quote", "citation": {"manual_name": "...", "page": 23, ...}}`.

**Acceptance criteria:**
- [ ] Given a claim copied from page 23 of the demo manual, then `supported == true`, `match_type == "exact_quote"`, `citation.page == 23`.
- [ ] Given a Hindi paraphrase of that claim, then `supported == false`, `match_type == "related"`, and `citation.page == 23` (nearest passage).
- [ ] Given "Refill R32 gas to 150 psi" (not in the manual), then `supported == false` and `match_type` is `"none"` or `"related"`.
- [ ] Given no keys set, then the endpoint works.
- [ ] Given `claim` of 5 chars, then `400` `CLAIM_TOO_SHORT`.

**Edge cases:**
1. **Claim in Hinglish, manual in English.** Exact quote cannot match → at best `related`. Documented in README: pass the `quote` for an exact check.
2. **Quote given but claim is off-topic.** Only the quote is fuzzy-matched; retrieval uses the claim. Decision: if `quote` is given, retrieval uses `quote` too (better recall).
3. **Unknown company.** `404` `UNKNOWN_COMPANY`.
4. **Empty collection.** `200`, `supported: false`, `match_type: "none"`, `candidates: []`.
5. **Very short generic claim ("check filter").** < 10 chars after trim → `400` `CLAIM_TOO_SHORT`; 10+ chars may match many chunks; the best one is returned.
6. **Concurrent calls during ingest.** Reads are safe (see UC-04 edge case 5).

**Error states:**

| Situation | HTTP | Code | User-facing message (in `message`) |
|---|---|---|---|
| Invalid JSON / missing claim | 400 | `INVALID_REQUEST` | `Invalid request: claim is required.` |
| Claim < 10 chars | 400 | `CLAIM_TOO_SHORT` | `Claim must be at least 10 characters.` |
| Claim > 500 chars | 400 | `CLAIM_TOO_LONG` | `Claim must be under 500 characters.` |
| Bad slug | 400 | `INVALID_COMPANY` | `Invalid company name.` |
| Unknown company | 404 | `UNKNOWN_COMPANY` | `No manual found for this company. Upload a manual first.` |
| Index read failure | 500 | `INDEX_UNAVAILABLE` | `The manual index could not be loaded.` |

**Dependencies:** UC-03, UC-04 (retrieval without rewrite), UC-06 (`verify.py` normaliser and threshold), UC-14.

**Out of scope for this use case:** A UI button, LLM-judged entailment, checking web sources, batch checking.

---

## UC-16: Run in DEMO_MODE without GROQ_API_KEY

**Actor:** Operator (starts the app) / Technician or judge (uses it)

**Description:** The hackathon rule is that the app must start and run the demo with no secret keys. When `GROQ_API_KEY` is missing, the backend starts in DEMO_MODE: `/chat` replays cached, real pipeline outputs for the scripted demo questions from `data/demo_cache.json`, streamed with the same SSE events so the UI behaves identically. The UI shows a visible `DEMO MODE` badge. Retrieval-only features (`/ingest`, `/check-manual`) keep working fully because the Chroma index ships in the repo and embeddings are local.

**Constraints / preconditions:**
- `GROQ_API_KEY` unset or empty (or `DEMO_MODE=1`).
- `data/demo_cache.json` exists and is valid (built by UC-19 and committed).
- `data/chroma_db/` committed with `company_demo`.

**Trigger:** Backend startup reads env (`config.py`); each `/chat` call checks `DEMO_MODE`.

**Inputs:** Typed `text` (voice is unavailable: no Whisper without a key); `history` (to find the previous cached entry).

**Main flow:**
1. `config.py` sets `DEMO_MODE = True`; `main.py` logs `MODE=DEMO (GROQ_API_KEY not set): /chat serves cached answers for scripted questions`.
2. `next.config.js` uses `NEXT_PUBLIC_KEYS_MODE` if it is already set (the Docker build passes it, Appendix G); otherwise it loads the root `.env` with `dotenv` and sets `NEXT_PUBLIC_KEYS_MODE = GROQ_API_KEY ? "live" : "demo"` (never the key). Any value other than `"live"` means demo. `layout.tsx` shows `DemoBadge` from first paint when it is `"demo"`. The backend's `demo_mode` field on every response is authoritative: if it differs, the badge follows the backend.
3. In DEMO_MODE the chat empty state shows `DemoChips` with the scripted questions (Part 4b list) under the heading `Try a demo question:`; `MicButton` is greyed with tooltip `Voice needs GROQ_API_KEY`.
4. `/chat` with `audio` → stream `meta` (`demo_mode: true`) then `error` `STT_UNAVAILABLE`.
5. `/chat` with `text` → `core/demo_mode.match_demo(text, history)`:
   - `normalise(text)`; for each cache entry, score = max `token_set_ratio` over its `match_phrases`.
   - Guards (0b.10): the text and the phrase must share ≥ `DEMO_MIN_SHARED_WORDS` (3) words, and if the text contains an error code (UC-03 regex) it must equal the entry's `code`.
   - Candidates: entries passing both guards with score ≥ 85. Prefer an entry whose `after` equals the `demo_entry_id` of the last history turn; else entries with `after == null`; tie → highest score.
6. Hit: replay the entry's events in order with a fresh `turn_id`, forcing `demo_mode: true` in `meta` and `done`; delays: 250 ms before the first `step`/`followup`/`refusal`/`resolved`, 0 otherwise. `meta` includes `demo_entry_id` so the client stores it in history.
7. Miss: `meta` then `refusal` with `reason: "demo_not_cached"` and text `Demo mode: this question is not cached. Try one of the demo questions above, or set GROQ_API_KEY for full answers.`, then `done`.
8. `/ingest` and `/check-manual` behave exactly as in live mode, and include `demo_mode: true` in their JSON.

**Expected behaviour:**
- `DemoBadge`: amber pill `DEMO MODE` in the top bar, always visible in demo mode; tapping it shows `GROQ_API_KEY is not set. Showing cached answers for the scripted demo questions.`
- Cached answers show real citation cards (they were produced by the live pipeline), safety banners and ⚠ web cards exactly as recorded.
- `/chat` full answer in ≤ 1 s.

**Acceptance criteria:**
- [ ] Given a fresh clone with no `.env` keys, when I run `make dev`, then the backend starts with no exception and logs `MODE=DEMO`.
- [ ] Given demo mode, when the chat page loads, then `DEMO MODE` is visible without asking anything.
- [ ] Given demo mode, when I tap the first demo chip, then a cited step with a citation card streams and `meta.demo_mode == true`.
- [ ] Given demo mode, when I type the turn-2 demo follow-up ("abhi bhi E4 aa raha hai") after the turn-1 chip, then the turn-2 cached step (different from turn 1) is shown.
- [ ] Given demo mode, when I type "washing machine kaise theek karein", then the `demo_not_cached` refusal is shown.
- [ ] Given demo mode, then `POST /check-manual` returns a real result.

**Edge cases:**
1. **Typo or different phrasing of a demo question ("E4 error aa rha h").** Measured: this scores only 64–67, so it misses unless that spelling is listed. Each entry lists 3–5 `match_phrases` variants (Hinglish with common spellings like `rha`/`raha`, Hindi, English); the chips remain the main way to run the demo. Very short input (`ac`) or a different code (`E1` vs the `E4` entry) never matches, because of the guards.
2. **Turn-2 phrase typed without turn 1** (history empty). Entries with `after != null` are allowed only if no `after == null` entry scores ≥ 85; then it is served anyway (the demo should not dead-end).
3. **`demo_cache.json` missing or invalid.** Backend still starts; logs `WARN: demo cache missing`; every demo `/chat` returns the `demo_not_cached` refusal. `make test` fails on this (a test asserts the cache loads).
4. **Key is set but invalid (401 from Groq).** NOT demo mode. The first Groq call fails → `error` `LLM_AUTH`: `GROQ_API_KEY is invalid. Check .env, or remove the key to run demo mode.` Startup does not call Groq (to keep startup fast and offline-safe).
5. **Groq key valid but quota exhausted mid-demo (429 repeatedly).** Decision: after a `RATE_LIMITED` error, if the same text matches the demo cache, the retry serves the cached answer with `meta.demo_fallback = true` and the badge shows `DEMO MODE (fallback)`. This keeps a live demo alive.
6. **`DEMO_MODE=1` forced with a key present.** Demo behaviour; badge shows.
7. **Frontend started without the root `.env` (e.g. deployed separately).** `NEXT_PUBLIC_KEYS_MODE` undefined → treated as demo, so the badge shows; the first backend response with `demo_mode: false` hides it.

**Error states:**

| Situation | HTTP | Code | User-facing message |
|---|---|---|---|
| Voice in demo mode | 200 (SSE `error`) | `STT_UNAVAILABLE` | `Voice is off in demo mode. Tap a demo question below or type.` |
| Question not cached | 200 (SSE `refusal`) | `demo_not_cached` | `Demo mode: this question is not cached. Try one of the demo questions above, or set GROQ_API_KEY for full answers.` |
| Invalid key (live mode) | 200 (SSE `error`) | `LLM_AUTH` | `GROQ_API_KEY is invalid. Check .env, or remove the key to run demo mode.` |

**Dependencies:** UC-19 (builds the cache); UC-08 (same stream/UI); UC-13–UC-15 (work in demo mode); UC-18.

**Out of scope for this use case:** Answering uncached questions without an LLM (e.g. showing raw chunks), local LLM fallback, voice in demo mode.

---

## UC-17: Run without TAVILY_API_KEY

**Actor:** Operator

**Description:** Tavily is optional. When `TAVILY_API_KEY` is missing, the web fallback (UC-05) is skipped and the pipeline goes straight from weak retrieval to drafting with manual chunks only, or to an honest refusal. Nothing errors and nothing in the UI mentions Tavily. This keeps the "no secret keys" rule true for every combination of keys.

**Constraints / preconditions:** `TAVILY_API_KEY` unset or empty.

**Trigger:** Startup (`config.WEB_ENABLED = False`) and every weak retrieval.

**Inputs:** None beyond env.

**Main flow:**
1. `config.py` sets `WEB_ENABLED = False`; `main.py` logs `WEB=OFF (TAVILY_API_KEY not set): web fallback skipped`.
2. `orchestrator` checks `WEB_ENABLED` before calling `web.web_search`; if false, `web = []`, `meta_update.web_used = false`, `meta.web_enabled = false`.
3. Drafting runs with manual chunks only; if there are none → refusal with `web_checked: false`.

**Expected behaviour:**
- No Tavily calls, no errors, no extra latency.
- Refusal subline reads `Checked: manual` (no `· web`).

**Acceptance criteria:**
- [ ] Given no Tavily key and weak retrieval, then no network call to Tavily is attempted (asserted with a mock) and the turn completes.
- [ ] Given no Tavily key and no chunks, then a refusal with `web_checked == false` is streamed.
- [ ] Given no keys at all, then startup logs both `MODE=DEMO` and `WEB=OFF`.

**Edge cases:**
1. **Key set but invalid (401).** Treated as a runtime failure (UC-05 edge case 1): skipped silently, logged once per process as `WARN: Tavily 401, check TAVILY_API_KEY`.
2. **Key added while running.** Not picked up until restart (README says restart).
3. **Demo cache recorded with web steps but Tavily now missing.** Cached events replay unchanged (they are recorded output).
4. **Strong retrieval.** Tavily is never needed; no behavioural difference.
5. **`TAVILY_API_KEY=" "` (whitespace).** Stripped → treated as unset.

**Error states:** None user-facing.

**Dependencies:** UC-05, UC-12.

**Out of scope for this use case:** Alternative web search providers.

---

## UC-18: Set up from a fresh clone

**Actor:** Developer / Judge

**Description:** A judge must be able to clone the repo and see the demo running with three commands and no keys. The repo ships the pre-built Chroma index, the demo cache, the sample manual(s) and `.env.example`; `make setup` installs everything and downloads the embedding model; `make dev` runs backend and frontend together. The README is tested from a fresh clone before submission.

**Constraints / preconditions:**
- Docker path (main): git and Docker Desktop / Docker Engine with Compose v2. Works the same on macOS (Intel or Apple Silicon), Windows and Linux.
- Make path (fallback): Python 3.11, Node 20, `make`, git. macOS, Linux or Windows via WSL.
- Internet access for the first build (`pip`, `npm`, one-time e5 model download ~470 MB).
- Ports 8000 and 3000 free.

**Trigger:** Developer runs the README commands (Docker path or Make path).

**Inputs:** None (optional `.env` with keys).

**Main flow (Docker path):**
1. `git clone <repo-url> kaamsaathi && cd kaamsaathi`; optionally `cp .env.example .env` and add keys.
2. `docker compose up --build`: builds `backend` (installs CPU torch and requirements, bakes the e5 model in) and `frontend` (`npm ci`, `next build`), mounts `./data` into the backend, starts the backend, waits for its health check (`/openapi.json`), then starts the frontend. Details in Appendix G.
3. Open `http://localhost:3000`. Same startup banner and behaviour as below.

**Main flow (Make path, no Docker):**
1. `git clone <repo-url> kaamsaathi && cd kaamsaathi`.
2. `make setup`:
   1. Checks `python3 --version` ≥ 3.11 and `node --version` ≥ 20, else prints `Need Python 3.11+ and Node 20+` and exits 1.
   2. `python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements.txt` (all versions pinned with `==`, incl. the exact `chromadb` version that built the index).
   3. `cd frontend && npm ci`.
   4. `[ -f .env ] || cp .env.example .env`.
   5. `backend/.venv/bin/python scripts/download_model.py` (downloads `intfloat/multilingual-e5-small` into the HF cache and embeds one test sentence).
3. `make dev`: starts `uvicorn app.main:app --port 8000` (cwd `backend/`, `CHROMA_PATH` resolved to the absolute repo path) and `next dev -p 3000` in parallel, with a `trap` that kills both on Ctrl-C.
4. `main.py` startup: load config, load safety keywords, load demo cache, warm the embedder, open Chroma, compare `data/chroma_db/BUILD_INFO.json` with the installed chromadb version and embed model, then print the banner.

**Expected behaviour:**
- Startup banner: `KaamSaathi backend ready · MODE=DEMO|LIVE · WEB=ON|OFF · collections: company_demo (<n> chunks) · http://localhost:8000`.
- `http://localhost:3000` loads the chat page with `DEMO MODE` badge (no keys) and demo chips; the first chip produces a cited step.
- `make setup` ≤ 5 min on a normal connection; `make dev` ready in ≤ 20 s (embedder warm-up included).
- `make test` (or `docker compose run --rm backend pytest backend/tests`) runs the tests and passes with no keys.
- Docker first build ≤ 10 min; later `docker compose up` ready in ≤ 30 s.

**Acceptance criteria:**
- [ ] Given a fresh clone on a machine without the HF cache, when I run the 3 commands, then the chat page works and the first demo question returns a cited step.
- [ ] Given `.env` missing, then `make setup` creates it from `.env.example`.
- [ ] Given `git status` right after clone, then `data/chroma_db/`, `data/demo_cache.json` and `data/manuals/demo/*.pdf` are present.
- [ ] Given `make test` with no keys, then all tests pass.
- [ ] Given a machine with only git and Docker, when I run `docker compose up --build` with no `.env`, then the chat page shows `DEMO MODE` and the first demo chip returns a cited step.
- [ ] Given the same commands on macOS and on Windows (Docker Desktop), then both work without changes.

**Edge cases:**
1. **Port 8000 or 3000 in use.** uvicorn/next fail; README troubleshooting: `PORT=8001 make dev` and `NEXT_PUBLIC_API_URL=http://localhost:8001`. `make dev` passes `PORT` through.
2. **Offline after setup.** Works: embedder from cache, Chroma local, DEMO_MODE needs no network. Live mode needs network for Groq.
3. **Model download fails during setup (network).** `download_model.py` exits 1 with `Could not download multilingual-e5-small. Check internet and rerun make setup.`
4. **Chroma version mismatch** (someone upgraded chromadb). Startup reads `BUILD_INFO.json`; on mismatch logs `WARN: index built with chromadb X, running Y. If retrieval fails run: make index` and continues.
5. **Running Chroma modifies committed files** (SQLite WAL / header changes) → `git status` shows `data/chroma_db` modified. Accepted; README says `git checkout data/chroma_db` resets it.
6. **Windows without WSL.** Use the Docker path (Docker Desktop). The Make path is not supported there.
7. **CORS when the frontend runs on another host (phone on LAN).** CORS allows `http://localhost:3000` and the origin in env `FRONTEND_ORIGIN`; README shows `FRONTEND_ORIGIN=http://<laptop-ip>:3000`. Mic on a phone needs HTTPS, so phone demos use the deployed URL or `next dev --experimental-https`.
8. **Docker not running / Compose v1 (`docker-compose`).** `docker compose` fails immediately; README says start Docker Desktop and use Compose v2 (`docker compose`, with a space).
9. **Changing keys after a Docker build.** The backend picks up `.env` on restart; the frontend badge flag is baked at build time, so README says rerun `docker compose up --build`. The backend's `demo_mode` field corrects the badge anyway.
10. **Testing on a phone.** See Appendix H (USB `adb reverse` for Android, HTTPS tunnel for any phone).

**Error states:**

| Situation | Where | Message |
|---|---|---|
| Wrong Python/Node | terminal | `Need Python 3.11+ and Node 20+` |
| Model download failed | terminal | `Could not download multilingual-e5-small. Check internet and rerun make setup.` |
| `chroma_db` missing | backend log, then `/chat` 404 | `WARN: no collections found in data/chroma_db. Run: make index` |
| Frontend cannot reach backend | UI toast | `Can't reach the backend (localhost:8000). Is it running (`docker compose up` or `make dev`)?` |

**Dependencies:** UC-16, UC-17, UC-19 (committed artefacts).

**Out of scope for this use case:** Cloud deployment scripts, CI pipelines, Kubernetes, publishing images to a registry.

---

## UC-19: Rebuild the shipped index and demo cache

**Actor:** Developer

**Description:** Two scripts produce the committed artefacts that make the no-key demo work. `scripts/build_index.py` rebuilds `data/chroma_db/` from the PDFs in `data/manuals/<company>/` using the same ingest code as `/ingest`. `scripts/build_demo_cache.py` runs the LIVE pipeline (needs `GROQ_API_KEY`, optionally `TAVILY_API_KEY`) on the scripted demo questions and records the exact SSE events into `data/demo_cache.json`, so cached answers carry real, verified citations.

**Constraints / preconditions:**
- `make setup` done.
- For the index: at least one PDF in `data/manuals/demo/`.
- For the cache: `GROQ_API_KEY` set; index built; the demo questions in `scripts/build_demo_cache.py` use error codes that exist in the sample manual.

**Trigger:** `make index` (`python scripts/build_index.py --company demo --reset`) and `make demo-cache` (`python scripts/build_demo_cache.py`).

**Inputs:**
- `build_index.py`: `--company <slug>` (default `demo`), `--dir data/manuals/<company>` (default derived), `--reset` (delete the collection first), `--models "A,B"` (optional).
- `build_demo_cache.py`: `--company demo`, `--out data/demo_cache.json`. Questions and expected outcomes are defined in the script (Part 4b list).

**Main flow:**
1. `build_index.py`: if `--reset`, `client.delete_collection(f"company_{company}")`; for each PDF (sorted), call `ingest_pdf(...)`; print per-file `pages / chunks / codes`; write `data/chroma_db/BUILD_INFO.json` `{chromadb_version, embed_model, built_at, company, manuals: [...]}`.
2. `build_demo_cache.py`: refuses to run if `DEMO_MODE` (prints `Set GROQ_API_KEY to build the demo cache`). For each scripted conversation, run turns in order through `orchestrator.run_chat_turn()` in-process, carrying history, and capture all events.
3. Check each turn's outcome against the expected outcome (`step`, `followup`, `refusal`, `resolved`, `step+warning`, `web_step`). On mismatch: print the diff and exit 1 without writing (rerun or adjust the question).
4. Write `demo_cache.json` (Appendix B schema) with `match_phrases` from the script, `after` links for follow-up turns, and the recorded events (minus `turn_id`, which is regenerated on replay).

**Expected behaviour:**
- `make index` on 2 manuals (~150 pages) ≤ 60 s, prints a summary table, exits 0.
- `make demo-cache` ≤ 90 s, prints `✓ 10/10 demo turns cached`, exits 0.

**Acceptance criteria:**
- [ ] Given PDFs in `data/manuals/demo/`, when I run `make index`, then `company_demo` contains their chunks and `BUILD_INFO.json` is written.
- [ ] Given `make index` run twice with `--reset`, then the chunk count is identical both times (deterministic).
- [ ] Given no `GROQ_API_KEY`, when I run `make demo-cache`, then it exits 1 with the key message and leaves the old cache unchanged.
- [ ] Given a demo turn whose outcome differs from expected, then the script exits 1 and does not overwrite the cache.

**Edge cases:**
1. **A sample PDF is scanned.** `build_index.py` prints `SKIP <file>: SCANNED_PDF` and continues with the rest; exits 1 if zero files indexed.
2. **Groq 429 during cache build.** Retries each turn up to 3 times with 5 s backoff, then exits 1.
3. **Web step expected but Tavily key missing.** The `web_step` turn fails its expected outcome; script prints `This turn needs TAVILY_API_KEY` and exits 1.
4. **LLM nondeterminism gives a different step on rerun.** Accepted; whatever passes verification is recorded. Commit the cache you rehearsed with.
5. **Index rebuilt after the cache was built.** Chunk ids are deterministic (`manual_id:page:index`), so cached citations remain valid unless the PDFs changed; `build_demo_cache.py` stores `index_built_at` and startup warns if it differs from `BUILD_INFO.json`.

**Error states:**

| Situation | Exit code | Message |
|---|---|---|
| No PDFs found | 1 | `No PDFs in data/manuals/<company>/` |
| No key for cache build | 1 | `Set GROQ_API_KEY to build the demo cache` |
| Outcome mismatch | 1 | `Turn <id>: expected <x>, got <y>. Cache not written.` |

**Dependencies:** UC-14 (ingest code), UC-03–UC-12 (live pipeline), UC-16 (consumer of the cache), UC-18 (ships the output).

**Out of scope for this use case:** Scheduled re-indexing, multi-company build in one command (run once per company), cache invalidation logic beyond the warning.

---

## Appendix A: API contracts

All three endpoints are served by FastAPI on `http://localhost:8000`. CORS allows `http://localhost:3000` and `FRONTEND_ORIGIN`. All JSON is UTF-8. Every JSON response and every `meta`/`done` event includes `demo_mode: boolean`.

### A.1 `POST /chat` request

`Content-Type: multipart/form-data`

| Field | Type | Required | Rules |
|---|---|---|---|
| `audio` | file | one of `audio`/`text` | MIME in `AUDIO_MIME_ALLOWED`, ≤ 5 MB |
| `text` | string | one of `audio`/`text` | 1–500 chars after trim |
| `session_id` | string | yes | UUID v4 |
| `company` | string | no (default `demo`) | `^[a-z0-9][a-z0-9_]{0,38}[a-z0-9]$` |
| `locale` | string | no (default `en`) | one of `SUPPORTED_LOCALES`, else `en`; language of fixed text in `message`/`text` fields |
| `history` | string (JSON) | no (default `[]`) | array of `HistoryTurn`, ≤ 6 items, ≤ 4000 chars; invalid → treated as `[]` |

`HistoryTurn`:

```json
{
  "turn_id": "string (uuid)",
  "question": "string (transcript or typed text)",
  "entities": {"model": "string|null", "error_code": "string|null"},
  "outcome": "step | followup | refusal | resolved",
  "step_text": "string|null",
  "source_ids": ["string (chunk id or URL)"],
  "demo_entry_id": "string|null"
}
```

### A.2 `POST /chat` response (SSE)

Success: `200`, `Content-Type: text/event-stream`. Each event: `event: <name>\ndata: <one-line JSON>\n\n`. Heartbeat: `: ping\n\n` every 10 s. Validation failures before streaming return the JSON error shape (A.5) with the listed HTTP code.

| Event | When | Payload |
|---|---|---|
| `meta` | always first | `{turn_id: str, session_id: str, demo_mode: bool, demo_fallback: bool, demo_entry_id: str\|null, input_mode: "voice"\|"text", transcript: str, stt_language: str\|null, entities: {model: str\|null, model_known: bool, error_code: str\|null, source: "turn"\|"history"\|"none", all_codes: [str]}, web_enabled: bool}` |
| `meta_update` | after retrieval / web / draft | `{turn_id, keywords: str\|null, rewrite_fallback: bool, filter_used: "model+code"\|"code"\|"model"\|"none"\|"unfiltered_fallback", best_sim: float\|null, web_used: bool, web_error: str\|null, language: str\|null}` (fields may arrive across several `meta_update` events; client merges) |
| `warning` | safety hit, at most once per turn, before the first step | `{turn_id, type: "safety", text: str, keywords: [str]}` |
| `step` | each verified step (max `MAX_STEPS_PER_TURN`) | `{turn_id, index: int (0-based), text: str, language: str, safety_restricted: bool, source: ManualSource \| WebSource}` |
| `followup` | UC-11 | `{turn_id, question: str}` |
| `refusal` | UC-12 / UC-16 miss | `{turn_id, reason: "no_sources"\|"no_grounded_answer"\|"all_steps_unverified"\|"demo_not_cached", text: str, web_checked: bool}` |
| `resolved` | UC-10 fixed | `{turn_id, text: str}` |
| `error` | any failure after stream start; ends the stream (no `done`) | `{turn_id, code: str, message: str, retryable: bool}` |
| `done` | always last on success | `{turn_id, demo_mode: bool, steps_shown: int, dropped_steps: int, latency_ms: int}` |

`ManualSource`:

```json
{"type": "manual", "manual_id": "string", "manual_name": "string", "page": 23, "section": "string", "chunk_id": "string", "quote": "string (exact substring from the chunk)", "similarity": 0.87}
```

`WebSource`:

```json
{"type": "web", "title": "string", "url": "string", "domain": "string", "quote": "string|null (null when safety_restricted)"}
```

Example normal stream:

```
event: meta
data: {"turn_id":"7f…","session_id":"c1…","demo_mode":false,"demo_fallback":false,"demo_entry_id":null,"input_mode":"text","transcript":"E4 aa raha hai","stt_language":null,"entities":{"model":null,"model_known":false,"error_code":"E4","source":"turn","all_codes":["E4"]},"web_enabled":true}

event: meta_update
data: {"turn_id":"7f…","keywords":"E4 error indoor coil sensor fault check","rewrite_fallback":false,"filter_used":"code","best_sim":0.88,"web_used":false,"web_error":null,"language":"hi-Latn"}

event: step
data: {"turn_id":"7f…","index":0,"text":"Indoor unit ka coil temperature sensor PCB par theek se laga hai ya nahi, check karein.","language":"hi-Latn","safety_restricted":false,"source":{"type":"manual","manual_id":"a1b2…","manual_name":"Split AC Service Manual","page":23,"section":"Troubleshooting","chunk_id":"a1b2…:23:1","quote":"Check the connection of the indoor coil temperature sensor","similarity":0.88}}

event: done
data: {"turn_id":"7f…","demo_mode":false,"steps_shown":1,"dropped_steps":0,"latency_ms":3120}
```

### A.3 Internal: rewrite LLM output (`prompts/rewrite.txt`)

```json
{"keywords": "string, ≤ 12 English words"}
```

### A.4 Internal: draft LLM output (`prompts/draft.txt`)

```json
{
  "language": "hi | hi-Latn | en | bn | ta | te | mr | kn | ml | gu | pa | or | other",
  "resolved": false,
  "needs_followup": false,
  "followup_question": "string|null (≤ 150 chars)",
  "steps": [
    {"text": "string ≤ 300 chars, one action, technician's language", "quote": "string 20–250 chars copied verbatim from the source", "source_id": "M1..M5 | W1..W3"}
  ]
}
```

`steps` has 0–3 items (`MAX_CANDIDATE_STEPS`), ordered by preference.

### A.5 Error JSON (non-streaming errors on all endpoints)

```json
{"error": {"code": "STRING_CODE", "message": "User-facing text", "retryable": false}, "demo_mode": true}
```

### A.6 `POST /ingest`

Request: `multipart/form-data`

| Field | Type | Required | Rules |
|---|---|---|---|
| `file` | file | yes | PDF, ≤ 20 MB, ≤ 400 pages, text-based, not encrypted |
| `company` | string | no (default `demo`) | `^[a-z0-9][a-z0-9_]{0,38}[a-z0-9]$` |
| `models` | string | no | comma-separated, each `^[A-Za-z0-9\-/]{3,20}$`, ≤ 30 |
| `manual_name` | string | no | ≤ 80 chars |
| `locale` | string | no (default `en`) | as in A.1 |

Response `201` (new) or `200` (duplicate):

```json
{
  "status": "indexed | duplicate",
  "manual_id": "string (16 hex)",
  "manual_name": "string",
  "company": "string",
  "collection": "company_<slug>",
  "pages": 120,
  "pages_indexed": 118,
  "chunks": 342,
  "models": ["AR18TY3QBUA"],
  "error_codes_found": ["E1", "E4", "F0"],
  "warnings": ["2 pages had no text (images) and were skipped."],
  "took_ms": 21450,
  "demo_mode": true
}
```

Errors: A.5 shape with codes from UC-13.

### A.7 `POST /check-manual`

Request: `Content-Type: application/json`

```json
{"company": "demo", "claim": "string 10–500 chars", "quote": "string 20–250 chars | null", "locale": "en"}
```

Response `200`:

```json
{
  "supported": true,
  "match_type": "exact_quote | related | none",
  "citation": {"manual_id": "string", "manual_name": "string", "page": 23, "section": "string", "chunk_id": "string", "quote": "string", "similarity": 0.91, "match_score": 97} ,
  "candidates": [{"manual_name": "string", "page": 23, "chunk_id": "string", "similarity": 0.91}],
  "demo_mode": true
}
```

`citation` is `null` when `match_type == "none"`. Errors: A.5 shape with codes from UC-15.

### A.8 Error code catalogue

| Code | HTTP / channel | Endpoint | Retryable |
|---|---|---|---|
| `EMPTY_INPUT` | 400 | /chat | no |
| `AMBIGUOUS_INPUT` | 400 | /chat | no |
| `TEXT_TOO_LONG` | 400 | /chat | no |
| `INVALID_COMPANY` | 400 | all | no |
| `UNKNOWN_COMPANY` | 404 | /chat, /check-manual | no |
| `AUDIO_TOO_LARGE` | 413 | /chat | no |
| `UNSUPPORTED_AUDIO` | 415 | /chat | no |
| `EMPTY_TRANSCRIPT` | SSE | /chat | yes |
| `STT_FAILED` | SSE | /chat | yes |
| `STT_UNAVAILABLE` | SSE | /chat | no |
| `RATE_LIMITED` | SSE | /chat | yes |
| `LLM_FAILED` | SSE | /chat | yes |
| `LLM_AUTH` | SSE | /chat | no |
| `TIMEOUT` | SSE | /chat | yes |
| `INDEX_UNAVAILABLE` | SSE / 500 | /chat, /check-manual | no |
| `INTERNAL` | SSE / 500 | all | yes |
| `NO_FILE` | 400 | /ingest | no |
| `INVALID_MODELS` | 400 | /ingest | no |
| `PDF_TOO_LARGE` | 413 | /ingest | no |
| `NOT_A_PDF` | 415 | /ingest | no |
| `CORRUPT_PDF` | 422 | /ingest | no |
| `ENCRYPTED_PDF` | 422 | /ingest | no |
| `SCANNED_PDF` | 422 | /ingest | no |
| `TOO_MANY_PAGES` | 422 | /ingest | no |
| `NOT_AC_MANUAL` | 422 | /ingest | no |
| `INDEX_WRITE_FAILED` | 500 | /ingest | yes |
| `INVALID_REQUEST` | 400 | /chat (bad `session_id`), /check-manual | no |
| `CLAIM_TOO_SHORT` | 400 | /check-manual | no |
| `CLAIM_TOO_LONG` | 400 | /check-manual | no |

---

## Appendix B: `data/demo_cache.json` schema

```json
{
  "version": 1,
  "generated_at": "ISO-8601",
  "index_built_at": "ISO-8601 (from BUILD_INFO.json)",
  "company": "demo",
  "entries": [
    {
      "id": "q1_e4",
      "after": null,
      "code": "E4",
      "match_phrases": ["mera split ac e4 error dikha raha hai", "ac me e4 aa raha hai", "AC showing E4 error", "एसी में ई4 एरर आ रहा है"],
      "expected_outcome": "step",
      "events": [{"event": "meta", "data": {}}, {"event": "step", "data": {}}, {"event": "done", "data": {}}]
    }
  ]
}
```

`after` = id of the entry that must precede this one in the session (for follow-up turns). `code` = the error code this entry answers, or `null`; used by the match guard in 0b.10.

---

## Appendix C: Pydantic models (`backend/app/schemas.py`)

A Pydantic model is a data shape, not a process. Its **input** is raw data (form fields, a JSON body, an LLM's JSON text, a Chroma result). Pydantic checks every field's type and rules and either gives back a typed Python object or raises a validation error. Its **output** is that object, which code passes to the next step, or turns back into JSON with `.model_dump()` / `.model_dump_json()`. So for each model below, "Filled from" is its input, "Goes to" is where the object is used, and "Fields" is what it holds.

All models live in `schemas.py`, use Pydantic v2, and set `model_config = ConfigDict(extra="ignore")` for inbound data (unknown fields are dropped) and `extra="forbid"` for LLM output (so a misspelled key fails loudly and triggers the JSON retry). `frontend/lib/types.ts` mirrors the request, event and response models one to one.

Shared field types: `Slug` = `str` matching `^[a-z0-9][a-z0-9_]{0,38}[a-z0-9]$`; `LangTag` = `Literal["hi","hi-Latn","en","bn","ta","te","mr","kn","ml","gu","pa","or","other"]`; `ErrorCode` = `str` like `E4`, `CH5`.

### C.1 Request models (data coming in)

| Model | Filled from | Goes to | Fields |
|---|---|---|---|
| `HistoryEntities` | each item of the `history` form field | `HistoryTurn` | `model: str \| None`, `error_code: str \| None` |
| `HistoryTurn` | the `history` form field (JSON string), parsed in `routes/chat.py` | `extract.py` (carry-forward), `rewrite.py` (last 2), `draft.py` (all), `demo_mode.py` (`demo_entry_id`) | `turn_id: UUID`, `question: str` (≤ 500), `entities: HistoryEntities`, `outcome: Literal["step","followup","refusal","resolved"]`, `step_text: str \| None` (≤ 300), `source_ids: list[str]` (≤ 3), `demo_entry_id: str \| None` |
| `ChatInput` | built in `routes/chat.py` from the multipart fields after the checks in D.1 | `orchestrator.run_chat_turn()` or `demo_mode.replay()` | `input_mode: Literal["voice","text"]`, `text: str \| None` (1–500), `audio: bytes \| None` (≤ 5 MB), `audio_mime: str \| None`, `session_id: UUID`, `company: Slug`, `locale: str = "en"`, `history: list[HistoryTurn]` (≤ 6, invalid → `[]`), `received_at: float` (for `TURN_DEADLINE`) |
| `IngestInput` | built in `routes/ingest.py` from the multipart fields | `indexer.ingest_pdf()` | `company: Slug`, `locale: str = "en"`, `models: list[str]` (comma string split, each `^[A-Za-z0-9\-/]{3,20}$`, ≤ 30), `manual_name: str \| None` (≤ 80), `filename: str`. The PDF bytes are passed next to it, not stored in the model |
| `CheckManualRequest` | the JSON body of `POST /check-manual` | `verify.check_claim()` | `company: Slug = "demo"`, `claim: str` (10–500 after trim), `quote: str \| None` (20–250), `locale: str = "en"` |

### C.2 Internal pipeline models (data passed from one step to the next)

These never leave the server. They make each pipeline function's input and output explicit and easy to fake in tests.

| Model | Filled from | Goes to | Fields |
|---|---|---|---|
| `Transcript` | Groq Whisper `verbose_json` response, in `stt.py` | orchestrator (`meta` event, then UC-03) | `text: str` (normalised), `raw_text: str`, `language: str \| None`, `duration_s: float`, `avg_no_speech_prob: float` |
| `Entities` | `extract.py` (regex + history carry-forward) | `retrieve.py` (`where` filter), `web.py` (query), `draft.py` (context), `meta` event | `model: str \| None`, `model_known: bool`, `error_code: str \| None`, `all_codes: list[str]`, `source: Literal["turn","history","none"]`, `where: dict \| None` (excluded from the event) |
| `RewriteResult` | the rewrite LLM's JSON text (A.3) | `retrieve.py` | `keywords: str` (1–25 words; otherwise the original text is used) |
| `RetrievedChunk` | one Chroma query row | `RetrievalResult`, `draft.py`, `verify.py` | `source_id: str` (`M1`..`M5`), `chunk_id: str`, `manual_id: str`, `manual_name: str`, `page: int`, `section: str`, `text: str`, `similarity: float` |
| `RetrievalResult` | `retrieve.py` | orchestrator (weak check), `meta_update` event, `draft.py` | `keywords: str`, `rewrite_fallback: bool`, `chunks: list[RetrievedChunk]`, `best_sim: float \| None`, `weak: bool`, `filter_used: Literal["model+code","code","model","none","unfiltered_fallback"]`, `collection_count: int` |
| `WebResult` | one Tavily result, in `web.py` | `draft.py`, `verify.py` | `source_id: str` (`W1`..`W3`), `title: str`, `url: HttpUrl`, `domain: str`, `content: str` (80–1500) |
| `DraftStep` | one item of the draft LLM's `steps` | `verify.verify_step()` | `text: str` (≤ 300 after truncation), `quote: str`, `source_id: str` |
| `DraftResult` | the draft LLM's JSON text (A.4) | orchestrator | `language: LangTag`, `resolved: bool`, `needs_followup: bool`, `followup_question: str \| None` (≤ 150), `steps: list[DraftStep]` (0–3) |
| `VerifiedStep` | `verify.verify_step()` on a pass | `safety.apply_safety()`, then `StepEvent` | `text: str`, `language: LangTag`, `source: ManualSource \| WebSource`, `match_score: int`, `safety_restricted: bool = False`, `safety_keywords: list[str]` |
| `VerifyFailure` | `verify.verify_step()` on a fail | log line, `done.dropped_steps` count | `source_id: str`, `quote: str`, `reason: Literal["unknown_source","quote_length","quote_mismatch"]`, `score: int \| None` |
| `ParsedPage` | `parser.parse_pdf()`, one per PDF page | `metadata.py`, `chunker.py` | `page: int` (1-based), `text: str`, `image_only: bool`, `section: str` |
| `ParsedPdf` | `parser.parse_pdf()` | `indexer.py` | `pages: list[ParsedPage]`, `page_count: int`, `toc: list[tuple[int, str, int]]`, `title: str \| None` |
| `ChunkRecord` | `chunker.py` + `metadata.py` | `indexer.py` (`collection.upsert`) | `id: str` (`<manual_id>:<page>:<index>`), `text: str`, `metadata: dict[str, str \| int \| bool]` (UC-14 step 8) |
| `DemoCacheEvent` | one item of an entry's `events` in `demo_cache.json` | `demo_mode.replay()` | `event: str`, `data: dict` |
| `DemoCacheEntry` | one item of `entries` | `demo_mode.match_demo()` | `id: str`, `after: str \| None`, `code: str \| None`, `match_phrases: list[str]` (3–5), `expected_outcome: str`, `events: list[DemoCacheEvent]` |
| `DemoCache` | `data/demo_cache.json`, loaded at startup | `demo_mode.py` | `version: int`, `generated_at: datetime`, `index_built_at: datetime`, `company: Slug`, `entries: list[DemoCacheEntry]` |

### C.3 Response and event models (data going out)

| Model | Filled from | Goes to | Fields |
|---|---|---|---|
| `ManualSource` | `RetrievedChunk` + verified quote | inside `StepEvent`, `Citation` | `type: Literal["manual"]`, `manual_id`, `manual_name`, `page: int`, `section`, `chunk_id`, `quote: str` (exact source substring), `similarity: float` |
| `WebSource` | `WebResult` + verified quote | inside `StepEvent` | `type: Literal["web"]`, `title`, `url`, `domain`, `quote: str \| None` (null when safety-restricted) |
| `MetaEvent` | orchestrator after STT/text + UC-03 | SSE `meta` | the A.2 `meta` fields |
| `MetaUpdateEvent` | orchestrator after rewrite, retrieval, web, draft | SSE `meta_update` | the A.2 `meta_update` fields, all optional except `turn_id` |
| `WarningEvent` | `safety.py` | SSE `warning` | `turn_id`, `type: Literal["safety"]`, `text`, `keywords: list[str]` |
| `StepEvent` | `VerifiedStep` | SSE `step` | `turn_id`, `index: int`, `text`, `language`, `safety_restricted: bool`, `source: ManualSource \| WebSource` (discriminated on `type`) |
| `FollowupEvent` | orchestrator (UC-11) | SSE `followup` | `turn_id`, `question: str` |
| `RefusalEvent` | orchestrator (UC-12) / demo miss | SSE `refusal` | `turn_id`, `reason: Literal["no_sources","no_grounded_answer","all_steps_unverified","demo_not_cached"]`, `text`, `web_checked: bool` |
| `ResolvedEvent` | orchestrator (UC-10) | SSE `resolved` | `turn_id`, `text` |
| `ErrorEvent` | any `AppError` after the stream started | SSE `error` (last event) | `turn_id`, `code`, `message`, `retryable: bool` |
| `DoneEvent` | orchestrator at the end | SSE `done` (last event) | `turn_id`, `demo_mode: bool`, `steps_shown: int`, `dropped_steps: int`, `latency_ms: int` |
| `IngestResponse` | `indexer.ingest_pdf()` result | `POST /ingest` JSON body | the A.6 fields |
| `Citation` | best chunk in `check_claim()` | inside `CheckManualResponse` | `manual_id`, `manual_name`, `page`, `section`, `chunk_id`, `quote`, `similarity: float`, `match_score: int` |
| `Candidate` | top-3 chunks in `check_claim()` | inside `CheckManualResponse` | `manual_name`, `page`, `chunk_id`, `similarity` |
| `CheckManualResponse` | `verify.check_claim()` | `POST /check-manual` JSON body | `supported: bool`, `match_type: Literal["exact_quote","related","none"]`, `citation: Citation \| None`, `candidates: list[Candidate]`, `demo_mode: bool` |
| `ErrorBody` / `ErrorResponse` | `errors.py` exception handler | JSON body of every non-streaming error (A.5) | `ErrorBody{code, message, retryable}`; `ErrorResponse{error: ErrorBody, demo_mode: bool}` |

**Count:** 5 request models, 16 internal models, 17 response/event models (38 total). If time runs short, the internal models in C.2 can be plain `@dataclass`es; the request and response models must stay Pydantic because FastAPI validates and documents them.

---

## Appendix D: Route design (the three endpoints)

There are exactly three routes. FastAPI also serves its built-in `GET /docs` and `GET /openapi.json`; we add nothing else (the Docker health check uses `/openapi.json`). Every check runs in the order listed, cheapest first, and the first failure returns the A.5 error JSON.

### D.1 `POST /chat`

- **File / handler:** `routes/chat.py`, `async def chat(request: Request, audio: UploadFile | None = File(None), text: str | None = Form(None), session_id: str = Form(...), company: str = Form("demo"), history: str = Form("[]"), locale: str = Form("en"))`.
- **Request:** `multipart/form-data` (A.1). Multipart because one route takes both a file (voice) and plain text.
- **Checks before streaming (JSON error, no stream):**
  1. Exactly one of `audio` / non-empty `text`: both → `400 AMBIGUOUS_INPUT`, neither → `400 EMPTY_INPUT`.
  2. Text: trim; > 500 chars → `400 TEXT_TOO_LONG`; no letters or digits left → `400 EMPTY_INPUT`.
  3. Audio: MIME (without `;codecs=`) not allowed → `415 UNSUPPORTED_AUDIO`; read up to 5 MB + 1 byte, over → `413 AUDIO_TOO_LARGE`.
  4. `session_id` not a UUID → `400 INVALID_REQUEST`.
  5. `company` slug invalid → `400 INVALID_COMPANY`; collection missing → `404 UNKNOWN_COMPANY`.
  6. `history` parsed leniently into `list[HistoryTurn]` (never fails).
- **Then:** builds `ChatInput`, picks `demo_mode.replay(input)` if `DEMO_MODE`, else `orchestrator.run_chat_turn(input)`, and returns `StreamingResponse(generator, media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})`.
- **Response:** `200` SSE stream with the A.2 events. Failures after this point arrive as an `error` event, never as an HTTP error code.
- **Example:** `curl -N -X POST localhost:8000/chat -F text="E4 aa raha hai" -F session_id=$(uuidgen)`.

### D.2 `POST /ingest`

- **File / handler:** `routes/ingest.py`, `async def ingest(request: Request, file: UploadFile | None = File(None), company: str = Form("demo"), models: str = Form(""), manual_name: str | None = Form(None), locale: str = Form("en"))`.
- **Request:** `multipart/form-data` (A.6).
- **Checks:** `Content-Length` header > 20 MB → `413 PDF_TOO_LARGE` (before reading the body); no file → `400 NO_FILE`; slug → `400 INVALID_COMPANY`; models field → `400 INVALID_MODELS`; read bytes, over 20 MB → `413`; first 5 bytes not `%PDF-` → `415 NOT_A_PDF`.
- **Then:** `await run_in_threadpool(indexer.ingest_pdf, pdf_bytes, IngestInput(...))`. Parse, AC check, chunk, embed and upsert all happen in that worker thread (UC-14). PDF errors raised inside (`CORRUPT_PDF`, `ENCRYPTED_PDF`, `SCANNED_PDF`, `TOO_MANY_PAGES`, `NOT_AC_MANUAL`) become `422`; write errors become `500 INDEX_WRITE_FAILED`.
- **Response:** `201` (new) or `200` (duplicate) with `IngestResponse` JSON.
- **Example:** `curl -X POST localhost:8000/ingest -F file=@manual.pdf -F company=demo -F models="AR18TY3QBUA"`.

### D.3 `POST /check-manual`

- **File / handler:** `routes/check_manual.py`, `async def check_manual(body: CheckManualRequest)`.
- **Request:** `application/json` (A.7). FastAPI validates the body against `CheckManualRequest`; its 422 validation error is mapped by `errors.py` to `400 INVALID_REQUEST`, `CLAIM_TOO_SHORT` or `CLAIM_TOO_LONG`.
- **Checks:** slug → `400`; collection missing → `404 UNKNOWN_COMPANY`.
- **Then:** `await run_in_threadpool(verify.check_claim, body.company, body.claim, body.quote)` (embedding is CPU work). No LLM, no web, works with no keys.
- **Response:** `200` `CheckManualResponse`.
- **Example:** `curl -X POST localhost:8000/check-manual -H 'Content-Type: application/json' -d '{"company":"demo","claim":"Check the indoor coil temperature sensor connection"}'`.

---

## Appendix E: What is asynchronous and where people wait

FastAPI runs on one event loop. Anything that waits on the network is awaited (the loop serves other requests meanwhile). Anything that keeps the CPU busy (embedding, PDF parsing, fuzzy matching on many chunks) is pushed to a worker thread with `run_in_threadpool` / `asyncio.to_thread`, otherwise one upload would freeze every chat. The Groq SDK's `AsyncGroq` client is used for Whisper and both LLM calls; Tavily's client is synchronous, so it runs in a thread.

### E.1 One live `/chat` turn

The steps run **one after another**, because each needs the previous one's output (no transcript → nothing to search; no chunks → nothing to draft from). Only the Tavily call is optional.

| # | Step | Kind | How it runs | Own timeout | Typical | Worst before giving up |
|---|---|---|---|---|---|---|
| 1 | Validation, read upload | trivial | inline | none | < 50 ms | 413/415 instantly |
| 2 | Whisper (voice only) | network | `await AsyncGroq` | 15 s | 0.5–1.5 s | 15 s (+ 3 s on a 429 retry) |
| 3 | Regex extraction | CPU, tiny | inline | none | < 5 ms | < 5 ms |
| 4 | Keyword rewrite | network | `await AsyncGroq` | 20 s | 0.3–0.7 s | 20 s, then falls back to the original text |
| 5 | Embed query + Chroma query | CPU | `run_in_threadpool` | none | 50–150 ms | ~0.5 s on a slow laptop |
| 6 | Tavily (weak retrieval only) | network | `asyncio.to_thread` | 6 s | ~1.5 s | 6 s, then continues without web |
| 7 | Draft LLM | network | `await AsyncGroq` | 20 s | 1.5–2.5 s | 20 s (+ 1 JSON retry), then `LLM_FAILED` |
| 8 | Verify + safety | CPU, small | inline | none | < 20 ms | < 50 ms |
| 9 | Stream events | network out | async generator | none | instant | n/a |

- **Whole turn:** capped by `TURN_DEADLINE` = 35 s (0b.8). Typical totals: typed ≈ 2.5–4 s, voice ≈ 3.5–6 s, plus ~1.5 s when Tavily runs.
- **What the technician sees while waiting:** after step 1 the input is disabled; after step 2 the transcript bubble appears (`meta`); during 4–7 the typing indicator `Checking the manual...`, which changes to `Not much in the manual, checking the web...` when step 6 starts; the step card appears at step 9.
- **DEMO_MODE turn:** no network calls; a fuzzy match (< 5 ms) and a deliberate 250 ms pause before the step, so it feels like a real answer.

### E.2 Other waits

| What | Kind | How it runs | Typical wait | Who waits and what they see |
|---|---|---|---|---|
| `/ingest` | CPU heavy (parse + embed) | `run_in_threadpool`; one HTTP request that returns only when indexing is done | 3-page PDF ~2 s; 100 pages ≤ 45 s; 400 pages 60–90 s | The uploader sees the spinner `Reading the manual...`; chat stays responsive for everyone else. Client gives up at 120 s |
| Two uploads to the same company | lock | per-collection `threading.Lock` around the upsert (a thread lock, because the upsert runs in a worker thread where an `asyncio.Lock` cannot be used) | the second waits for the first | Second uploader just sees a longer spinner |
| `/check-manual` | CPU, small | `run_in_threadpool` | ≤ 300 ms | API caller |
| Backend startup | CPU + disk | before the server accepts requests | 5–20 s (loading e5 is most of it) | Docker marks the backend healthy only after this; the frontend container waits for it |
| First `docker compose up --build` | download + install | one time | 5–10 min | The developer; later starts take seconds |

---

## Appendix F: Test plan (`backend/tests/`)

Nothing has been written yet: the file tree in Part 1 is the plan. All tests run with `pytest` and need **no API keys and no network**. Groq and Tavily are always replaced by fakes, so tests are fast, free and give the same result every time. Run them with `make test`, or `docker compose run --rm backend pytest backend/tests`.

### F.1 Two meanings of "fixture"

- **`tests/fixtures/` (folder):** small input **files** the tests read. `tiny_manual.pdf` (3 text pages; page 2 has `E4: Indoor coil sensor fault` with its fix, page 3 has `E1` and a filter-cleaning section, and a TOC with a `Troubleshooting` entry), `scanned.pdf` (pages that are only images, no text), `corrupt.pdf` (the first 2 KB of `tiny_manual.pdf`, so it is cut off). They are produced by `tests/fixtures/make_fixtures.py` with PyMuPDF, so nobody hand-crafts PDFs, and the outputs are committed.
- **pytest fixtures (`conftest.py`):** small setup **functions** that pytest runs before a test and hands to it by name. A test that writes `def test_x(tmp_chroma, fake_groq):` automatically gets a fresh empty Chroma folder and a fake Groq client.

### F.2 Fixtures in `conftest.py`

| Fixture | What it provides |
|---|---|
| `tmp_chroma` | A temporary folder used as `CHROMA_PATH`, with a fresh Chroma client, deleted after the test |
| `tiny_pdf`, `scanned_pdf`, `corrupt_pdf` | The bytes of the three fixture files |
| `indexed_test_company` | `tiny_manual.pdf` already ingested into `company_test` (built once per test session, because embedding takes a few seconds) |
| `fake_groq` | A stand-in for `AsyncGroq`. Each test scripts what it returns (a transcript, rewrite JSON, draft JSON) or raises (429, timeout, 401). It records every call so tests can assert on prompts |
| `fake_tavily` | A stand-in for Tavily: scripted results or an error, plus a call counter (used to prove Tavily was *not* called) |
| `live_mode` / `demo_mode` | Set the env flags (`GROQ_API_KEY` dummy value or empty) and reload `config` |
| `client` | FastAPI `TestClient` wired to the fakes above |
| `read_sse` | Helper that turns a streamed `/chat` response into a list of `(event_name, data_dict)` pairs, ignoring `: ping` lines |

### F.3 What each test file checks

| File | Use cases | What is tested (examples) |
|---|---|---|
| `test_extract.py` | UC-03 | `E 4`, `e-4`, `E four`, `E for`, `ई 4`, `E04`, `error code e4` all give `E4`; `CH 05` gives `CH5`; `230V`, `1.5 ton`, `PCB`, `H2O` give no code; two codes pick the right one; fuzzy known-model match; carry-forward from history; the `where` filter shape |
| `test_verify.py` | UC-06, UC-15 | exact quote passes; case, whitespace, curly quotes, line-break hyphen and `ﬁ` ligature still pass; paraphrase fails `quote_mismatch`; 16-char quote fails `quote_length`; unknown `M4` fails `unknown_source`; `quote` in the event is the source's own substring |
| `test_safety.py` | UC-07 | `capacitor`, `gas khatam`, `करंट` match; `delivery` does not match `live`; web step on a safety topic becomes `WEB_SAFETY_TEXT` with no quote; one `warning` per turn; a matching question alone shows the banner |
| `test_retrieve.py` | UC-04 | using `indexed_test_company` and real e5: `E4 aa raha hai` returns a page-2 chunk with `ec_E4`; `E99` falls back to unfiltered; chunks under 0.70 are dropped; `weak` flag; rewrite timeout falls back to raw text |
| `test_ingest.py` | UC-13, UC-14 | `tiny_manual.pdf` → `201`, 3 pages, chunks > 0, `E1`/`E4` found, `section == "Troubleshooting"`; same file again → `200 duplicate` and chunk count unchanged; scanned → `422 SCANNED_PDF`; corrupt → `422 CORRUPT_PDF`; renamed `.txt` → `415`; 21 MB body → `413`; every chunk's text is inside one page |
| `test_check_manual.py` | UC-15 | sentence copied from page 2 → `supported`, `exact_quote`, page 2; paraphrase → `related`; unrelated claim → `none` or `related`; 5-char claim → `400 CLAIM_TOO_SHORT`; works in demo mode |
| `test_chat_stream.py` | UC-01, 02, 05, 06, 08, 10, 11, 12, 17 | with `fake_groq`: event order `meta → meta_update → step → done` with one `turn_id`; candidate 1 fails, candidate 2 is streamed, `dropped_steps == 1`; all fail → `refusal all_steps_unverified`; `resolved`; follow-up and never two in a row; weak retrieval calls `fake_tavily` once, strong does not, no key never calls it; Groq 429 twice → `error RATE_LIMITED`; empty transcript → `EMPTY_TRANSCRIPT`; all the pre-stream `400/413/415/404` checks; broken `history` still works |
| `test_locales.py` | Localisation | every `t("...")` key in backend and frontend code exists in `en.json`; any other locale file has exactly the keys of `en.json`; an unknown `locale` falls back to `en` |
| `test_demo_mode.py` | UC-16 | app starts with no keys; `demo_cache.json` loads; chip text replays a cited step with `demo_mode: true`; turn-2 phrase after turn 1 gives the turn-2 entry; `ac` alone and `ac mein e1 aa raha hai` do **not** replay the E4 entry (0b.10 guards); unknown text → `demo_not_cached`; voice → `STT_UNAVAILABLE` |

**Not automated in the MVP:** the frontend (recording, TTS, rendering). It is checked by hand with the list in Appendix H.3 on a laptop and a phone before submission. `scripts/smoke_test.sh` runs the README curl examples against a running server as a final end-to-end check.

---

## Appendix G: Docker setup

Docker is the main way to run KaamSaathi, so it builds and runs the same way on macOS, Windows and Linux. The Makefile path (UC-18) stays as the no-Docker option. The only thing a machine needs is Docker Desktop (macOS, Windows) or Docker Engine with Compose v2 (Linux).

### G.1 Files

`backend/Dockerfile` (build context = repo root, so it can copy `scripts/` and `data/`):

```dockerfile
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/opt/hf
WORKDIR /repo
COPY backend/requirements.txt backend/requirements.txt
# CPU-only torch first, so sentence-transformers does not pull the multi-GB CUDA build
ARG TORCH_VERSION=2.5.1
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==${TORCH_VERSION} \
 && pip install -r backend/requirements.txt
# Bake the e5 model into the image so the container works offline
COPY scripts/download_model.py scripts/download_model.py
RUN python scripts/download_model.py
COPY backend backend
COPY scripts scripts
COPY data data
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=12 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/openapi.json')"
CMD ["uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
```

`frontend/Dockerfile`:

```dockerfile
FROM node:20-slim AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ARG NEXT_PUBLIC_KEYS_MODE=
ARG NEXT_PUBLIC_COMPANIES=demo
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL NEXT_PUBLIC_KEYS_MODE=$NEXT_PUBLIC_KEYS_MODE NEXT_PUBLIC_COMPANIES=$NEXT_PUBLIC_COMPANIES
RUN npm run build

FROM node:20-slim
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /app ./
EXPOSE 3000
CMD ["npx", "next", "start", "-p", "3000"]
```

`docker-compose.yml` (repo root):

```yaml
services:
  backend:
    build: { context: ., dockerfile: backend/Dockerfile }
    ports: ["8000:8000"]
    environment:
      GROQ_API_KEY: ${GROQ_API_KEY:-}
      TAVILY_API_KEY: ${TAVILY_API_KEY:-}
      GROQ_DRAFT_MODEL: ${GROQ_DRAFT_MODEL:-llama-3.3-70b-versatile}
      DEMO_MODE: ${DEMO_MODE:-}
      FRONTEND_ORIGIN: ${FRONTEND_ORIGIN:-http://localhost:3000}
    volumes:
      - ./data:/repo/data          # committed index + uploads persist on the host
  frontend:
    build:
      context: .
      dockerfile: frontend/Dockerfile
      args:
        NEXT_PUBLIC_API_URL: ${NEXT_PUBLIC_API_URL:-http://localhost:8000}
        NEXT_PUBLIC_KEYS_MODE: ${GROQ_API_KEY:+live}   # "live" if a key is set, else empty (demo)
        NEXT_PUBLIC_COMPANIES: ${NEXT_PUBLIC_COMPANIES:-demo}
    ports: ["3000:3000"]
    depends_on:
      backend: { condition: service_healthy }
```

`.dockerignore`: `.git`, `.env`, `**/node_modules`, `**/.next`, `backend/.venv`, `**/__pycache__`. Excluding `.env` means API keys are never copied into an image; they reach the backend only as environment variables at run time.

`.gitattributes`: `* text=auto eol=lf`, so a Windows clone does not add `\r` to shell scripts and break them inside Linux containers.

### G.2 Commands

| Task | Command |
|---|---|
| First run (README) | `git clone <repo-url> kaamsaathi && cd kaamsaathi`, then optionally `cp .env.example .env` to add keys, then `docker compose up --build` and open `http://localhost:3000` |
| Run tests | `docker compose run --rm backend pytest backend/tests` (alias `make docker-test`) |
| Rebuild index | `docker compose run --rm backend python scripts/build_index.py --company demo --reset` (writes to the host's `data/` through the volume) |
| Rebuild demo cache | `docker compose run --rm backend python scripts/build_demo_cache.py` (needs `GROQ_API_KEY` in `.env`) |
| Stop | `Ctrl-C`, or `docker compose down` |

Notes:

- Compose reads `.env` from the repo root for the `${...}` values. If `.env` does not exist, every value falls back to its default and the app runs in DEMO_MODE.
- `NEXT_PUBLIC_*` values are fixed when the frontend image is built. After adding or removing `GROQ_API_KEY`, run `docker compose up --build` again so the badge is right. The backend's `demo_mode` field still corrects the badge on the first response if they ever disagree.
- First build: about 5–10 min and a ~2.5–3 GB backend image (CPU torch plus the 470 MB model). Later starts take seconds.
- All base images are multi-architecture, so the same files work on Apple Silicon and Intel/AMD machines.

---

## Appendix H: Testing it on a phone

KaamSaathi is a **mobile-first web app**, not a native Android or iOS app. There is nothing to install from a store: the technician opens a URL in Chrome (Android) or Safari (iPhone). The same Next.js app works on a laptop, so most testing happens in a desktop browser, and the phone is for the final real-device check.

### H.1 Three ways to test, in the order to use them

1. **Laptop browser, phone-sized (fastest, every day).** Run the app, open `http://localhost:3000` in Chrome, open DevTools and turn on device mode (for example a 390 × 844 phone). This checks layout, touch-target sizes and the full flow. The mic works, because `localhost` counts as a secure page.
2. **Real Android phone over USB (real mic and TTS, no HTTPS setup).** Turn on USB debugging on the phone, connect it, and run `adb reverse tcp:3000 tcp:3000` and `adb reverse tcp:8000 tcp:8000`. On the phone, open `http://localhost:3000` in Chrome. The phone's `localhost` now points at the laptop, so the mic is allowed and `NEXT_PUBLIC_API_URL=http://localhost:8000` still works unchanged. `chrome://inspect` on the laptop shows the phone's console.
3. **Any phone, including iPhone (needs HTTPS).** Phone browsers only allow the mic on HTTPS pages (or `localhost`). Expose both ports through a free HTTPS tunnel, for example `cloudflared tunnel --url http://localhost:3000` and the same for `8000`, which print two `https://...trycloudflare.com` URLs. Set `NEXT_PUBLIC_API_URL=<backend tunnel URL>` and `FRONTEND_ORIGIN=<frontend tunnel URL>` in `.env`, restart (with Docker, `docker compose up --build`), and open the frontend URL on the phone. This is also the setup for showing judges the app on their own phones.

### H.2 What only a real phone can show

- iOS Safari records `audio/mp4`, not webm (UC-01 acceptance criterion).
- Which `speechSynthesis` voices the phone has for Hindi and Tamil (UC-09).
- The iOS silent switch muting speech.
- Real mobile network behaviour for the SSE stream and the heartbeat.

### H.3 Manual checklist before submitting

- [ ] Fresh clone, `docker compose up --build`, no `.env`: `DEMO MODE` badge shows and all 10 demo chips replay (laptop).
- [ ] With keys: speak demo question 1 and 2 on an Android phone; transcript, cited step and speech all work.
- [ ] Same on an iPhone through the tunnel.
- [ ] Capacitor question shows the red safety banner; refusal question shows the refusal card.
- [ ] Upload `tiny_manual.pdf` to a new company and ask about `E4` there.

---

## Part 4a: Build order (4-hour solo build)

Times are cumulative. Each block ends with the listed check passing. If a block overruns by 15 min, apply the cut noted. Docker adds roughly 20 minutes (writing the files in block 1, the first slow build, and the fresh-clone check at the end); start the first `docker compose build` early and let it run while you write code.

| Time | Use cases | Build | Done when |
|---|---|---|---|
| 0:00–0:20 | UC-18 (skeleton) | Repo tree, `docker-compose.yml`, both `Dockerfile`s, `.dockerignore`, `Makefile`, `config.py`, `schemas.py` (Appendix C), `locales/en.json` + `t()` helpers on both sides, FastAPI with 3 stub routes, Next.js page shell, `.env.example` | `docker compose up --build` serves both; stubs return fixed JSON |
| 0:20–0:55 | UC-14, UC-19 (index part), UC-13 (API only) | `parser.py`, `chunker.py`, `metadata.py`, `indexer.py`, `embeddings.py`, `chroma_store.py`, `build_index.py`; pick the sample manual and build `company_demo` | `make index` works; a chunk with `ec_E4` exists; `curl /ingest` returns 201 |
| 0:55–1:10 | UC-03 | `extract.py` + `test_extract.py` | All UC-03 acceptance cases pass |
| 1:10–1:30 | UC-04 | `rewrite.py`, `retrieve.py` (filter → unfiltered, thresholds) | Demo question top chunk is the right page |
| 1:30–2:05 | UC-06, UC-12, UC-08 (backend) | `draft.py`, `verify.py`, `messages.py`, `sse.py`, `orchestrator.py`, `routes/chat.py` (text only) | `curl -N /chat -F text="E4 aa raha hai"` streams `meta → step → done` with a real quote |
| 2:05–2:45 | UC-02, UC-08 (frontend), UC-09 | `TextInput`, `sse.ts`, `api.ts`, `StepCard`, `CitationCard`, `WebSourceCard`, `RefusalCard`, `ErrorToast`, `tts.ts` | Typed question shows a cited step card and it is spoken |
| 2:45–3:05 | UC-01 | `recorder.ts`, `MicButton`, `stt.py` | Spoken Hinglish question returns a step on Chrome and iOS Safari |
| 3:05–3:20 | UC-10, UC-11 | `session.ts` history, draft prompt rules, follow-up rule, `NewProblemButton` | Two-turn E4 conversation gives two different steps; "ho gaya" resolves |
| 3:20–3:30 | UC-07, UC-05, UC-17 | `safety.py` + keywords file, `web.py`, `SafetyBanner` | Capacitor question shows banner; weak question shows ⚠ web card; no-Tavily run is clean |
| 3:30–3:45 | UC-16, UC-19 (cache part) | `demo_mode.py`, `build_demo_cache.py`, `DemoBadge`, `DemoChips`, `next.config.js` mode flag | With key removed, chips replay all scripted answers; badge visible on load. **Never cut this block: it is a hackathon rule.** |
| 3:45–4:00 | UC-13 (UI), UC-15, UC-18 (final) | `upload/page.tsx`, `routes/check_manual.py`, README, fresh-clone test in a temp folder with Docker, phone check (Appendix H) | Fresh clone + `docker compose up --build` runs the demo with no keys |

**Cut order if behind schedule** (cut the first first): UC-13 upload page (keep the `/ingest` API, demo with curl) → UC-15 `related` match type (keep exact only) → UC-09 voice selection logic (use default voice) → UC-11 LLM-asked follow-ups (keep only the deterministic rule). Never cut: UC-06 verification, UC-07 safety banner, UC-12 refusal, UC-16 DEMO_MODE, UC-18 README.

---

## Part 4b: Scripted demo questions DEMO_MODE must cache

These assume the sample manual documents error codes `E4` and `E1` and has a cleaning/maintenance section. After choosing the real manual (block 0:20), replace the codes with ones that exist in it, keeping the shapes. Each row is one cache entry; `after` links make the multi-turn conversation work in demo mode.

| # | Entry id | After | Technician says (chip text) | Language | Expected outcome | What it demonstrates |
|---|---|---|---|---|---|---|
| 1 | `q1_e4` | – | `Mera split AC E4 error dikha raha hai` | Hinglish | `step` (manual citation) | Hero flow: one cited step |
| 2 | `q1_e4_t2` | `q1_e4` | `Sensor check kar liya, abhi bhi E4 aa raha hai` | Hinglish | `step` (different manual step) | Adaptive loop uses earlier steps |
| 3 | `q1_e4_t3` | `q1_e4_t2` | `Ho gaya, ab theek chal raha hai` | Hinglish | `resolved` | Loop ends when fixed |
| 4 | `q2_nocool` | – | `AC kaam nahi kar raha` | Hinglish | `followup` | ONE follow-up when code/model missing |
| 5 | `q2_nocool_t2` | `q2_nocool` | `E1 likha aa raha hai` | Hinglish | `step` | Follow-up answer leads to a cited step |
| 6 | `q3_hindi_leak` | – | `इनडोर यूनिट से पानी टपक रहा है` | Hindi (Devanagari) | `step` | Reply in Devanagari, manual citation |
| 7 | `q4_capacitor` | – | `Outdoor unit ka capacitor kaise check karu?` | Hinglish | `step+warning` | Safety banner on a manual step |
| 8 | `q5_web` | – | `AC se jalne ki smell aa rahi hai` (or any fault the manual does not cover but the web does) | Hinglish | `web_step` | ⚠ Not in official manual + source URL (safety-restricted if it matches a keyword) |
| 9 | `q6_refuse` | – | `AC ko WiFi se kaise connect karein?` (pick something neither manual nor reliable web answers for this model) | Hinglish | `refusal` | Honest "manual doesn't cover it" |
| 10 | `q7_tamil` | – | `AC la E4 error varudhu` | Tamil (Roman) | `step` | Any Indian language |

Demo script order for judges (≈ 2 min): 1 → 2 → 3, then 7, then 9, then 6 or 10. In live mode, speak 1 and 2 by voice.

---

## Part 4c: Future (out of scope for the MVP)

- Multi-company self-onboarding with accounts (company sign-up, admin roles, access-controlled collections)
- OCR for scanned manuals and table parsing for spec sheets
- Photo or nameplate input (vision model reading the model number and error display)
- 3D part and motion demos
- Feedback loop ("worked / didn't work" on each step, re-ranking, flagging manual gaps)
- Offline caching of manuals on the technician's phone
- Self-hosted vLLM (Whisper + Llama/Qwen) replacing Groq
- Dashboards (top faults, manual gaps, technician usage)
