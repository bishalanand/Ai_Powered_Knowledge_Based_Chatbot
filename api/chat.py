
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from api.models import (
    ChatRequest,
    ChatResponse,
    SessionCreateRequest,
    SessionResponse,
    SessionDetailResponse,
)
from src.core.dependencies import get_current_user
from src.database.connection import get_db
from src.database.models import User, Document, ChatSession
from src.pipelines.rag_pipeline import build_rag_pipeline
from store import pipeline_cache

logger = logging.getLogger(__name__)

router = APIRouter()


# ---------- Create Chat Session ----------

@router.post(
    "/sessions",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED
)
def create_session(
    request: SessionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        document = None

        # Validate document ownership and processing status.
        if request.document_id is not None:
            document = db.execute(
                select(Document).where(
                    Document.id == request.document_id,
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
                    detail="Document is not ready for chat."
                )

        session = ChatSession(
            user_id=current_user.id,
            title=request.title or "New Chat",
            selected_document_id=document.id if document else None
        )

        db.add(session)
        db.commit()
        db.refresh(session)

        logger.info(
            "Chat session created: user_id=%s session_id=%s document_id=%s",
            current_user.id,
            session.id,
            session.selected_document_id
        )

        return session

    except HTTPException:
        raise

    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Database error while creating chat session: user_id=%s",
            current_user.id
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create chat session."
        )


# ---------- List User Chat Sessions ----------

@router.get(
    "/sessions",
    response_model=list[SessionResponse],
    status_code=status.HTTP_200_OK
)
def get_user_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        sessions = db.execute(
            select(ChatSession)
            .where(ChatSession.user_id == current_user.id)
            .order_by(ChatSession.updated_at.desc())
        ).scalars().all()

        logger.info(
            "Chat sessions retrieved: user_id=%s count=%s",
            current_user.id,
            len(sessions)
        )

        return sessions

    except SQLAlchemyError:
        logger.exception(
            "Database error while retrieving chat sessions: user_id=%s",
            current_user.id
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve chat sessions."
        )


# ---------- Get Individual Chat Session ----------

@router.get(
    "/sessions/{session_id}",
    response_model=SessionDetailResponse,
    status_code=status.HTTP_200_OK
)
def get_session_details(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        session = db.execute(
            select(ChatSession)
            .options(selectinload(ChatSession.selected_document))
            .where(
                ChatSession.id == session_id,
                ChatSession.user_id == current_user.id
            )
        ).scalar_one_or_none()

        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found."
            )

        logger.info(
            "Chat session details retrieved: user_id=%s session_id=%s",
            current_user.id,
            session_id
        )

        return session

    except HTTPException:
        raise

    except SQLAlchemyError:
        logger.exception(
            "Database error while retrieving session: user_id=%s session_id=%s",
            current_user.id,
            session_id
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve chat session."
        )


# ---------- Chat with PDF ----------

@router.post("/chat", response_model=ChatResponse)
def chatting(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    session = None

    # If a session is supplied, verify that it belongs to this user.
    if request.session_id is not None:
        session = db.execute(
            select(ChatSession).where(
                ChatSession.id == request.session_id,
                ChatSession.user_id == current_user.id
            )
        ).scalar_one_or_none()

        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found."
            )

    # Resolve the selected document.
    if request.document_id:
        try:
            document_uuid = UUID(request.document_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid document ID."
            )

    elif session and session.selected_document_id:
        document_uuid = session.selected_document_id

    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Select a document before asking a question."
        )

    # Verify document ownership.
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
            detail="Document is not ready for chat."
        )

    # Persist the selected document for this chat session.
    # Create a new session for the first question.
    if session is None:
        session = ChatSession(
            user_id=current_user.id,
            title=request.question[:255],
            selected_document_id=document.id
        )
        db.add(session)
        db.commit()
        db.refresh(session)

    # Update the selected document if the user changes it.
    elif session.selected_document_id != document.id:
        session.selected_document_id = document.id
        db.commit()

    # Cache is separated by both user and document.
    cache_key = (str(current_user.id), str(document.id))

    try:
        qa_chain = pipeline_cache.get(cache_key)

        if qa_chain is None:
            qa_chain = build_rag_pipeline(
                user_id=str(current_user.id),
                doc_id=str(document.id)
            )

            pipeline_cache[cache_key] = qa_chain

        result = qa_chain.invoke({
            "query": request.question
        })

        return ChatResponse(
            answer=result["result"],
            session_id=session.id
        )

    except Exception:
        logger.exception(
            "Chat processing failed: user_id=%s document_id=%s session_id=%s",
            current_user.id,
            document.id,
            session.id
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to process your question."
        )
