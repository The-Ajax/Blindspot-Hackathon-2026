from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient


def upload_pdf(
    client: TestClient,
    content: bytes,
    language: str = "ko",
    filename: str = "fictional.pdf",
    content_type: str = "application/pdf",
):
    return client.post(
        "/api/documents/extract",
        data={"language": language},
        files={"file": (filename, content, content_type)},
    )


def extracted_document(language: str, document_id: str) -> dict:
    return {
        "document_id": document_id,
        "language": language,
        "filename": f"{language}.pdf",
        "fields": {
            "birth_date": {
                "value": "1978-03-12",
                "original_text": "fictional evidence",
                "page": 1,
                "status": "extracted",
                "user_corrected": True,
            }
        },
    }


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("language", ["ko", "en"])
def test_mock_extraction_is_explicit_and_traceable(
    client: TestClient,
    make_pdf: Callable[[int, bool], bytes],
    language: str,
) -> None:
    response = upload_pdf(client, make_pdf(), language=language)
    body = response.json()

    assert response.status_code == 200
    assert body["document_id"].startswith("doc_")
    assert len(body["document_id"]) == 36
    assert body["language"] == language
    assert set(body["fields"]) == {
        "birth_date",
        "admission_date",
        "case_number",
        "sex",
    }
    assert all(value["page"] == 1 for value in body["fields"].values())
    assert all(value["bbox"] is None for value in body["fields"].values())
    assert "Mock extraction only" in body["warnings"][0]


def test_two_mock_outputs_produce_demo_summary(
    client: TestClient,
    make_pdf: Callable[[int, bool], bytes],
) -> None:
    ko = upload_pdf(client, make_pdf(), language="ko").json()
    en = upload_pdf(client, make_pdf(), language="en").json()

    response = client.post("/api/compare", json={"documents": [ko, en]})

    assert response.status_code == 200
    assert response.json()["summary"] == {
        "matched": 3,
        "contradictions": 1,
        "missing": 0,
        "uncertain": 0,
    }


def test_invalid_language_is_rejected(
    client: TestClient,
    make_pdf: Callable[[int, bool], bytes],
) -> None:
    response = upload_pdf(client, make_pdf(), language="fr")
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("filename", "content_type", "content", "code"),
    [
        ("record.txt", "application/pdf", b"%PDF-fake", "INVALID_FILE_EXTENSION"),
        ("record.pdf", "text/plain", b"%PDF-fake", "INVALID_CONTENT_TYPE"),
        ("record.pdf", "application/pdf", b"not a pdf", "INVALID_PDF_SIGNATURE"),
        ("record.pdf", "application/pdf", b"", "EMPTY_FILE"),
        ("record.pdf", "application/pdf", b"%PDF-not-valid", "MALFORMED_PDF"),
    ],
)
def test_invalid_uploads_have_stable_errors(
    client: TestClient,
    filename: str,
    content_type: str,
    content: bytes,
    code: str,
) -> None:
    response = upload_pdf(
        client,
        content,
        filename=filename,
        content_type=content_type,
    )
    assert response.status_code in {400, 422}
    assert response.json()["detail"]["code"] == code
    assert response.json()["detail"]["message"]


def test_encrypted_pdf_is_rejected(
    client: TestClient,
    make_pdf: Callable[[int, bool], bytes],
) -> None:
    response = upload_pdf(client, make_pdf(encrypted=True))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "ENCRYPTED_PDF"


def test_size_limit_is_configurable(
    client: TestClient,
    make_pdf: Callable[[int, bool], bytes],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MAX_UPLOAD_BYTES", "10")
    response = upload_pdf(client, make_pdf())
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "FILE_TOO_LARGE"


def test_page_limit_is_configurable(
    client: TestClient,
    make_pdf: Callable[[int, bool], bytes],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MAX_PDF_PAGES", "1")
    response = upload_pdf(client, make_pdf(page_count=2))
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "PAGE_LIMIT_EXCEEDED"


def test_cors_allows_default_frontend(client: TestClient) -> None:
    response = client.options(
        "/api/compare",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


@pytest.mark.parametrize(
    "documents",
    [
        [extracted_document("ko", "ko")],
        [
            extracted_document("ko", "ko-1"),
            extracted_document("en", "en"),
            extracted_document("ko", "ko-2"),
        ],
        [extracted_document("ko", "ko-1"), extracted_document("ko", "ko-2")],
    ],
)
def test_comparison_requires_exactly_one_document_per_language(
    client: TestClient,
    documents: list[dict],
) -> None:
    response = client.post("/api/compare", json={"documents": documents})
    assert response.status_code == 422


def test_comparison_preserves_evidence(client: TestClient) -> None:
    ko = extracted_document("ko", "ko")
    en = extracted_document("en", "en")
    en["fields"]["birth_date"]["original_text"] = "March 21, 1978"

    response = client.post("/api/compare", json={"documents": [ko, en]})
    finding = response.json()["findings"][0]

    assert response.status_code == 200
    assert finding["document_b"]["original_text"] == "March 21, 1978"
    assert finding["document_b"]["user_corrected"] is True
