import pypandoc

content = r"""# PDF Chatbot V2

A new, independently developed version of the AI-Powered Knowledge-Based PDF Chatbot. V2 is being built with persistent storage, user authentication, document ownership, and a foundation for multi-user RAG workflows.

> **Scope of this README:** This document records the V2 work completed through **Phase 3 only**. Later phases and planned features are intentionally not documented as completed.

---

## 1. Project Overview

The application allows users to upload PDF documents and interact with them through AI-powered summaries and question answering.

V2 improves the original implementation by introducing:

- A structured FastAPI backend.
- MySQL persistence for application data.
- SQLAlchemy models and Alembic database migrations.
- Secure password hashing and JWT-based authentication.
- User ownership checks for protected resources.
- User-specific document storage paths.
- User-specific Pinecone namespaces for vector isolation.
- Centralized configuration and application logging.

The original V1 implementation is preserved separately. V2 development takes place on its own Git branch.

## 2. Technology Stack

| Area | Technology |
|---|---|
| Backend API | Python, FastAPI |
| Data validation | Pydantic |
| Relational database | MySQL |
| ORM | SQLAlchemy |
| Database migrations | Alembic |
| Database driver | PyMySQL |
| Authentication | JWT using PyJWT |
| Password hashing | Argon2 through `pwdlib` |
| PDF loading | LangChain `PyPDFLoader` |
| Text splitting | `RecursiveCharacterTextSplitter` |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` |
| Vector database | Pinecone |
| LLM provider | Groq |
| Default LLM | `llama-3.1-8b-instant` |
| Frontend (existing project) | React, Vite |

## 3. Repository and Version Control

- Repository: `bishalanand/Ai_Powered_Knowledge_Based_Chatbot`
- V1 branch: `v1-separate`
- V2 development branch: `v2-development`

V1 should remain unchanged. V2 changes should be committed to the V2 branch.

## 4. V2 Project Structure

The following is the relevant structure established or used through Phase 3. Some existing V1-era modules remain in the repository and are being integrated into the V2 backend incrementally.

```text
Ai_Powered_Knowledge_Based_Chatbot/
│
├── main.py
├── requirement.txt
├── .env
│
├── api/
│   ├── models.py
│   ├── auth.py
│   ├── upload.py
│   ├── summary.py
│   └── chat.py
│
├── src/
│   ├── config/
│   │   └── config.py
│   │
│   ├── core/
│   │   ├── logging_config.py
│   │   ├── security.py
│   │   └── dependencies.py
│   │
│   ├── database/
│   │   ├── base.py
│   │   ├── connection.py
│   │   └── models.py
│   │
│   ├── ingestion/
│   │   └── ingest.py
│   │
│   ├── retrieval/
│   │   └── retriever.py
│   │
│   └── pipelines/
│       └── rag_pipeline.py
│
├── migrations/
├── rag-frontend/
├── data/
│   └── uploads/
├── logs/
├── store.py
└── .venv/
```

## 5. Phase 1 — Project Foundation and Configuration

### 5.1 V1 preservation and V2 setup

- Preserved the original implementation on `v1-separate`.
- Created and used `v2-development` for V2 work.
- Kept the V2 implementation separate so new architecture changes do not disturb V1.

### 5.2 Centralized configuration

Application settings are managed in:

```text
src/config/config.py
```

The configuration uses Pydantic Settings and reads values from the project's `.env` file.

Configuration includes:

- MySQL connection settings.
- Pinecone API key and index name.
- Groq API key and model name.
- JWT secret key and algorithm.
- JWT access-token expiration.

The default Groq model is `llama-3.1-8b-instant`, and the configured access-token lifetime is 30 minutes.

**Security:** `.env` contains secrets and must not be committed to Git. Use a separate environment file or environment variables for each deployment environment. Never put real API keys or JWT secrets in this README.

### 5.3 Database connection

The database connection is implemented in:

```text
src/database/connection.py
```

- SQLAlchemy is used for database access.
- PyMySQL is used as the MySQL driver.
- The connection URL uses the `mysql+pymysql` dialect.
- A `get_db()` dependency provides database sessions to API endpoints.

### 5.4 Centralized logging

Logging configuration is maintained in:

```text
src/core/logging_config.py
```

Application logs are written under:

```text
logs/app.log
```

The logs directory and generated log files are excluded from Git.

---

## 6. Phase 2 — Database Design and Migrations

### 6.1 Database

The V2 MySQL database is:

```text
pdf_chatbot_v2
```

SQLAlchemy models are maintained in:

```text
src/database/models.py
```

Alembic is used to track and apply schema changes.

### 6.2 Database models

#### User

Stores account information.

| Field | Purpose |
|---|---|
| `id` | UUID primary key |
| `name` | Optional user's name |
| `email` | Unique, indexed email address |
| `password_hash` | Hashed password; plaintext passwords are not stored |
| `profession` | Optional profession |
| `profile_picture` | Optional profile-picture reference |
| `created_at` | Creation timestamp |
| `updated_at` | Last-update timestamp |

A user has relationships with their documents and chat sessions.

#### Document

Stores PDF metadata and its ownership.

| Field | Purpose |
|---|---|
| `id` | UUID primary key |
| `user_id` | Owner's user ID |
| `original_filename` | Original uploaded filename |
| `storage_key` | Relative path/key used to locate the stored PDF |
| `status` | Processing state; initially `queued` |
| `total_chunks` | Number of chunks produced during ingestion |
| `error_message` | Processing error information, when applicable |
| `created_at` | Creation timestamp |
| `updated_at` | Last-update timestamp |

The document is linked to its owner through `user_id`.

#### ChatSession

Stores a user's conversation session.

| Field | Purpose |
|---|---|
| `id` | UUID primary key |
| `user_id` | Owner of the session |
| `title` | Session title |
| `selected_document_id` | Optional selected document |
| `created_at` | Creation timestamp |
| `updated_at` | Last-update timestamp |

The selected-document foreign key is nullable and uses `ON DELETE SET NULL`.

#### ChatMessage

Stores messages belonging to a chat session.

| Field | Purpose |
|---|---|
| `id` | UUID primary key |
| `session_id` | Related chat session |
| `role` | Message role, such as user or assistant |
| `content` | Message text |
| `created_at` | Message timestamp |

The table and relationship are part of the database foundation. Full message-history API behavior is not claimed as complete in this phase.

#### DocumentProcessingCheckpoint

Tracks chunk-level ingestion progress.

| Field | Purpose |
|---|---|
| `id` | UUID primary key |
| `document_id` | Related document |
| `chunk_index` | Chunk position |
| `chunk_id` | Vector/chunk identifier |
| `status` | Processing state |
| `error_message` | Error information, when applicable |
| `processed_at` | Processing timestamp |
| `created_at`, `updated_at` | Record timestamps |

A unique constraint is defined for the combination of `document_id` and `chunk_index`.

### 6.3 Alembic migrations

The following migrations were created and applied during database setup:

| Revision | Change |
|---|---|
| `b6feb44648aa` | Created users and documents |
| `487fbb968c6d` | Added chat and document-processing models |
| `438fba9891c3` | Added selected document to chat sessions |
| Later password-hash migration | Added `password_hash` to users |

The `password_hash` column was verified in MySQL as a non-null `VARCHAR(255)` column.

Do not recreate or reapply these migrations unnecessarily. Use a new Alembic revision for future schema changes.

---

## 7. Phase 3 — Authentication and Backend Authorization

Phase 3 introduced account registration, login, JWT authentication, and protected backend endpoints.

### 7.1 Password security

Security utilities are maintained in:

```text
src/core/security.py
```

Implemented functions:

- `hash_password(password)` — hashes a password using the configured Argon2 password hasher.
- `verify_password(plain_password, hashed_password)` — verifies a submitted password against its stored hash.
- `create_access_token(data, expires_delta=None)` — creates a signed JWT.
- `verify_access_token(token)` — validates and decodes a JWT; invalid or expired tokens are rejected.

Passwords are never stored in plaintext. The JWT secret is read from environment configuration and must remain private.

### 7.2 Authentication schemas

Request and response schemas are defined in:

```text
api/models.py
```

Authentication schemas include:

- `UserRegister`
- `UserLogin`
- `UserResponse`
- `TokenResponse`

The registration schema validates email addresses and requires a password of at least eight characters. User responses expose safe account fields and do not return `password_hash`.

### 7.3 Authentication endpoints

Authentication routes are implemented in:

```text
api/auth.py
```

The router uses the `/auth` prefix.

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/auth/register` | Registers a new user |
| `POST` | `/auth/login` | Authenticates a user and returns an access token |
| `GET` | `/auth/me` | Returns the currently authenticated user's profile |

#### Registration behavior

- Normalizes the email address by trimming whitespace and converting it to lowercase.
- Checks whether the email is already registered.
- Returns HTTP `409 Conflict` for an existing email.
- Hashes the password before saving the user.
- Commits the user record to MySQL.
- Returns a safe `UserResponse`, not the password or password hash.
- Rolls back the transaction when a database error occurs.

#### Login behavior

- Normalizes the email address.
- Verifies the password against the stored Argon2 hash.
- Returns a generic HTTP `401 Unauthorized` response when the email or password is incorrect.
- Creates a JWT whose `sub` claim contains the user's UUID as a string.
- Returns an access token with bearer token type.

### 7.4 Current-user dependency

Protected routes use:

```text
src/core/dependencies.py
```

The `get_current_user` dependency:

1. Reads the bearer token from the Authorization header.
2. Rejects missing, invalid, or expired tokens.
3. Decodes the JWT and validates its `sub` claim.
4. Converts the user ID to a UUID.
5. Looks up the user in MySQL.
6. Rejects the request if the user no longer exists.
7. Returns the authenticated `User` database object.

Authentication failures return HTTP `401`. Database errors during authentication are logged and handled without exposing internal database details.

### 7.5 Document ownership and upload protection

The upload route has been updated to require an authenticated user.

The upload implementation in:

```text
api/upload.py
```

performs the following operations:

- Requires the current authenticated user.
- Validates the uploaded file's PDF extension and PDF signature.
- Generates a UUID for the document.
- Creates a user-specific upload directory:

  ```text
  data/uploads/<user_uuid_without_hyphens>/
  ```

- Saves the PDF using its generated document UUID as the stored filename.
- Saves a relative `storage_key` in the database.
- Creates a `Document` record associated with the authenticated user's ID.
- Starts ingestion with the PDF path, user ID, and document ID.
- Returns the document ID in the upload response.

The original filename is retained as metadata; the generated UUID is used for the stored file name.

### 7.6 User-specific vector namespace

The ingestion workflow uses a Pinecone namespace based on the authenticated user's UUID:

```text
user_<user_uuid_without_hyphens>
```

This separates each user's vectors at the namespace level.

Chunk metadata includes:

- `doc_id`
- `user_id`
- `source`

Vector IDs are generated deterministically from the document UUID and chunk index using UUID5.

The ingestion workflow updates the document's processing status and records chunk-level checkpoints. The current implementation is an initial ingestion workflow; fully resumable ingestion, retry handling, and production-grade batch processing are not claimed as completed.

### 7.7 API integration

The authentication router is registered in `main.py` alongside the existing upload, summary, and chat routers.

The configured frontend development CORS origins are:

- `http://localhost:5173`
- `http://127.0.0.1:5173`

CORS allows credentials, methods, and headers for the development setup. Production CORS settings must be restricted to the deployed frontend origin.

---

## 8. Running the Backend Locally

These are the general development commands from the project root. Activate the existing virtual environment first.

### Windows PowerShell

```powershell
.\.venv\Scripts\Activate.ps1
```

### Windows Command Prompt

```cmd
.venv\Scripts\activate
```

Install project dependencies if the environment has not already been prepared:

```bash
pip install -r requirement.txt
```

Run the FastAPI development server:

```bash
uvicorn main:app --reload
```

Open the interactive API documentation at:

```text
http://127.0.0.1:8000/docs
```

Ensure MySQL, Pinecone, and required environment variables are configured before testing endpoints.

---

## 9. Authentication and Upload Testing

Use the Swagger UI at `/docs` or an API client.

### Suggested verification sequence

1. Call `POST /auth/register` with a valid email and password.
2. Confirm the user record is created in MySQL.
3. Confirm `password_hash` contains a hash, not the original password.
4. Register the same email again and confirm the duplicate is rejected.
5. Call `POST /auth/login` with the registered credentials.
6. Copy the returned access token.
7. Use the Swagger **Authorize** control and provide the token. Enter the token itself; the Swagger bearer scheme adds the `Bearer` prefix.
8. Call `GET /auth/me` and confirm the authenticated user's profile is returned.
9. Call the protected upload endpoint with the token and a valid PDF.
10. Confirm the PDF is stored under the user's upload directory and a document record is created with the correct `user_id`.

### Expected authentication outcomes

| Scenario | Expected result |
|---|---|
| Valid registration | User is created |
| Duplicate email | `409 Conflict` |
| Valid login | Access token returned |
| Incorrect email/password | `401 Unauthorized` |
| Valid token on `/auth/me` | `200 OK` with safe user profile |
| Missing token on protected route | `401 Unauthorized` |
| Invalid or expired token | `401 Unauthorized` |

Actual endpoint behavior should be re-tested after code changes.

---

## 10. Current Status Through Phase 3

| Area | Status |
|---|---|
| V1 preservation and V2 branch | Completed |
| Centralized configuration | Implemented |
| MySQL connection | Implemented |
| SQLAlchemy database models | Implemented |
| Alembic migrations through password hash | Applied and verified |
| Centralized logging | Implemented |
| Password hashing and verification | Tested |
| JWT creation and verification | Tested |
| User registration | Implemented |
| User login | Implemented |
| Current-user authentication dependency | Implemented |
| `/auth/me` endpoint | Tested successfully |
| Authenticated upload flow | Implemented and checked by the developer |
| User-specific file directory | Implemented |
| User-specific Pinecone namespace | Implemented in ingestion |
| Summary endpoint end-to-end verification | Not yet recorded as complete |
| Chat/session end-to-end verification | Not yet recorded as complete |
| Cross-user isolation testing | Not yet recorded as complete |
| Frontend authentication integration | Not part of the completed phases documented here |

**Important:** “Implemented” does not automatically mean every edge case has passed end-to-end testing. The next validation work is to test summary and chat access, verify document/vector persistence, and confirm that one user cannot access another user's documents or chat sessions.

---

## 11. Security and Repository Notes

- Never commit `.env`, API keys, database passwords, or JWT secrets.
- Keep password hashes out of API responses and logs.
- Keep protected endpoints dependent on `get_current_user`.
- Always scope document and session database queries by the authenticated user's ID.
- Never trust a user-supplied document or session ID without checking ownership.
- Keep Pinecone retrieval within the authenticated user's namespace.
- Store uploaded files using generated identifiers rather than trusting user-provided paths.
- Keep logs free of passwords, bearer tokens, and secrets.
- Do not modify the preserved V1 branch while implementing V2.

---

## 12. Phase 3 Completion Boundary

This README intentionally stops at Phase 3: foundation, database, authentication, authorization groundwork, and authenticated upload/ingestion integration.

It does not claim that the following are complete:

- Full chat-message persistence and conversation-history APIs.
- Complete summary and chat endpoint verification.
- Comprehensive two-user isolation testing.
- Crash-safe resumable ingestion and production retry mechanisms.
- Advanced cross-document retrieval and retrieval-quality evaluation.
- Complete-document hierarchical summarization.
- Frontend login and registration integration.
- Production deployment and operations.

These items should be documented only after they are implemented and tested.
"""

output_path = "/mnt/data/v2readme.md"
pypandoc.convert_text(
    content,
    to="md",
    format="md",
    outputfile=output_path,
    extra_args=["--standalone"]
)
print(f"Created: {output_path}")
