"""Evidence-preserving deterministic document comparison."""

from collections.abc import Callable

from backend.app.schemas import (
    ComparisonResponse,
    ComparisonSummary,
    ExtractedDocument,
    ExtractedField,
    Finding,
)
from backend.app.utils.normalization import (
    normalize_case_number,
    normalize_date,
    normalize_sex,
)

Normalizer = Callable[[str], str | None]

_NORMALIZERS: dict[str, tuple[Normalizer, str, str]] = {
    "birth_date": (
        normalize_date,
        "normalized_date_comparison",
        "birth dates",
    ),
    "admission_date": (
        normalize_date,
        "normalized_date_comparison",
        "admission dates",
    ),
    "case_number": (
        normalize_case_number,
        "normalized_case_number_comparison",
        "case numbers",
    ),
    "sex": (
        normalize_sex,
        "normalized_sex_comparison",
        "recorded sex values",
    ),
}


def _is_unreadable(field: ExtractedField | None) -> bool:
    return field is not None and field.status == "unreadable"


def _usable_value(field: ExtractedField | None) -> str | None:
    if field is None or field.status != "extracted" or field.value is None:
        return None
    value = field.value.strip()
    return value or None


def _uncertain_finding(
    field_name: str,
    field_a: ExtractedField | None,
    field_b: ExtractedField | None,
    method: str,
    explanation: str,
) -> Finding:
    return Finding(
        field=field_name,
        status="uncertain",
        document_a=field_a,
        document_b=field_b,
        method=method,
        explanation=explanation,
    )


def _compare_field(
    field_name: str,
    field_a: ExtractedField | None,
    field_b: ExtractedField | None,
) -> Finding | None:
    if _is_unreadable(field_a) or _is_unreadable(field_b):
        return _uncertain_finding(
            field_name,
            field_a,
            field_b,
            "extraction_status_check",
            "At least one recorded value is unreadable, so it cannot be compared reliably.",
        )

    value_a = _usable_value(field_a)
    value_b = _usable_value(field_b)
    is_extracted_a = field_a is not None and field_a.status == "extracted"
    is_extracted_b = field_b is not None and field_b.status == "extracted"

    if (is_extracted_a and value_a is None) or (is_extracted_b and value_b is None):
        return _uncertain_finding(
            field_name,
            field_a,
            field_b,
            "value_validation",
            "At least one extracted value is blank, so it cannot be compared reliably.",
        )

    if value_a is None and value_b is None:
        return None

    if field_name not in _NORMALIZERS:
        return _uncertain_finding(
            field_name,
            field_a,
            field_b,
            "unsupported_field",
            "This field is preserved as evidence but is not supported by the current comparison engine.",
        )

    if value_a is None or value_b is None:
        return Finding(
            field=field_name,
            status="missing",
            document_a=field_a,
            document_b=field_b,
            method="presence_check",
            explanation="This information is recorded in one document but not found in the other.",
        )

    normalizer, method, label = _NORMALIZERS[field_name]
    normalized_a = normalizer(value_a)
    normalized_b = normalizer(value_b)
    if normalized_a is None or normalized_b is None:
        return _uncertain_finding(
            field_name,
            field_a,
            field_b,
            method,
            f"At least one of the {label} could not be normalized reliably.",
        )

    if normalized_a == normalized_b:
        return Finding(
            field=field_name,
            status="matched",
            document_a=field_a,
            document_b=field_b,
            method=method,
            explanation=f"The {label} are equivalent after deterministic normalization.",
        )
    return Finding(
        field=field_name,
        status="contradiction",
        document_a=field_a,
        document_b=field_b,
        method=method,
        explanation=f"The two recorded {label} differ; this comparison does not determine which is correct.",
    )


def compare_documents(
    document_a: ExtractedDocument,
    document_b: ExtractedDocument,
) -> ComparisonResponse:
    """Compare submitted evidence without mutating either document."""
    field_names = sorted(document_a.fields.keys() | document_b.fields.keys())
    findings = [
        finding
        for field_name in field_names
        if (
            finding := _compare_field(
                field_name,
                document_a.fields.get(field_name),
                document_b.fields.get(field_name),
            )
        )
        is not None
    ]

    summary = ComparisonSummary()
    for finding in findings:
        if finding.status == "matched":
            summary.matched += 1
        elif finding.status == "contradiction":
            summary.contradictions += 1
        elif finding.status == "missing":
            summary.missing += 1
        else:
            summary.uncertain += 1

    return ComparisonResponse(summary=summary, findings=findings)
