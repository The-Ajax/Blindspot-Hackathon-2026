from typing import Annotated

from fastapi import APIRouter, Depends

from backend.app.config import Settings
from backend.app.core.ocr import ocr_available
from backend.app.runtime import Runtime, get_runtime, get_settings
from backend.app.schemas import HealthResponse

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health(
    runtime: Annotated[Runtime, Depends(get_runtime)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    device = (
        runtime.classifier.device
        if runtime.classifier.mode == "custom_weights"
        else runtime.ner.device
    )
    return HealthResponse(
        status="ok",
        version=settings.version,
        ocr_mode="paddleocr" if ocr_available() else "unavailable",
        ner_mode=runtime.ner.mode,
        discrepancy_mode=runtime.classifier.mode,
        device=device,
        air_gapped=True,
        zero_retention=True,
        demo_cases=len(runtime.demo_cases),
    )
