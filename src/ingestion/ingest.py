
import os
import uuid
import logging
from datetime import datetime, timezone

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_pinecone import PineconeVectorStore

from src.config.config import settings
from src.database.connection import SessionLocal
from src.database.models import Document, DocumentProcessingCheckpoint


logger = logging.getLogger(__name__)


# Validate Pinecone configuration
if not settings.PINECONE_API_KEY or not settings.PINECONE_INDEX_NAME:
    raise ValueError("Pinecone configuration is missing.")


# Initialize embedding model
embeddings = HuggingFaceEmbeddings(
    model_name="sentence-transformers/all-MiniLM-L6-v2"
)


# PDF text splitter
splitter = RecursiveCharacterTextSplitter(
    chunk_size=800,
    chunk_overlap=150
)


def load_pdf_chunks(pdf_path: str):
    """Load a PDF and split its text into chunks."""

    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"{pdf_path} does not exist.")

    loader = PyPDFLoader(pdf_path)
    documents = loader.load()

    chunks = splitter.split_documents(documents)

    if not chunks:
        raise ValueError("No text could be extracted from the PDF.")

    return chunks


def ingest_pdf(
    pdf_path: str,
    user_id: uuid.UUID,
    document_id: uuid.UUID
):
    """Process a PDF and store its vectors in the user's Pinecone namespace."""

    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"{pdf_path} does not exist.")

    file_name = os.path.basename(pdf_path)

    # Separate Pinecone namespace for each user.
    namespace = f"user_{user_id.hex}"

    # Verify document ownership and update its status.
    with SessionLocal() as db:

        document = db.get(Document, document_id)

        if document is None or document.user_id != user_id:
            raise ValueError("Document does not belong to this user.")

        document.status = "processing"
        document.error_message = None

        db.commit()

    try:
        # Load and split PDF.
        chunks = load_pdf_chunks(pdf_path)

        # Add metadata to every chunk.
        for chunk in chunks:
            chunk.metadata["doc_id"] = str(document_id)
            chunk.metadata["user_id"] = str(user_id)
            chunk.metadata["source"] = file_name

        # Generate deterministic vector IDs.
        vector_ids = [
            str(uuid.uuid5(document_id, str(index)))
            for index in range(len(chunks))
        ]

        # Create checkpoint records in MySQL.
        with SessionLocal() as db:

            document = db.get(Document, document_id)

            document.total_chunks = len(chunks)

            # Clear previous checkpoint records for this document.
            db.query(DocumentProcessingCheckpoint).filter(
                DocumentProcessingCheckpoint.document_id == document_id
            ).delete(synchronize_session=False)

            for chunk_index, vector_id in enumerate(vector_ids):

                checkpoint = DocumentProcessingCheckpoint(
                    document_id=document_id,
                    chunk_index=chunk_index,
                    chunk_id=vector_id,
                    status="pending"
                )

                db.add(checkpoint)

            db.commit()

        # Connect to the user's Pinecone namespace.
        vector_store = PineconeVectorStore(
            index_name=settings.PINECONE_INDEX_NAME,
            embedding=embeddings,
            namespace=namespace
        )

        # Insert chunks and update their checkpoints.
        for chunk_index, chunk in enumerate(chunks):

            vector_store.add_documents(
                documents=[chunk],
                ids=[vector_ids[chunk_index]]
            )

            with SessionLocal() as db:

                checkpoint = db.query(
                    DocumentProcessingCheckpoint
                ).filter_by(
                    document_id=document_id,
                    chunk_index=chunk_index
                ).first()

                if checkpoint is None:
                    raise ValueError(
                        f"Checkpoint not found for chunk {chunk_index}."
                    )

                checkpoint.status = "completed"
                checkpoint.processed_at = datetime.now(
                    timezone.utc
                ).replace(tzinfo=None)

                db.commit()

        # Mark document ingestion as completed.
        with SessionLocal() as db:

            document = db.get(Document, document_id)

            document.status = "completed"
            document.total_chunks = len(chunks)
            document.error_message = None

            db.commit()

        logger.info(
            "Document ingestion completed: document_id=%s chunks=%s",
            document_id,
            len(chunks)
        )

        return {
            "doc_id": str(document_id),
            "file_name": file_name,
            "chunks": len(chunks)
        }

    except Exception as exc:

        # Mark document as failed.
        try:
            with SessionLocal() as db:

                document = db.get(Document, document_id)

                if document is not None:
                    document.status = "failed"
                    document.error_message = str(exc)[:1000]
                    db.commit()

        except Exception:
            logger.exception(
                "Could not update failed ingestion status: document_id=%s",
                document_id
            )

        logger.exception(
            "Document ingestion failed: document_id=%s",
            document_id
        )

        raise
