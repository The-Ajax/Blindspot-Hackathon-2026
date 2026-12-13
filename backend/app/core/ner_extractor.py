"""
Layer 2 — Bilingual adoption-record NER + spatial alignment to OCR blocks.

Primary path : fine-tuned ``xlm-roberta-base`` token classifier (models/xlmr_adoption_ner) run over
               the OCR words; predictions are decoded from BIO tags and mapped back to the exact
               OCR block (and an estimated sub-box) through character offsets.
Fallback path: high-precision bilingual key/value extractor (form labels such as 아동성명, 생년월일,
               Date of Birth, Birth Mother ...) + certificate sentence patterns + redaction-region
               attribution. Used when weights are missing, and to fill fields the model missed.

Every entity carries a normalized ``{x, y, w, h}`` box so the UI can highlight it on the scan.
"""
from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from rapidfuzz import fuzz

from backend.app.core.normalizers import (
    FIELD_KEYS,
    classify_origin,
    clean_value,
    detect_language,
    lookup_key,
    match_key_only,
    match_key_value,
    normalize_agency_id,
    normalize_location,
    parse_date,
    value_status,
)
from backend.app.core.phonetic_matcher import contains_hangul, romanize, split_hangul_name
from backend.app.schemas import BBox, Entity, OCRBlock

log = logging.getLogger("recorddiff.ner")

ENTITY_TYPES = ["CHILD_NAME", "DOB", "LOCATION", "PARENT_NAME", "ORIGIN_STATUS", "AGENCY_ID", "REDACTED"]

_INLINE_KEY_RE = re.compile(
    r"(?P<key>" + "|".join(re.escape(k) for k, _, _ in sorted(FIELD_KEYS, key=lambda x: -len(x[0])) if len(k) > 1)
    + r")\s*[:：]", re.IGNORECASE)


# ---------------------------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------------------------
def _char_weight(ch: str) -> float:
    if "가" <= ch <= "힣" or ch in "■█":
        return 1.0
    if ch.isspace():
        return 0.32
    if ch.isupper() or ch.isdigit():
        return 0.62
    return 0.52


def sub_bbox(block: OCRBlock, start: int, end: int) -> BBox:
    """Estimate the box of text[start:end] inside an OCR line using glyph-width weights."""
    text = block.text
    if not text or start <= 0 and end >= len(text):
        return block.bbox
    weights = [_char_weight(c) for c in text]
    total = sum(weights) or 1.0
    s = sum(weights[:max(0, start)]) / total
    e = sum(weights[:min(len(text), end)]) / total
    b = block.bbox
    x = b.x + b.w * s
    w = max(0.004, b.w * (e - s))
    return BBox(x=min(1.0, x), y=b.y, w=min(1.0 - min(1.0, x), w), h=b.h)


def union_bbox(boxes: Sequence[BBox]) -> BBox:
    x0 = min(b.x for b in boxes)
    y0 = min(b.y for b in boxes)
    x1 = max(b.x + b.w for b in boxes)
    y1 = max(b.y + b.h for b in boxes)
    return BBox(x=x0, y=y0, w=min(1.0, x1) - x0, h=min(1.0, y1) - y0)


def _same_row(a: BBox, b: BBox) -> bool:
    ca, cb = a.y + a.h / 2, b.y + b.h / 2
    return abs(ca - cb) <= max(a.h, b.h) * 0.6


def align_value_to_blocks(value: str, blocks: Sequence[OCRBlock]) -> Tuple[Optional[OCRBlock], Optional[BBox], float]:
    """Locate ``value`` on the page: exact substring first, then RapidFuzz partial alignment."""
    v = re.sub(r"\s+", " ", value).strip()
    if not v:
        return None, None, 0.0
    for b in blocks:
        if b.block_type != "TEXT":
            continue
        idx = b.text.find(v)
        if idx >= 0:
            return b, sub_bbox(b, idx, idx + len(v)), 1.0
    best: Tuple[Optional[OCRBlock], float] = (None, 0.0)
    for b in blocks:
        if b.block_type != "TEXT":
            continue
        score = fuzz.partial_ratio(v, b.text) / 100.0
        if score > best[1]:
            best = (b, score)
    if best[0] is not None and best[1] >= 0.8:
        b = best[0]
        al = fuzz.partial_ratio_alignment(v, b.text)
        if al is not None and al.dest_end > al.dest_start:
            return b, sub_bbox(b, al.dest_start, al.dest_end), best[1]
        return b, b.bbox, best[1]
    return None, None, 0.0


# ---------------------------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------------------------
def normalize_entity_value(label: str, field: str, value: str, lang: str) -> Optional[str]:
    if label == "REDACTED":
        return "REDACTED"
    status = value_status(value)
    if field == "DOB":
        d = parse_date(value, prefer_us=lang != "ko")
        return d.iso() if d else ("UNKNOWN" if status == "UNKNOWN" else None)
    if field == "LOCATION":
        loc = normalize_location(value)
        if loc.city or loc.province:
            return loc.display
        return "UNKNOWN" if status == "UNKNOWN" else None
    if field in ("CHILD_NAME", "PARENT_NAME"):
        if status != "PRESENT":
            return "UNKNOWN"
        if contains_hangul(value):
            sur, given = split_hangul_name(value)
            return f"{romanize(sur).title()} {romanize(given).title()}".strip()
        return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z\-\s,']", " ", value)).strip()
    if field == "ORIGIN_STATUS":
        return classify_origin(value)
    if field == "AGENCY_ID":
        return normalize_agency_id(value) or None
    return None


# ---------------------------------------------------------------------------------------------
# Fallback (regex / key-value) extractor
# ---------------------------------------------------------------------------------------------
@dataclass
class _Candidate:
    field: str
    role: Optional[str]
    value: str
    block: OCRBlock
    bbox: BBox
    confidence: float
    source: str
    is_redaction: bool


def _split_inline_pairs(text: str) -> List[Tuple[int, int]]:
    """Return [(segment_start, segment_end)] when one OCR line contains several 'Key: value' pairs."""
    starts = [m.start() for m in _INLINE_KEY_RE.finditer(text)]
    if len(starts) <= 1:
        return [(0, len(text))]
    if starts[0] != 0:
        starts = [0] + starts
    return [(s, starts[i + 1] if i + 1 < len(starts) else len(text)) for i, s in enumerate(starts)]


def _find_right_neighbor(block: OCRBlock, blocks: Sequence[OCRBlock]) -> Optional[OCRBlock]:
    right = [b for b in blocks if b is not block and _same_row(block.bbox, b.bbox) and b.bbox.x >= block.bbox.x + block.bbox.w * 0.6]
    if right:
        return min(right, key=lambda b: b.bbox.x)
    below = [b for b in blocks if b is not block and b.bbox.y > block.bbox.y + block.bbox.h * 0.5
             and b.bbox.y - (block.bbox.y + block.bbox.h) < block.bbox.h * 1.6
             and abs(b.bbox.x - block.bbox.x) < 0.08]
    if below:
        return min(below, key=lambda b: b.bbox.y)
    return None


def _continuation_lines(value_box: BBox, anchor: OCRBlock, blocks: Sequence[OCRBlock],
                        consumed: set) -> List[OCRBlock]:
    """Lines directly below a narrative value that are aligned with the value's left edge
    (wrapped origin stories in forms and reports)."""
    out: List[OCRBlock] = []
    prev = anchor.bbox
    below = sorted((b for b in blocks if b.bbox.y > anchor.bbox.y + anchor.bbox.h * 0.5), key=lambda b: (b.bbox.y, b.bbox.x))
    for b in below:
        if b.id in consumed or b is anchor:
            continue
        gap = b.bbox.y - (prev.y + prev.h)
        if gap > max(prev.h, b.bbox.h) * 0.9:
            break
        if abs(b.bbox.x - value_box.x) > 0.04 or match_key_value(b.text) or match_key_only(b.text):
            if _same_row(prev, b.bbox):
                continue
            break
        out.append(b)
        prev = b.bbox
    return out


CERT_PATTERNS = [
    ("CHILD_NAME", re.compile(r"certif(?:y|ies)\s+that\s+(?P<v>[A-Z][A-Za-z'\-]+(?:,?\s+[A-Z][A-Za-z'\-]+){1,3})\s*,?\s+(?:born|a\s+child|was)", re.IGNORECASE)),
    ("DOB", re.compile(r"\bborn\s+(?:on\s+)?(?P<v>(?:[A-Za-z]{3,9}\.?\s+\d{1,2},?\s+\d{4})|(?:\d{1,2}\s+[A-Za-z]{3,9}\.?\s+\d{4})|(?:\d{1,2}/\d{1,2}/\d{4})|(?:\d{4}-\d{2}-\d{2}))", re.IGNORECASE)),
    ("LOCATION", re.compile(r"\bborn\s+(?:on\s+)?[^;.]*?\d{4}\s*,?\s+(?:in|at)\s+(?P<v>[A-Z][A-Za-z\-]+(?:,\s*[A-Z][A-Za-z\-]+)?)")),
]


def extract_fallback(blocks: Sequence[OCRBlock], lang: str) -> List[_Candidate]:
    text_blocks = [b for b in blocks if b.block_type == "TEXT"]
    regions = [b for b in blocks if b.block_type == "REDACTED_REGION"]
    used_regions: set = set()
    out: List[_Candidate] = []
    consumed_value_blocks: set = set()

    for b in text_blocks:
        if b.id in consumed_value_blocks:
            continue
        found_any = False
        for seg_start, seg_end in _split_inline_pairs(b.text):
            seg = b.text[seg_start:seg_end]
            kv = match_key_value(seg)
            if not kv:
                continue
            field, role, value, vstart, _ = kv
            abs_start = seg_start + vstart
            located = b.text.find(value, abs_start)
            if located >= 0:
                abs_start = located
            bbox = sub_bbox(b, abs_start, abs_start + len(value))
            is_red = value_status(value) == "REDACTED"
            # a redaction box drawn over the value position on this line
            for r in regions:
                if r.id not in used_regions and _same_row(b.bbox, r.bbox) and r.bbox.x >= b.bbox.x + b.bbox.w * 0.3 \
                        and r.bbox.x <= b.bbox.x + b.bbox.w + 0.05:
                    if is_red or len(value) <= 2:
                        bbox, is_red = r.bbox, True
                        used_regions.add(r.id)
            if field == "ORIGIN_STATUS" and not is_red:
                cont = _continuation_lines(bbox, b, text_blocks, consumed_value_blocks)
                if cont:
                    value = value + " " + " ".join(c.text.strip() for c in cont)
                    bbox = union_bbox([bbox] + [c.bbox for c in cont])
                    consumed_value_blocks.update(c.id for c in cont)
            out.append(_Candidate(field, role, value, b, bbox, round(0.92 * b.confidence, 4), "regex_fallback", is_red))
            found_any = True
        if found_any:
            continue
        ko = match_key_only(b.text)
        if not ko:
            continue
        field, role = ko
        region = next((r for r in regions if r.id not in used_regions and _same_row(b.bbox, r.bbox)
                       and r.bbox.x >= b.bbox.x + b.bbox.w * 0.6), None)
        neighbor = _find_right_neighbor(b, text_blocks)
        if region is not None and (neighbor is None or region.bbox.x <= neighbor.bbox.x or not _same_row(b.bbox, neighbor.bbox)):
            used_regions.add(region.id)
            out.append(_Candidate(field, role, "[REDACTED]", region, region.bbox, 0.9, "redaction_detector", True))
            continue
        if neighbor is not None and not match_key_only(neighbor.text) and not match_key_value(neighbor.text):
            value = clean_value(neighbor.text)
            if value:
                consumed_value_blocks.add(neighbor.id)
                vbox = neighbor.bbox
                if field == "ORIGIN_STATUS":
                    cont = _continuation_lines(neighbor.bbox, neighbor, text_blocks, consumed_value_blocks)
                    if cont:
                        value = value + " " + " ".join(c.text.strip() for c in cont)
                        vbox = union_bbox([vbox] + [c.bbox for c in cont])
                        consumed_value_blocks.update(c.id for c in cont)
                out.append(_Candidate(field, role, value, neighbor, vbox,
                                      round(0.88 * neighbor.confidence, 4), "regex_fallback",
                                      value_status(value) == "REDACTED"))

    # Certificate-style sentences ("This is to certify that Min Soo Kim, born on ... in Busan")
    full = " ".join(b.text for b in text_blocks)
    have = {c.field for c in out}
    for field, pat in CERT_PATTERNS:
        if field in have:
            continue
        m = pat.search(full)
        if not m:
            continue
        value = m.group("v").strip(" ,")
        blk, bbox, score = align_value_to_blocks(value, text_blocks)
        if blk is not None and bbox is not None:
            out.append(_Candidate(field, None, value, blk, bbox, round(0.8 * score * blk.confidence, 4), "regex_fallback", False))

    # Unattributed redaction regions still become REDACTED entities (field = NARRATIVE)
    for r in regions:
        if r.id not in used_regions:
            out.append(_Candidate("NARRATIVE", None, "[REDACTED REGION]", r, r.bbox, 0.85, "redaction_detector", True))
    return out


# ---------------------------------------------------------------------------------------------
# Model-based extractor
# ---------------------------------------------------------------------------------------------
class _NERModel:
    def __init__(self, model_dir: Path) -> None:
        import torch
        from transformers import AutoModelForTokenClassification, AutoTokenizer

        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True)
        self.model = AutoModelForTokenClassification.from_pretrained(str(model_dir), local_files_only=True)
        if self.torch.cuda.is_available():
            self.device = "cuda"
        elif getattr(self.torch.backends, "mps", None) is not None and self.torch.backends.mps.is_available():
            self.device = "mps"
        else:
            self.device = "cpu"
        self.model.to(self.device).eval()
        self.id2label = {int(k): v for k, v in self.model.config.id2label.items()}

    def predict_words(self, words: List[str], window: int = 64) -> List[Tuple[str, float]]:
        torch = self.torch
        out: List[Tuple[str, float]] = []
        for i in range(0, len(words), window):
            chunk = words[i:i + window]
            enc = self.tokenizer(chunk, is_split_into_words=True, truncation=True, max_length=320, return_tensors="pt")
            word_ids = enc.word_ids(0)
            with torch.no_grad():
                probs = self.model(**{k: v.to(self.device) for k, v in enc.items()}).logits[0].softmax(-1).cpu()
            labels: Dict[int, Tuple[str, float]] = {}
            for pos, wid in enumerate(word_ids):
                if wid is None or wid in labels:
                    continue
                p, idx = probs[pos].max(-1)
                labels[wid] = (self.id2label[int(idx)], float(p))
            out.extend(labels.get(j, ("O", 1.0)) for j in range(len(chunk)))
        return out


def _infer_key_for_span(block: OCRBlock, start: int, blocks: Sequence[OCRBlock]) -> Tuple[Optional[str], Optional[str]]:
    """Which form field / parent role does a span at ``start`` in ``block`` belong to?"""
    prefix = block.text[:start]
    keys = list(_INLINE_KEY_RE.finditer(prefix))
    if keys:
        hit = next((f for f in FIELD_KEYS if f[0].lower() == keys[-1].group("key").lower()), None)
        if hit:
            return hit[1], hit[2]
    kv = match_key_value(block.text)
    if kv and kv[3] <= start + 1:
        return kv[0], kv[1]
    left = [b for b in blocks if b is not block and _same_row(block.bbox, b.bbox) and b.bbox.x + b.bbox.w <= block.bbox.x + 0.01]
    if left:
        ko = match_key_only(max(left, key=lambda b: b.bbox.x).text)
        if ko:
            return ko
    return None, None


# Minimum mean token probability for a model span to be kept. Spans below this are treated as noise:
# the labelled key/value extractor (or nothing) is preferred over a low-confidence guess.
MODEL_SPAN_MIN_PROB = 0.55

_NAME_STOPWORDS = {"of", "the", "and", "or", "to", "in", "at", "by", "for", "on", "male", "female",
                   "korea", "republic", "report", "study", "certificate", "adoption", "child", "name",
                   "date", "birth", "sex", "agency", "unknown", "남", "여", "성명", "이름"}


def _plausible_model_span(etype: str, value: str) -> bool:
    """Type-specific sanity checks so a span tagger cannot emit field labels or junk as facts."""
    v = value.strip()
    if etype in ("REDACTED", "ORIGIN_STATUS"):
        return True
    if lookup_key(v.rstrip(":：").strip()) is not None:
        return False  # the span is a form label (e.g. "성명", "Date of Birth"), not a value
    if value_status(v) != "PRESENT":
        return True   # 미상 / Unknown / [REDACTED] are meaningful values for any field
    if etype == "DOB":
        return parse_date(v) is not None
    if etype == "AGENCY_ID":
        return any(ch.isdigit() for ch in v) and len(normalize_agency_id(v)) >= 4
    if etype in ("CHILD_NAME", "PARENT_NAME"):
        if any(ch.isdigit() for ch in v):
            return False
        tokens = [t for t in re.split(r"[\s,]+", v) if t]
        if not tokens or len(tokens) > 4:
            return False
        if contains_hangul(v):
            return all(len(t) <= 5 for t in tokens)
        return all(t.lower().strip(".") not in _NAME_STOPWORDS for t in tokens)
    if etype == "LOCATION":
        loc = normalize_location(v)
        return loc.city is not None or loc.province is not None
    return True


def extract_with_model(model: _NERModel, blocks: Sequence[OCRBlock]) -> List[_Candidate]:
    text_blocks = [b for b in blocks if b.block_type == "TEXT"]
    words: List[Tuple[str, OCRBlock, int, int]] = []
    for b in text_blocks:
        for m in re.finditer(r"\S+", b.text):
            words.append((m.group(0), b, m.start(), m.end()))
    if not words:
        return []
    preds = model.predict_words([w[0] for w in words])
    spans: List[Dict] = []
    cur: Optional[Dict] = None
    for (word, blk, s, e), (label, prob) in zip(words, preds):
        if label == "O":
            cur = None
            continue
        prefix, etype = label.split("-", 1)
        if cur is not None and prefix == "I" and cur["type"] == etype:
            cur["parts"].append((blk, s, e))
            cur["probs"].append(prob)
            continue
        cur = {"type": etype, "parts": [(blk, s, e)], "probs": [prob]}
        spans.append(cur)
    out: List[_Candidate] = []
    for sp in spans:
        parts = sp["parts"]
        by_block: Dict[str, List[Tuple[OCRBlock, int, int]]] = {}
        for blk, s, e in parts:
            by_block.setdefault(blk.id, []).append((blk, s, e))
        boxes, texts = [], []
        for items in by_block.values():
            blk = items[0][0]
            s, e = min(i[1] for i in items), max(i[2] for i in items)
            boxes.append(sub_bbox(blk, s, e))
            texts.append(blk.text[s:e])
        value = clean_value(" ".join(texts))
        if not value:
            continue
        mean_prob = sum(sp["probs"]) / len(sp["probs"])
        if mean_prob < MODEL_SPAN_MIN_PROB or not _plausible_model_span(sp["type"], value):
            continue
        first_blk, first_start = parts[0][0], parts[0][1]
        etype = sp["type"]
        field, role = _infer_key_for_span(first_blk, first_start, text_blocks)
        if etype != "REDACTED":
            field = etype
            if etype != "PARENT_NAME":
                role = None
        elif field is None:
            field = "NARRATIVE"
        conf = sum(sp["probs"]) / len(sp["probs"]) * first_blk.confidence
        out.append(_Candidate(field, role, value, first_blk, union_bbox(boxes), round(conf, 4), "ner_model",
                              etype == "REDACTED" or value_status(value) == "REDACTED"))
    return out


# ---------------------------------------------------------------------------------------------
# Public facade
# ---------------------------------------------------------------------------------------------
class NERExtractor:
    def __init__(self, model_dir: Path) -> None:
        self.model_dir = Path(model_dir)
        self._model: Optional[_NERModel] = None
        self._lock = threading.Lock()
        self._load_error: Optional[str] = None
        self._attempted = False

    def _try_load(self) -> None:
        with self._lock:
            if self._attempted:
                return
            self._attempted = True
            if not (self.model_dir / "config.json").exists():
                self._load_error = f"weights not found at {self.model_dir}"
                log.warning("NER: %s — using regex fallback", self._load_error)
                return
            try:
                self._model = _NERModel(self.model_dir)
                log.info("NER: loaded custom weights from %s on %s", self.model_dir, self._model.device)
            except Exception as exc:  # torch missing, corrupt weights ...
                self._load_error = str(exc)
                log.warning("NER: failed to load weights (%s) — using regex fallback", exc)

    @property
    def mode(self) -> str:
        self._try_load()
        return "custom_weights" if self._model is not None else "fallback"

    @property
    def device(self) -> str:
        self._try_load()
        return self._model.device if self._model is not None else "cpu"

    def extract(self, blocks: Sequence[OCRBlock], doc_id: str, lang: Optional[str] = None) -> List[Entity]:
        self._try_load()
        lang = lang or detect_language(" ".join(b.text for b in blocks if b.block_type == "TEXT"))
        fallback = extract_fallback(blocks, lang)
        candidates: List[_Candidate] = []
        if self._model is not None:
            try:
                candidates = extract_with_model(self._model, blocks)
            except Exception as exc:  # pragma: no cover - defensive
                log.exception("NER model inference failed: %s", exc)
                candidates = []
            # Explicitly labelled key/value fields ("생년월일: ...", "Date of Birth: ...") are the most
            # reliable evidence on a form, so they take precedence. The model contributes the fields
            # the labelled extractor could not find (unlabelled prose, odd layouts, noisy keys). This
            # also means an under-trained checkpoint can only add evidence, never overwrite it.
            have = {(c.field, c.role) for c in fallback}
            have_fields = {c.field for c in fallback if not c.is_redaction}
            candidates = list(fallback) + [
                c for c in candidates
                if (c.field, c.role) not in have and not (c.field in have_fields and c.field != "PARENT_NAME")
            ]
        else:
            candidates = fallback
        return self._to_entities(candidates, doc_id, lang)

    @staticmethod
    def _to_entities(cands: List[_Candidate], doc_id: str, lang: str) -> List[Entity]:
        entities: List[Entity] = []
        seen = set()
        for i, c in enumerate(cands):
            label = "REDACTED" if c.is_redaction else c.field
            if label == "NARRATIVE":
                continue
            key = (label, c.field, c.role, c.value, c.block.id)
            if key in seen:
                continue
            seen.add(key)
            entities.append(Entity(
                id=f"{doc_id}-e{len(entities):02d}",
                label=label,
                field=c.field,
                value=c.value,
                normalized_value=normalize_entity_value(label, c.field, c.value, lang),
                confidence=max(0.0, min(1.0, c.confidence)),
                bbox=c.bbox,
                block_id=c.block.id,
                source=c.source,  # type: ignore[arg-type]
                role=c.role if c.field == "PARENT_NAME" else None,  # type: ignore[arg-type]
            ))
        return entities

