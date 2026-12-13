
from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from backend.app.config import Settings
from backend.app.core.normalizers import detect_language
from backend.app.core.ocr import (
    OCRUnavailableError,
    load_image,
    ocr_available,
    run_ocr,
)
from backend.app.runtime import Runtime
from backend.app.schemas import (
    DemoCaseSummary,
    DocumentMeta,
    PrecomputedDocument,
    PrivacyAttestation,
    ReconcileReport,
)

PRIVACY_STATEMENT = (
    "The Discretion does not intentionally write uploaded documents, extracted text, or reports "
    "to disk or a database. Application references to upload buffers are dropped after local "
    "processing, but Python memory reclamation is not secure erasure. The application makes no "
    "third-party AI API calls, and optional local model libraries are configured for offline use."
)

ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/tiff",
    "image/webp",
}


def make_attestation(file_count: int, byte_count: int) -> PrivacyAttestation:
    return PrivacyAttestation(
        zero_disk_persistence=True,
        air_gapped_inference=True,
        third_party_api_calls=0,
        files_processed_in_memory=file_count,
        bytes_processed_in_memory=byte_count,
        buffers_released=True,
        processed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        statement=PRIVACY_STATEMENT,
    )


def demo_summary(case: dict) -> DemoCaseSummary:
    return DemoCaseSummary(
        case_id=case["case_id"],
        title=case["title"],
        subtitle=case["subtitle"],
        scenario=case["scenario"],
        expected_risk_level=case["expected_risk_level"],
        document_count=len(case["documents"]),
    )


def _safe_demo_image_path(root: Path, image_url: str) -> Path:
    resolved_root = root.resolve()
    candidate = (resolved_root / image_url.lstrip("/")).resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError:
        raise HTTPException(400, "Demo image path escapes the configured image directory.")
    return candidate


def run_demo_case(
    case_id: str,
    runtime: Runtime,
    settings: Settings,
    live_ocr: bool = False,
) -> ReconcileReport:
    case = runtime.demo_cases.get(case_id)
    if case is None:
        available = ", ".join(sorted(runtime.demo_cases)) or "none"
        raise HTTPException(404, f"Unknown demo case '{case_id}'. Available: {available}")

    started = time.perf_counter()
    documents = [
        PrecomputedDocument.model_validate(document) for document in case["documents"]
    ]
    ocr_mode = "precomputed"
    ocr_ms = 0.0

    if live_ocr:
        if not ocr_available():
            raise HTTPException(503, "Live OCR requested, but PaddleOCR is unavailable.")
        live_documents: list[PrecomputedDocument] = []
        for document in documents:
            if not document.image_url:
                raise HTTPException(404, f"No demo image configured for {document.doc_id}.")
            path = _safe_demo_image_path(settings.demo_image_root, document.image_url)
            if not path.is_file():
                raise HTTPException(404, f"Demo image for {document.doc_id} was not found.")
            image_bytes = path.read_bytes()
            result = run_ocr(image_bytes)
            del image_bytes
            ocr_ms += result.latency_ms
            live_documents.append(
                document.model_copy(
                    update={
                        "ocr_blocks": result.blocks,
                        "page_width": result.page_width,
                        "page_height": result.page_height,
                    }
                )
            )
        documents = live_documents
        ocr_mode = "paddleocr"

    return runtime.reconciler.reconcile(
        documents,
        case_id=case_id,
        case_title=case["title"],
        ocr_mode=ocr_mode,
        privacy=make_attestation(len(documents), 0),
        layer_latency_ms={"ocr_ms": round(ocr_ms, 2)},
        started_at=started,
    )


async def _read_limited(upload: UploadFile, byte_limit: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while chunk := await upload.read(min(1024 * 1024, byte_limit + 1 - total)):
        chunks.append(chunk)
        total += len(chunk)
        if total > byte_limit:
            raise HTTPException(
                413,
                f"{upload.filename or 'Upload'} exceeds the {byte_limit}-byte file limit.",
            )
    return b"".join(chunks)


async def reconcile_uploads(
    uploads: list[UploadFile],
    metadata: list[DocumentMeta],
    case_title: str | None,
    runtime: Runtime,
    settings: Settings,
) -> ReconcileReport:
    """Validate, OCR, and reconcile image uploads without intentional persistence."""
    started = time.perf_counter()
    if len(uploads) < 2:
        raise HTTPException(400, "Upload at least two documents to reconcile.")
    if len(uploads) > settings.max_files:
        raise HTTPException(400, f"At most {settings.max_files} documents are allowed.")
    if metadata and len(metadata) != len(uploads):
        raise HTTPException(422, "Metadata must contain one entry per uploaded file.")
    if not ocr_available():
        raise HTTPException(
            503,
            "PaddleOCR is unavailable. Install the optional OCR dependencies or use "
            "/api/reconcile/blocks and the built-in demos.",
        )

    documents: list[PrecomputedDocument] = []
    total_bytes = 0
    ocr_ms = 0.0
    try:
        for index, upload in enumerate(uploads):
            content_type = (upload.content_type or "").lower()
            if content_type not in ALLOWED_IMAGE_TYPES:
                raise HTTPException(
                    415,
                    f"{upload.filename or 'Upload'}: supported types are PNG, JPEG, TIFF, and WEBP.",
                )

            image_bytes = await _read_limited(upload, settings.max_file_bytes)
            total_bytes += len(image_bytes)
            try:
                with load_image(image_bytes):
                    pass
                result = await run_in_threadpool(run_ocr, image_bytes)
            except OCRUnavailableError as exc:
                raise HTTPException(503, str(exc)) from exc
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(
                    422,
                    f"{upload.filename or 'Upload'} could not be decoded as an image "
                    f"({exc.__class__.__name__}).",
                ) from exc
            finally:
                del image_bytes

            ocr_ms += result.latency_ms
            meta = (
                metadata[index]
                if metadata
                else DocumentMeta(title=upload.filename or f"Document {index + 1}")
            )
            text = " ".join(
                block.text for block in result.blocks if block.block_type == "TEXT"
            )
            documents.append(
                PrecomputedDocument(
                    doc_id=f"doc_{uuid4().hex}",
                    title=meta.title,
                    doc_type=meta.doc_type,
                    doc_date=meta.doc_date,
                    language=detect_language(text),
                    page_width=result.page_width,
                    page_height=result.page_height,
                    image_url=None,
                    ocr_blocks=result.blocks,
                )
            )

        report = await run_in_threadpool(
            runtime.reconciler.reconcile,
            documents,
            case_id=f"upload-{uuid4().hex}",
            case_title=case_title,
            ocr_mode="paddleocr",
            privacy=make_attestation(len(uploads), total_bytes),
            layer_latency_ms={"ocr_ms": round(ocr_ms, 2)},
            started_at=started,
        )
        return report
    finally:
        for upload in uploads:
            await upload.close()
        documents.clear()
