"""
Layer 4B — Temporal provenance graph + cross-document reconciliation + evidence report.

1. Documents are placed on a NetworkX ``DiGraph`` ordered by document date (upload order breaks
   ties / missing dates). Consecutive documents are joined by PROVENANCE edges (how the record
   was handed down); every other pair gets a CROSS_CHECK edge. The graph is asserted acyclic.
2. Every pair of documents is compared on child name, date of birth, birthplace, birth parents,
   origin story, agency case number and redactions. Deterministic analyzers (date arithmetic,
   Layer-3 phonetic matching, bilingual city table, origin-state transitions) make the structural
   decision; the Layer-4A cross-lingual classifier contributes calibrated 4-class probabilities
   for every claim pair and a holistic narrative assessment per document pair.
3. Origin-state transitions along the provenance chain (KNOWN_FAMILY → ABANDONED_FOUNDLING) are
   surfaced as the TRC "origin-status transition" pattern.
4. Findings are severity-scored and rolled up into an overall risk level and a structured report.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Sequence, Tuple

import networkx as nx

from backend.app.core.discrepancy_model import DiscrepancyClassifier, DiscrepancyPrediction, LABELS
from backend.app.core.ner_extractor import NERExtractor
from backend.app.core.normalizers import (
    ABANDON_RE,
    claim_text,
    classify_origin,
    detect_language,
    normalize_agency_id,
    normalize_location,
    parse_date,
    value_status,
)
from backend.app.core.phonetic_matcher import NameComparison, compare_names, contains_hangul
from rapidfuzz.distance import Levenshtein
from backend.app.schemas import (
    BBox,
    Discrepancy,
    Entity,
    FieldMutation,
    ModelStatus,
    PrecomputedDocument,
    PrivacyAttestation,
    ProcessedDocument,
    ReconcileReport,
    SourceRef,
    Timeline,
    TimelineEdge,
    TimelineNode,
)

SEVERITY_RANK = {"CRITICAL": 5, "HIGH": 4, "MEDIUM": 3, "REDACTED": 2, "LOW": 1, "INFO": 0}
SEVERITY_POINTS = {"CRITICAL": 40, "HIGH": 18, "MEDIUM": 7, "REDACTED": 5, "LOW": 2, "INFO": 0}
DOC_TYPE_LABEL = {
    "FAMILY_REGISTRY": "호적등본 / Family Registry",
    "AGENCY_INTAKE": "입양아동카드 / Agency Intake Card",
    "CERTIFICATE_OF_ADOPTION": "Certificate of Adoption",
    "CHILD_STUDY_REPORT": "Child Study Report",
    "OTHER": "Other document",
}
FIELD_LABEL = {
    "CHILD_NAME": "Child's name", "DOB": "Date of birth", "LOCATION": "Place of birth",
    "PARENT_NAME:mother": "Birth mother", "PARENT_NAME:father": "Birth father", "ORIGIN_STATUS": "Origin story",
    "AGENCY_ID": "Agency case number", "NARRATIVE": "Full narrative",
}
FACT_KEYS = ["CHILD_NAME", "DOB", "LOCATION", "PARENT_NAME:mother", "PARENT_NAME:father", "ORIGIN_STATUS", "AGENCY_ID"]
FLAG_WHEN_OMITTED = {"CHILD_NAME", "DOB", "LOCATION", "PARENT_NAME:mother"}
NCRC = "the National Center for the Rights of the Child (NCRC, 아동권리보장원)"


# ---------------------------------------------------------------------------------------------
# Per-document state
# ---------------------------------------------------------------------------------------------
@dataclass
class DocState:
    index: int
    src: PrecomputedDocument
    lang: str
    entities: List[Entity]
    facts: Dict[str, Entity]
    redacted: Dict[str, Entity]
    date: Optional[date]
    origin_state: str = "NOT_STATED"

    @property
    def doc_id(self) -> str:
        return self.src.doc_id

    @property
    def title(self) -> str:
        return self.src.title

    @property
    def label(self) -> str:
        return f"{self.src.title} ({self.src.doc_date or 'undated'})"


def fact_key_of(key: str) -> str:
    """Internal comparison key (PARENT_NAME:mother) -> public fact key (PARENT_MOTHER)."""
    return key.replace("PARENT_NAME:", "PARENT_").upper()


def _fact_key(e: Entity) -> str:
    return f"PARENT_NAME:{e.role or 'parents'}" if e.field == "PARENT_NAME" else e.field


def build_doc_state(index: int, doc: PrecomputedDocument, entities: List[Entity], lang: str) -> DocState:
    facts: Dict[str, Entity] = {}
    redacted: Dict[str, Entity] = {}
    for e in entities:
        key = _fact_key(e)
        if e.label == "REDACTED":
            if e.field != "NARRATIVE":
                redacted.setdefault(key, e)
            continue
        current = facts.get(key)
        if current is None or (value_status(current.value) != "PRESENT" and value_status(e.value) == "PRESENT") \
                or (value_status(current.value) == value_status(e.value) and e.confidence > current.confidence):
            facts[key] = e
    d: Optional[date] = None
    if doc.doc_date:
        try:
            d = date.fromisoformat(doc.doc_date[:10])
        except ValueError:
            parsed = parse_date(doc.doc_date)
            d = parsed.value if parsed else None
    state = DocState(index, doc, lang, entities, facts, redacted, d)
    origin = facts.get("ORIGIN_STATUS")
    if origin is not None:
        state.origin_state = classify_origin(origin.value)
    elif "ORIGIN_STATUS" in redacted:
        state.origin_state = "REDACTED"
    # Parents explicitly "unknown (foundling)" also imply a foundling narrative
    if state.origin_state in ("NOT_STATED", "UNKNOWN"):
        for k in ("PARENT_NAME:parents", "PARENT_NAME:mother"):
            p = facts.get(k)
            if p is not None and ABANDON_RE.search(p.value):
                state.origin_state = "ABANDONED_FOUNDLING"
    return state


def get_fact(doc: DocState, key: str) -> Tuple[str, Optional[Entity]]:
    """Return (status, entity) where status ∈ PRESENT | UNKNOWN | REDACTED | EMPTY."""
    e = doc.facts.get(key)
    if e is None and key.startswith("PARENT_NAME:"):
        e = doc.facts.get("PARENT_NAME:parents")
    if e is not None:
        st = value_status(e.value)
        if key == "LOCATION" and st == "UNKNOWN" and normalize_location(e.value).city:
            st = "PRESENT"
        return st, e
    r = doc.redacted.get(key)
    if r is None and key.startswith("PARENT_NAME:"):
        r = doc.redacted.get("PARENT_NAME:parents")
    if r is not None:
        return "REDACTED", r
    return "EMPTY", None


# ---------------------------------------------------------------------------------------------
# Findings
# ---------------------------------------------------------------------------------------------
@dataclass
class Finding:
    key: str
    category: str
    severity: str
    pattern: str
    confidence: float
    title: str
    explanation: str
    action: str
    question: str
    a: DocState
    b: DocState
    ea: Optional[Entity]
    eb: Optional[Entity]
    consecutive: bool
    detector: str
    phonetic: Optional[NameComparison] = None
    ml: Optional[DiscrepancyPrediction] = None
    extras: Dict[str, str] = field(default_factory=dict)


def _v(e: Optional[Entity], fallback: str = "(not recorded)") -> str:
    return e.value if e is not None else fallback


def _q(s: str) -> str:
    return f"“{s}”"


class Reconciler:
    def __init__(self, ner: NERExtractor, classifier: DiscrepancyClassifier) -> None:
        self.ner = ner
        self.classifier = classifier

    # ------------------------------------------------------------------ public
    def reconcile(self, docs: Sequence[PrecomputedDocument], *, case_id: str, case_title: Optional[str],
                  ocr_mode: str, privacy: PrivacyAttestation, layer_latency_ms: Optional[Dict[str, float]] = None,
                  started_at: Optional[float] = None) -> ReconcileReport:
        t_start = started_at if started_at is not None else time.perf_counter()
        latency = dict(layer_latency_ms or {})
        if len(docs) < 2:
            raise ValueError("At least two documents are required for reconciliation")

        t0 = time.perf_counter()
        states: List[DocState] = []
        for i, d in enumerate(docs):
            text = " ".join(b.text for b in d.ocr_blocks if b.block_type == "TEXT")
            lang = d.language if d.language in ("ko", "en") else detect_language(text)
            ents = self.ner.extract(d.ocr_blocks, d.doc_id, lang)
            states.append(build_doc_state(i, d, ents, lang))
        latency["ner_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        t1 = time.perf_counter()
        graph, ordered = self._build_graph(states)
        findings, narrative = self._compare_all(ordered)
        latency["reconcile_ms"] = round((time.perf_counter() - t1) * 1000, 2)

        report = self._assemble(case_id, case_title, ordered, graph, findings, narrative, ocr_mode, privacy, latency, t_start)
        return report

    # ------------------------------------------------------------------ graph
    @staticmethod
    def _build_graph(states: List[DocState]) -> Tuple[nx.DiGraph, List[DocState]]:
        ordered = sorted(states, key=lambda s: (s.date or date.max, s.index))
        g = nx.DiGraph()
        for order, s in enumerate(ordered):
            g.add_node(s.doc_id, order=order, date=s.date, title=s.title, origin_state=s.origin_state)
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                a, b = ordered[i], ordered[j]
                days = (b.date - a.date).days if a.date and b.date else None
                g.add_edge(a.doc_id, b.doc_id, edge_type="PROVENANCE" if j == i + 1 else "CROSS_CHECK", days=days)
        if not nx.is_directed_acyclic_graph(g):  # pragma: no cover - construction guarantees a DAG
            raise RuntimeError("Provenance graph must be acyclic")
        topo = list(nx.topological_sort(g))
        by_id = {s.doc_id: s for s in ordered}
        return g, [by_id[d] for d in topo]

    # ------------------------------------------------------------------ comparisons
    def _compare_all(self, ordered: List[DocState]) -> Tuple[List[Finding], Dict[Tuple[str, str], DiscrepancyPrediction]]:
        comparisons: List[Tuple[DocState, DocState, str, str, Optional[Entity], str, Optional[Entity], bool]] = []
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                a, b = ordered[i], ordered[j]
                for key in FACT_KEYS:
                    sa, ea = get_fact(a, key)
                    sb, eb = get_fact(b, key)
                    if sa == "EMPTY" and sb == "EMPTY":
                        continue
                    comparisons.append((a, b, key, sa, ea, sb, eb, j == i + 1))

        # one batched ML call for every claim pair
        claim_pairs, hints = [], []
        for a, b, key, sa, ea, sb, eb, _ in comparisons:
            fld, role = (key.split(":") + [None])[:2] if key.startswith("PARENT") else (key, None)
            claim_pairs.append((claim_text(fld, _v(ea, ""), a.lang, role), claim_text(fld, _v(eb, ""), b.lang, role)))
            hints.append(fld)
        preds = self.classifier.predict_batch(claim_pairs, hints) if claim_pairs else []

        findings: List[Finding] = []
        dob_shift_pairs: Dict[Tuple[str, str], int] = {}
        # DOB first so the name analyzer can flag combined name/date conflicts.
        order_idx = sorted(range(len(comparisons)), key=lambda k: 0 if comparisons[k][2] == "DOB" else 1)
        for k in order_idx:
            a, b, key, sa, ea, sb, eb, consecutive = comparisons[k]
            f = self._decide(a, b, key, sa, ea, sb, eb, consecutive, preds[k], dob_shift_pairs)
            if f is not None:
                findings.append(f)

        # holistic narrative assessment per document pair
        narrative: Dict[Tuple[str, str], DiscrepancyPrediction] = {}
        pair_texts, pair_keys = [], []
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                a, b = ordered[i], ordered[j]
                pair_texts.append((self._narrative_text(a), self._narrative_text(b)))
                pair_keys.append((a.doc_id, b.doc_id))
        for key, pred in zip(pair_keys, self.classifier.predict_batch(pair_texts, ["NARRATIVE"] * len(pair_texts))):
            narrative[key] = pred
        if self.classifier.mode == "custom_weights":
            by_id = {s.doc_id: s for s in ordered}
            position = {s.doc_id: i for i, s in enumerate(ordered)}
            for (ida, idb), pred in narrative.items():
                severe_exists = any(f.a.doc_id == ida and f.b.doc_id == idb and f.category == "MATERIAL_CONTRADICTION" for f in findings)
                if pred.label == "MATERIAL_CONTRADICTION" and pred.confidence >= 0.75 and not severe_exists:
                    a, b = by_id[ida], by_id[idb]
                    findings.append(Finding(
                        "NARRATIVE", "MATERIAL_CONTRADICTION", "HIGH", "ML_NARRATIVE_ANOMALY", pred.confidence,
                        "Narrative-level material contradiction",
                        f"The cross-lingual model judges the overall account in {a.label} and {b.label} to be "
                        f"inconsistent ({pred.confidence:.0%} MATERIAL_CONTRADICTION) even though no single structured "
                        f"field crossed a rule threshold.",
                        "Have a bilingual reviewer read both documents in full and compare every narrative detail.",
                        f"Can you provide the complete original file so the narrative differences between "
                        f"{a.title} and {b.title} can be explained?",
                        a, b, None, None, position[idb] == position[ida] + 1, "xlmr_discrepancy_clf", ml=pred))
        return findings, narrative

    @staticmethod
    def _narrative_text(d: DocState) -> str:
        parts = []
        for key in FACT_KEYS:
            st, e = get_fact(d, key)
            if e is None:
                continue
            fld, role = (key.split(":") + [None])[:2] if key.startswith("PARENT") else (key, None)
            parts.append(claim_text(fld, e.value, d.lang, role))
        sep = " / " if d.lang == "ko" else "; "
        return sep.join(parts) or "(empty)"

    def _blend(self, rule_conf: float, category: str, pred: DiscrepancyPrediction) -> float:
        if pred.mode == "custom_weights":
            return round(min(0.99, 0.55 * rule_conf + 0.45 * pred.probabilities.get(category, 0.0)), 4)
        return round(min(0.99, rule_conf), 4)

    def _decide(self, a: DocState, b: DocState, key: str, sa: str, ea: Optional[Entity], sb: str,
                eb: Optional[Entity], consecutive: bool, pred: DiscrepancyPrediction,
                dob_shift_pairs: Dict[Tuple[str, str], int]) -> Optional[Finding]:
        label = FIELD_LABEL[key]
        va, vb = _v(ea), _v(eb)

        def make(category: str, severity: str, pattern: str, conf: float, title: str, expl: str, action: str,
                 question: str, detector: str, phon: Optional[NameComparison] = None) -> Finding:
            return Finding(key, category, severity, pattern, self._blend(conf, category, pred), title, expl, action,
                           question, a, b, ea, eb, consecutive, detector, phon, pred)

        # -------------------------------------------------- missing / redacted / unknown
        if sa != "PRESENT" or sb != "PRESENT":
            if sa == "EMPTY" or sb == "EMPTY":
                if key not in FLAG_WHEN_OMITTED or (sa != "PRESENT" and sb != "PRESENT"):
                    if not (sa == "REDACTED" or sb == "REDACTED"):
                        return None
                missing_doc = a if sa == "EMPTY" else b
                present_doc = b if sa == "EMPTY" else a
                present_val = vb if sa == "EMPTY" else va
                if sa == "REDACTED" or sb == "REDACTED":
                    red_doc = a if sa == "REDACTED" else b
                    return make("REDACTED_OR_MISSING", "REDACTED", "FIELD_REDACTED", 0.9,
                                f"{label} redacted in {red_doc.title}",
                                f"{label} is blacked out / redacted in {red_doc.label} and not recorded at all in "
                                f"{missing_doc.label if missing_doc is not red_doc else present_doc.label}.",
                                f"Request the unredacted original from {NCRC} via an adoption-information disclosure request.",
                                f"Please disclose the redacted {label.lower()} in {red_doc.title}, or state the legal basis for withholding it.",
                                "redaction_rules")
                return make("REDACTED_OR_MISSING", "REDACTED", "FIELD_OMITTED", 0.8,
                            f"{label} omitted from {missing_doc.title}",
                            f"{present_doc.label} records the {label.lower()} as {_q(present_val)}, but {missing_doc.label} "
                            f"does not record it at all. Omitting a field that the earlier paperwork contained can conceal a change.",
                            f"Ask the agency why the {label.lower()} was not carried over and request any intermediate documents.",
                            f"Why does {missing_doc.title} omit the {label.lower()} that appears in {present_doc.title} ({present_val})?",
                            "redaction_rules")
            if sa == "REDACTED" and sb == "REDACTED":
                return make("REDACTED_OR_MISSING", "REDACTED", "REDACTED_IN_BOTH", 0.92,
                            f"{label} redacted in every document",
                            f"The {label.lower()} is redacted in both {a.label} and {b.label}, so it cannot be verified from this file.",
                            f"Submit a disclosure request to {NCRC} for the unredacted {label.lower()}; adoptees may request their own adoption information.",
                            f"Please provide the unredacted {label.lower()} recorded in {a.title} and {b.title}.",
                            "redaction_rules")
            if "REDACTED" in (sa, sb):
                red_doc, other_doc = (a, b) if sa == "REDACTED" else (b, a)
                other_val = vb if sa == "REDACTED" else va
                other_status = sb if sa == "REDACTED" else sa
                shown = _q(other_val) if other_status == "PRESENT" else f"as {_q(other_val)}"
                return make("REDACTED_OR_MISSING", "REDACTED", "FIELD_REDACTED", 0.9,
                            f"{label} redacted in {red_doc.title}",
                            f"{red_doc.label} redacts the {label.lower()}, while {other_doc.label} records it {shown}. "
                            f"The redacted value cannot be checked against the other record.",
                            f"Request the unredacted {red_doc.title} from {NCRC} and compare it with {other_doc.title}.",
                            f"What {label.lower()} is recorded under the redaction in {red_doc.title}?",
                            "redaction_rules")
            # UNKNOWN on one or both sides
            if sa == "UNKNOWN" and sb == "UNKNOWN":
                return make("REDACTED_OR_MISSING", "REDACTED", "UNKNOWN_IN_BOTH", 0.8,
                            f"{label} recorded as unknown in every document",
                            f"Both {a.label} and {b.label} record the {label.lower()} as unknown.",
                            "Search for earlier source records (hospital, police, municipal registry) that predate the agency file.",
                            f"Are there any earlier records that state the {label.lower()}?", "redaction_rules")
            unk_doc, known_doc = (a, b) if sa == "UNKNOWN" else (b, a)
            unk_val, known_val = (va, vb) if sa == "UNKNOWN" else (vb, va)
            erased_later = unk_doc is b
            foundling_story = unk_doc.origin_state == "ABANDONED_FOUNDLING" or bool(ABANDON_RE.search(unk_val))
            if key in ("PARENT_NAME:mother", "PARENT_NAME:father", "LOCATION") and erased_later and foundling_story:
                who = label.lower()
                return make("MATERIAL_CONTRADICTION", "HIGH", "PARENT_BECAME_UNKNOWN" if key != "LOCATION" else "BIRTHPLACE_BECAME_UNKNOWN", 0.88,
                            f"{label} erased: known → {_q(unk_val)}",
                            f"{known_doc.label} names the {who} as {_q(known_val)}. The later {unk_doc.label} records "
                            f"{_q(unk_val)} and describes the child as a foundling. Knowledge of a {who} cannot legitimately "
                            f"disappear between documents; this erasure is a core step of the 'origin-status transition' pattern "
                            f"documented by the 2025 Truth and Reconciliation Commission.",
                            f"Request the original relinquishment / consent record signed by the {who} and any 기아발견신고 "
                            f"(foundling report) from {NCRC}; ask whether an orphan family register (고아호적) was created.",
                            f"{known_doc.title} names the {who} as {known_val}. On what basis did {unk_doc.title} record the {who} as '{unk_val}'?",
                            "provenance_rules")
            return make("REDACTED_OR_MISSING", "REDACTED", "VALUE_UNKNOWN", 0.75,
                        f"{label} marked unknown in {unk_doc.title}",
                        f"{known_doc.label} records the {label.lower()} as {_q(known_val)}, but {unk_doc.label} records {_q(unk_val)}.",
                        f"Ask the agency to reconcile the two records and explain the source of each value.",
                        f"Why is the {label.lower()} recorded as '{unk_val}' in {unk_doc.title} when {known_doc.title} states {known_val}?",
                        "redaction_rules")

        assert ea is not None and eb is not None
        # -------------------------------------------------- date of birth
        if key == "DOB":
            da, db = parse_date(va, prefer_us=a.lang != "ko"), parse_date(vb, prefer_us=b.lang != "ko")
            if da is None or db is None:
                return make("CLERICAL_ERROR", "LOW", "UNPARSEABLE_DATE", 0.4, "Date of birth could not be compared",
                            f"One of the birth dates ({_q(va)} / {_q(vb)}) could not be parsed.",
                            "Check the original documents by eye.", "Please confirm the exact date of birth on record.", "date_rules")
            diff = (db.value - da.value).days
            ad = abs(diff)
            est = " One record marks the date as estimated." if (da.estimated or db.estimated) else ""
            transposed = da.value.year == db.value.year and da.value.month == db.value.day and da.value.day == db.value.month and ad > 0
            if ad == 0:
                return make("CONSISTENT", "INFO", "DATE_FORMAT_VARIANT", 0.96, "Date of birth matches",
                            f"{_q(va)} and {_q(vb)} are the same date ({da.iso()}).", "No action needed.", "", "date_rules")
            if transposed:
                return make("CLERICAL_ERROR", "MEDIUM", "TRANSPOSED_MONTH_DAY", 0.9, "Month and day transposed",
                            f"{a.label} gives {_q(va)} ({da.iso()}) and {b.label} gives {_q(vb)} ({db.iso()}). The month and day "
                            f"are swapped — a common error when converting Korean year-month-day dates into US month/day/year format.{est}",
                            "Low risk, but correct the date in your records and confirm which ordering the original registry uses.",
                            f"Can you confirm whether the date of birth is {da.iso()} or {db.iso()}?", "date_rules")
            if ad <= 14:
                return make("CLERICAL_ERROR", "MEDIUM", "DOB_DRIFT_MINOR", 0.85, f"Date of birth drifts by {ad} days",
                            f"{_q(va)} vs. {_q(vb)}: a {ad}-day difference, typical of transcription error.{est}",
                            "Low risk. Confirm against the earliest Korean record (hospital or registry).",
                            f"Which source document was used for the date of birth in {b.title}?", "date_rules")
            if ad <= 30:
                return make("CLERICAL_ERROR", "HIGH", "DOB_DRIFT_AMBIGUOUS", 0.6, f"Date of birth differs by {ad} days",
                            f"{_q(va)} vs. {_q(vb)} differ by {ad} days — too large for a simple typo, too small to be conclusive.{est}",
                            "Request the earliest birth record (hospital record, 출생신고) to establish the true date.",
                            f"Why was the date of birth changed by {ad} days between {a.title} and {b.title}?", "date_rules")
            dob_shift_pairs[(a.doc_id, b.doc_id)] = ad
            span = f"{ad // 365} year(s) and {(ad % 365) // 30} month(s)" if ad >= 365 else f"{ad // 30} month(s) ({ad} days)"
            return make("MATERIAL_CONTRADICTION", "HIGH", "DOB_SHIFT", min(0.97, 0.78 + ad / 3650),
                        f"Date of birth shifted by {span}",
                        f"{a.label} records the date of birth as {_q(va)} ({da.iso()}); {b.label} records {_q(vb)} ({db.iso()}). "
                        f"A shift of {span} is larger than this prototype's clerical-error threshold and resembles documentary "
                        f"discrepancies discussed by the TRC. The software cannot determine the reason for the change.{est}",
                        f"Request the original birth registration and hospital record from {NCRC}; do not rely on the later date "
                        f"for birth-family searches or DNA-match age filters.",
                        f"Why does {b.title} give a date of birth {ad} days {'later' if diff > 0 else 'earlier'} than {a.title}? "
                        f"Which document was the source?", "date_rules")

        # -------------------------------------------------- names
        if key in ("CHILD_NAME", "PARENT_NAME:mother", "PARENT_NAME:father"):
            cmp = compare_names(va, vb)
            same_script = contains_hangul(va) == contains_hangul(vb)
            who = label.lower()
            if cmp.keys_identical or (cmp.classification == "MATCH_OR_ROMANIZATION_VARIANT" and not same_script):
                return make("CONSISTENT", "INFO", "ROMANIZATION_VARIANT", max(0.8, cmp.score), f"{label} matches",
                            cmp.explanation, "No action needed.", "", "phonetic_matcher", cmp)
            if cmp.classification in ("MATCH_OR_ROMANIZATION_VARIANT", "PARTIAL_MISMATCH"):
                return make("CLERICAL_ERROR", "MEDIUM", "NAME_SPELLING_ERROR", 0.75 if cmp.classification.startswith("MATCH") else 0.6,
                            f"{label} spelled inconsistently",
                            f"{_q(va)} vs. {_q(vb)} (phonetic score {cmp.score:.2f}). {cmp.explanation}",
                            "Low-to-moderate risk. Use the Hangul spelling from the earliest record when searching.",
                            f"Which spelling of the {who} appears on the original Korean documents?", "phonetic_matcher", cmp)
            shifted = dob_shift_pairs.get((a.doc_id, b.doc_id))
            if key == "CHILD_NAME" and shifted:
                return make("MATERIAL_CONTRADICTION", "CRITICAL", "IDENTITY_CONFLICT", 0.94,
                            "Combined name and birth-date conflict",
                            f"{a.label} identifies the child as {_q(va)}; {b.label} names a different child, {_q(vb)} "
                            f"(phonetic score {cmp.score:.2f} — not a romanization variant), AND the date of birth shifts by "
                            f"{shifted} days. A different name combined with a different birth date is the combined identity-conflict "
                            f"pattern documented by the TRC, where a child was sent abroad under another child's paperwork.",
                            f"Treat this as a priority case: request both children's complete files from {NCRC}, and consider "
                            f"DNA-based family search rather than relying on the paperwork identity.",
                            f"Is there a second child file under the name {vb}? Why does {b.title} carry the name {vb} and a different "
                            f"date of birth for case {_v(a.facts.get('AGENCY_ID'), '(case no.)')}?", "phonetic_matcher+date_rules", cmp)
            return make("MATERIAL_CONTRADICTION", "HIGH", "NAME_CONFLICT", min(0.95, 1.0 - cmp.score * 0.5),
                        f"{label} conflict",
                        f"{_q(va)} and {_q(vb)} are different names (phonetic score {cmp.score:.2f}). {cmp.explanation}",
                        f"Request the source records that establish the {who}; check whether names were changed or substituted.",
                        f"Why do {a.title} and {b.title} record different names for the {who}?", "phonetic_matcher", cmp)

        # -------------------------------------------------- location
        if key == "LOCATION":
            la, lb = normalize_location(va), normalize_location(vb)
            found_note = ""
            for d, l in ((a, la), (b, lb)):
                if l.unknown_marker or l.found_context:
                    found_note = (f" {d.title} lists the birthplace as unknown and substitutes the place the child was "
                                  f"allegedly found ({l.city or l.raw}).")
            if la.city and lb.city and la.city != lb.city:
                return make("MATERIAL_CONTRADICTION", "HIGH", "LOCATION_CONFLICT", 0.88,
                            f"Birthplace changed: {la.city} → {lb.city}",
                            f"{a.label} records the birthplace as {_q(va)} ({la.display}); {b.label} records {_q(vb)} "
                            f"({lb.display}).{found_note} Relocating a child's origin to another city breaks the trail to the "
                            f"birth family and appears in the TRC's location-conflict findings.",
                            f"Request police, hospital and municipal records from BOTH {la.city} and {lb.city} for the relevant dates.",
                            f"Why does {b.title} place the child in {lb.city} when {a.title} records {la.city}? "
                            f"Is there a foundling report or police record from {lb.city}?", "location_rules")
            pa, pb = la.province or la.city, lb.province or lb.city
            if la.city and lb.city and la.city == lb.city or (pa and pb and pa == pb):
                return make("CONSISTENT", "INFO", "LOCATION_VARIANT", 0.9, "Place of birth matches",
                            f"{_q(va)} and {_q(vb)} refer to the same place ({la.display}).", "No action needed.", "", "location_rules")
            if pa and pb and pa != pb:
                return make("MATERIAL_CONTRADICTION", "HIGH", "LOCATION_CONFLICT", 0.75, f"Birthplace region changed: {pa} → {pb}",
                            f"{_q(va)} vs. {_q(vb)} point to different regions.",
                            "Request birth and foundling records from both regions.",
                            f"Why do {a.title} and {b.title} give birthplaces in different regions?", "location_rules")
            cat = pred.label if pred.mode == "custom_weights" else "CLERICAL_ERROR"
            sev = {"CONSISTENT": "INFO", "CLERICAL_ERROR": "LOW", "MATERIAL_CONTRADICTION": "HIGH", "REDACTED_OR_MISSING": "REDACTED"}[cat]
            return make(cat, sev, "LOCATION_UNRESOLVED", 0.45, "Place of birth could not be normalized",
                        f"{_q(va)} vs. {_q(vb)} could not be mapped to the city table; the cross-lingual model assessed the pair as {cat}.",
                        "Verify both place names manually.", "Please confirm the place of birth on the original record.",
                        "xlmr_discrepancy_clf" if pred.mode == "custom_weights" else "location_rules")

        # -------------------------------------------------- origin story
        if key == "ORIGIN_STATUS":
            oa, ob = classify_origin(va), classify_origin(vb)
            if oa == "KNOWN_FAMILY" and ob == "ABANDONED_FOUNDLING":
                return make("MATERIAL_CONTRADICTION", "CRITICAL", "ORIGIN_STATUS_TRANSITION", 0.95,
                            "Origin status changed: known family → abandoned foundling",
                            f"{a.label} states: {_q(va)}. The later {b.label} states instead: {_q(vb)}. A child relinquished by "
                            f"an identified parent was re-documented as an abandoned foundling with no known family. The 2025 "
                            f"Truth and Reconciliation Commission identified exactly this transition ('origin-status transition') as the "
                            f"mechanism used to make children legally available for overseas adoption without parental consent.",
                            f"Request from {NCRC}: (1) the complete original intake file, (2) the relinquishment/consent document, "
                            f"(3) any police foundling report and orphan family register (고아호적). Share this dossier with legal "
                            f"counsel and the TRC follow-up desk.",
                            f"{a.title} records that the child came into care from an identified family ({va}). Why does {b.title} "
                            f"describe the child as an abandoned foundling, and who authorised that change?", "provenance_rules")
            if oa == "ABANDONED_FOUNDLING" and ob == "KNOWN_FAMILY":
                return make("MATERIAL_CONTRADICTION", "HIGH", "ORIGIN_CONFLICT", 0.8, "Origin story contradicts earlier foundling record",
                            f"{a.label} describes a foundling ({_q(va)}) but {b.label} names a family ({_q(vb)}).",
                            "Request all records explaining how the family information was obtained.",
                            f"How was the family information in {b.title} obtained after {a.title} recorded the child as a foundling?",
                            "provenance_rules")
            if oa == ob and oa in ("KNOWN_FAMILY", "ABANDONED_FOUNDLING"):
                if pred.mode == "custom_weights" and pred.label == "MATERIAL_CONTRADICTION" and pred.confidence >= 0.7:
                    return make("MATERIAL_CONTRADICTION", "HIGH", "ML_NARRATIVE_CONFLICT", pred.confidence,
                                "Origin narratives conflict in detail",
                                f"Both documents use the same origin category, but the cross-lingual model flags the accounts "
                                f"({_q(va)} vs. {_q(vb)}) as contradictory ({pred.confidence:.0%}).",
                                "Have a bilingual reviewer compare the two narratives line by line.",
                                f"Can you explain the differences between the origin accounts in {a.title} and {b.title}?",
                                "xlmr_discrepancy_clf")
                return make("CONSISTENT", "INFO", "ORIGIN_CONSISTENT", 0.8, "Origin story consistent",
                            f"Both documents describe the same origin ({oa.replace('_', ' ').lower()}).", "No action needed.", "",
                            "provenance_rules")
            return make("REDACTED_OR_MISSING", "REDACTED", "ORIGIN_WITHHELD", 0.75, "Origin story withheld",
                        f"{a.label}: {_q(va)} — {b.label}: {_q(vb)}. At least one account does not state how the child came into care.",
                        f"Request the full intake narrative from {NCRC}.",
                        "How did the child come into the agency's care, and who brought the child?", "provenance_rules")

        # -------------------------------------------------- agency case number
        if key == "AGENCY_ID":
            na, nb = normalize_agency_id(va), normalize_agency_id(vb)
            if na == nb:
                return make("CONSISTENT", "INFO", "CASE_NUMBER_MATCH", 0.97, "Agency case number matches",
                            f"Both documents carry case number {_q(va)}, linking them to the same agency file.",
                            "No action needed.", "", "agency_rules")
            dist = Levenshtein.distance(na, nb)
            if dist <= 2:
                return make("CLERICAL_ERROR", "MEDIUM", "CASE_NUMBER_TYPO", 0.8, "Case number differs slightly",
                            f"{_q(va)} vs. {_q(vb)} differ by {dist} character(s).", "Confirm the correct case number with the agency.",
                            f"Which case number is correct: {va} or {vb}?", "agency_rules")
            return make("MATERIAL_CONTRADICTION", "HIGH", "CASE_NUMBER_MISMATCH", 0.82, "Different agency case numbers",
                        f"{a.label} is filed under {_q(va)} and {b.label} under {_q(vb)}. Two different case files for one "
                        f"child can indicate a file swap.",
                        f"Request BOTH case files ({va} and {vb}) from {NCRC}.",
                        f"Why is this child associated with two different case numbers ({va}, {vb})?", "agency_rules")
        return None

    # ------------------------------------------------------------------ report
    def _assemble(self, case_id: str, case_title: Optional[str], ordered: List[DocState], graph: nx.DiGraph,
                  findings: List[Finding], narrative: Dict[Tuple[str, str], DiscrepancyPrediction], ocr_mode: str,
                  privacy: PrivacyAttestation, latency: Dict[str, float], t_start: float) -> ReconcileReport:
        issues = [f for f in findings if f.category != "CONSISTENT"]
        matches = [f for f in findings if f.category == "CONSISTENT"]
        issues.sort(key=lambda f: (-SEVERITY_RANK[f.severity], not f.consecutive, f.a.index, f.b.index, FACT_KEYS.index(f.key) if f.key in FACT_KEYS else 99))
        matches.sort(key=lambda f: (f.a.index, f.b.index, FACT_KEYS.index(f.key) if f.key in FACT_KEYS else 99))

        def to_disc(f: Finding, ident: str) -> Discrepancy:
            fld = "PARENT_NAME" if f.key.startswith("PARENT_NAME") else f.key
            return Discrepancy(
                id=ident, field=fld, fact_key=fact_key_of(f.key), category=f.category, severity=f.severity, confidence=max(0.0, min(1.0, f.confidence)),
                ml_probabilities={k: round(float(f.ml.probabilities.get(k, 0.0)), 4) for k in LABELS} if f.ml else None,
                phonetic_score=round(f.phonetic.score, 4) if f.phonetic else None,
                phonetic_class=f.phonetic.classification if f.phonetic else None,  # type: ignore[arg-type]
                pattern=f.pattern, title=f.title, explanation=f.explanation, recommended_action=f.action,
                follow_up_question=f.question,
                source_a=SourceRef(doc_id=f.a.doc_id, doc_title=f.a.title, value=_v(f.ea), bbox=f.ea.bbox if f.ea else None,
                                   entity_id=f.ea.id if f.ea else None),
                source_b=SourceRef(doc_id=f.b.doc_id, doc_title=f.b.title, value=_v(f.eb), bbox=f.eb.bbox if f.eb else None,
                                   entity_id=f.eb.id if f.eb else None),
                is_consecutive=f.consecutive, detector=f.detector)

        discrepancies = [to_disc(f, f"D-{i + 1:03d}") for i, f in enumerate(issues)]
        verified = [to_disc(f, f"V-{i + 1:03d}") for i, f in enumerate(matches)]

        # ---- timeline
        nodes: List[TimelineNode] = []
        for order, s in enumerate(ordered):
            facts: Dict[str, str] = {}
            for key in FACT_KEYS:
                st, e = get_fact(s, key)
                if e is not None:
                    facts[fact_key_of(key)] = "[REDACTED]" if st == "REDACTED" else e.value
            nodes.append(TimelineNode(doc_id=s.doc_id, title=s.title, doc_type=s.src.doc_type, doc_date=s.src.doc_date,
                                      order=order, origin_state=s.origin_state, facts=facts))
        edges: List[TimelineEdge] = []
        for u, v, data in graph.edges(data=True):
            muts = [FieldMutation(field=d.field, fact_key=d.fact_key, from_value=d.source_a.value, to_value=d.source_b.value, discrepancy_id=d.id,
                                  severity=d.severity, category=d.category)
                    for d in discrepancies if d.source_a.doc_id == u and d.source_b.doc_id == v]
            pred = narrative.get((u, v))
            edges.append(TimelineEdge(source_doc_id=u, target_doc_id=v, edge_type=data["edge_type"], days_elapsed=data["days"],
                                      mutations=muts,
                                      narrative_assessment={k: round(float(pred.probabilities.get(k, 0.0)), 4) for k in LABELS} if pred else None,
                                      narrative_label=pred.label if pred else None))  # type: ignore[arg-type]
        edges.sort(key=lambda e: (0 if e.edge_type == "PROVENANCE" else 1, [n.doc_id for n in nodes].index(e.source_doc_id)))
        transitions: List[str] = []
        for i in range(len(ordered) - 1):
            a, b = ordered[i], ordered[i + 1]
            if a.origin_state != b.origin_state and "NOT_STATED" not in (a.origin_state, b.origin_state):
                tag = " ⚠ ORIGIN STATUS CHANGED" if (a.origin_state, b.origin_state) == ("KNOWN_FAMILY", "ABANDONED_FOUNDLING") else ""
                transitions.append(f"{a.label}: {a.origin_state} → {b.label}: {b.origin_state}{tag}")

        # ---- risk
        score = min(100, sum(SEVERITY_POINTS[d.severity] for d in discrepancies))
        sevs = {d.severity for d in discrepancies}
        n_red = sum(1 for d in discrepancies if d.severity == "REDACTED")
        if "CRITICAL" in sevs:
            level = "CRITICAL"
        elif "HIGH" in sevs:
            level = "HIGH"
        elif "MEDIUM" in sevs or n_red >= 2:
            level = "MODERATE"
        else:
            level = "LOW"
        score = max(score, {"CRITICAL": 80, "HIGH": 55, "MODERATE": 25, "LOW": 0}[level])

        summary = self._summary(ordered, discrepancies, verified, level, transitions)
        ner_mode = self.ner.mode
        clf_mode = self.classifier.mode
        modes = {ner_mode, clf_mode}
        model_mode = "custom_weights" if modes == {"custom_weights"} else ("fallback" if modes == {"fallback"} else "mixed")
        latency["total_ms"] = round((time.perf_counter() - t_start) * 1000, 2)
        status = ModelStatus(
            model_mode=model_mode, ocr_mode=ocr_mode, ner_mode=ner_mode, discrepancy_mode=clf_mode,  # type: ignore[arg-type]
            ner_model_path=str(self.ner.model_dir) if ner_mode == "custom_weights" else None,
            discrepancy_model_path=str(self.classifier.model_dir) if clf_mode == "custom_weights" else None,
            device=self.classifier.device if clf_mode == "custom_weights" else self.ner.device,
            processing_ms=latency["total_ms"], layer_latency_ms=latency)

        documents = []
        by_id = {s.doc_id: s for s in ordered}
        for d in sorted(ordered, key=lambda s: s.index):
            documents.append(ProcessedDocument(
                doc_id=d.doc_id, title=d.title, doc_type=d.src.doc_type, doc_date=d.src.doc_date,
                language=d.lang if d.lang in ("ko", "en") else "mixed", page_width=d.src.page_width,  # type: ignore[arg-type]
                page_height=d.src.page_height, image_url=d.src.image_url, ocr_blocks=d.src.ocr_blocks,
                entities=by_id[d.doc_id].entities,
                redaction_boxes=[b.bbox for b in d.src.ocr_blocks if b.block_type == "REDACTED_REGION"]
                + [e.bbox for e in d.entities if e.label == "REDACTED" and e.bbox is not None
                   and e.source != "redaction_detector"],
                full_text="\n".join(b.text for b in d.src.ocr_blocks if b.block_type == "TEXT")))

        return ReconcileReport(
            case_id=case_id, case_title=case_title, generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            overall_risk_level=level, risk_score=int(score), executive_summary=summary,  # type: ignore[arg-type]
            model_status=status, timeline=Timeline(nodes=nodes, edges=edges, state_transitions=transitions),
            documents=documents, discrepancies=discrepancies, verified_matches=verified, privacy_attestation=privacy)

    @staticmethod
    def _summary(ordered: List[DocState], discs: List[Discrepancy], verified: List[Discrepancy], level: str,
                 transitions: List[str]) -> str:
        dates = [s.date for s in ordered if s.date]
        span = f" spanning {min(dates).isoformat()} to {max(dates).isoformat()}" if len(dates) >= 2 else ""
        counts = {s: sum(1 for d in discs if d.severity == s) for s in ("CRITICAL", "HIGH", "MEDIUM", "REDACTED", "LOW")}
        parts = [
            f"RecordDiff compared {len(ordered)} documents{span} and assigned {level} review priority. "
            "This is a heuristic triage result, not a determination of truth, fraud, or responsibility."
        ]
        if discs:
            bits = [f"{n} {s.lower()}" for s, n in counts.items() if n]
            parts.append(f"It found {len(discs)} discrepanc{'y' if len(discs) == 1 else 'ies'} ({', '.join(bits)}).")
            top = discs[0]
            parts.append(f"The highest-priority difference is “{top.title}” between {top.source_a.doc_title} and {top.source_b.doc_title}.")
        else:
            parts.append("No discrepancies were found between the documents.")
        if any("ORIGIN STATUS CHANGED" in t for t in transitions):
            parts.append(
                "The provenance chain records a change from known-family information to an "
                "abandoned-foundling description. The documents and their sources require human review; "
                "the software does not determine why the change occurred."
            )
        if verified:
            n = len(verified)
            parts.append(f"{n} field comparison{'s were' if n != 1 else ' was'} verified as consistent "
                         f"(including benign romanization and date-format variants).")
        return " ".join(parts)

