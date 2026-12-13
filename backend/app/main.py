from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import Settings
from backend.app.privacy import configure_in_memory_multipart, install_privacy_middleware
from backend.app.routers.demo import router as demo_router
from backend.app.routers.health import router as health_router
from backend.app.routers.reconciliation import router as reconciliation_router
from backend.app.runtime import Runtime, build_runtime

logging.basicConfig(
    level=os.getenv("RECORDDIFF_LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("recorddiff.api")


def create_app(
    settings: Settings | None = None,
    runtime: Runtime | None = None,
) -> FastAPI:
    active_settings = settings or Settings()
    active_runtime = runtime or build_runtime(active_settings)
    configure_in_memory_multipart(active_settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        started = time.perf_counter()
        log.info(
            "The Discretion %s starting — NER=%s discrepancy=%s demos=%d (%.0f ms)",
            active_settings.version,
            active_runtime.ner.mode,
            active_runtime.classifier.mode,
            len(active_runtime.demo_cases),
            (time.perf_counter() - started) * 1000,
        )
        yield

    application = FastAPI(
        title="The Discretion API",
        version=active_settings.version,
        description=(
            "Local, evidence-linked reconciliation of Korean and English adoption records. "
            "Review-priority outputs do not determine truth, fraud, or legal responsibility."
        ),
        lifespan=lifespan,
    )
    application.state.settings = active_settings
    application.state.runtime = active_runtime
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(active_settings.cors_origins),
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=[
            "X-RecordDiff-Persistence",
            "X-RecordDiff-Processing-Ms",
        ],
    )
    install_privacy_middleware(application, active_settings)
    application.include_router(health_router)
    application.include_router(demo_router)
    application.include_router(reconciliation_router)
    return application


app = create_app()
