
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import SummaryRequest, SummaryResponse
from src.core.dependencies import get_current_user
from src.database.connection import get_db
from src.database.models import User, Document
from src.ingestion.ingest import load_pdf_chunks
from src.summarization.pdf_explainer import generate_pdf_summary

logger = logging.getLogger(__name__)

router = APIRouter()

PROJECT_ROOT = Path(__file__).resolve().parents[1]
UPLOAD_FOLDER = (PROJECT_ROOT / "data" / "uploads").resolve()


@router.post("/summary", response_model=SummaryResponse)
def summary_generator(
    request: SummaryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # Verify document ID format.
    from uuid import UUID

    try:
        document_uuid = UUID(request.document_id)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid document ID."
        )

    # Verify that this document belongs to the authenticated user.
    document = db.execute(
        select(Document).where(
            Document.id == document_uuid,
            Document.user_id == current_user.id
        )
    ).scalar_one_or_none()

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found."
        )

    if document.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is not ready for summary generation."
        )

    file_path = (PROJECT_ROOT / document.storage_key).resolve()

    # Ensure the stored path stays inside the upload directory.
    if not file_path.is_relative_to(UPLOAD_FOLDER):
        logger.error("Invalid document storage path: %s", document.id)

        raise HTTPException(
            status_code=500,
            detail="Invalid document storage location."
        )

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Stored PDF file was not found."
        )

    try:
        # Chunks exist only temporarily during summary generation.
        docs = load_pdf_chunks(str(file_path))
        summary = generate_pdf_summary(docs)

        del docs

        return SummaryResponse(
            document_id=str(document.id),
            summary=summary
        )

    except Exception:
        logger.exception(
            "Summary generation failed: document_id=%s",
            document.id
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to generate document summary."
        )
