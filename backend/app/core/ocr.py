from __future__ import annotations

import io
import logging
import os
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
from PIL import Image, ImageOps

from backend.app.schemas import BBox, OCRBlock

log = logging.getLogger("recorddiff.ocr")

MAX_IMAGE_PIXELS = 40_000_000
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


class OCRUnavailableError(RuntimeError):
    pass

@dataclass
class OCRResult:
    blocks: List[OCRBlock]
    page_width: int
    page_height: int
    latency_ms: float


def load_image(image_bytes: bytes) -> Image.Image:
    if not image_bytes:
        raise ValueError("Empty image payload")
    with io.BytesIO(image_bytes) as buf:
        img = Image.open(buf)
        img.load()
    if getattr(img, "n_frames", 1) > 1:
        img.seek(0)
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        background = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode in ("RGBA", "LA", "P"):
            rgba = img.convert("RGBA")
            background.paste(rgba, mask=rgba.split()[-1])
            img = background
        else:
            img = img.convert("RGB")
    return img.convert("RGB")


def _clamp01(v: float) -> float:
    return float(min(1.0, max(0.0, v)))


def poly_to_bbox(points: Sequence[Sequence[float]], width: int, height: int) -> BBox:
    xs = [float(p[0]) for p in points]
    ys = [float(p[1]) for p in points]
    x0, x1 = max(0.0, min(xs)), min(float(width), max(xs))
    y0, y1 = max(0.0, min(ys)), min(float(height), max(ys))
    return BBox(x=_clamp01(x0 / width), y=_clamp01(y0 / height),
                w=_clamp01((x1 - x0) / width), h=_clamp01((y1 - y0) / height))


def _erode(mask: np.ndarray, iterations: int) -> np.ndarray:
    m = mask.copy()
    for _ in range(iterations):
        p = np.pad(m, 1, constant_values=False)
        m = (p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
             & p[:-2, :-2] & p[:-2, 2:] & p[2:, :-2] & p[2:, 2:])
    return m


def _components_numpy(mask: np.ndarray) -> List[Tuple[int, int, int, int, int]]:
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    out = []
    ys, xs = np.nonzero(mask)
    for sy, sx in zip(ys.tolist(), xs.tolist()):
        if seen[sy, sx]:
            continue
        q = deque([(sy, sx)])
        seen[sy, sx] = True
        x0 = x1 = sx
        y0 = y1 = sy
        area = 0
        while q:
            y, x = q.popleft()
            area += 1
            x0, x1, y0, y1 = min(x0, x), max(x1, x), min(y0, y), max(y1, y)
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    q.append((ny, nx))
        out.append((x0, y0, x1, y1, area))
    return out


def detect_redaction_regions(img: Image.Image, dark_threshold: int = 70) -> List[BBox]:
    scale_w = 600
    small = img.convert("L")
    if small.width > scale_w:
        small = small.resize((scale_w, max(1, round(small.height * scale_w / small.width))), Image.BILINEAR)
    arr = np.asarray(small, dtype=np.uint8)
    h, w = arr.shape
    mask = arr < dark_threshold
    erosion = 2
    core = _erode(mask, erosion)
    try:
        import cv2

        n, _, stats, _ = cv2.connectedComponentsWithStats(core.astype(np.uint8), connectivity=4)
        comps = [(int(s[0]), int(s[1]), int(s[0] + s[2] - 1), int(s[1] + s[3] - 1), int(s[4])) for s in stats[1:n]]
    except Exception:
        comps = _components_numpy(core)

    boxes: List[BBox] = []
    for x0, y0, x1, y1, area in comps:
        x0, y0, x1, y1 = x0 - erosion, y0 - erosion, x1 + erosion, y1 + erosion
        bw, bh = x1 - x0 + 1, y1 - y0 + 1
        if bw < 0.025 * w or bh < 0.008 * h:
            continue
        if bw * bh > 0.35 * w * h:
            continue
        if x0 <= 0 or y0 <= 0 or x1 >= w - 1 or y1 >= h - 1:
            continue
        x0c, y0c, x1c, y1c = max(0, x0), max(0, y0), min(w - 1, x1), min(h - 1, y1)
        fill = mask[y0c:y1c + 1, x0c:x1c + 1].mean()
        if fill < 0.80:
            continue
        boxes.append(BBox(x=_clamp01(x0c / w), y=_clamp01(y0c / h), w=_clamp01(bw / w), h=_clamp01(bh / h)))
    boxes.sort(key=lambda b: (round(b.y, 2), b.x))
    return boxes


# ---------------------------------------------------------------------------------------------
# Archive photos: multi-page spreads and Hanja-labelled forms
# ---------------------------------------------------------------------------------------------
# PaddleOCR's default text detector shrinks images to 960 px on the long side. Archive photos are
# often 2–3 pages side by side at 2000–3000 px, which makes form text too small to detect
# (koreaoldest.png: 18 lines found at 960 px, 222 at 2000 px).
DET_LIMIT_SIDE = int(os.environ.get("RECORDDIFF_OCR_DET_SIDE", "2000"))
# The Korean recognizer has almost no Hanja in its alphabet, so labels on older forms such as
# 入養兒童調書 / 後見人 / 性格 come out as garbage. Uncertain lines get a second read with PaddleOCR's
# Traditional Chinese model, which is kept only if it is confident and mostly Hanja.
HANJA_PASS = os.environ.get("RECORDDIFF_OCR_HANJA", "1") != "0"
# The Korean recognizer is also weak on typewritten English ("Sscial Sersise" for "Social Service").
# English pages, and Latin-looking lines on Korean pages, get a second read with the English model.
LATIN_PASS = os.environ.get("RECORDDIFF_OCR_LATIN", "1") != "0"
# Pages smaller than this share of DET_LIMIT_SIDE are upscaled (max 2x) before detection, because
# small archive photos leave Hanja strokes and spaced-out letterpress labels too thin to recognize
# (koreamodern.png: title "입양의뢰신청서" read as "Y온&E6%경" without upscaling, correctly with it).
UPSCALE_BELOW = 1.0


def find_page_spans(gray: np.ndarray, min_gutter: float = 0.004, min_page: float = 0.18) -> List[Tuple[int, int]]:
    """Split a photo of several pages laid side by side into per-page column spans.

    A gutter is a run of columns that is uniformly dark (black separator bar) or uniformly light
    (blank background) over almost the full height. Pages narrower than ``min_page`` of the width
    are never created, so ordinary single pages come back as one span."""
    h, w = gray.shape[:2]
    band = gray[int(h * 0.03):max(int(h * 0.97), int(h * 0.03) + 1)].astype(np.float32)
    std = band.std(axis=0)
    mean = band.mean(axis=0)
    gutter = (std < 12) & ((mean < 70) | (mean > 200))
    cuts: List[int] = []
    x = 0
    while x < w:
        if gutter[x]:
            start = x
            while x < w and gutter[x]:
                x += 1
            if x - start >= max(3, min_gutter * w) and start > min_page * w and x < (1 - min_page) * w:
                cuts.append((start + x) // 2)
        x += 1
    edges = [0]
    for c in cuts:
        if c - edges[-1] >= min_page * w:
            edges.append(c)
    if len(edges) > 1 and w - edges[-1] < min_page * w:
        edges.pop()
    edges.append(w)
    return [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)]


def _is_han(ch: str) -> bool:
    o = ord(ch)
    return 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0xF900 <= o <= 0xFAFF


def han_ratio(text: str) -> float:
    chars = [c for c in text if not c.isspace()]
    return sum(_is_han(c) for c in chars) / len(chars) if chars else 0.0


def latin_ratio(text: str) -> float:
    chars = [c for c in text if not c.isspace()]
    return sum(c.isascii() and c.isalpha() for c in chars) / len(chars) if chars else 0.0


def is_english_page(texts: Sequence[str]) -> bool:
    """Most detected lines are Latin text (e.g. an English Child Study Summary)."""
    lines = [t for t in texts if t.strip()]
    return bool(lines) and sum(latin_ratio(t) >= 0.5 for t in lines) / len(lines) >= 0.5


def prefer_latin(english_page: bool, ko_conf: float, en_text: str, en_conf: float) -> bool:
    """On English pages the English reading wins unless it is very unsure and the Korean one is
    more confident (Korean addresses in letterheads). On Korean pages it must be about as confident."""
    if not en_text.strip():
        return False
    if english_page:
        return not (en_conf < 0.5 and ko_conf > en_conf)
    return en_conf >= 0.75 and en_conf >= ko_conf - 0.1 and latin_ratio(en_text) >= 0.5


def needs_hanja_check(text: str, conf: float) -> bool:
    """Lines worth a second read: low confidence, or the Korean model already emitted Hanja."""
    return conf < 0.9 or any(_is_han(c) for c in text)


def prefer_hanja(ko_conf: float, cht_text: str, cht_conf: float) -> bool:
    """Keep the Traditional-Chinese reading only when it is confident, beats the Korean reading,
    and is mostly Hanja. On Hangul or English lines it produces low-confidence noise, so this
    rule leaves those lines alone."""
    return cht_conf >= 0.6 and cht_conf > ko_conf and han_ratio(cht_text) >= 0.6


class OCREngine:
    _lock = threading.Lock()
    _instance: Optional["OCREngine"] = None

    def __init__(self) -> None:
        self._ocr: Any = None
        self._api = "v2"
        self._init_error: Optional[str] = None
        self._extra: Dict[str, Any] = {}   # second-pass recognizers by language (Hanja / English)
        self._failed: Set[str] = set()

    @classmethod
    def get(cls) -> "OCREngine":
        with cls._lock:
            if cls._instance is None:
                cls._instance = OCREngine()
            return cls._instance

    @staticmethod
    def installed() -> bool:
        try:
            import importlib.util

            return importlib.util.find_spec("paddleocr") is not None
        except Exception:
            return False

    def _ensure(self) -> None:
        if self._ocr is not None:
            return
        if self._init_error:
            raise OCRUnavailableError(self._init_error)
        try:
            from paddleocr import PaddleOCR
        except Exception as exc:
            self._init_error = f"PaddleOCR is not installed ({exc}). Install backend/requirements.txt or use demo mode."
            raise OCRUnavailableError(self._init_error) from exc
        try:
            self._ocr = PaddleOCR(use_angle_cls=True, lang="korean", show_log=False,
                                  det_limit_side_len=DET_LIMIT_SIDE, det_limit_type="max")
            self._api = "v2"
        except (TypeError, ValueError):
            # PaddleOCR >= 3.0 renamed the arguments and removed show_log
            try:
                self._ocr = PaddleOCR(use_textline_orientation=True, lang="korean",
                                      text_det_limit_side_len=DET_LIMIT_SIDE, text_det_limit_type="max")
            except (TypeError, ValueError):
                self._ocr = PaddleOCR(use_textline_orientation=True, lang="korean")
            self._api = "v3"
        except Exception as exc:
            self._init_error = f"PaddleOCR failed to initialise: {exc}"
            raise OCRUnavailableError(self._init_error) from exc

    def warmup(self) -> str:
        self._ensure()
        blank = np.full((64, 256, 3), 255, dtype=np.uint8)
        self._raw_ocr(blank)
        if HANJA_PASS:
            self._recognizer("chinese_cht")   # downloads the Traditional Chinese (Hanja) model once
        if LATIN_PASS:
            self._recognizer("en")
        return self._api

    def _recognizer(self, lang: str) -> Any:
        """Lazily create a second-pass recognizer ("chinese_cht" for Hanja, "en" for English).
        PaddleOCR 2.x API only; if a model cannot load, OCR simply runs without that pass."""
        if self._api != "v2" or lang in self._failed:
            return None
        if lang not in self._extra:
            try:
                from paddleocr import PaddleOCR  # type: ignore

                self._extra[lang] = PaddleOCR(use_angle_cls=False, lang=lang, show_log=False)
            except Exception as exc:
                log.warning("OCR second pass %s disabled: %s", lang, exc)
                self._failed.add(lang)
                return None
        return self._extra[lang]

    @staticmethod
    def _read_crop(rec: Any, bgr: np.ndarray, pts: List[List[float]]) -> Optional[Tuple[str, float]]:
        h, w = bgr.shape[:2]
        p = np.asarray(pts)
        x0, y0 = np.maximum(p.min(axis=0).astype(int), 0)
        x1, y1 = np.minimum(p.max(axis=0).astype(int), [w, h])
        if x1 - x0 < 8 or y1 - y0 < 8:
            return None
        try:
            text, conf = rec.ocr(np.ascontiguousarray(bgr[y0:y1, x0:x1]), det=False, cls=False)[0][0]
            return str(text), float(conf)
        except Exception:  # paddle 3.0 occasionally fails on odd crop shapes; keep the first read
            return None

    def _second_pass(self, bgr: np.ndarray, lines: List[Tuple[List[List[float]], str, float]]
                     ) -> List[Tuple[List[List[float]], str, float]]:
        """Re-read uncertain lines with the Hanja and English recognizers (see prefer_* rules)."""
        cht = self._recognizer("chinese_cht") if HANJA_PASS else None
        en = self._recognizer("en") if LATIN_PASS else None
        english_page = is_english_page([t for _, t, _ in lines])
        out = []
        for pts, text, conf in lines:
            if en is not None and (english_page or latin_ratio(text) >= 0.5):
                alt = self._read_crop(en, bgr, pts)
                if alt and prefer_latin(english_page, conf, *alt):
                    out.append((pts, *alt))
                    continue
            if cht is not None and not english_page and needs_hanja_check(text, conf):
                alt = self._read_crop(cht, bgr, pts)
                if alt and prefer_hanja(conf, *alt):
                    text, conf = alt
            out.append((pts, text, conf))
        return out

    def _raw_ocr(self, bgr: np.ndarray) -> List[Tuple[List[List[float]], str, float]]:
        lines: List[Tuple[List[List[float]], str, float]] = []
        if self._api == "v2":
            result = self._ocr.ocr(bgr, cls=True)
            page = result[0] if result else None
            for item in page or []:
                pts, (text, score) = item[0], item[1]
                lines.append(([list(map(float, p)) for p in pts], str(text), float(score)))
            return lines
        result = self._ocr.predict(bgr)
        for page in result or []:
            data = page.json.get("res", page.json) if hasattr(page, "json") else page
            texts = data.get("rec_texts", [])
            scores = data.get("rec_scores", [])
            polys = data.get("rec_polys", data.get("dt_polys", []))
            for pts, text, score in zip(polys, texts, scores):
                lines.append(([list(map(float, p)) for p in np.asarray(pts).tolist()], str(text), float(score)))
        return lines

    def run(self, image_bytes: bytes, detect_redactions: bool = True) -> OCRResult:
        self._ensure()
        t0 = time.perf_counter()
        img = load_image(image_bytes)
        width, height = img.size
        rgb = np.asarray(img)
        bgr = np.ascontiguousarray(rgb[:, :, ::-1])
        # Photos of several pages side by side are OCR'd page by page, so each page is read at full
        # detail and lines from different pages are never merged into one reading-order line.
        spans = find_page_spans(np.asarray(img.convert("L")))
        pages: List[List[OCRBlock]] = [[] for _ in spans]
        for pi, (x0, x1) in enumerate(spans):
            page_bgr = np.ascontiguousarray(bgr[:, x0:x1])
            scale = 1.0
            long_side = max(page_bgr.shape[:2])
            if long_side < UPSCALE_BELOW * DET_LIMIT_SIDE:
                scale = min(2.0, DET_LIMIT_SIDE / long_side)
                page_bgr = np.asarray(Image.fromarray(page_bgr).resize(
                    (round(page_bgr.shape[1] * scale), round(page_bgr.shape[0] * scale)), Image.BICUBIC))
            raw = self._second_pass(page_bgr, self._raw_ocr(page_bgr))
            for pts, text, score in raw:
                text = text.strip()
                if not text:
                    continue
                pts = [[p[0] / scale + x0, p[1] / scale] for p in pts]
                pages[pi].append(OCRBlock(id="", text=text, bbox=poly_to_bbox(pts, width, height),
                                          confidence=_clamp01(score), block_type="TEXT"))
            del page_bgr, raw
        if detect_redactions:
            for box in detect_redaction_regions(img):
                cx = (box.x + box.w / 2) * width
                pi = next((i for i, (a, b) in enumerate(spans) if a <= cx < b), len(spans) - 1)
                pages[pi].append(OCRBlock(id="", text="[REDACTED REGION]", bbox=box, confidence=0.9,
                                          block_type="REDACTED_REGION"))
        blocks = [b for page in pages for b in sort_reading_order(page)]
        for i, b in enumerate(blocks):
            b.id = f"b{i:03d}"
        # release decoded pixel buffers immediately (zero-retention)
        del rgb, bgr
        img.close()
        return OCRResult(blocks=blocks, page_width=width, page_height=height,
                         latency_ms=round((time.perf_counter() - t0) * 1000, 1))


def sort_reading_order(blocks: List[OCRBlock]) -> List[OCRBlock]:
    if not blocks:
        return blocks
    items = sorted(blocks, key=lambda b: b.bbox.y + b.bbox.h / 2)
    lines: List[List[OCRBlock]] = []
    for b in items:
        cy = b.bbox.y + b.bbox.h / 2
        if lines:
            last = lines[-1]
            ref = sum(x.bbox.y + x.bbox.h / 2 for x in last) / len(last)
            tol = max(0.006, 0.5 * max(x.bbox.h for x in last))
            if abs(cy - ref) <= tol:
                last.append(b)
                continue
        lines.append([b])
    ordered: List[OCRBlock] = []
    for line in lines:
        ordered.extend(sorted(line, key=lambda b: b.bbox.x))
    return ordered


def ocr_available() -> bool:
    return OCREngine.installed()


def run_ocr(image_bytes: bytes) -> OCRResult:
    return OCREngine.get().run(image_bytes)


if __name__ == "__main__":
    import argparse
    import json
    import sys

    ap = argparse.ArgumentParser(description="The Discretion OCR utility")
    ap.add_argument("image", nargs="?", help="image path to OCR (read into memory)")
    ap.add_argument("--warmup", action="store_true", help="download / initialise PaddleOCR Korean, Traditional Chinese (Hanja) and English models")
    a = ap.parse_args()
    if a.warmup:
        api = OCREngine.get().warmup()
        print(f"PaddleOCR ready (api {api}). Models are cached locally; the app can now run offline.")
        sys.exit(0)
    if not a.image:
        ap.error("provide an image path or --warmup")
    with open(a.image, "rb") as fh:
        data = fh.read()
    res = run_ocr(data)
    print(json.dumps({"page_width": res.page_width, "page_height": res.page_height,
                      "latency_ms": res.latency_ms, "blocks": [b.model_dump() for b in res.blocks]},
                     ensure_ascii=False, indent=2))
    os._exit(0)

