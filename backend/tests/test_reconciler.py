"""Integration tests for Layers 1–4: OCR geometry helpers, NER fallback, reconciler scenarios and the API."""
import io
import json
from pathlib import Path
from typing import List, Optional, Sequence

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from backend.app.core.discrepancy_model import DiscrepancyClassifier, LABELS, semantic_fallback
from backend.app.core.ner_extractor import NERExtractor
from backend.app.core.normalizers import classify_origin, normalize_location, parse_date, value_status
from backend.app.core.ocr import detect_redaction_regions, load_image, ocr_available, poly_to_bbox, sort_reading_order
from backend.app.core.reconciler import Reconciler
from backend.app.schemas import BBox, OCRBlock, PrecomputedDocument, PrivacyAttestation, ReconcileReport

MISSING_MODELS = Path("/nonexistent/recorddiff-models")


# ------------------------------------------------------------------ helpers
def make_doc(doc_id: str, lines: Sequence[str], *, title: Optional[str] = None, doc_type: str = "OTHER",
             doc_date: Optional[str] = None, redaction_rows: Sequence[int] = ()) -> PrecomputedDocument:
    """One OCR block per 'Key: value' line, stacked vertically like a scanned form."""
    blocks: List[OCRBlock] = []
    for i, line in enumerate(lines):
        y = 0.08 + i * 0.045
        blocks.append(OCRBlock(id=f"b{i:03d}", text=line, bbox=BBox(x=0.1, y=y, w=min(0.8, 0.014 * len(line)), h=0.02),
                               confidence=0.97, block_type="TEXT"))
        if i in redaction_rows:
            blocks.append(OCRBlock(id=f"r{i:03d}", text="[REDACTED REGION]", bbox=BBox(x=0.3, y=y, w=0.2, h=0.02),
                                   confidence=0.9, block_type="REDACTED_REGION"))
    return PrecomputedDocument(doc_id=doc_id, title=title or doc_id, doc_type=doc_type, doc_date=doc_date,
                               ocr_blocks=blocks)


@pytest.fixture(scope="module")
def reconciler() -> Reconciler:
    return Reconciler(NERExtractor(MISSING_MODELS / "ner"), DiscrepancyClassifier(MISSING_MODELS / "clf"))


def privacy() -> PrivacyAttestation:
    return PrivacyAttestation(zero_disk_persistence=True, air_gapped_inference=True, third_party_api_calls=0,
                              files_processed_in_memory=2, bytes_processed_in_memory=0, buffers_released=True,
                              processed_at="2026-01-01T00:00:00+00:00", statement="test")


def run(reconciler: Reconciler, docs: Sequence[PrecomputedDocument]) -> ReconcileReport:
    return reconciler.reconcile(docs, case_id="test", case_title=None, ocr_mode="precomputed", privacy=privacy())


def by_pattern(report: ReconcileReport, pattern: str):
    return [d for d in report.discrepancies + report.verified_matches if d.pattern == pattern]


KOREAN_INTAKE = [
    "입양아동카드", "관리번호: K-78-0412", "아동성명: 김민수", "생년월일: 1977년 11월 3일", "출생지: 대구시 중구",
    "친모: 이순자", "입양경위: 미혼모인 친모 이순자가 경제적 사정으로 입양을 의뢰함",
]


# ------------------------------------------------------------------ scenario: consistent
def test_consistent_records_are_low_risk(reconciler):
    a = make_doc("a", KOREAN_INTAKE, doc_date="1978-03-14", doc_type="AGENCY_INTAKE")
    b = make_doc("b", [
        "CHILD STUDY REPORT", "Case No.: K-78-0412", "Name: KIM, Min-su", "Date of Birth: November 3, 1977",
        "Place of Birth: Taegu, Korea", "Birth Mother: Lee Soon-ja",
        "Background: Relinquished by birth mother Lee Soon-ja due to financial hardship.",
    ], doc_date="1978-06-02", doc_type="CHILD_STUDY_REPORT")
    r = run(reconciler, [a, b])
    assert r.overall_risk_level == "LOW"
    assert r.discrepancies == []
    patterns = {d.pattern for d in r.verified_matches}
    assert {"ROMANIZATION_VARIANT", "DATE_FORMAT_VARIANT", "LOCATION_VARIANT", "ORIGIN_CONSISTENT",
            "CASE_NUMBER_MATCH"} <= patterns
    name = next(d for d in r.verified_matches if d.field == "CHILD_NAME")
    assert name.phonetic_class == "MATCH_OR_ROMANIZATION_VARIANT" and name.phonetic_score >= 0.85


# ------------------------------------------------------------------ scenario: clerical error
def test_clerical_errors_are_medium(reconciler):
    a = make_doc("a", ["아동성명: 이은정", "생년월일: 1980년 4월 9일", "출생지: 경기도 수원시"], doc_date="1981-07-02")
    b = make_doc("b", ["Name: RHEE, Eun Jeong", "Date of Birth: 09/04/1980", "Place of Birth: Suwon"], doc_date="1981-09-15")
    r = run(reconciler, [a, b])
    transposed = by_pattern(r, "TRANSPOSED_MONTH_DAY")
    assert transposed and transposed[0].category == "CLERICAL_ERROR" and transposed[0].severity == "MEDIUM"
    assert r.overall_risk_level == "MODERATE"


def test_small_dob_drift_is_clerical(reconciler):
    a = make_doc("a", ["아동성명: 김민수", "생년월일: 1977년 11월 3일"], doc_date="1978-01-01")
    b = make_doc("b", ["Name: Min Soo Kim", "Date of Birth: November 12, 1977"], doc_date="1978-02-01")
    r = run(reconciler, [a, b])
    drift = by_pattern(r, "DOB_DRIFT_MINOR")
    assert drift and drift[0].category == "CLERICAL_ERROR"
    assert "9-day" in drift[0].explanation


def test_name_typo_is_clerical(reconciler):
    a = make_doc("a", ["Name: Kim Min-soo", "Date of Birth: 1977-11-03"], doc_date="1978-01-01")
    b = make_doc("b", ["Name: Kim Minsoe", "Date of Birth: 1977-11-03"], doc_date="1978-02-01")
    r = run(reconciler, [a, b])
    name = next(d for d in r.discrepancies if d.field == "CHILD_NAME")
    assert name.category == "CLERICAL_ERROR"


# ------------------------------------------------------------------ scenario: orphan creation
def test_orphan_creation_is_critical(reconciler):
    a = make_doc("a", KOREAN_INTAKE, doc_date="1978-03-14", doc_type="AGENCY_INTAKE", title="Intake card")
    b = make_doc("b", [
        "CHILD STUDY REPORT", "Case No.: K-78-0412", "Name: Min Soo Kim",
        "Date of Birth: January 15, 1978 (estimated)", "Place of Birth: Unknown; found in Busan", "Parents: Unknown",
        "Background: Child was found abandoned near the Bujeon-dong police box in Busan.",
    ], doc_date="1978-06-02", title="Child Study Report")
    r = run(reconciler, [b, a])                          # upload order reversed: graph must re-order by date
    assert r.overall_risk_level == "CRITICAL"
    assert [n.doc_id for n in r.timeline.nodes] == ["a", "b"]
    orphan = by_pattern(r, "ORIGIN_STATUS_TRANSITION")[0]
    assert orphan.severity == "CRITICAL" and orphan.category == "MATERIAL_CONTRADICTION"
    assert orphan.source_a.doc_id == "a" and orphan.source_b.doc_id == "b"
    assert orphan.source_a.bbox is not None and orphan.source_b.bbox is not None
    assert set(orphan.ml_probabilities) == set(LABELS)
    assert abs(sum(orphan.ml_probabilities.values()) - 1.0) < 0.02
    assert by_pattern(r, "PARENT_BECAME_UNKNOWN")[0].severity == "HIGH"
    assert by_pattern(r, "DOB_SHIFT")[0].category == "MATERIAL_CONTRADICTION"
    assert by_pattern(r, "LOCATION_CONFLICT")[0].severity == "HIGH"
    assert any("ORIGIN STATUS CHANGED" in t for t in r.timeline.state_transitions)
    assert [n.origin_state for n in r.timeline.nodes] == ["KNOWN_FAMILY", "ABANDONED_FOUNDLING"]
    edge = r.timeline.edges[0]
    assert edge.edge_type == "PROVENANCE" and edge.days_elapsed == 80
    assert {m.discrepancy_id for m in edge.mutations} == {d.id for d in r.discrepancies}
    assert r.risk_score >= 80


# ------------------------------------------------------------------ scenario: identity substitution
def test_identity_substitution_is_critical(reconciler):
    a = make_doc("a", ["관리번호: 75-C-1187", "아동성명: 박지영", "생년월일: 1973년 8월 21일", "출생지: 광주시"], doc_date="1975-02-10")
    b = make_doc("b", ["Agency File No.: 75-C-1187", "Name of Child: Eun-hee Chung", "Date of Birth: April 2, 1972",
                       "Place of Birth: Gwangju"], doc_date="1975-09-30")
    r = run(reconciler, [a, b])
    sub = by_pattern(r, "IDENTITY_CONFLICT")
    assert sub and sub[0].severity == "CRITICAL" and sub[0].phonetic_class == "CONFLICT"
    assert by_pattern(r, "CASE_NUMBER_MATCH"), "shared case number should be a verified match"
    assert r.overall_risk_level == "CRITICAL"


def test_name_conflict_without_dob_shift_is_high_not_critical(reconciler):
    a = make_doc("a", ["아동성명: 박지영", "생년월일: 1973년 8월 21일"], doc_date="1975-02-10")
    b = make_doc("b", ["Name: Eun-hee Chung", "Date of Birth: August 21, 1973"], doc_date="1975-09-30")
    r = run(reconciler, [a, b])
    conflict = by_pattern(r, "NAME_CONFLICT")
    assert conflict and conflict[0].severity == "HIGH"
    assert not by_pattern(r, "IDENTITY_CONFLICT")


# ------------------------------------------------------------------ scenario: redaction
def test_redactions_are_flagged_with_boxes(reconciler):
    a = make_doc("a", ["성명: 이은정", "부", "모", "출생: 1980년 4월 9일"], doc_date="1981-07-02", redaction_rows=(1, 2))
    b = make_doc("b", ["Name: Lee Eun-jung", "Birth Mother: [REDACTED]", "Birth Father: ■■■■",
                       "Date of Birth: April 9, 1980", "Background: [REDACTED]"], doc_date="1981-09-15")
    r = run(reconciler, [a, b])
    both = by_pattern(r, "REDACTED_IN_BOTH")
    assert len(both) == 2 and all(d.severity == "REDACTED" for d in both)
    assert {d.fact_key for d in both} == {"PARENT_MOTHER", "PARENT_FATHER"}, "parent findings must be role-aware"
    muts = r.timeline.edges[0].mutations
    assert {m.fact_key for m in muts if m.field == "PARENT_NAME"} == {"PARENT_MOTHER", "PARENT_FATHER"}
    assert all(d.source_a.bbox is not None for d in both), "redaction regions must carry their boxes"
    assert by_pattern(r, "FIELD_REDACTED")                       # background redacted only in b
    assert r.overall_risk_level == "MODERATE"
    doc_a = next(d for d in r.documents if d.doc_id == "a")
    assert len(doc_a.redaction_boxes) == 2


def test_field_omitted_is_flagged(reconciler):
    a = make_doc("a", ["아동성명: 김민수", "생년월일: 1977년 11월 3일", "출생지: 대구시"], doc_date="1978-01-01")
    b = make_doc("b", ["Name: Min Soo Kim", "Date of Birth: November 3, 1977"], doc_date="1978-02-01")
    r = run(reconciler, [a, b])
    omitted = by_pattern(r, "FIELD_OMITTED")
    assert omitted and omitted[0].field == "LOCATION" and omitted[0].source_b.bbox is None


# ------------------------------------------------------------------ graph & report structure
def test_three_documents_build_provenance_and_cross_check_edges(reconciler):
    a = make_doc("a", ["아동성명: 김민수", "생년월일: 1977년 11월 3일"], doc_date="1978-01-01")
    b = make_doc("b", ["Name: Min Soo Kim", "Date of Birth: November 3, 1977"], doc_date="1978-03-01")
    c = make_doc("c", ["Name: Kim Min-su", "Date of Birth: January 15, 1978"], doc_date="1978-06-01")
    r = run(reconciler, [c, a, b])
    types = [(e.source_doc_id, e.target_doc_id, e.edge_type) for e in r.timeline.edges]
    assert ("a", "b", "PROVENANCE") in types and ("b", "c", "PROVENANCE") in types and ("a", "c", "CROSS_CHECK") in types
    shifts = by_pattern(r, "DOB_SHIFT")
    assert {(d.source_a.doc_id, d.source_b.doc_id) for d in shifts} == {("a", "c"), ("b", "c")}
    assert any(d.is_consecutive for d in shifts) and any(not d.is_consecutive for d in shifts)
    assert all(e.narrative_assessment is not None for e in r.timeline.edges)


def test_report_metadata(reconciler):
    r = run(reconciler, [make_doc("a", KOREAN_INTAKE, doc_date="1978-03-14"),
                         make_doc("b", ["Name: Min Soo Kim"], doc_date="1978-04-01")])
    assert r.model_status.ner_mode == "fallback" and r.model_status.discrepancy_mode == "fallback"
    assert r.model_status.model_mode == "fallback"
    assert r.privacy_attestation.zero_disk_persistence and r.privacy_attestation.third_party_api_calls == 0
    assert all(e.bbox is not None for d in r.documents for e in d.entities)
    json.loads(r.model_dump_json())


def test_requires_two_documents(reconciler):
    with pytest.raises(ValueError):
        run(reconciler, [make_doc("a", KOREAN_INTAKE)])


# ------------------------------------------------------------------ NER fallback & alignment
def test_ner_fallback_extracts_and_aligns():
    ner = NERExtractor(MISSING_MODELS / "ner")
    doc = make_doc("a", KOREAN_INTAKE)
    ents = {e.label: e for e in ner.extract(doc.ocr_blocks, "a", "ko")}
    assert ner.mode == "fallback"
    assert ents["CHILD_NAME"].value == "김민수" and ents["CHILD_NAME"].normalized_value == "Gim Minsu"
    assert ents["DOB"].normalized_value == "1977-11-03"
    assert ents["LOCATION"].normalized_value == "Daegu"
    assert ents["ORIGIN_STATUS"].normalized_value == "KNOWN_FAMILY"
    name_block = next(b for b in doc.ocr_blocks if b.id == ents["CHILD_NAME"].block_id)
    bb = ents["CHILD_NAME"].bbox
    assert bb.x > name_block.bbox.x and bb.x + bb.w <= name_block.bbox.x + name_block.bbox.w + 1e-6, "value sub-box"


def test_ner_label_value_table_layout():
    blocks = [
        OCRBlock(id="b0", text="아동성명", bbox=BBox(x=0.1, y=0.2, w=0.1, h=0.02), confidence=0.98),
        OCRBlock(id="b1", text="김민수", bbox=BBox(x=0.32, y=0.2, w=0.08, h=0.02), confidence=0.97),
        OCRBlock(id="b2", text="입양경위", bbox=BBox(x=0.1, y=0.25, w=0.1, h=0.02), confidence=0.98),
        OCRBlock(id="b3", text="친모가 경제적 사정으로", bbox=BBox(x=0.32, y=0.25, w=0.3, h=0.02), confidence=0.97),
        OCRBlock(id="b4", text="입양을 의뢰함", bbox=BBox(x=0.32, y=0.28, w=0.2, h=0.02), confidence=0.97),
    ]
    ents = {e.label: e for e in NERExtractor(MISSING_MODELS / "ner").extract(blocks, "t", "ko")}
    assert ents["CHILD_NAME"].block_id == "b1"
    assert ents["ORIGIN_STATUS"].value == "친모가 경제적 사정으로 입양을 의뢰함", "wrapped narrative is joined"
    assert ents["ORIGIN_STATUS"].bbox.h > 0.04


def test_certificate_sentence_patterns():
    blocks = [OCRBlock(id="b0", text="This is to certify that Min Soo Kim, born on November 3, 1977 in Daegu, Korea,",
                       bbox=BBox(x=0.1, y=0.2, w=0.8, h=0.02), confidence=0.96)]
    ents = {e.label: e for e in NERExtractor(MISSING_MODELS / "ner").extract(blocks, "t", "en")}
    assert ents["CHILD_NAME"].value == "Min Soo Kim"
    assert ents["DOB"].normalized_value == "1977-11-03"
    assert ents["LOCATION"].normalized_value == "Daegu"


# ------------------------------------------------------------------ normalizers & classifier fallback
@pytest.mark.parametrize("text, iso", [
    ("1977년 11월 3일", "1977-11-03"), ("단기 4290년 3월 5일", "1957-03-05"), ("l977.ll.O3", "1977-11-03"),
    ("Nov. 3, 1977", "1977-11-03"), ("3 NOV 1977", "1977-11-03"), ("11/03/1977", "1977-11-03"),
])
def test_parse_date_formats(text, iso):
    assert parse_date(text).iso() == iso


def test_location_and_origin_normalization():
    assert normalize_location("Pusan").city == "Busan"
    assert normalize_location("경기도 수원시").province == "Gyeonggi-do"
    assert classify_origin("파출소 앞에서 발견된 기아") == "ABANDONED_FOUNDLING"
    assert classify_origin("Relinquished by birth mother due to poverty") == "KNOWN_FAMILY"
    assert value_status("■■■") == "REDACTED" and value_status("미상") == "UNKNOWN" and value_status("Na Mi-ok") == "PRESENT"


@pytest.mark.parametrize("a, b, label", [
    ("생년월일: 1977년 11월 3일", "Date of Birth: November 3, 1977", "CONSISTENT"),
    ("생년월일: 1977년 11월 3일", "Date of Birth: November 10, 1977", "CLERICAL_ERROR"),
    ("생년월일: 1977년 11월 3일", "Date of Birth: March 3, 1979", "MATERIAL_CONTRADICTION"),
    ("친모: 이순자", "Birth Mother: [REDACTED]", "REDACTED_OR_MISSING"),
    ("입양경위: 친모가 입양 의뢰", "Background: Found abandoned at a police box.", "MATERIAL_CONTRADICTION"),
    ("아동성명: 김민수", "Name: Min-soo Kim", "CONSISTENT"),
])
def test_semantic_fallback_classifier(a, b, label):
    pred = semantic_fallback(a, b)
    assert pred.label == label
    assert abs(sum(pred.probabilities.values()) - 1.0) < 0.02


# ------------------------------------------------------------------ OCR geometry (no PaddleOCR needed)
def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_redaction_region_detector_finds_black_boxes_not_text():
    img = Image.new("RGB", (1000, 1414), "white")
    d = ImageDraw.Draw(img)
    for y in range(100, 1300, 60):
        d.text((100, y), "Birth Mother: Lee Soon-ja 1977-11-03", fill="black")
    d.rectangle([300, 400, 520, 430], fill="black")
    d.rectangle([300, 700, 800, 745], fill=(20, 20, 20))
    boxes = detect_redaction_regions(load_image(_png(img)))
    assert len(boxes) == 2
    first = boxes[0]
    assert abs(first.x - 0.30) < 0.01 and abs(first.y - 400 / 1414) < 0.01 and abs(first.w - 0.22) < 0.015


def test_poly_to_bbox_normalizes_and_clamps():
    bb = poly_to_bbox([[100, 200], [300, 200], [300, 240], [100, 240]], 1000, 2000)
    assert (bb.x, bb.y, bb.w, bb.h) == (0.1, 0.1, 0.2, 0.02)
    clamped = poly_to_bbox([[-5, -5], [1200, 10]], 1000, 1000)
    assert clamped.x == 0.0 and clamped.x + clamped.w <= 1.0


def test_reading_order_groups_lines():
    blocks = [OCRBlock(id=i, text=i, bbox=BBox(x=x, y=y, w=0.1, h=0.02), confidence=1.0)
              for i, x, y in [("c", 0.1, 0.30), ("b", 0.5, 0.101), ("a", 0.1, 0.10)]]
    assert [b.id for b in sort_reading_order(blocks)] == ["a", "b", "c"]


# ------------------------------------------------------------------ API (FastAPI TestClient)
@pytest.fixture(scope="module")
def client():
    from backend.app import main
    return TestClient(main.app)


def test_api_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["zero_retention"] and body["air_gapped"] and body["demo_cases"] == 3
    assert r.headers["cache-control"].startswith("no-store") and r.headers["x-recorddiff-persistence"] == "none-by-application"


@pytest.mark.parametrize("case_id, level, pattern", [
    ("case1_orphan_creation", "CRITICAL", "ORIGIN_STATUS_TRANSITION"),
    ("case2_identity_substitution", "CRITICAL", "IDENTITY_CONFLICT"),
    ("case3_redacted_romanization", "MODERATE", "REDACTED_IN_BOTH"),
])
def test_api_demo_cases(client, case_id, level, pattern):
    r = client.get(f"/api/demo/{case_id}")
    assert r.status_code == 200
    rep = ReconcileReport.model_validate(r.json())
    assert rep.overall_risk_level == level
    assert any(d.pattern == pattern for d in rep.discrepancies)
    assert all(d.image_url and d.image_url.startswith("/demo/") for d in rep.documents)


def test_api_demo_case3_romanization_is_verified(client):
    rep = client.get("/api/demo/case3_redacted_romanization").json()
    name = next(v for v in rep["verified_matches"] if v["field"] == "CHILD_NAME")
    assert name["source_b"]["value"] == "RHEE, Eun Jeong" and name["phonetic_class"] == "MATCH_OR_ROMANIZATION_VARIANT"


def test_api_demo_unknown_case(client):
    assert client.get("/api/demo/nope").status_code == 404


def test_api_blocks_endpoint(client):
    a = make_doc("a", KOREAN_INTAKE, doc_date="1978-03-14")
    b = make_doc("b", ["Name: Min Soo Kim", "Background: Found abandoned at the police box."], doc_date="1978-06-02")
    r = client.post("/api/reconcile/blocks", json={"documents": [a.model_dump(), b.model_dump()]})
    assert r.status_code == 200 and r.json()["overall_risk_level"] == "CRITICAL"


def test_api_upload_validation(client):
    from backend.app import main
    png = _png(Image.new("RGB", (64, 64), "white"))
    one = client.post("/api/reconcile", files=[("files", ("a.png", png, "image/png"))])
    assert one.status_code == 400
    files = [("files", ("a.png", png, "image/png")), ("files", ("b.txt", b"hello", "text/plain"))]
    meta = json.dumps([{"title": "A", "doc_type": "AGENCY_INTAKE"}, {"title": "B"}])
    r = client.post("/api/reconcile", files=files, data={"metadata": meta})
    expected = 415 if ocr_available() else 503
    assert r.status_code == expected
    bad_meta = client.post("/api/reconcile", files=files[:1] * 2, data={"metadata": "[{\"title\": \"only one\"}]"})
    assert bad_meta.status_code == 422


def test_api_rejects_oversized_upload_before_parsing(client):
    from backend.app import main
    r = client.post("/api/reconcile", content=b"x", headers={"content-length": str(main.app.state.settings.max_request_bytes + 1),
                                                             "content-type": "multipart/form-data; boundary=x"})
    assert r.status_code == 413


def test_multipart_spool_never_touches_disk():
    from backend.app import main
    from starlette.formparsers import MultiPartParser
    assert MultiPartParser.spool_max_size > main.app.state.settings.max_request_bytes


# ------------------------------------------------------------------ checked-in demo contract
def test_demo_cases_json_matches_schema():
    path = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "advanced_demo_cases.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert len(data["cases"]) == 3
    for case in data["cases"]:
        for document in case["documents"]:
            PrecomputedDocument.model_validate(document)


# ---------------------------------------------------------------------------------------------
# Model-span guard: an under-trained NER checkpoint must not inject labels/junk as facts
# ---------------------------------------------------------------------------------------------
def test_model_span_plausibility_rejects_labels_and_junk():
    from backend.app.core.ner_extractor import _plausible_model_span

    assert _plausible_model_span("CHILD_NAME", "김민수")
    assert _plausible_model_span("CHILD_NAME", "RHEE, Eun Jeong")
    assert _plausible_model_span("PARENT_NAME", "미상")
    assert not _plausible_model_span("PARENT_NAME", "성명")          # form label, not a value
    assert not _plausible_model_span("PARENT_NAME", "of")
    assert not _plausible_model_span("PARENT_NAME", "1980년 4월")
    assert _plausible_model_span("DOB", "1977년 11월 3일")
    assert not _plausible_model_span("DOB", "Female")
    assert _plausible_model_span("AGENCY_ID", "K-78-0412")
    assert not _plausible_model_span("AGENCY_ID", "호적등본")
    assert _plausible_model_span("LOCATION", "Suwon, Kyonggi-do")
    assert not _plausible_model_span("LOCATION", "Sex")


def test_labelled_fields_take_precedence_over_model_spans():
    from backend.app.core.ner_extractor import NERExtractor, _Candidate

    blocks = [
        OCRBlock(id="b0", text="생년월일: 1977년 11월 3일", bbox=BBox(x=0.1, y=0.1, w=0.5, h=0.03),
                 confidence=0.99, block_type="TEXT"),
    ]

    class _JunkModel:
        device = "cpu"

    ext = NERExtractor(Path("/nonexistent"))
    ext._attempted = True
    ext._model = _JunkModel()  # type: ignore[assignment]
    import backend.app.core.ner_extractor as ner

    junk = _Candidate("DOB", None, "1999-01-01", blocks[0], blocks[0].bbox, 0.99, "ner_model", False)
    orig = ner.extract_with_model
    ner.extract_with_model = lambda model, blks: [junk]
    try:
        ents = ext.extract(blocks, "d1", "ko")
    finally:
        ner.extract_with_model = orig
    dobs = [e for e in ents if e.field == "DOB"]
    assert [e.value for e in dobs] == ["1977년 11월 3일"]

