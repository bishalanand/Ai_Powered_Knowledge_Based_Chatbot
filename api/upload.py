
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from fastapi.security import HTTPBearer

from api.models import UploadResponse, DocumentResponse
from src.core.dependencies import get_current_user
from src.database.connection import get_db
from src.database.models import User, Document
from src.ingestion.ingest import ingest_pdf

logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer()

router = APIRouter(
    dependencies=[Depends(bearer_scheme)]
)

# Project root directory
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Persistent upload directory
UPLOAD_FOLDER = PROJECT_ROOT / "data" / "uploads"


# --------------------------------------------------
# UPLOAD PDF
# --------------------------------------------------

@router.post(
    "/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED
)
async def upload_pdf(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    document_id = uuid.uuid4()

    # Validate filename
    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Filename is required."
        )

    original_filename = Path(file.filename.replace("\\", "/")).name

    if Path(original_filename).suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed."
        )

    # Each user gets a separate folder.
    # Each document gets a unique UUID filename.
    user_folder = UPLOAD_FOLDER / current_user.id.hex
    user_folder.mkdir(parents=True, exist_ok=True)

    file_path = user_folder / f"{document_id}.pdf"

    # Store the relative path in MySQL.
    storage_key = file_path.relative_to(PROJECT_ROOT).as_posix()

    try:
        # Read and validate the PDF signature.
        first_bytes = await file.read(5)

        if first_bytes != b"%PDF-":
            raise HTTPException(
                status_code=400,
                detail="Invalid PDF file."
            )

        # Create the database record before ingestion.
        document = Document(
            id=document_id,
            user_id=current_user.id,
            original_filename=original_filename,
            storage_key=storage_key,
            status="queued"
        )

        db.add(document)
        db.commit()
        db.refresh(document)

        # Save the PDF to persistent storage.
        with open(file_path, "wb") as output_file:
            output_file.write(first_bytes)

            while True:
                content = await file.read(1024 * 1024)

                if not content:
                    break

                output_file.write(content)

        # Start ingestion with the authenticated user's ID
        # and the document record created above.
        result = ingest_pdf(
            pdf_path=str(file_path),
            user_id=current_user.id,
            document_id=document.id
        )

        logger.info(
            "PDF uploaded successfully: user_id=%s document_id=%s",
            current_user.id,
            document.id
        )

        return UploadResponse(
            message="PDF uploaded and processed successfully.",
            document_id=result["doc_id"]
        )

    except HTTPException:
        raise

    except SQLAlchemyError:
        db.rollback()

        logger.exception(
            "Database error during PDF upload: user_id=%s",
            current_user.id
        )

        raise HTTPException(
            status_code=500,
            detail="Database error while uploading the PDF."
        )

    except Exception:
        logger.exception(
            "PDF upload or ingestion failed: user_id=%s document_id=%s",
            current_user.id,
            document_id
        )

        raise HTTPException(
            status_code=500,
            detail="PDF upload or processing failed."
        )

    finally:
        await file.close()


# --------------------------------------------------
# LIST USER DOCUMENTS
# --------------------------------------------------

@router.get(
    "/documents",
    response_model=list[DocumentResponse],
    status_code=status.HTTP_200_OK
)
def get_user_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        documents = (
            db.query(Document)
            .filter(Document.user_id == current_user.id)
            .order_by(Document.created_at.desc())
            .all()
        )

        logger.info(
            "Document list retrieved successfully: user_id=%s count=%s",
            current_user.id,
            len(documents)
        )

        return documents

    except SQLAlchemyError:
        logger.exception(
            "Database error while retrieving documents: user_id=%s",
            current_user.id
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve documents."
        )
