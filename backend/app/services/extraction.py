"""Replaceable extraction service interface with an explicit fictional mock."""

from uuid import uuid4

from backend.app.schemas import ExtractedDocument, ExtractedField, Language

MOCK_WARNING = (
    "Mock extraction only: these are fictional demonstration values. "
    "No OCR or analysis of the uploaded PDF was performed."
)

_MOCK_FIELDS: dict[Language, dict[str, dict[str, str]]] = {
    "ko": {
        "birth_date": {
            "value": "1978-03-12",
            "original_text": "생년월일: 1978년 3월 12일",
        },
        "admission_date": {
            "value": "1978-03-15",
            "original_text": "입소일: 1978년 3월 15일",
        },
        "case_number": {
            "value": "KSS-001",
            "original_text": "사건번호: KSS-001",
        },
        "sex": {"value": "여", "original_text": "성별: 여"},
    },
    "en": {
        "birth_date": {
            "value": "1978-03-21",
            "original_text": "Date of birth: March 21, 1978",
        },
        "admission_date": {
            "value": "March 15, 1978",
            "original_text": "Date of admission: March 15, 1978",
        },
        "case_number": {
            "value": "KSS 001",
            "original_text": "Case No.: KSS 001",
        },
        "sex": {"value": "Female", "original_text": "Sex: Female"},
    },
}


def extract_document(
    content: bytes,
    filename: str,
    language: Language,
) -> ExtractedDocument:
    """Return fictional values behind the future AI extraction interface.

    The validated content argument is intentionally unused by this mock. Keeping it
    in the signature lets a real OCR implementation replace this service without an
    API or router change.
    """
    del content
    fields = {
        field_name: ExtractedField(
            value=field_data["value"],
            original_text=field_data["original_text"],
            page=1,
            status="extracted",
        )
        for field_name, field_data in _MOCK_FIELDS[language].items()
    }
    return ExtractedDocument(
        document_id=f"doc_{uuid4().hex}",
        language=language,
        filename=filename,
        fields=fields,
        warnings=[MOCK_WARNING],
    )
