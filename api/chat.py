
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from api.models import (
    ChatRequest,
    ChatResponse,
    ChatMessageResponse,
    SessionUpdateRequest,
    SessionCreateRequest,
    SessionResponse,
    SessionDetailResponse,
)
from src.core.dependencies import get_current_user
from src.database.connection import get_db
from src.database.models import User, Document, ChatSession, ChatMessage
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



# ---------- Rename Chat Session ----------

@router.patch(
    "/sessions/{session_id}",
    response_model=SessionResponse,
    status_code=status.HTTP_200_OK
)
def rename_session(
    session_id: UUID,
    request: SessionUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        session = db.execute(
            select(ChatSession).where(
                ChatSession.id == session_id,
                ChatSession.user_id == current_user.id
            )
        ).scalar_one_or_none()

        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found."
            )

        new_title = request.title.strip()

        if not new_title:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Session title cannot be empty."
            )

        session.title = new_title
        session.updated_at = func.now()

        db.commit()
        db.refresh(session)

        logger.info(
            "Chat session renamed: user_id=%s session_id=%s",
            current_user.id,
            session_id
        )

        return session

    except HTTPException:
        raise

    except SQLAlchemyError:
        db.rollback()

        logger.exception(
            "Database error while renaming session: user_id=%s session_id=%s",
            current_user.id,
            session_id
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to rename chat session."
        )


# ---------- Delete Chat Session ----------

@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        session = db.execute(
            select(ChatSession).where(
                ChatSession.id == session_id,
                ChatSession.user_id == current_user.id
            )
        ).scalar_one_or_none()

        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found."
            )

        db.delete(session)
        db.commit()

        logger.info(
            "Chat session deleted: user_id=%s session_id=%s",
            current_user.id,
            session_id
        )

        return None

    except HTTPException:
        raise

    except SQLAlchemyError:
        db.rollback()

        logger.exception(
            "Database error while deleting session: user_id=%s session_id=%s",
            current_user.id,
            session_id
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete chat session."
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


# ---------- Get Chat Message History ----------

@router.get(
    "/sessions/{session_id}/messages",
    response_model=list[ChatMessageResponse],
    status_code=status.HTTP_200_OK
)
def get_session_messages(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        # Verify that the session belongs to the authenticated user.
        session = db.execute(
            select(ChatSession.id).where(
                ChatSession.id == session_id,
                ChatSession.user_id == current_user.id
            )
        ).scalar_one_or_none()

        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found."
            )

        # Retrieve messages in chronological order.
        messages = db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(
                ChatMessage.created_at.asc(),
                ChatMessage.id.asc()
            )
        ).scalars().all()

        logger.info(
            "Chat history retrieved: user_id=%s session_id=%s message_count=%s",
            current_user.id,
            session_id,
            len(messages)
        )

        return messages

    except HTTPException:
        raise

    except SQLAlchemyError:
        logger.exception(
            "Database error while retrieving chat history: user_id=%s session_id=%s",
            current_user.id,
            session_id
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve chat history."
        )


# ---------- Chat with PDF ----------

@router.post("/chat", response_model=ChatResponse)
def chatting(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    session = None

    # 1. Validate existing session ownership.
    if request.session_id is not None:
        try:
            session = db.execute(
                select(ChatSession).where(
                    ChatSession.id == request.session_id,
                    ChatSession.user_id == current_user.id
                )
            ).scalar_one_or_none()

        except SQLAlchemyError:
            logger.exception(
                "Database error while validating session: user_id=%s session_id=%s",
                current_user.id,
                request.session_id
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to validate chat session."
            )

        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chat session not found."
            )

    # 2. Resolve the selected document.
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

    # 3. Verify document ownership.
    try:
        document = db.execute(
            select(Document).where(
                Document.id == document_uuid,
                Document.user_id == current_user.id
            )
        ).scalar_one_or_none()

    except SQLAlchemyError:
        logger.exception(
            "Database error while validating document: user_id=%s document_id=%s",
            current_user.id,
            document_uuid
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to validate document."
        )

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

    # 4. Create a session for the first question if necessary.
    if session is None:
        session = ChatSession(
            user_id=current_user.id,
            title=request.question[:255],
            selected_document_id=document.id
        )

        try:
            db.add(session)
            db.commit()
            db.refresh(session)

            logger.info(
                "New chat session created during chat: user_id=%s session_id=%s",
                current_user.id,
                session.id
            )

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

    # 5. Update the selected document if it has changed.
    elif session.selected_document_id != document.id:
        try:
            session.selected_document_id = document.id
            db.commit()

            logger.info(
                "Session document updated: session_id=%s document_id=%s",
                session.id,
                document.id
            )

        except SQLAlchemyError:
            db.rollback()
            logger.exception(
                "Database error while updating session document: session_id=%s",
                session.id
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to update selected document."
            )

    # 6. Retrieve or build the user/document-specific RAG pipeline.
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

        answer = result["result"]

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

    # 7. Persist both messages in one database transaction.
    try:
        user_message = ChatMessage(
            session_id=session.id,
            role="user",
            content=request.question
        )

        assistant_message = ChatMessage(
            session_id=session.id,
            role="assistant",
            content=answer
        )

        db.add_all([
            user_message,
            assistant_message
        ])

        # Message insertion alone does not update the session row.
        session.updated_at = func.now()

        db.commit()

        logger.info(
            "Chat messages saved: user_id=%s session_id=%s",
            current_user.id,
            session.id
        )

    except SQLAlchemyError:
        db.rollback()

        logger.exception(
            "Failed to persist chat messages: user_id=%s session_id=%s",
            current_user.id,
            session.id
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The answer was generated, but unable to save the conversation."
        )

    return ChatResponse(
        answer=answer,
        session_id=session.id
    )
