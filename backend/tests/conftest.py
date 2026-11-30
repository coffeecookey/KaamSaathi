# Shared test fixtures: a FastAPI test client, a fake Groq transcription
# backend, a fake e5 embedder + throwaway Chroma dir, and an SSE line
# reader. No test here touches the network.
import json
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config
from app.core import chroma_store, demo_mode, embeddings, groq_client, tavily_client, user_store
from app.main import app

FIXTURES_DIR = Path(__file__).parent / "fixtures"

# Captured before `tmp_chroma` monkeypatches embeddings.embed_query to the
# fake deterministic stand-in, so `indexed_test_company` can restore the
# real e5 model for tests that query a collection built with real vectors.
_REAL_EMBED_QUERY = embeddings.embed_query


@pytest.fixture(autouse=True)
def not_demo_mode(monkeypatch):
    """Tests run with no GROQ_API_KEY, which would otherwise force
    DEMO_MODE on; default it off so voice tests exercise the real path."""
    monkeypatch.setattr(config, "DEMO_MODE", False)


@pytest.fixture(autouse=True)
def reset_demo_cache():
    """UC-16: each test starts with no demo cache loaded, so a prior test's
    `load_cache()` never leaks into another test's `match_demo()`."""
    demo_mode._cache = None
    yield
    demo_mode._cache = None


@pytest.fixture
def tiny_pdf() -> bytes:
    return (FIXTURES_DIR / "tiny_manual.pdf").read_bytes()


@pytest.fixture
def scanned_pdf() -> bytes:
    return (FIXTURES_DIR / "scanned.pdf").read_bytes()


@pytest.fixture
def corrupt_pdf() -> bytes:
    return (FIXTURES_DIR / "corrupt.pdf").read_bytes()


@pytest.fixture
def indexed_test_company(tmp_chroma, tiny_pdf, monkeypatch) -> str:
    """`tiny_manual.pdf` already ingested into company_test, with real
    (non-fake) e5 embeddings for both passages and queries, for retrieval/
    check-manual tests that need real similarity scores."""
    monkeypatch.setattr(embeddings, "embed_query", _REAL_EMBED_QUERY)
    from app.ingest.indexer import ingest_pdf

    ingest_pdf(tiny_pdf, "test", [], None, "tiny_manual")
    return "test"


# UC-04: primary tags are weighted far above secondary ones, so two chunks
# that share only an error code still score a high cosine similarity even
# if their surrounding words differ -- mimicking a real e5 match.
_VOCAB_PRIMARY = ["e1", "e4", "e99"]
_VOCAB_SECONDARY = ["filter", "fan", "sensor", "gas", "cooling"]


def fake_embed_query(text: str) -> list[float]:
    """Deterministic stand-in for the real e5 model, so retrieval tests get
    predictable similarity scores without loading a real model."""
    lowered = text.lower()
    vector = [5.0 if tag in lowered else 0.0 for tag in _VOCAB_PRIMARY]
    vector += [1.0 if tag in lowered else 0.0 for tag in _VOCAB_SECONDARY]
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]


DEMO_E4_CHUNK = {
    "id": "demo-e4-1",
    "text": "E4 means the indoor fan sensor has failed. Clean the filter and check the sensor wiring.",
    "metadata": {"ec_E4": True, "manual_name": "demo-manual.pdf", "page": 12, "section": "4.2"},
}


def seed_company(company: str, chunks: list[dict]) -> None:
    """Create (or replace) company_<slug>'s Chroma collection with the given
    {id, text, metadata} rows, embedded with the fake e5 stand-in."""
    client = chroma_store._client()
    name = f"{config.CHROMA_COLLECTION_PREFIX}{company}"
    if name in {c.name for c in client.list_collections()}:
        client.delete_collection(name)
    collection = client.create_collection(name, metadata={"hnsw:space": "cosine"})
    if chunks:
        collection.add(
            ids=[c["id"] for c in chunks],
            embeddings=[fake_embed_query(c["text"]) for c in chunks],
            documents=[c["text"] for c in chunks],
            metadatas=[c["metadata"] for c in chunks],
        )


@pytest.fixture(autouse=True)
def tmp_chroma(monkeypatch, tmp_path):
    """Points chroma_store/embeddings at a throwaway Chroma dir and the fake
    embedder, seeded with one E4 chunk for company_demo so the UC-01/02/03
    tests (which don't exercise retrieval) still get a normal response.
    Yields `seed_company` so a test can reseed a company with its own
    chunks (e.g. an empty collection, or one with no matching chunks)."""
    monkeypatch.setattr(config, "CHROMA_DIR", str(tmp_path / "chroma_db"))
    chroma_store._client.cache_clear()
    monkeypatch.setattr(embeddings, "embed_query", fake_embed_query)
    seed_company("demo", [DEMO_E4_CHUNK])
    yield seed_company
    chroma_store._client.cache_clear()


@pytest.fixture(autouse=True)
def tmp_users(monkeypatch, tmp_path):
    """Points user_store at a throwaway SQLite file, so account tests never
    touch data/users.db and each test starts with no technicians."""
    monkeypatch.setattr(config, "USERS_DB_PATH", str(tmp_path / "users.db"))
    user_store._connect.cache_clear()
    user_store.init_db()
    yield
    user_store._connect.cache_clear()


@pytest.fixture(autouse=True)
def fake_rewrite(monkeypatch):
    """Rewrite falls back to the raw text by default, with no network call;
    a test can monkeypatch groq_client.rewrite_keywords for other cases."""
    monkeypatch.setattr(groq_client, "rewrite_keywords", lambda *_args, **_kwargs: None)


class FakeGroq:
    """Swaps in for core.groq_client.transcribe_audio. Call `.set(...)` to
    script the next response, or `.fail_with(...)` to script an AppError."""

    def __init__(self):
        self._result = groq_client.GroqTranscription(text="AC mein E4 error aa raha hai", language="hi", avg_no_speech_prob=0.1)
        self._error = None

    def set(self, text: str, language: str | None = "hi", avg_no_speech_prob: float | None = 0.1):
        self._result = groq_client.GroqTranscription(text=text, language=language, avg_no_speech_prob=avg_no_speech_prob)
        self._error = None

    def fail_with(self, error: Exception):
        self._error = error

    def __call__(self, audio_bytes: bytes, filename: str) -> groq_client.GroqTranscription:
        if self._error is not None:
            raise self._error
        return self._result


@pytest.fixture
def fake_groq(monkeypatch):
    fake = FakeGroq()
    monkeypatch.setattr(groq_client, "transcribe_audio", fake)
    yield fake


class FakeTavily:
    """Swaps in for core.tavily_client.search. Call `.set(...)` to script
    the next raw results, or `.fail_with(...)` to script an exception.
    `.calls` records every (query, max_results) pair, so a test can assert
    Tavily was -- or wasn't -- called (UC-05)."""

    def __init__(self):
        self._results: list[dict] = []
        self._error: Exception | None = None
        self.calls: list[tuple[str, int]] = []

    def set(self, results: list[dict]) -> None:
        self._results = results
        self._error = None

    def fail_with(self, error: Exception) -> None:
        self._error = error

    def __call__(self, query: str, max_results: int) -> list[dict]:
        self.calls.append((query, max_results))
        if self._error is not None:
            raise self._error
        return self._results


_NO_STEPS_DRAFT_JSON = (
    '{"language": "en", "steps": [], "resolved": false, "needs_followup": false, "followup_question": null}'
)


class FakeDraft:
    """Swaps in for core.groq_client.draft_completion. Defaults to a no-steps
    response (UC-06 refusal, no quotes to verify). `.set_json(*bodies)`
    scripts the raw response(s) returned on successive calls -- pass two to
    exercise the invalid-JSON retry. `.fail_with(...)` scripts an exception.
    `.calls` records each user_prompt passed in."""

    def __init__(self):
        self._responses: list[str] = [_NO_STEPS_DRAFT_JSON]
        self._error: Exception | None = None
        self.calls: list[str] = []

    def set_json(self, *bodies: str) -> None:
        self._responses = list(bodies)
        self._error = None

    def fail_with(self, error: Exception) -> None:
        self._error = error

    def __call__(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append(user_prompt)
        if self._error is not None:
            raise self._error
        if len(self._responses) > 1:
            return self._responses.pop(0)
        return self._responses[0]


@pytest.fixture(autouse=True)
def fake_draft(monkeypatch):
    """No test hits the real draft LLM; a test can call .set_json(...) or
    .fail_with(...) on the fixture for UC-06-specific scripted responses."""
    fake = FakeDraft()
    monkeypatch.setattr(groq_client, "draft_completion", fake)
    yield fake


@pytest.fixture
def fake_tavily(monkeypatch):
    """Enables WEB_ENABLED and swaps in a FakeTavily for tavily_client.search,
    so UC-05 tests exercise the web fallback with no real network call."""
    monkeypatch.setattr(config, "WEB_ENABLED", True)
    fake = FakeTavily()
    monkeypatch.setattr(tavily_client, "search", fake)
    yield fake


TEST_TECHNICIAN = {"email": "tech@example.com", "password": "password1"}


@pytest.fixture
def anon_client():
    """A client with no session token, for the signup/login routes and for
    checking that /chat refuses an unauthenticated turn."""
    return TestClient(app)


@pytest.fixture
def client(anon_client):
    """A client signed in as a test technician, so every /chat test can post a
    turn without doing the signup dance itself."""
    response = anon_client.post("/auth/signup", json=TEST_TECHNICIAN)
    anon_client.headers["Authorization"] = f"Bearer {response.json()['token']}"
    return anon_client


def read_sse(response_text: str) -> list[dict]:
    """Parse an SSE response body into a list of {"event":..., **data},
    ignoring `: ping` heartbeat comments (UC-08)."""
    events = []
    for block in response_text.strip().split("\n\n"):
        if not block.strip() or block.startswith(":"):
            continue
        event_name, data_line = block.split("\n", 1)
        data = json.loads(data_line.removeprefix("data: "))
        events.append({"event": event_name.removeprefix("event: "), **data})
    return events
