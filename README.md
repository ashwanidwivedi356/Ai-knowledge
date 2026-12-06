# KnowledgeDesk — AI Knowledge & Decision Assistant

A multi-tenant SaaS MVP. Organizations upload internal PDFs and get their own assistant: a public URL and embed
code that visitors use to ask questions. Answers are grounded in that organization's documents only, with
page-level references.

Questions that need a **decision** (for example, "Am I eligible for X given my situation?") are **not** answered
by the LLM alone:

* the **LLM** understands the question and turns text into structured data;
* deterministic **System 1 decision models** evaluate each rule independently and in parallel (Boolean, Choice, Score, Classification);
* **application logic** combines the results into a verdict;
* the **LLM** then explains that verdict in plain language, with sources.

```
Organization KB → Retrieval → LLM understand/decompose → Boolean/Choice/Score decisions (parallel)
               → Combined result (app logic) → LLM answer → Answer + "File.pdf — Page N"
```

---

## Contents
1. [Features](#features)
2. [Quick start (local)](#quick-start-local)
3. [Configuration](#configuration)
4. [Docker](#docker)
5. [Architecture](#architecture)
6. [Knowledge base & retrieval](#knowledge-base--retrieval)
7. [AI architecture: LLM + System 1](#ai-architecture-llm--system-1)
8. [Security & multi-tenant isolation](#security--multi-tenant-isolation)
9. [API reference](#api-reference)
10. [Testing](#testing)
11. [Sample data & test questions](#sample-data--test-questions)
12. [Demo walkthrough](#demo-walkthrough)
13. [Known limitations & production improvements](#known-limitations--production-improvements)

---

## Features

| Area | What's included |
|---|---|
| Accounts | Organization registration, login, logout (server-side token revocation), JWT-protected dashboard |
| Knowledge base | PDF upload with drag & drop and progress; list, replace and delete; limits enforced server-side: 10 PDFs/org, 20 pages/PDF, 10 MB/PDF; clear errors for invalid, corrupted, encrypted, empty or image-only PDFs and duplicate names |
| Processing | Page-level text extraction → cleaning → page-aware chunking → embeddings → indexed chunks tagged with `organization_id`, document and page |
| Assistant | Unique random token per organization; public URL (no login); regenerate token (old one stops working immediately); enable/disable; name and welcome message |
| Embedding | Iframe embed code **and** a floating-button JS widget (`widget.js`); external demo page in `demo/embed_demo.html` |
| Q&A | Hybrid retrieval (vector + BM25), decomposition into sub-queries, evidence gate, grounded answers with `File.pdf — Page N` references, explicit "not in knowledge base" answer |
| Decisions | Boolean, Choice, Score and Classification models; parallel execution; three-valued logic (TRUE/FALSE/UNKNOWN); missing facts are never guessed |
| Transparency | Every answer includes a pipeline trace showing which component (LLM / retrieval / System 1 / app logic) did what; the chat UI shows it under "How this answer was produced" |
| Analytics | Questions asked, answered, not in knowledge base, needs human review, decisions executed, question types, recent questions |
| Resilience | If an LLM call fails, that step falls back to a deterministic local model and the answer is flagged as degraded; one failing decision is isolated as ERROR → "needs review" |

---

## Quick start (local)

### Prerequisites
* Python **3.11+** (developed and tested with 3.14 on Windows)
* Node.js **20+** (tested with 22.21)
* Optional: an OpenAI API key. Without one the app runs fully offline using the local heuristic model (see [Configuration](#configuration)).

No database server is needed locally: SQLite is the default. PostgreSQL is used via Docker.

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then edit: set JWT_SECRET_KEY and OPENAI_API_KEY (or LLM_PROVIDER=local, EMBEDDING_PROVIDER=local)
python -m uvicorn app.main:app --reload --port 8000
```

API docs (Swagger UI): http://localhost:8000/docs

With SQLite and `AUTO_CREATE_TABLES=true` (the default in `.env.example`), tables are created on startup. To use
migrations instead (as Docker does):

```bash
python -m alembic upgrade head
```

### 2. Demo data (optional but recommended)

Creates the two demo organizations, uploads their sample PDFs, and prints their logins and assistant URLs:

```bash
cd backend
python scripts/seed_demo.py
```

| Organization | Login | Documents |
|---|---|---|
| Greenfield University | `admin@greenfield.example.com` / `Demo@12345` | Scholarship_Rules.pdf, Student_Handbook.pdf |
| Nimbus Technologies | `admin@nimbus.example.com` / `Demo@12345` | Leave_Policy.pdf, Remote_Work_Policy.pdf, Travel_Expense_Policy.pdf |

### 3. Frontend

```bash
cd frontend
npm install
cp .env.example .env          # VITE_API_URL=http://localhost:8000
npm run dev                   # http://localhost:5173
```

### 4. Embed demo
Open `demo/embed_demo.html` in a browser (straight from disk is fine) and paste an assistant URL from the
dashboard. The page shows both embed methods: an inline iframe and the floating widget.

> **Windows note:** if your machine blocks unsigned executables (Smart App Control / Application Control),
> launchers such as `uvicorn.exe` or `alembic.exe` may be refused. Use the `python -m ...` forms shown above,
> which avoid them.

---

## Configuration

All backend settings are environment variables (see `backend/.env.example`). The important ones:

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./data/app.db` | SQLAlchemy URL. PostgreSQL: `postgresql+psycopg://user:pass@host:5432/db` |
| `JWT_SECRET_KEY` | — | **Required.** Signs dashboard tokens. Startup fails in `production` if left at the default |
| `LLM_PROVIDER` | `openai` | `openai` = real LLM (falls back per step to `local` on API failure). `local` = offline deterministic model |
| `EMBEDDING_PROVIDER` | `openai` | `openai` (`text-embedding-3-small`) or `local` (hashing embedder) |
| `OPENAI_API_KEY` | empty | If empty, the app logs a warning and uses the local providers |
| `OPENAI_CHAT_MODEL` | `gpt-4o-mini` | Any chat model that supports JSON mode |
| `FRONTEND_URL` | `http://localhost:5173` | Used to build assistant URLs and embed code |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Origins allowed to call the API |
| `MAX_DOCUMENTS_PER_ORG` / `MAX_PAGES_PER_PDF` / `MAX_PDF_SIZE_MB` | 10 / 20 / 10 | Assignment limits |
| `MIN_VECTOR_SCORE`, `MIN_KEYWORD_COVERAGE` | 0.28 / 0.5 | Evidence thresholds for "not in knowledge base" |
| `ASK_RATE_LIMIT_PER_MINUTE` | 30 | Per assistant + client IP |

Frontend: `VITE_API_URL` (backend base URL).

**About the `local` provider.** This is a small rule-based stand-in for the LLM (keyword classification and
regular expressions for common rule and fact phrasings). It is used by the automated tests, for running the demo
without an API key, and as the per-step fallback during an LLM outage. It handles the sample documents well but
does **not** generalise like a real LLM. For real documents, use `LLM_PROVIDER=openai`. If you switch embedding
providers after uploading, the Knowledge Base page offers **Re-index now** (`POST /api/documents/reindex`).

---

## Docker

```bash
cp backend/.env.example backend/.env    # set JWT_SECRET_KEY and OPENAI_API_KEY
docker compose up --build
```

* Frontend: http://localhost:5173 (nginx serving the built SPA)
* Backend: http://localhost:8000 (runs `alembic upgrade head`, then uvicorn)
* PostgreSQL 16 with persistent volumes for data and uploads

To seed demo data inside the container: `docker compose exec backend python scripts/seed_demo.py`

> The Docker files were written but **not run** during development (Docker was not available on the
> development machine). The same code was verified end to end locally with SQLite, and the Alembic migration
> was verified to apply cleanly.

---

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        D[Dashboard SPA<br/>React + TS]
        V[Visitor chat<br/>/assistant/:token]
        E[External site<br/>iframe / widget.js]
    end
    E --> V
    D -- "JWT (admin APIs)" --> API
    V -- "POST /api/ask {token, question}" --> API

    subgraph Backend["FastAPI backend"]
        API[Routes + auth deps] --> DOC[Document service<br/>validate · extract · chunk · embed]
        API --> ASK[Ask pipeline<br/>orchestrator]
        ASK --> RET[Hybrid retriever<br/>vector + BM25, org-filtered]
        ASK --> LLM[Language model<br/>OpenAI / local fallback]
        ASK --> S1[System 1 decision engine<br/>Boolean · Choice · Score · Classification]
        ASK --> AGG[Aggregator<br/>app logic]
    end

    DOC --> DB[(PostgreSQL / SQLite<br/>orgs · users · assistants · documents ·<br/>chunks + embeddings · logs)]
    RET --> DB
    DOC --> FS[(Private file storage<br/>never served over HTTP)]
    LLM --> OAI[(OpenAI API)]
```

### Components

| Layer | Location | Responsibility |
|---|---|---|
| Frontend | `frontend/src` | Landing, register/login, dashboard (Overview, Knowledge Base, Assistant, Usage), public chat page, `public/widget.js` |
| API | `backend/app/api` | Routes, JWT auth dependency, tenant scoping, rate limiting |
| Services | `backend/app/services` | Auth, documents, assistant, analytics, and **`ask_service.py`** (the question pipeline) |
| RAG | `backend/app/rag` | PDF extraction (`pypdf`), cleaning, page-aware chunking, embedders, hybrid retriever |
| LLM | `backend/app/llm` | `LanguageModel` interface, OpenAI implementation, local implementation, resilient wrapper, prompts |
| Decision engine | `backend/app/decision_engine` | Pure, typed System 1 models, parallel executor, aggregator |
| Data | `backend/app/models`, `backend/migrations` | SQLAlchemy models, Alembic migration |

### Data model

```mermaid
erDiagram
    ORGANIZATION ||--o{ USER : has
    ORGANIZATION ||--|| ASSISTANT : has
    ORGANIZATION ||--o{ DOCUMENT : owns
    DOCUMENT ||--o{ DOCUMENT_CHUNK : "split into"
    ORGANIZATION ||--o{ DOCUMENT_CHUNK : "tagged with (denormalised)"
    ORGANIZATION ||--o{ QUESTION_LOG : receives
    QUESTION_LOG ||--o{ DECISION_EXECUTION_LOG : records
    ASSISTANT { string token UK "random, opaque" bool is_active }
    DOCUMENT { string filename string stored_filename int page_count int size_bytes string embedding_model }
    DOCUMENT_CHUNK { string organization_id FK string document_id FK int page_number text text json embedding }
    QUESTION_LOG { string status string question_type string verdict json citations int latency_ms }
    DECISION_EXECUTION_LOG { string decision_type string outcome json inputs json output float duration_ms }
```

`revoked_tokens` stores the JWT ids of logged-out sessions until they expire.

### API flow for `POST /api/ask`

```mermaid
sequenceDiagram
    participant V as Visitor
    participant API as FastAPI
    participant L as LLM
    participant R as Retriever
    participant S as System 1 engine
    V->>API: {token, question}
    API->>API: validate token → assistant → organization (server-side)
    API->>L: analyze question (type, target, sub-questions, search queries)
    API->>R: hybrid search, WHERE organization_id = :org (one query per sub-query)
    API->>S: Classification: is the evidence sufficient?
    alt no evidence
        API-->>V: "not in knowledge base" (no LLM answer call)
    else decision required
        API->>L: extract rules from passages (rules as data, each with a source quote)
        API->>API: grounding check: drop rules whose quote isn't in the cited passage
        API->>L: extract the user's facts for exactly those attributes (unknown → null)
        par one task per condition
            API->>S: Boolean decision c1
            API->>S: Boolean decision c2 … cN
        end
        par
            API->>S: Choice: which category applies
            API->>S: Score: support per category
        end
        API->>API: aggregate (three-valued) → verdict
    end
    API->>L: write answer from passages (+ verdict)
    API->>API: map passage labels → "File.pdf — Page N", log question + decisions
    API-->>V: answer, status, references, decision, pipeline trace
```

---

## Knowledge base & retrieval

1. **Validation** (`rag/pdf_processor.py`, `services/document_service.py`). The extension, empty files and size
   are checked before parsing (size is checked again while reading the stream, so an oversized upload is cut off
   early). Then: the `%PDF` signature, parseability, encryption, page count, at least one page with text, the
   per-organization document count, and duplicate names. Every failure returns a specific error code and a
   human-readable message.
2. **Extraction.** `pypdf` extracts text page by page, keeping the 1-based page number.
3. **Cleaning.** Unicode normalisation, re-joining words hyphenated across lines, collapsing whitespace.
4. **Chunking** (`rag/chunker.py`). Sentence-aware chunks of about 900 characters with about 150 characters of
   overlap. **Chunks never cross page boundaries**, so every chunk maps to exactly one page and citations are
   precise.
5. **Embedding.** OpenAI `text-embedding-3-small` (or the local hashing embedder), computed on
   `"<document title>\n<chunk>"`, L2-normalised.
6. **Indexing.** Each chunk row stores `organization_id`, `document_id`, `document_name`, `page_number`, its text,
   the embedding and the embedding model name. An upload is one transaction: if anything fails, nothing is
   stored and the saved file is removed. Deleting a document cascades to its chunks and deletes the file.
7. **Retrieval** (`rag/retriever.py`). The candidate set is loaded with `WHERE organization_id = :org`. Scoring
   combines cosine similarity (NumPy) with BM25 keyword scores, fused with Reciprocal Rank Fusion. Decomposed
   sub-queries (for example one per option in a comparison) are searched separately and merged.
8. **Evidence gate** (System 1 classification). SUFFICIENT / WEAK / NONE, from the top vector score and the share
   of the question's content words found in a chunk. NONE produces the fixed answer *"I could not find sufficient
   information in this organization's knowledge base to answer your question."* without calling the LLM. As a
   second safety net, the answer LLM can still set `answerable=false`.
9. **References.** The LLM reports which passage labels (`S1`, `S2`, …) it used. The application maps those labels
   to `File.pdf — Page N` itself, so the model cannot invent a citation.

**Why no separate vector database?** With the assignment's limits, one organization has at most a few hundred
chunks. Exact in-memory scoring over a tenant-filtered SQL result is fast, needs no extra infrastructure, and
makes isolation easy to verify. pgvector is the natural next step (see limitations).

---

## AI architecture: LLM + System 1

### Who does what

| Responsibility | Component | Why |
|---|---|---|
| Understand and classify the question; decompose it into sub-questions and search queries | **LLM** (`analyze_question`) | Language understanding is what LLMs are good at |
| Turn policy text into machine-checkable rules: `{attribute, operator, value, category, source, quote}` | **LLM** (`extract_policy`) | Reading prose. The rules are *data*, not decisions |
| Check that every rule is traceable to a retrieved passage | **App logic** (`ground_policy`) | Guards against hallucinated rules |
| Extract the user's facts for exactly the required attributes; missing → `null` | **LLM** (`extract_facts`) | Language understanding, constrained to a schema |
| Is condition *i* satisfied? → TRUE / FALSE / UNKNOWN | **System 1 Boolean model** | Deterministic, auditable, testable; never guesses |
| Which policy category applies? | **System 1 Choice model** | Ranks categories by evaluated status |
| How strongly does the policy support the outcome? | **System 1 Score model** | `support` = share of conditions met; `confidence` = share of conditions that could be evaluated |
| Is there enough evidence to answer at all? | **System 1 Classification model** | Cheap gate before any LLM answer call |
| Combine decisions → verdict; decide "needs review" | **App logic** (`aggregator.py`) | Business rules belong in code |
| Explain the verdict in natural language with sources | **LLM** (`generate_answer`) | Instructed to state the engine's verdict, not to re-decide it |

All LLM outputs are validated Pydantic models (JSON mode, one retry that feeds back the validation error).
Decision inputs and outputs are typed too (`decision_engine/schemas.py`).

### Decision types

* **Boolean.** Operators `eq, neq, gt, gte, lt, lte, in, not_in, is_true, is_false`, with type coercion
  ("INR 4,50,000" → 450000, "no" → False). A missing or uninterpretable value gives **UNKNOWN**, never a guessed
  TRUE or FALSE.
* **Choice.** If the user names a category, it is selected (or flagged as "not defined in the documents" rather
  than silently answering about another one). Otherwise it picks the best category: QUALIFIES > UNDETERMINED >
  EXCLUDED, then by number of conditions passed.
* **Score.** Support score and confidence per category, plus a band (STRONG / MODERATE / WEAK / NONE).
* **Classification.** Evidence sufficiency, used for no-answer handling.

### Parallel execution (`decision_engine/executor.py`)
* **Stage 1:** one Boolean decision per condition, run concurrently with `asyncio.gather` over worker threads. Each
  is independent, separately timed and logged. An exception in one becomes `ERROR` for that condition only.
* **Stage 2:** the Choice decision and one Score decision per category, concurrently (they depend on Stage 1, not
  on each other).
* **Stage 3:** aggregation.

The models are pure functions today, so parallelism matters most when a decision is backed by something slow
(a remote rules service or an ML model). A test injects a 300 ms delay per decision and asserts that the total
runtime is well under the sequential time.

### Aggregation (three-valued logic)
* any applicable condition FALSE → **NOT_ELIGIBLE** (one unmet hard requirement decides, whatever is unknown)
* otherwise any UNKNOWN or ERROR → **INSUFFICIENT_INFORMATION**, status `needs_review`, and the answer lists what to provide
* otherwise all TRUE → **ELIGIBLE**
* no applicable conditions → **NO_APPLICABLE_POLICY**

### Worked example
> *"Am I eligible for the Merit Scholarship if I am in my second year, my CGPA is 8.5, and I already receive a sports scholarship?"*

| Step | Output |
|---|---|
| LLM analyze | `eligibility_decision`, target "Merit Scholarship", requires_decision = true |
| Retrieval | Scholarship_Rules.pdf pages 2–4 (Greenfield only) |
| LLM rules | `year_of_study ≥ 2`, `cgpa ≥ 8.0`, `has_other_scholarship is_false`, `attendance_percent ≥ 75` (Merit); plus the Need-Based and Sports rules found in the same passages |
| Grounding | every rule's quote is found in its cited page |
| LLM facts | year_of_study = 2, cgpa = 8.5, has_other_scholarship = true, attendance_percent = null |
| Boolean ×N (parallel) | TRUE, TRUE, **FALSE**, UNKNOWN |
| Choice / Score | selected = Merit Scholarship; support 0.5, confidence 0.75 |
| Aggregate | **NOT_ELIGIBLE** (the Merit Scholarship cannot be combined with another scholarship) |
| LLM answer | explains the verdict, condition by condition, citing *Scholarship_Rules.pdf — Page 2* |

### Why not let the LLM decide?
LLM eligibility judgements can't be fully reproduced or audited, can be argued with by a persuasive prompt, and
tend to "fill in" missing facts. Here the rules are extracted once into structured data with a source quote, the
evaluation is plain code that gives the same answer every time, and every step is logged in
`decision_execution_logs`. An organization can show *why* an answer was given.

**About "System 1".** No external System 1 framework (such as Laya or TypeSafe Jev) is used. The decision engine is
a custom, clearly separated Python implementation of System 1-style models: fast, deterministic, narrow
decisions with typed inputs and outputs.

---

## Security & multi-tenant isolation

| Rule | Implementation |
|---|---|
| Tenant comes from a trusted source only | Admin requests: the organization is taken from the authenticated user's **database row** (not from a JWT claim or a request parameter). Public requests: only via a server-side assistant-token lookup. Extra fields such as `organization_id` in a request body are ignored (tested) |
| Every document and chunk carries `organization_id` | Denormalised onto `document_chunks` and indexed |
| Every retrieval is tenant-filtered | The corpus query itself has `WHERE organization_id = :org` (and joins documents of the same organization), so other tenants' chunks never reach the scoring code |
| No cross-tenant reads or writes | Every document lookup is `WHERE id = :id AND organization_id = :org`; another tenant's id behaves exactly like a missing one (404) |
| Admin APIs need authentication | Bearer JWT (HS256, `jti`, `exp`, `type`), checked against `revoked_tokens` on every request; logout revokes the token |
| Assistant tokens can't open the dashboard | They are opaque random strings (`ast_` + 256 bits), not JWTs, so JWT validation rejects them (tested) |
| Tokens reveal nothing | Random; they encode no organization, user or document information |
| Regenerating a token invalidates the old one | The token is replaced in place; the old value no longer resolves (tested) |
| Private documents are never exposed | Files are stored under `STORAGE_DIR/<org_id>/<uuid>.pdf`, outside any static route; no download endpoint exists; client file names are stripped of path components |
| Passwords | bcrypt; same error and similar timing for an unknown email and a wrong password |
| Abuse | Question length limit; per-assistant, per-IP rate limit on `/api/ask` |
| Errors | One error shape, `{"error": {"code", "message"}}`; stack traces and provider errors are logged server-side, never returned |

Isolation is explicitly tested in `backend/tests/test_tenant_isolation.py` (see [Testing](#testing)).

---

## API reference

Interactive docs: `http://localhost:8000/docs`. 🔒 = requires `Authorization: Bearer <JWT>`.

| Method | Path | Description |
|---|---|---|
| POST | `/api/auth/register` | Create organization + admin user + assistant; returns a JWT |
| POST | `/api/auth/login` | Returns a JWT |
| POST | `/api/auth/logout` 🔒 | Revokes the current JWT |
| GET | `/api/auth/me` 🔒 | Current user and organization |
| GET / PATCH | `/api/organization` 🔒 | Read / rename the organization |
| GET | `/api/documents` 🔒 | Documents, limits, remaining slots |
| POST | `/api/documents/upload` 🔒 | Multipart `file` (PDF) → validated, extracted, chunked, embedded |
| GET | `/api/documents/{id}` 🔒 | One document |
| PUT | `/api/documents/{id}` 🔒 | Replace a document with a new PDF (allowed at the 10-document limit) |
| DELETE | `/api/documents/{id}` 🔒 | Delete the document, its chunks and its file |
| POST | `/api/documents/reindex` 🔒 | Re-embed chunks made with a different embedding model |
| GET / PATCH | `/api/assistant` 🔒 | Assistant details, URL, iframe and script embed code / update name, welcome message, active flag |
| POST | `/api/assistant/regenerate-token` 🔒 | New token; the old URL stops working |
| GET | `/api/assistant/embed-code` 🔒 | `{assistant_url, iframe, script}` |
| GET | `/api/analytics/overview` 🔒 | Usage counts, question types, recent questions |
| GET | `/api/public/assistant/{token}` | Public: assistant name, organization name, welcome message |
| POST | `/api/ask` | Public: `{token, question}` → answer |
| GET | `/api/health` | Liveness + DB check |

`POST /api/ask` response (abridged):

```json
{
  "question_id": "…",
  "status": "answered | no_answer | needs_review",
  "answer": "Based on the information you provided, you are not eligible for Merit Scholarship. …",
  "question_type": "eligibility_decision",
  "references": [{"document_name": "Scholarship_Rules.pdf", "page_number": 2,
                  "citation": "Scholarship_Rules.pdf — Page 2", "snippet": "…"}],
  "decision": {
    "verdict": "NOT_ELIGIBLE", "target_category": "Merit Scholarship",
    "conditions": [{"requirement": "cgpa at least 8.0", "user_value": 8.5, "outcome": "TRUE",
                    "source": "Scholarship_Rules.pdf — Page 2"}],
    "choice": {"options": ["Merit Scholarship", "Need-Based Scholarship"], "selected": "Merit Scholarship"},
    "scores": [{"category": "Merit Scholarship", "support_score": 0.5, "confidence": 0.75, "band": "WEAK"}],
    "missing_information": ["attendance percent"], "parallel_tasks": 12
  },
  "pipeline": [{"step": "Decision engine", "component": "system1", "duration_ms": 3.1, "detail": "…"}],
  "degraded": false
}
```

Error codes include `invalid_file_type`, `invalid_pdf`, `corrupted_pdf`, `encrypted_pdf`, `empty_file`,
`no_text`, `file_too_large`, `too_many_pages`, `document_limit_reached`, `duplicate_document`,
`invalid_assistant_token`, `validation_error` (for example an empty question), `question_too_long`,
`rate_limited`, `invalid_credentials`, `token_revoked`, `token_expired`, `ai_service_unavailable`,
`pipeline_failed`.

---

## Testing

```bash
cd backend
python -m pytest
```

**87 tests, all passing.** They run the real application (routes, SQLite, PDF parsing, chunking, hybrid
retrieval, decision engine and the full `/api/ask` pipeline) with the offline `local` LLM and embedding
providers, so no network access or API key is needed. Nothing important is mocked. The exceptions are a
simulated LLM outage (to test the fallback) and injected slow or failing decisions (to test parallelism and
failure isolation).

| File | Covers |
|---|---|
| `test_auth.py` | register, login, wrong password, unknown email, duplicate email, validation, logout revocation, tampered JWT, admin endpoints require auth |
| `test_documents.py` | valid upload (pages, chunks, tenant tag), non-PDF, fake PDF, corrupted, empty, image-only, >10 MB, 21 pages, exactly 20 pages, 10-document limit + replace at limit, duplicate name, path-stripping, delete removes chunks and file, no public file route |
| `test_decision_engine.py` | every Boolean operator, text/membership, flags, UNKNOWN on missing data, Score bands, Choice (requested / best / undefined), Classification, aggregation rules, **parallel execution timing**, **failure isolation** |
| `test_ask_pipeline.py` | all 17 sample questions, multi-decision pipeline shape (components, sources, choice, scores), comparisons cover every compared option, the asked-for fact is returned, eligibility for an option the documents don't define is refused (not answered with another option's rules), greeting reply, empty question, overlong question, invalid token, empty knowledge base, analytics logging, LLM outage fallback |
| `test_tenant_isolation.py` | retrieval returns only own chunks, A can't answer from B's documents and vice versa, scoped listing, cross-tenant get/delete/replace → 404, assistant token rejected by admin APIs, `organization_id` in the body ignored, scoped analytics |
| `test_assistant.py` | token format, embed codes, token reveals nothing, public info endpoint, regeneration invalidates the old token, deactivation, settings updates, health |

Frontend: `npm run build` runs a strict TypeScript check and a production build.

---

## Sample data & test questions

* `sample_data/organization_a/` (Greenfield University): `Scholarship_Rules.pdf` (5 pages), `Student_Handbook.pdf` (4 pages)
* `sample_data/organization_b/` (Nimbus Technologies): `Leave_Policy.pdf` (4), `Remote_Work_Policy.pdf` (2), `Travel_Expense_Policy.pdf` (2)
* Regenerate them with `python backend/scripts/generate_sample_data.py` (a small dependency-free PDF writer, `scripts/simple_pdf.py`)
* `sample_data/test_questions.json`: 17 questions with expected status, source, text and verdict (used by the tests)

| # | Org | Type | Question | Expected |
|---|---|---|---|---|
| A1 | A | direct | What are the library opening hours? | answered, Student_Handbook.pdf |
| A2 | A | policy | Can the Merit Scholarship be combined with other scholarships? | answered |
| A3 | A | procedural | How do I apply for a scholarship? | answered (steps) |
| A4 | A | **multi-decision** | …second year, CGPA 8.5, already receive a sports scholarship? | NOT_ELIGIBLE |
| A5 | A | multi-condition | First-year, CGPA 7.2, family income INR 450,000 — Need-Based Scholarship? | ELIGIBLE |
| A6 | A | multi-condition, missing info | Third-year, CGPA 9.1 — Merit Scholarship? | INSUFFICIENT_INFORMATION → needs review |
| A7 | A | comparison | Compare the Merit Scholarship and the Need-Based Scholarship. | answered |
| A8 | A | not in KB | What is the cafeteria menu on Fridays? | no_answer |
| B1 | B | direct | What is the per diem for domestic travel? | answered, "3,000" |
| B2 | B | policy | How many unused annual leave days can be carried forward? | answered, "8" |
| B3 | B | procedural | How do I apply for leave? | answered, PeopleHub steps |
| B4 | B | **multi-decision** | 8 months, full-time, 20 weeks of parental leave? | ELIGIBLE |
| B5 | B | multi-condition | Joined 2 months ago, rating 4 — remote work? | NOT_ELIGIBLE |
| B6 | B | comparison | Difference between annual leave and sick leave? | answered |
| B7 | B | not in KB | Stock option vesting schedule? | no_answer |
| X1 | A | cross-tenant | Parental leave weeks (only in B's docs) | no_answer |
| X2 | B | cross-tenant | Merit Scholarship CGPA (only in A's docs) | no_answer |

---

## Demo walkthrough

A full 8–15 minute narration script is in [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md). Short version:

1. `python scripts/seed_demo.py`, start the backend and the frontend.
2. Register a new organization live, or log in as Greenfield. Show the Overview, then upload a PDF in the Knowledge
   Base and demonstrate a validation error (for example a `.txt` file or a 21-page PDF).
3. On the Assistant page, copy the URL and embed code, open `demo/embed_demo.html`, and paste the URL.
4. In the embedded chat, ask A1, A4 and A8. Expand **How this answer was produced** to show the LLM, retrieval,
   System 1 and app-logic steps.
5. Log in as Nimbus and ask X1 on Greenfield's assistant and B1 on Nimbus's to show isolation.
6. Run `python -m pytest tests/test_tenant_isolation.py -v`.

---

## Known limitations & production improvements

| Limitation | Production improvement |
|---|---|
| Documents are processed synchronously in the upload request (fine for 20 pages) | Background worker queue (Celery/RQ/Arq) with a `processing` status and polling |
| Embeddings are stored as JSON and scored in memory per tenant | PostgreSQL + pgvector (HNSW index) with row-level security on `organization_id` |
| Text PDFs only; scanned PDFs are rejected with a clear error | OCR (for example Tesseract or a document-AI service) |
| The local fallback model covers only common phrasings | Use it only as an outage fallback; add a second LLM provider |
| Policy extraction runs per question (with an in-memory cache) | Extract rules once at upload time into a reviewed, versioned rules table that admins can approve |
| Rate limiter and policy cache are in-process | Redis |
| JWT kept in `localStorage` | httpOnly secure cookie + CSRF protection; refresh tokens; SSO |
| One admin user per organization | Invitations and roles |
| No conversation memory (each question stands alone) | Session-scoped follow-ups, so a visitor can supply missing facts after "needs review" |
| Basic usage counts | Feedback buttons, a human-review queue, answer-quality evaluation sets, tracing (OpenTelemetry) |
| OpenAI path not exercised by the automated tests (they run offline) | A small nightly evaluation suite against the real LLM using `test_questions.json` |
| The iframe can be embedded on any site | Per-assistant allowed-domains list enforced with CSP `frame-ancestors` and an origin check |
