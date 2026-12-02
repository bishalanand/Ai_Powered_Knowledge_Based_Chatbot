
import os
import uuid
import logging
from datetime import datetime

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_pinecone import PineconeVectorStore
from pinecone import Pinecone

from src.config.config import settings
from src.database.connection import SessionLocal
from src.database.models import Document, DocumentProcessingCheckpoint

logger = logging.getLogger(__name__)

if not settings.PINECONE_API_KEY or not settings.PINECONE_INDEX_NAME:
    raise ValueError("Pinecone configuration is missing.")

pc = Pinecone(api_key=settings.PINECONE_API_KEY)

embeddings = HuggingFaceEmbeddings(
    model_name="sentence-transformers/all-MiniLM-L6-v2"
)


def ingest_pdf(
    pdf_path: str,
    user_id: uuid.UUID,
    document_id: uuid.UUID
):
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"{pdf_path} does not exist")

    file_name = os.path.basename(pdf_path)

    # Each user gets an isolated Pinecone namespace.
    namespace = f"user_{user_id.hex}"

    with SessionLocal() as db:
        document = db.get(Document, document_id)

        if document is None:
            raise ValueError("Document record does not exist.")

        if document.user_id != user_id:
            raise PermissionError(
                "Document does not belong to this user."
            )

        document.status = "processing"
        document.error_message = None
        db.commit()

    try:
        loader = PyPDFLoader(pdf_path)
        documents = loader.load()

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=800,
            chunk_overlap=150
        )

        chunks = splitter.split_documents(documents)

        if not chunks:
            raise ValueError("No text could be extracted from the PDF.")

        # Stable metadata and vector IDs.
        for index, chunk in enumerate(chunks):
            chunk.metadata["doc_id"] = str(document_id)
            chunk.metadata["user_id"] = str(user_id)
            chunk.metadata["source"] = file_name

        vector_ids = [
            str(uuid.uuid5(document_id, str(index)))
            for index in range(len(chunks))
        ]

        index = pc.Index(settings.PINECONE_INDEX_NAME)

        # Remove previous vectors for this document only.
        index.delete(
            filter={"doc_id": str(document_id)},
            namespace=namespace
        )

        with SessionLocal() as db:
            document = db.get(Document, document_id)
            document.total_chunks = len(chunks)

            # Recreate checkpoints for this ingestion attempt.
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

        vector_store = PineconeVectorStore(
            index_name=settings.PINECONE_INDEX_NAME,
            embedding=embeddings,
            namespace=namespace
        )

        # Process chunks individually so each completed chunk is checkpointed.
        for chunk_index, chunk in enumerate(chunks):
            vector_id = vector_ids[chunk_index]

            vector_store.add_documents(
                documents=[chunk],
                ids=[vector_id]
            )

            with SessionLocal() as db:
                checkpoint = db.query(
                    DocumentProcessingCheckpoint
                ).filter_by(
                    document_id=document_id,
                    chunk_index=chunk_index
                ).first()

                checkpoint.status = "completed"
                checkpoint.processed_at = datetime.utcnow()
                db.commit()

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
        with SessionLocal() as db:
            document = db.get(Document, document_id)

            if document:
                document.status = "failed"
                document.error_message = str(exc)[:1000]
                db.commit()

        logger.exception(
            "Document ingestion failed: document_id=%s",
            document_id
        )
        raise
