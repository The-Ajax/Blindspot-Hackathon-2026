"""In-memory validation for sensitive PDF uploads."""

import os
from pathlib import Path

import pymupdf
from fastapi import HTTPException, status

DEFAULT_MAX_UPLOAD_BYTES = 10 * 1024 * 1024
DEFAULT_MAX_PDF_PAGES = 10


def _positive_env_int(name: str, default: int) -> int:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        parsed = int(raw_value)
    except ValueError:
        return default
    return parsed if parsed > 0 else default


def max_upload_bytes() -> int:
    return _positive_env_int("MAX_UPLOAD_BYTES", DEFAULT_MAX_UPLOAD_BYTES)


def max_pdf_pages() -> int:
    return _positive_env_int("MAX_PDF_PAGES", DEFAULT_MAX_PDF_PAGES)


def upload_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
    )


def validate_upload_metadata(filename: str, content_type: str | None) -> None:
    if Path(filename).suffix.casefold() != ".pdf":
        raise upload_error(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_FILE_EXTENSION",
            "The uploaded file must have a .pdf extension.",
        )
    if content_type != "application/pdf":
        raise upload_error(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_CONTENT_TYPE",
            "The uploaded file must use the application/pdf content type.",
        )


def validate_pdf_content(content: bytes) -> int:
    """Validate bytes as a readable, unencrypted PDF and return its page count."""
    if not content:
        raise upload_error(
            status.HTTP_400_BAD_REQUEST,
            "EMPTY_FILE",
            "The uploaded PDF is empty.",
        )
    if not content.startswith(b"%PDF-"):
        raise upload_error(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_PDF_SIGNATURE",
            "The uploaded file does not have a valid PDF signature.",
        )

    try:
        document = pymupdf.open(stream=content, filetype="pdf")
    except (pymupdf.FileDataError, RuntimeError, ValueError):
        raise upload_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "MALFORMED_PDF",
            "The uploaded PDF could not be read.",
        ) from None

    try:
        if document.needs_pass:
            raise upload_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "ENCRYPTED_PDF",
                "Encrypted or password-protected PDFs are not supported.",
            )
        page_count = document.page_count
        if page_count < 1:
            raise upload_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "EMPTY_PDF",
                "The uploaded PDF must contain at least one page.",
            )
        page_limit = max_pdf_pages()
        if page_count > page_limit:
            raise upload_error(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "PAGE_LIMIT_EXCEEDED",
                f"The uploaded PDF exceeds the {page_limit}-page limit.",
            )
        return page_count
    finally:
        document.close()
