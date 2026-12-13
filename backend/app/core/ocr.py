"""
Layer 1 — Layout-aware bilingual OCR (PaddleOCR, lang="korean") with redaction-box detection.

No-persistence contract: images arrive as ``bytes`` and are decoded via ``io.BytesIO`` → PIL.
Application code does not write them to disk; decoded arrays become eligible for reclamation after OCR.

Every OCR line is returned with a normalized [0..1] ``{x, y, w, h}`` box plus confidence.
Solid dark rectangles (black-marker / ■ redactions) are detected with a NumPy (or OpenCV, when
installed) heuristic and returned as ``REDACTED_REGION`` blocks so the UI can highlight them.

CLI:
    python -m core.ocr --warmup              # download PaddleOCR Korean models once (then run offline)
    python -m core.ocr path/to/scan.png      # print OCR blocks as JSON (reads file into memory only)
"""
from __future__ import annotations

import io
import logging
import os
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageOps

from backend.app.schemas import BBox, OCRBlock

log = logging.getLogger("recorddiff.ocr")

MAX_IMAGE_PIXELS = 40_000_000
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


class OCRUnavailableError(RuntimeError):
    """Raised when PaddleOCR is not installed / cannot initialise."""


@dataclass
class OCRResult:
    blocks: List[OCRBlock]
    page_width: int
    page_height: int
    latency_ms: float


# ---------------------------------------------------------------------------------------------
# Image decoding (memory only)
# ---------------------------------------------------------------------------------------------
def load_image(image_bytes: bytes) -> Image.Image:
    """Decode PNG / JPEG / TIFF / WEBP bytes in memory, honour EXIF rotation, return RGB."""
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


# ---------------------------------------------------------------------------------------------
# Redaction-box detection
# ---------------------------------------------------------------------------------------------
def _erode(mask: np.ndarray, iterations: int) -> np.ndarray:
    m = mask.copy()
    for _ in range(iterations):
        p = np.pad(m, 1, constant_values=False)
        m = (p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
             & p[:-2, :-2] & p[:-2, 2:] & p[2:, :-2] & p[2:, 2:])
    return m


def _components_numpy(mask: np.ndarray) -> List[Tuple[int, int, int, int, int]]:
    """4-connected components → (x0, y0, x1, y1, area). Pure NumPy/BFS fallback when OpenCV is absent."""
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
    """Find solid dark rectangles: dark-pixel mask → erosion (kills thin text strokes) → components
    filtered by size, rectangularity and fill ratio. Returns normalized boxes."""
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
        import cv2  # type: ignore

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
            continue                                      # page border / dark scan background
        if x0 <= 0 or y0 <= 0 or x1 >= w - 1 or y1 >= h - 1:
            continue                                      # touches scan edge
        x0c, y0c, x1c, y1c = max(0, x0), max(0, y0), min(w - 1, x1), min(h - 1, y1)
        fill = mask[y0c:y1c + 1, x0c:x1c + 1].mean()
        if fill < 0.80:
            continue
        boxes.append(BBox(x=_clamp01(x0c / w), y=_clamp01(y0c / h), w=_clamp01(bw / w), h=_clamp01(bh / h)))
    boxes.sort(key=lambda b: (round(b.y, 2), b.x))
    return boxes


# ---------------------------------------------------------------------------------------------
# PaddleOCR engine (lazy singleton, supports PaddleOCR 2.x and 3.x result formats)
# ---------------------------------------------------------------------------------------------
class OCREngine:
    _lock = threading.Lock()
    _instance: Optional["OCREngine"] = None

    def __init__(self) -> None:
        self._ocr: Any = None
        self._api = "v2"
        self._init_error: Optional[str] = None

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
            from paddleocr import PaddleOCR  # type: ignore
        except Exception as exc:
            self._init_error = f"PaddleOCR is not installed ({exc}). Install backend/requirements.txt or use demo mode."
            raise OCRUnavailableError(self._init_error) from exc
        try:
            self._ocr = PaddleOCR(use_angle_cls=True, lang="korean", show_log=False)
            self._api = "v2"
        except (TypeError, ValueError):
            # PaddleOCR >= 3.0 renamed the arguments and removed show_log
            self._ocr = PaddleOCR(use_textline_orientation=True, lang="korean")
            self._api = "v3"
        except Exception as exc:  # model download failure, paddle runtime error...
            self._init_error = f"PaddleOCR failed to initialise: {exc}"
            raise OCRUnavailableError(self._init_error) from exc

    def warmup(self) -> str:
        self._ensure()
        blank = np.full((64, 256, 3), 255, dtype=np.uint8)
        self._raw_ocr(blank)
        return self._api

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
        raw = self._raw_ocr(bgr)
        blocks: List[OCRBlock] = []
        for pts, text, score in raw:
            text = text.strip()
            if not text:
                continue
            blocks.append(OCRBlock(id="", text=text, bbox=poly_to_bbox(pts, width, height),
                                   confidence=_clamp01(score), block_type="TEXT"))
        if detect_redactions:
            for box in detect_redaction_regions(img):
                blocks.append(OCRBlock(id="", text="[REDACTED REGION]", bbox=box, confidence=0.9,
                                       block_type="REDACTED_REGION"))
        blocks = sort_reading_order(blocks)
        for i, b in enumerate(blocks):
            b.id = f"b{i:03d}"
        # Drop application references to decoded pixel buffers after OCR.
        del rgb, bgr, raw
        img.close()
        return OCRResult(blocks=blocks, page_width=width, page_height=height,
                         latency_ms=round((time.perf_counter() - t0) * 1000, 1))


def sort_reading_order(blocks: List[OCRBlock]) -> List[OCRBlock]:
    """Group blocks into lines (vertical-centre tolerance) then left-to-right."""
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


if __name__ == "__main__":  # pragma: no cover - manual utility
    import argparse
    import json
    import sys

    ap = argparse.ArgumentParser(description="RecordDiff OCR utility")
    ap.add_argument("image", nargs="?", help="image path to OCR (read into memory)")
    ap.add_argument("--warmup", action="store_true", help="download / initialise PaddleOCR Korean models")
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

