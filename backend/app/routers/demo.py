from typing import Annotated

from fastapi import APIRouter, Depends, Query

from backend.app.config import Settings
from backend.app.runtime import Runtime, get_runtime, get_settings
from backend.app.schemas import DemoCaseSummary, ReconcileReport
from backend.app.services.reconciliation import demo_summary, run_demo_case

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.get("", response_model=list[DemoCaseSummary])
def list_demo_cases(
    runtime: Annotated[Runtime, Depends(get_runtime)],
) -> list[DemoCaseSummary]:
    return [demo_summary(case) for case in runtime.demo_cases.values()]


@router.get("/{case_id}", response_model=ReconcileReport)
def get_demo_case(
    case_id: str,
    runtime: Annotated[Runtime, Depends(get_runtime)],
    settings: Annotated[Settings, Depends(get_settings)],
    live_ocr: bool = Query(
        False,
        description="Run local OCR on configured demo images instead of precomputed blocks.",
    ),
) -> ReconcileReport:
    return run_demo_case(case_id, runtime, settings, live_ocr)
