import time
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import TypeAdapter, ValidationError

from backend.app.config import Settings
from backend.app.runtime import Runtime, get_runtime, get_settings
from backend.app.schemas import BlocksReconcileRequest, DocumentMeta, ReconcileReport
from backend.app.services.reconciliation import make_attestation, reconcile_uploads

router = APIRouter(prefix="/api/reconcile", tags=["reconciliation"])


@router.post("", response_model=ReconcileReport)
async def reconcile_images(
    runtime: Annotated[Runtime, Depends(get_runtime)],
    settings: Annotated[Settings, Depends(get_settings)],
    files: Annotated[list[UploadFile], File(description="Two or more document scans")],
    metadata: Annotated[str, Form()] = "[]",
    case_title: Annotated[str | None, Form()] = None,
) -> ReconcileReport:
    try:
        parsed_metadata = TypeAdapter(list[DocumentMeta]).validate_json(metadata or "[]")
    except ValidationError as exc:
        errors = exc.errors(include_url=False)[:3]
        raise HTTPException(422, {"message": "Invalid metadata JSON.", "errors": errors})

    return await reconcile_uploads(
        files, parsed_metadata, case_title, runtime, settings
    )


@router.post("/blocks", response_model=ReconcileReport)
def reconcile_blocks(
    request: BlocksReconcileRequest,
    runtime: Annotated[Runtime, Depends(get_runtime)],
) -> ReconcileReport:
    started = time.perf_counter()
    return runtime.reconciler.reconcile(
        request.documents,
        case_id=request.case_id or f"blocks-{uuid4().hex}",
        case_title=request.case_title,
        ocr_mode="precomputed",
        privacy=make_attestation(len(request.documents), 0),
        started_at=started,
    )
