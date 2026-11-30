# UC-13/14 (upload a manual PDF / parse, chunk, tag and index it):
# /ingest-level behaviour with the real PyMuPDF parser and e5 embedder
# (no network, no LLM calls involved).
from app import config


def test_happy_path_indexes_tiny_manual(client, tmp_chroma, tiny_pdf):
    response = client.post("/ingest", data={"company": "test"}, files={"file": ("tiny_manual.pdf", tiny_pdf, "application/pdf")})
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "indexed"
    assert body["pages"] == 3
    assert body["chunks"] > 0
    assert set(body["error_codes_found"]) == {"E1", "E4"}
    assert body["manual_name"] == "tiny_manual"


def test_same_file_twice_is_a_duplicate_with_unchanged_chunk_count(client, tmp_chroma, tiny_pdf):
    files = {"file": ("tiny_manual.pdf", tiny_pdf, "application/pdf")}
    first = client.post("/ingest", data={"company": "test"}, files=files)
    second = client.post("/ingest", data={"company": "test"}, files=files)
    assert second.status_code == 200
    assert second.json()["status"] == "duplicate"
    assert second.json()["chunks"] == first.json()["chunks"]


def test_scanned_pdf_is_rejected(client, tmp_chroma, scanned_pdf):
    response = client.post("/ingest", data={"company": "test"}, files={"file": ("scanned.pdf", scanned_pdf, "application/pdf")})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "SCANNED_PDF"


def test_corrupt_pdf_is_rejected(client, tmp_chroma, corrupt_pdf):
    response = client.post("/ingest", data={"company": "test"}, files={"file": ("corrupt.pdf", corrupt_pdf, "application/pdf")})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "CORRUPT_PDF"


def test_renamed_non_pdf_is_rejected(client, tmp_chroma):
    response = client.post("/ingest", data={"company": "test"}, files={"file": ("manual.pdf", b"not a pdf at all", "application/pdf")})
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "NOT_A_PDF"


def test_oversize_body_is_rejected_by_content_length(client, tmp_chroma, tiny_pdf):
    big = b"%PDF-" + b"0" * (config.PDF_MAX_BYTES + 1)
    response = client.post(
        "/ingest", data={"company": "test"}, files={"file": ("big.pdf", big, "application/pdf")},
        headers={"content-length": str(len(big))},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PDF_TOO_LARGE"


def test_no_file_returns_400(client, tmp_chroma):
    response = client.post("/ingest", data={"company": "test"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "NO_FILE"


def test_bad_company_slug_returns_400(client, tmp_chroma, tiny_pdf):
    response = client.post("/ingest", data={"company": "Bad Slug!"}, files={"file": ("tiny_manual.pdf", tiny_pdf, "application/pdf")})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_COMPANY"


def test_bad_models_field_returns_400(client, tmp_chroma, tiny_pdf):
    response = client.post(
        "/ingest", data={"company": "test", "models": "ok,a"}, files={"file": ("tiny_manual.pdf", tiny_pdf, "application/pdf")},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_MODELS"


def test_every_chunk_text_is_inside_one_page(client, tmp_chroma, tiny_pdf):
    from app.ingest import parser

    parsed = parser.parse_pdf(tiny_pdf)
    response = client.post("/ingest", data={"company": "test"}, files={"file": ("tiny_manual.pdf", tiny_pdf, "application/pdf")})
    assert response.status_code == 201
    from app.core import chroma_store

    collection = chroma_store.get_collection("test")
    rows = collection.get(include=["documents", "metadatas"])
    for text, meta in zip(rows["documents"], rows["metadatas"]):
        page_text = parsed.pages[meta["page"] - 1].text
        assert text.split("\n\n")[0].strip()[:40] in page_text


def test_troubleshooting_page_chunk_has_that_section(client, tmp_chroma, tiny_pdf):
    client.post("/ingest", data={"company": "test"}, files={"file": ("tiny_manual.pdf", tiny_pdf, "application/pdf")})
    from app.core import chroma_store

    collection = chroma_store.get_collection("test")
    rows = collection.get(where={"ec_E4": True})
    assert rows["metadatas"][0]["section"] == "Troubleshooting"
    assert rows["metadatas"][0]["page"] == 2
