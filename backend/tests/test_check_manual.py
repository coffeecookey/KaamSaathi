# UC-15 (check whether a claim is in the manual): /check-manual-level
# behaviour against a real (non-fake) indexed company. No keys needed.
BODY = {"company": "test"}


def test_exact_sentence_from_the_manual_is_supported(client, indexed_test_company):
    response = client.post("/check-manual", json={**BODY, "claim": "Check the connection of the indoor coil temperature sensor on the PCB"})
    assert response.status_code == 200
    body = response.json()
    assert body["supported"] is True
    assert body["match_type"] == "exact_quote"
    assert body["citation"]["page"] == 2


def test_paraphrase_is_related_not_supported(client, indexed_test_company):
    response = client.post("/check-manual", json={**BODY, "claim": "Please make sure the coil sensor wiring looks fine today"})
    body = response.json()
    assert body["supported"] is False
    assert body["match_type"] in ("related", "none")


def test_unrelated_claim_is_none_or_related(client, indexed_test_company):
    response = client.post("/check-manual", json={**BODY, "claim": "Refill R32 refrigerant gas to 150 psi right now"})
    body = response.json()
    assert body["supported"] is False
    assert body["match_type"] in ("none", "related")


def test_claim_too_short_returns_400(client, indexed_test_company):
    response = client.post("/check-manual", json={**BODY, "claim": "short"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "CLAIM_TOO_SHORT"


def test_claim_too_long_returns_400(client, indexed_test_company):
    response = client.post("/check-manual", json={**BODY, "claim": "a" * 501})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "CLAIM_TOO_LONG"


def test_unknown_company_returns_404(client, tmp_chroma):
    response = client.post("/check-manual", json={"company": "nosuch", "claim": "Check the indoor coil sensor wiring"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "UNKNOWN_COMPANY"


def test_empty_collection_returns_none_with_no_candidates(client, tmp_chroma):
    tmp_chroma("test", [])
    response = client.post("/check-manual", json={"company": "test", "claim": "Check the indoor coil sensor wiring"})
    assert response.status_code == 200
    body = response.json()
    assert body["supported"] is False
    assert body["match_type"] == "none"
    assert body["candidates"] == []


def test_works_with_no_keys_at_all(client, indexed_test_company):
    """UC-15 needs no Groq/Tavily keys -- only local embeddings and Chroma."""
    response = client.post("/check-manual", json={**BODY, "claim": "Check the connection of the indoor coil temperature sensor"})
    assert response.status_code == 200
    assert response.json()["demo_mode"] is False
