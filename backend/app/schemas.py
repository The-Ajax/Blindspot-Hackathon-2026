"""Public request and response models for the RecordDiff API."""

from typing import Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, model_validator

Language: TypeAlias = Literal["ko", "en"]
ExtractionStatus: TypeAlias = Literal["extracted", "not_found", "unreadable"]
ComparisonStatus: TypeAlias = Literal[
    "matched", "contradiction", "missing", "uncertain"
]


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExtractedField(APIModel):
    value: str | None = None
    original_text: str | None = None
    page: int | None = Field(default=None, ge=1)
    status: ExtractionStatus = "not_found"
    bbox: tuple[float, float, float, float] | None = None
    user_corrected: bool = False


class ExtractedDocument(APIModel):
    document_id: str = Field(min_length=1)
    language: Language
    filename: str = ""
    fields: dict[str, ExtractedField]
    warnings: list[str] = Field(default_factory=list)


class ComparisonRequest(APIModel):
    documents: tuple[ExtractedDocument, ExtractedDocument]

    @model_validator(mode="after")
    def require_one_document_per_language(self) -> "ComparisonRequest":
        languages = {document.language for document in self.documents}
        if languages != {"ko", "en"}:
            raise ValueError("documents must contain exactly one Korean and one English document")
        return self


class Finding(APIModel):
    field: str
    status: ComparisonStatus
    document_a: ExtractedField | None = None
    document_b: ExtractedField | None = None
    method: str
    explanation: str


class ComparisonSummary(APIModel):
    matched: int = 0
    contradictions: int = 0
    missing: int = 0
    uncertain: int = 0


class ComparisonResponse(APIModel):
    summary: ComparisonSummary
    findings: list[Finding]
