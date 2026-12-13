"""Structured document comparison routes."""

from fastapi import APIRouter

from backend.app.schemas import ComparisonRequest, ComparisonResponse
from backend.app.services.comparison import compare_documents

router = APIRouter(prefix="/api", tags=["comparison"])


@router.post("/compare", response_model=ComparisonResponse)
def compare_extracted_documents(request: ComparisonRequest) -> ComparisonResponse:
    document_a, document_b = request.documents
    return compare_documents(document_a, document_b)
