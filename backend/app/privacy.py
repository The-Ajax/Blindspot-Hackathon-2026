from __future__ import annotations

import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.formparsers import MultiPartParser

from backend.app.config import Settings


def configure_in_memory_multipart(settings: Settings) -> None:
    MultiPartParser.spool_max_size = settings.max_request_bytes + 1
    if hasattr(MultiPartParser, "max_part_size"):
        MultiPartParser.max_part_size = settings.max_request_bytes  # type: ignore[attr-defined]


def install_privacy_middleware(app: FastAPI, settings: Settings) -> None:
    @app.middleware("http")
    async def privacy_headers(request: Request, call_next):
        if request.method == "POST" and request.url.path == "/api/reconcile":
            length = request.headers.get("content-length")
            if length is None:
                return JSONResponse(
                    {"detail": "Content-Length is required for bounded in-memory uploads."},
                    status_code=411,
                )
            if not length.isdigit():
                return JSONResponse(
                    {"detail": "Invalid Content-Length header."}, status_code=400
                )
            if int(length) > settings.max_request_bytes:
                return JSONResponse(
                    {
                        "detail": (
                            "Upload exceeds the configured in-memory request limit "
                            f"of {settings.max_request_bytes} bytes."
                        )
                    },
                    status_code=413,
                )

        started = time.perf_counter()
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["X-RecordDiff-Persistence"] = "none-by-application"
        response.headers["X-RecordDiff-Processing-Ms"] = (
            f"{(time.perf_counter() - started) * 1000:.1f}"
        )
        return response
