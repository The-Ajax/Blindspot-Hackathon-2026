"""Document upload and extraction routes."""

from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile, status

from backend.app.schemas import ExtractedDocument, Language
from backend.app.services.extraction import extract_document
from backend.app.utils.validation import (
    max_upload_bytes,
    upload_error,
    validate_pdf_content,
    validate_upload_metadata,
)

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/extract", response_model=ExtractedDocument)
async def extract_uploaded_document(
    file: Annotated[UploadFile, File(description="A Korean or English PDF")],
    language: Annotated[Language, Form()],
) -> ExtractedDocument:
    filename = file.filename or ""
    try:
        validate_upload_metadata(filename, file.content_type)
        byte_limit = max_upload_bytes()
        content = await file.read(byte_limit + 1)
        if len(content) > byte_limit:
            raise upload_error(
                status.HTTP_413_CONTENT_TOO_LARGE,
                "FILE_TOO_LARGE",
                f"The uploaded PDF exceeds the {byte_limit}-byte limit.",
            )
        validate_pdf_content(content)
        return extract_document(content, filename, language)
    finally:
        await file.close()
