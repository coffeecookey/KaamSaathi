# Account routes: signup, login, logout and the onboarding profile write.
# Covers the validation limits in config.py and that a password hash never
# reaches a response body.
from app import config
from app.core import auth, user_store
from tests.conftest import TEST_TECHNICIAN

PROFILE = {"name": "Ramesh", "age": 31, "preferred_language": "hi-Latn", "other_languages": ["en", "hi"]}


def _signup(anon_client, **overrides) -> dict:
    return anon_client.post("/auth/signup", json={**TEST_TECHNICIAN, **overrides}).json()


def test_signup_returns_a_token_and_an_unonboarded_profile(anon_client):
    response = anon_client.post("/auth/signup", json=TEST_TECHNICIAN)
    body = response.json()
    assert response.status_code == 201
    assert body["token"]
    assert body["technician"]["email"] == TEST_TECHNICIAN["email"]
    assert body["technician"]["onboarded"] is False
    assert body["demo_mode"] is False


def test_signup_normalises_the_email(anon_client):
    body = _signup(anon_client, email="  Tech@Example.COM ")
    assert body["technician"]["email"] == "tech@example.com"


def test_signup_twice_with_the_same_email_gives_EMAIL_TAKEN(anon_client):
    anon_client.post("/auth/signup", json=TEST_TECHNICIAN)
    response = anon_client.post("/auth/signup", json=TEST_TECHNICIAN)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_TAKEN"


def test_signup_with_a_bad_email_gives_INVALID_EMAIL(anon_client):
    response = anon_client.post("/auth/signup", json={**TEST_TECHNICIAN, "email": "not-an-email"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_EMAIL"


def test_signup_with_a_short_password_gives_WEAK_PASSWORD(anon_client):
    response = anon_client.post("/auth/signup", json={**TEST_TECHNICIAN, "password": "short"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "WEAK_PASSWORD"


def test_signup_response_never_contains_the_password_or_its_hash(anon_client):
    raw = anon_client.post("/auth/signup", json=TEST_TECHNICIAN).text
    assert TEST_TECHNICIAN["password"] not in raw
    assert "pbkdf2" not in raw
    assert "password_hash" not in raw


def test_login_with_the_right_password_returns_a_new_token(anon_client):
    signup_token = _signup(anon_client)["token"]
    response = anon_client.post("/auth/login", json=TEST_TECHNICIAN)
    assert response.status_code == 200
    assert response.json()["token"] != signup_token


def test_wrong_password_and_unknown_email_give_the_same_error(anon_client):
    _signup(anon_client)
    wrong = anon_client.post("/auth/login", json={**TEST_TECHNICIAN, "password": "wrongpassword"})
    unknown = anon_client.post("/auth/login", json={"email": "nobody@example.com", "password": "password1"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"] == unknown.json()["error"] == {
        "code": "INVALID_CREDENTIALS",
        "message": "Email or password is wrong.",
        "retryable": False,
    }


def test_me_without_a_token_gives_UNAUTHORIZED(anon_client):
    response = anon_client.get("/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_me_with_a_malformed_or_unknown_token_gives_UNAUTHORIZED(anon_client):
    for header in ["", "nonsense", "Bearer ", "Bearer not-a-real-token"]:
        response = anon_client.get("/auth/me", headers={"Authorization": header})
        assert response.status_code == 401, header


def test_me_with_an_expired_token_gives_UNAUTHORIZED(anon_client):
    token = _signup(anon_client)["token"]
    technician_id = auth.resolve_token(token).id
    user_store.insert_session(auth._token_hash(token), technician_id, "2020-01-01T00:00:00+00:00")
    assert anon_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_me_returns_the_signed_in_technician(client):
    body = client.get("/auth/me").json()
    assert body["email"] == TEST_TECHNICIAN["email"]
    assert body["onboarded"] is False


def test_logout_revokes_the_token(client):
    assert client.post("/auth/logout").json() == {"ok": True, "demo_mode": False}
    assert client.get("/auth/me").status_code == 401


def test_logout_is_idempotent(client):
    client.post("/auth/logout")
    assert client.post("/auth/logout").json()["ok"] is True


def test_logout_without_a_token_still_succeeds(anon_client):
    assert anon_client.post("/auth/logout").json()["ok"] is True


def test_put_me_saves_the_onboarding_answers_and_marks_onboarded(client):
    body = client.put("/auth/me", json=PROFILE).json()
    assert body["name"] == "Ramesh"
    assert body["age"] == 31
    assert body["preferred_language"] == "hi-Latn"
    assert body["other_languages"] == ["en", "hi"]
    assert body["onboarded"] is True
    assert client.get("/auth/me").json()["onboarded"] is True


def test_put_me_trims_the_name(client):
    assert client.put("/auth/me", json={**PROFILE, "name": "  Ramesh  "}).json()["name"] == "Ramesh"


def test_put_me_rejects_an_age_outside_the_allowed_range(client):
    for age in [config.AGE_MIN - 1, config.AGE_MAX + 1]:
        response = client.put("/auth/me", json={**PROFILE, "age": age})
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "INVALID_PROFILE"


def test_put_me_rejects_an_empty_or_overlong_name(client):
    for name in ["", "   ", "x" * (config.NAME_MAX_CHARS + 1)]:
        assert client.put("/auth/me", json={**PROFILE, "name": name}).status_code == 400


def test_put_me_rejects_the_preferred_language_repeated_in_other_languages(client):
    response = client.put("/auth/me", json={**PROFILE, "other_languages": ["hi-Latn", "en"]})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PROFILE"


def test_put_me_rejects_duplicate_and_too_many_other_languages(client):
    duplicates = client.put("/auth/me", json={**PROFILE, "other_languages": ["en", "en"]})
    too_many = client.put("/auth/me", json={**PROFILE, "other_languages": ["en", "hi", "ta", "te", "bn", "mr"]})
    assert duplicates.status_code == too_many.status_code == 400


def test_put_me_rejects_an_unsupported_language_tag(client):
    """A tag outside the Part 0 list fails Pydantic's LangTag validation."""
    assert client.put("/auth/me", json={**PROFILE, "preferred_language": "klingon"}).status_code == 422


def test_put_me_without_a_token_gives_UNAUTHORIZED(anon_client):
    assert anon_client.put("/auth/me", json=PROFILE).status_code == 401


def test_resubmitting_the_profile_keeps_the_technician_onboarded(client):
    client.put("/auth/me", json=PROFILE)
    body = client.put("/auth/me", json={**PROFILE, "name": "Suresh", "other_languages": []}).json()
    assert body["name"] == "Suresh"
    assert body["other_languages"] == []
    assert body["onboarded"] is True


def test_purge_expired_sessions_drops_only_the_expired_ones(anon_client):
    live = _signup(anon_client)["token"]
    technician_id = auth.resolve_token(live).id
    user_store.insert_session("deadbeef", technician_id, "2020-01-01T00:00:00+00:00")
    assert user_store.purge_expired_sessions() == 1
    assert auth.resolve_token(live) is not None
