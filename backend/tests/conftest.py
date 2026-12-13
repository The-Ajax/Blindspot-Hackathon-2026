from collections.abc import Callable

import pymupdf
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def make_pdf() -> Callable[[int, bool], bytes]:
    def _make_pdf(page_count: int = 1, encrypted: bool = False) -> bytes:
        document = pymupdf.open()
        for page_number in range(page_count):
            page = document.new_page()
            page.insert_text((72, 72), f"Fictional test page {page_number + 1}")
        if encrypted:
            content = document.tobytes(
                encryption=pymupdf.PDF_ENCRYPT_AES_256,
                owner_pw="recorddiff-owner",
                user_pw="recorddiff-user",
            )
        else:
            content = document.tobytes()
        document.close()
        return content

    return _make_pdf
