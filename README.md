# PolicyPilot AI

**PolicyPilot AI** is an AI-powered company policy assistant that enables employees to ask questions about company HR, leave, travel, and IT security policies and receive accurate, grounded answers with **document name and page-number citations**.

---

## Key Features

- **Role-Based Access Control (Single-Company):**
  - **Admin:** Upload and delete policy documents (`PDF`, `DOCX`, `TXT`), view document metrics, and provision employee accounts.
  - **Employee:** Query company policies via a real-time streaming AI chat workspace with persistent conversation history.
- **Hybrid RAG Pipeline (LangGraph):**
  - **Query Rewriting:** Resolves follow-up references using conversation history (last 10 messages of the active chat).
  - **Hybrid Retrieval + Reranking:** Combines Pinecone dense vector search (`jina-embeddings-v5-text-small`, 1024-dim) and keyword text search with Reciprocal Rank Fusion (RRF) and Pinecone hosted reranking (`bge-reranker-v2-m3`).
  - **Strict Guardrails:** Prompt-injection checks, Microsoft Presidio PII detection/redaction, and automated citation verification (`[Source: Document Name, Page: X]`).
- **Semantic Caching (Upstash Redis):**
  - Caches first-turn Q&A embeddings in Upstash Redis (`rediss://`) using cosine similarity matching and automatic invalidation on document upload/deletion.
- **Observability & Evaluation:**
  - Tracing and token usage tracking via **Langfuse**.
  - Retrieval evaluation (`Hit@1`, `Hit@3`, `Hit@5`, `MRR`) and RAGAS evaluation (`faithfulness`, `answer_relevancy`, `context_precision`, `context_recall`).

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.12, FastAPI, Uvicorn, SQLAlchemy (Async + `asyncpg`), PostgreSQL, PyJWT, Argon2 (`pwdlib`) |
| **AI / RAG** | LangGraph, LangChain, Groq LLM, Jina Embeddings API, Pinecone (Vector + Text + Rerank), Presidio Analyzer, Langfuse |
| **Caching** | Upstash Redis (`redis[hiredis]`) |
| **Document Parsing** | PyMuPDF (`fitz`), `python-docx` |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, React Router, Axios, `react-markdown`, Lucide React |

---

## Project Structure

```text
PolicyPilot/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers (documents, chat)
│   │   ├── Auth/           # JWT auth, dependencies, login & employee creation
│   │   ├── database/       # Async SQLAlchemy engine & session setup
│   │   ├── Evalution/      # Retrieval & RAGAS evaluation scripts
│   │   ├── models/         # User, Document, Chat, Message ORM models
│   │   ├── Prompt/         # System prompt with citation rules
│   │   ├── Rag/            # Extract, chunk, embed, Pinecone, retrieval, guardrails, cache, LangGraph
│   │   ├── schemas/        # Pydantic request/response schemas
│   │   ├── config.py       # Pydantic Settings
│   │   └── main.py         # FastAPI entry point & CORS config
│   ├── create_tables.py    # Initialize PostgreSQL tables
│   ├── Dockerfile          # Backend container configuration
│   └── requirements.txt    # Python dependencies
└── frontend/
    ├── src/
    │   ├── api/            # Axios client, auth/document/chat APIs, SSE stream reader
    │   ├── components/     # Reusable UI, layout, chat, citations, document modals
    │   ├── context/        # AuthContext & ToastContext
    │   ├── pages/          # LoginPage, Admin dashboard/docs/employees, Employee ChatPage
    │   ├── routes/         # ProtectedRoute & AppRoutes
    │   ├── types/          # TypeScript interfaces
    │   └── utils/          # Citation parser & date helpers
    ├── package.json
    └── vite.config.ts
```

---

## Environment Variables

### Backend (`backend/.env`)

```ini
DATABASE_URL=postgresql+asyncpg://<user>:<password>@<host>/<db>
SECRET_KEY=<jwt_secret_key>
PINECONE_API_KEY=<pinecone_api_key>
PINECONE_INDEX_NAME=<pinecone_index_name>
GROQ_API_KEY=<groq_api_key>
GROQ_MODEL=<groq_model_name>
JINA_API_KEY=<jina_api_key>
REDIS_URL=rediss://default:<upstash_read_write_token>@<upstash_host>:6379
REDIS_CACHE_THRESHOLD=0.72
REDIS_CACHE_TTL=86400
LANGFUSE_SECRET_KEY=<optional>
LANGFUSE_PUBLIC_KEY=<optional>
LANGFUSE_BASE_URL=https://us.cloud.langfuse.com
```

### Frontend (`frontend/.env`)

```ini
VITE_API_BASE_URL=http://127.0.0.1:8000
```

---

## Local Setup & Running

### 1. Backend

```bash
cd backend

# Create and activate virtual environment
python -m venv .venv312
.venv312\Scripts\activate   # Windows

# Install dependencies
pip install -r requirements.txt

# Create database tables
python create_tables.py

# Start FastAPI server
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Frontend

```bash
cd frontend

# Install dependencies
npm install

# Start Vite development server
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## API Overview

- **Auth:** `POST /api/auth/login` (OAuth2 form), `POST /api/auth/create-employee` (Admin), `GET /api/auth/me`
- **Documents (Admin):** `POST /api/documents/upload`, `GET /api/documents/`, `DELETE /api/documents/{document_id}`
- **Chat (Employee):** `POST /api/chat/`, `GET /api/chat/`, `GET /api/chat/{chat_id}/messages`, `POST /api/chat/{chat_id}/messages`, `POST /api/chat/{chat_id}/stream` (SSE), `DELETE /api/chat/{chat_id}`

---

## Evaluation

Run from the `backend/` directory:

```bash
# Retrieval evaluation (Hit@1, Hit@3, Hit@5, MRR)
python -m app.Evalution.retrival_eval

# Full RAGAS evaluation
python -m app.Evalution.collect_results
```
