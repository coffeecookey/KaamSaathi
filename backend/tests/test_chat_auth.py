# /chat is login-gated: an unauthenticated turn is refused before streaming,
# and the signed-in technician's preferred_language reaches the draft prompt
# as a hint only (never overriding the latest message's language).
from tests.conftest import TEST_TECHNICIAN, read_sse

FORM = {"session_id": "11111111-1111-4111-8111-111111111111", "company": "demo", "history": "[]"}
HINT_PREFIX = "Technician's preferred language"
PROFILE = {"name": "Ramesh", "age": 31, "preferred_language": "hi-Latn", "other_languages": ["en"]}


def test_chat_without_a_token_is_refused_before_streaming(anon_client):
    response = anon_client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    assert response.status_code == 401
    assert response.json() == {
        "error": {"code": "UNAUTHORIZED", "message": "Please log in to continue.", "retryable": False},
        "demo_mode": False,
    }


def test_chat_with_an_invalid_token_is_refused(anon_client):
    anon_client.headers["Authorization"] = "Bearer not-a-real-token"
    assert anon_client.post("/chat", data={**FORM, "text": "E4 aa raha hai"}).status_code == 401


def test_chat_after_logout_is_refused(client):
    client.post("/auth/logout")
    assert client.post("/chat", data={**FORM, "text": "E4 aa raha hai"}).status_code == 401


def test_signed_in_technician_still_gets_a_normal_stream(client):
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    events = read_sse(response.text)
    assert response.status_code == 200
    assert events[0]["event"] == "meta"
    assert events[-1]["event"] == "done"


def test_an_onboarded_technician_sends_the_language_hint_to_the_draft_llm(client, fake_draft):
    client.put("/auth/me", json=PROFILE)
    client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    assert f"{HINT_PREFIX} (use ONLY if the latest message's language is unclear): hi-Latn" in fake_draft.calls[0]


def test_a_technician_without_a_preferred_language_sends_no_hint(client, fake_draft):
    client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    assert HINT_PREFIX not in fake_draft.calls[0]


def test_the_hint_does_not_replace_the_latest_message_rule(client, fake_draft):
    """The hint is additive: the prompt still leads with the latest message,
    so draft.txt's "reply in the language of the LATEST message" still wins."""
    client.put("/auth/me", json=PROFILE)
    client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    prompt = fake_draft.calls[0]
    assert prompt.startswith("Technician's latest message: E4 aa raha hai")
    assert prompt.index("latest message") < prompt.index(HINT_PREFIX)


def test_two_technicians_get_their_own_language_hints(anon_client, fake_draft):
    anon_client.post("/auth/signup", json=TEST_TECHNICIAN)
    second = anon_client.post("/auth/signup", json={"email": "two@example.com", "password": "password1"}).json()
    anon_client.headers["Authorization"] = f"Bearer {second['token']}"
    anon_client.put("/auth/me", json={**PROFILE, "preferred_language": "ta"})
    anon_client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    assert "unclear): ta" in fake_draft.calls[0]
