"""
Layer 4A — Cross-lingual 4-class discrepancy classifier.

Primary path : fine-tuned ``xlm-roberta-base`` sequence-pair classifier (models/xlmr_discrepancy_clf)
               trained on Korean ↔ English claim pairs, returning calibrated softmax probabilities:
               CONSISTENT / CLERICAL_ERROR / MATERIAL_CONTRADICTION / REDACTED_OR_MISSING.
Fallback path: deterministic *semantic* rules built on the same normalizers the reconciler uses
               (date arithmetic, phonetic name matching, bilingual city table, origin-state
               transitions, redaction markers). Produces pseudo-probabilities so the UI contract
               is identical in both modes.
"""
from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from rapidfuzz.distance import Levenshtein

from backend.app.core.normalizers import (
    ABANDON_RE,
    classify_origin,
    match_key_value,
    normalize_agency_id,
    normalize_location,
    parse_date,
    value_status,
)
from backend.app.core.phonetic_matcher import compare_names, contains_hangul

log = logging.getLogger("recorddiff.discrepancy")

LABELS = ["CONSISTENT", "CLERICAL_ERROR", "MATERIAL_CONTRADICTION", "REDACTED_OR_MISSING"]
_SEVERITY_ORDER = {"MATERIAL_CONTRADICTION": 3, "REDACTED_OR_MISSING": 2, "CLERICAL_ERROR": 1, "CONSISTENT": 0}


@dataclass
class DiscrepancyPrediction:
    label: str
    confidence: float
    probabilities: Dict[str, float]
    mode: str                       # custom_weights | fallback
    rationale: str = ""
    extras: Dict[str, float] = field(default_factory=dict)


def pseudo_probabilities(label: str, confidence: float) -> Dict[str, float]:
    """Spread the residual mass so that neighbouring classes get more than distant ones."""
    confidence = max(0.25, min(0.99, confidence))
    neighbours = {
        "CONSISTENT": {"CLERICAL_ERROR": 0.6, "MATERIAL_CONTRADICTION": 0.15, "REDACTED_OR_MISSING": 0.25},
        "CLERICAL_ERROR": {"CONSISTENT": 0.45, "MATERIAL_CONTRADICTION": 0.4, "REDACTED_OR_MISSING": 0.15},
        "MATERIAL_CONTRADICTION": {"CONSISTENT": 0.1, "CLERICAL_ERROR": 0.6, "REDACTED_OR_MISSING": 0.3},
        "REDACTED_OR_MISSING": {"CONSISTENT": 0.15, "CLERICAL_ERROR": 0.15, "MATERIAL_CONTRADICTION": 0.7},
    }[label]
    rest = 1.0 - confidence
    probs = {label: round(confidence, 4)}
    for k, w in neighbours.items():
        probs[k] = round(rest * w, 4)
    return {k: probs[k] for k in LABELS}


# ---------------------------------------------------------------------------------------------
# Deterministic semantic fallback
# ---------------------------------------------------------------------------------------------
def _split_claims(text: str) -> List[str]:
    parts = re.split(r"\s+/\s+|;\s+(?=[A-Z가-힣][^:]{0,30}:)", text)
    return [p.strip() for p in parts if p.strip()]


def _parse_claim(text: str) -> Tuple[Optional[str], Optional[str], str]:
    kv = match_key_value(text)
    if kv:
        return kv[0], kv[1], kv[2]
    m = re.match(r"^\s*([^:：]{1,40})[:：]\s*$", text)
    if m:
        kv2 = match_key_value(m.group(1) + ": -")
        if kv2:
            return kv2[0], kv2[1], ""
    return None, None, text


def compare_values(field_name: Optional[str], a: str, b: str, lang_a_ko: bool = False, lang_b_ko: bool = False) -> Tuple[str, float, str]:
    """Rule decision for a single field. Returns (label, confidence, rationale)."""
    sa, sb = value_status(a), value_status(b)
    if sa != "PRESENT" or sb != "PRESENT":
        other = b if sa != "PRESENT" else a
        missing = a if sa != "PRESENT" else b
        if field_name in ("PARENT_NAME", "LOCATION", "ORIGIN_STATUS") and ABANDON_RE.search(missing or "") and sa != sb:
            return "MATERIAL_CONTRADICTION", 0.82, "Known fact replaced by an abandonment / foundling statement."
        if sa == sb == "PRESENT":
            pass
        elif sa != "PRESENT" and sb != "PRESENT":
            return "REDACTED_OR_MISSING", 0.9, "Field redacted or missing on both documents."
        else:
            return "REDACTED_OR_MISSING", 0.9, f"Field present on one document ('{other}') but '{missing or 'blank'}' on the other."

    if field_name == "DOB":
        da, db = parse_date(a, prefer_us=not lang_a_ko), parse_date(b, prefer_us=not lang_b_ko)
        if not da or not db:
            return "CLERICAL_ERROR", 0.45, "Could not parse one of the dates."
        diff = abs((da.value - db.value).days)
        transposed = (da.value.year == db.value.year and da.value.month == db.value.day and da.value.day == db.value.month)
        if diff == 0:
            return "CONSISTENT", 0.95, "Same calendar date in different formats."
        if transposed:
            return "CLERICAL_ERROR", 0.88, "Month and day are transposed."
        if diff <= 14:
            return "CLERICAL_ERROR", 0.85, f"Dates differ by {diff} days."
        if diff <= 30:
            return "CLERICAL_ERROR", 0.6, f"Dates differ by {diff} days (ambiguous)."
        return "MATERIAL_CONTRADICTION", min(0.97, 0.75 + diff / 3650), f"Dates differ by {diff} days."
    if field_name in ("CHILD_NAME", "PARENT_NAME"):
        cmp = compare_names(a, b)
        same_script = contains_hangul(a) == contains_hangul(b)
        if cmp.keys_identical or (cmp.classification == "MATCH_OR_ROMANIZATION_VARIANT" and not same_script):
            return "CONSISTENT", max(0.7, cmp.score), cmp.explanation
        if cmp.classification == "MATCH_OR_ROMANIZATION_VARIANT":
            return "CLERICAL_ERROR", 0.7, cmp.explanation
        if cmp.classification == "PARTIAL_MISMATCH":
            return "CLERICAL_ERROR", 0.6, cmp.explanation
        return "MATERIAL_CONTRADICTION", min(0.95, 1.0 - cmp.score), cmp.explanation
    if field_name == "LOCATION":
        la, lb = normalize_location(a), normalize_location(b)
        if la.city and lb.city:
            if la.city == lb.city:
                return "CONSISTENT", 0.9, f"Both refer to {la.city}."
            return "MATERIAL_CONTRADICTION", 0.85, f"{la.city} vs. {lb.city}."
        if (la.province or la.city) and (lb.province or lb.city):
            pa = la.province or la.city
            pb = lb.province or lb.city
            if pa == pb or la.city is None and la.province == lb.province or lb.city is None and lb.province == la.province:
                return "CONSISTENT", 0.7, "Same province; one record is less specific."
            return "MATERIAL_CONTRADICTION", 0.75, f"{pa} vs. {pb}."
        return "CLERICAL_ERROR", 0.4, "Location could not be normalized."
    if field_name == "ORIGIN_STATUS":
        oa, ob = classify_origin(a), classify_origin(b)
        if {oa, ob} == {"KNOWN_FAMILY", "ABANDONED_FOUNDLING"}:
            return "MATERIAL_CONTRADICTION", 0.93, "Known-family relinquishment vs. abandoned-foundling narrative."
        if oa == ob:
            return "CONSISTENT", 0.75, "Same origin narrative category."
        if "REDACTED" in (oa, ob) or "UNKNOWN" in (oa, ob):
            return "REDACTED_OR_MISSING", 0.7, "Origin narrative withheld on one document."
        return "CLERICAL_ERROR", 0.4, "Origin narratives differ in detail."
    if field_name == "AGENCY_ID":
        na, nb = normalize_agency_id(a), normalize_agency_id(b)
        if na == nb:
            return "CONSISTENT", 0.95, "Same case number."
        dist = Levenshtein.distance(na, nb)
        if dist <= 2:
            return "CLERICAL_ERROR", 0.8, f"Case numbers differ by {dist} character(s)."
        return "MATERIAL_CONTRADICTION", 0.75, "Different case numbers for the same child."
    return "CONSISTENT", 0.35, "No structured field recognised; no conflict detected."


def semantic_fallback(text_a: str, text_b: str, field_hint: Optional[str] = None) -> DiscrepancyPrediction:
    claims_a = [_parse_claim(c) for c in _split_claims(text_a)]
    claims_b = [_parse_claim(c) for c in _split_claims(text_b)]
    decisions: List[Tuple[str, float, str]] = []
    used_b = set()
    for fa, ra, va in claims_a:
        for j, (fb, rb, vb) in enumerate(claims_b):
            if j in used_b:
                continue
            same_field = fa is not None and fa == fb and (fa != "PARENT_NAME" or ra == rb or "parents" in (ra, rb))
            if same_field or (fa is None and fb is None and field_hint):
                used_b.add(j)
                decisions.append(compare_values(fa or field_hint, va, vb, contains_hangul(va), contains_hangul(vb)))
                break
    if not decisions:
        decisions.append(compare_values(field_hint, text_a, text_b, contains_hangul(text_a), contains_hangul(text_b)))
    label, conf, why = max(decisions, key=lambda d: (_SEVERITY_ORDER[d[0]], d[1]))
    return DiscrepancyPrediction(label, round(conf, 4), pseudo_probabilities(label, conf), "fallback", why)


# ---------------------------------------------------------------------------------------------
# Fine-tuned model
# ---------------------------------------------------------------------------------------------
class _PairModel:
    def __init__(self, model_dir: Path) -> None:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(str(model_dir), local_files_only=True)
        if torch.cuda.is_available():
            self.device = "cuda"
        elif getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
            self.device = "mps"
        else:
            self.device = "cpu"
        self.model.to(self.device).eval()
        self.labels = [self.model.config.id2label[i] for i in range(self.model.config.num_labels)]

    def predict(self, pairs: Sequence[Tuple[str, str]]) -> List[Dict[str, float]]:
        torch = self.torch
        enc = self.tokenizer([p[0] for p in pairs], [p[1] for p in pairs], truncation=True, max_length=256,
                             padding=True, return_tensors="pt")
        with torch.no_grad():
            probs = self.model(**{k: v.to(self.device) for k, v in enc.items()}).logits.softmax(-1).cpu().tolist()
        return [{lab: round(float(p), 4) for lab, p in zip(self.labels, row)} for row in probs]


class DiscrepancyClassifier:
    def __init__(self, model_dir: Path) -> None:
        self.model_dir = Path(model_dir)
        self._model: Optional[_PairModel] = None
        self._attempted = False
        self._lock = threading.Lock()
        self.load_error: Optional[str] = None

    def _try_load(self) -> None:
        with self._lock:
            if self._attempted:
                return
            self._attempted = True
            if not (self.model_dir / "config.json").exists():
                self.load_error = f"weights not found at {self.model_dir}"
                log.warning("Discrepancy model: %s — using semantic fallback", self.load_error)
                return
            try:
                self._model = _PairModel(self.model_dir)
                log.info("Discrepancy model: loaded custom weights on %s", self._model.device)
            except Exception as exc:
                self.load_error = str(exc)
                log.warning("Discrepancy model failed to load (%s) — using semantic fallback", exc)

    @property
    def mode(self) -> str:
        self._try_load()
        return "custom_weights" if self._model is not None else "fallback"

    @property
    def device(self) -> str:
        self._try_load()
        return self._model.device if self._model is not None else "cpu"

    def predict(self, text_a: str, text_b: str, field_hint: Optional[str] = None) -> DiscrepancyPrediction:
        return self.predict_batch([(text_a, text_b)], [field_hint])[0]

    def predict_batch(self, pairs: Sequence[Tuple[str, str]], field_hints: Optional[Sequence[Optional[str]]] = None) -> List[DiscrepancyPrediction]:
        self._try_load()
        hints = list(field_hints) if field_hints is not None else [None] * len(pairs)
        if not pairs:
            return []
        if self._model is not None:
            try:
                out = []
                for probs, (a, b), hint in zip(self._model.predict(pairs), pairs, hints):
                    label = max(probs, key=probs.get)
                    rule = semantic_fallback(a, b, hint)
                    out.append(DiscrepancyPrediction(label, probs[label], {k: probs.get(k, 0.0) for k in LABELS},
                                                     "custom_weights", rule.rationale,
                                                     {"rule_label_index": float(LABELS.index(rule.label))}))
                return out
            except Exception as exc:  # pragma: no cover - defensive
                log.exception("Discrepancy model inference failed, falling back: %s", exc)
        return [semantic_fallback(a, b, h) for (a, b), h in zip(pairs, hints)]

