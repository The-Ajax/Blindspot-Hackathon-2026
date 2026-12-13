from copy import deepcopy

from backend.app.schemas import ExtractedDocument, ExtractedField
from backend.app.services.comparison import compare_documents


def document(
    document_id: str,
    language: str,
    fields: dict[str, ExtractedField],
) -> ExtractedDocument:
    return ExtractedDocument(
        document_id=document_id,
        language=language,
        fields=fields,
    )


def field(value: str | None = None, status: str = "extracted", **kwargs: object) -> ExtractedField:
    return ExtractedField(value=value, status=status, **kwargs)


def test_all_classification_branches_and_summary() -> None:
    ko = document(
        "ko",
        "ko",
        {
            "birth_date": field("1978년 3월 12일"),
            "admission_date": field("1978-03-15"),
            "case_number": field("KSS-001"),
            "sex": field("여"),
            "birth_name": field("김영희"),
        },
    )
    en = document(
        "en",
        "en",
        {
            "birth_date": field("March 12, 1978"),
            "admission_date": field("1978-03-21"),
            "case_number": field(status="not_found"),
            "sex": field(status="unreadable"),
            "birth_name": field("Kim Young Hee"),
        },
    )

    response = compare_documents(ko, en)
    statuses = {finding.field: finding.status for finding in response.findings}

    assert statuses == {
        "admission_date": "contradiction",
        "birth_date": "matched",
        "birth_name": "uncertain",
        "case_number": "missing",
        "sex": "uncertain",
    }
    assert response.summary.model_dump() == {
        "matched": 1,
        "contradictions": 1,
        "missing": 1,
        "uncertain": 2,
    }


def test_both_not_found_is_omitted() -> None:
    ko = document("ko", "ko", {"sex": field(status="not_found")})
    en = document("en", "en", {"sex": field(status="not_found")})
    assert compare_documents(ko, en).findings == []


def test_unsupported_field_not_found_on_both_sides_is_omitted() -> None:
    ko = document("ko", "ko", {"birth_name": field(status="not_found")})
    en = document("en", "en", {"birth_name": field(status="not_found")})
    assert compare_documents(ko, en).findings == []


def test_blank_and_unparseable_values_are_uncertain() -> None:
    ko = document(
        "ko",
        "ko",
        {"sex": field("  "), "birth_date": field("unknown")},
    )
    en = document(
        "en",
        "en",
        {"sex": field("Female"), "birth_date": field("1978-03-12")},
    )
    response = compare_documents(ko, en)
    assert {finding.status for finding in response.findings} == {"uncertain"}


def test_evidence_and_user_correction_are_preserved_without_mutation() -> None:
    corrected = field(
        "1978-03-12",
        original_text="March 21, 1978",
        page=1,
        user_corrected=True,
    )
    ko = document("ko", "ko", {"birth_date": field("1978-03-12")})
    en = document("en", "en", {"birth_date": corrected})
    before_ko = deepcopy(ko)
    before_en = deepcopy(en)

    finding = compare_documents(ko, en).findings[0]

    assert finding.status == "matched"
    assert finding.document_b == corrected
    assert finding.document_b.original_text == "March 21, 1978"
    assert finding.document_b.user_corrected is True
    assert ko == before_ko
    assert en == before_en


def test_document_order_does_not_change_classification() -> None:
    ko = document("ko", "ko", {"case_number": field("KSS-001")})
    en = document("en", "en", {"case_number": field("kss 001")})

    forward = compare_documents(ko, en)
    reverse = compare_documents(en, ko)

    assert forward.summary == reverse.summary
    assert forward.findings[0].status == reverse.findings[0].status == "matched"
    assert reverse.findings[0].document_a.value == "kss 001"
