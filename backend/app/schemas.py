from __future__ import annotations

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

DocType = Literal["FAMILY_REGISTRY", "AGENCY_INTAKE", "CERTIFICATE_OF_ADOPTION", "CHILD_STUDY_REPORT", "OTHER"]
Language = Literal["ko", "en", "mixed"]
BlockType = Literal["TEXT", "REDACTED_REGION"]
EntityLabel = Literal["CHILD_NAME", "DOB", "LOCATION", "PARENT_NAME", "ORIGIN_STATUS", "AGENCY_ID", "REDACTED"]
FieldName = Literal["CHILD_NAME", "DOB", "LOCATION", "PARENT_NAME", "ORIGIN_STATUS", "AGENCY_ID", "NARRATIVE"]
EntitySource = Literal["ner_model", "regex_fallback", "redaction_detector"]
Category = Literal["CONSISTENT", "CLERICAL_ERROR", "MATERIAL_CONTRADICTION", "REDACTED_OR_MISSING"]
Severity = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "REDACTED", "INFO"]
RiskLevel = Literal["CRITICAL", "HIGH", "MODERATE", "LOW"]
EngineMode = Literal["custom_weights", "fallback", "precomputed", "unavailable"]
OCRMode = Literal["paddleocr", "precomputed", "unavailable"]
PhoneticClass = Literal["MATCH_OR_ROMANIZATION_VARIANT", "PARTIAL_MISMATCH", "CONFLICT"]
OriginState = Literal["KNOWN_FAMILY", "ABANDONED_FOUNDLING", "REDACTED", "UNKNOWN", "NOT_STATED"]
EdgeType = Literal["PROVENANCE", "CROSS_CHECK"]
ParentRole = Literal["mother", "father", "parents"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class BBox(StrictModel):
    """Normalized bounding box, all values in [0.0, 1.0] relative to page width/height."""
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    w: float = Field(ge=0.0, le=1.0)
    h: float = Field(ge=0.0, le=1.0)


class OCRBlock(StrictModel):
    id: str
    text: str
    bbox: BBox
    confidence: float = Field(ge=0.0, le=1.0)
    block_type: BlockType = "TEXT"


class Entity(StrictModel):
    id: str
    label: EntityLabel
    field: FieldName 
    value: str
    normalized_value: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: Optional[BBox] = None
    block_id: Optional[str] = None
    source: EntitySource
    role: Optional[ParentRole] = None


class DocumentMeta(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    doc_type: DocType = "OTHER"
    doc_date: Optional[str] = Field(default=None, description="ISO date YYYY-MM-DD")


class PrecomputedDocument(StrictModel):
    doc_id: str
    title: str
    doc_type: DocType = "OTHER"
    doc_date: Optional[str] = None
    language: Language = "mixed"
    page_width: int = 1000
    page_height: int = 1414
    image_url: Optional[str] = None
    ocr_blocks: List[OCRBlock]


class BlocksReconcileRequest(StrictModel):
    case_id: Optional[str] = None
    case_title: Optional[str] = None
    documents: List[PrecomputedDocument] = Field(min_length=2)


class ProcessedDocument(StrictModel):
    doc_id: str
    title: str
    doc_type: DocType
    doc_date: Optional[str] = None
    language: Language
    page_width: int
    page_height: int
    image_url: Optional[str] = None
    ocr_blocks: List[OCRBlock]
    entities: List[Entity]
    redaction_boxes: List[BBox]
    full_text: str


class SourceRef(StrictModel):
    doc_id: str
    doc_title: str
    value: str
    bbox: Optional[BBox] = None
    entity_id: Optional[str] = None


class Discrepancy(StrictModel):
    id: str
    field: FieldName
    fact_key: str
    category: Category
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    ml_probabilities: Optional[Dict[str, float]] = None
    phonetic_score: Optional[float] = None
    phonetic_class: Optional[PhoneticClass] = None
    pattern: str
    title: str
    explanation: str
    recommended_action: str
    follow_up_question: str
    source_a: SourceRef
    source_b: SourceRef
    is_consecutive: bool
    detector: str


class FieldMutation(StrictModel):
    field: FieldName
    fact_key: str
    from_value: str
    to_value: str
    discrepancy_id: str
    severity: Severity
    category: Category


class TimelineNode(StrictModel):
    doc_id: str
    title: str
    doc_type: DocType
    doc_date: Optional[str] = None
    order: int
    origin_state: OriginState
    facts: Dict[str, str]


class TimelineEdge(StrictModel):
    source_doc_id: str
    target_doc_id: str
    edge_type: EdgeType
    days_elapsed: Optional[int] = None
    mutations: List[FieldMutation]
    narrative_assessment: Optional[Dict[str, float]] = None
    narrative_label: Optional[Category] = None


class Timeline(StrictModel):
    nodes: List[TimelineNode]
    edges: List[TimelineEdge]
    state_transitions: List[str]


class ModelStatus(StrictModel):
    model_mode: Literal["custom_weights", "fallback", "mixed", "precomputed"]
    ocr_mode: OCRMode
    ner_mode: EngineMode
    discrepancy_mode: EngineMode
    ner_model_path: Optional[str] = None
    discrepancy_model_path: Optional[str] = None
    device: str
    processing_ms: float
    layer_latency_ms: Dict[str, float]


class PrivacyAttestation(StrictModel):
    zero_disk_persistence: bool
    air_gapped_inference: bool
    third_party_api_calls: int
    files_processed_in_memory: int
    bytes_processed_in_memory: int
    buffers_released: bool
    processed_at: str
    statement: str


class ReconcileReport(StrictModel):
    case_id: str
    case_title: Optional[str] = None
    generated_at: str
    overall_risk_level: RiskLevel = Field(description="Review-priority level only; not a finding of truth, fraud, or legal responsibility.")
    risk_score: int = Field(ge=0, le=100, description="Heuristic review-priority score; not a validated probability.")
    executive_summary: str
    model_status: ModelStatus
    timeline: Timeline
    documents: List[ProcessedDocument]
    discrepancies: List[Discrepancy]
    verified_matches: List[Discrepancy]
    privacy_attestation: PrivacyAttestation


class DemoCaseSummary(StrictModel):
    case_id: str
    title: str
    subtitle: str
    scenario: str
    expected_risk_level: RiskLevel
    document_count: int


class HealthResponse(StrictModel):
    status: Literal["ok"]
    version: str
    ocr_mode: OCRMode
    ner_mode: EngineMode
    discrepancy_mode: EngineMode
    device: str
    air_gapped: bool
    zero_retention: bool
    demo_cases: int
