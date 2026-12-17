
from pydantic import BaseModel, Field, EmailStr, ConfigDict
from typing import Optional, List
from uuid import UUID
from datetime import datetime


# ---------- Authentication ----------

class UserRegister(BaseModel):
    name: Optional[str] = Field(None, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8)
    profession: Optional[str] = Field(None, max_length=100)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: UUID
    name: Optional[str] = None
    email: EmailStr
    profession: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- Upload ----------

class UploadResponse(BaseModel):
    message: str = Field(..., example="PDF uploaded successfully")
    document_id: str = Field(..., example="doc_12345")


# ---------- Document Listing ----------

class DocumentResponse(BaseModel):
    id: UUID
    original_filename: str
    status: str
    total_chunks: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------- Chat ----------

class ChatRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=3,
        example="What is curb space management?"
    )
    document_id: Optional[str] = None
    session_id: Optional[UUID] = None


class Source(BaseModel):
    page: Optional[int] = Field(None, example=3)
    content: Optional[str] = Field(None, example="Curb space is managed using...")


class ChatResponse(BaseModel):
    answer: str
    sources: Optional[List[Source]] = None
    session_id: Optional[UUID] = None


class ChatMessageResponse(BaseModel):
    id: UUID
    role: str
    content: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

# ---------- Chat Session Management ----------

class SessionCreateRequest(BaseModel):
    title: Optional[str] = Field(None, max_length=255)
    document_id: Optional[UUID] = None


class SessionUpdateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)


class SessionResponse(BaseModel):
    id: UUID
    title: Optional[str] = None
    selected_document_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SessionDetailResponse(SessionResponse):
    selected_document: Optional[DocumentResponse] = None


# ---------- Summary ----------

class SummaryRequest(BaseModel):
    document_id: str = Field(..., example="doc_12345")


class SummaryResponse(BaseModel):
    document_id: str
    summary: str
