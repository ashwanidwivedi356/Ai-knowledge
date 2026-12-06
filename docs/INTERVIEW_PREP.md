# Interview preparation

## 60-second explanation
A multi-tenant FastAPI + React app. An organization uploads PDFs. They're split per page into chunks, embedded,
and stored with the organization's id. Visitors use a public token URL to ask questions. The backend resolves the
token to the organization, retrieves only that organization's chunks with hybrid vector + BM25 search, and asks
an LLM to classify and decompose the question. If it needs a decision, the LLM extracts the rules from the
retrieved text as structured data and the user's facts as typed values. Then deterministic decision functions
check each rule in parallel, and code combines the results with three-valued logic. The LLM writes the final
answer from the passages and the verdict, and the app attaches page references it computes itself.

## Why each technology
| Choice | Reason |
|---|---|
| FastAPI + Pydantic | async I/O for LLM calls, typed request/response schemas, automatic Swagger docs |
| SQLAlchemy + Alembic | one model layer for SQLite (local) and PostgreSQL (Docker); versioned migrations |
| pypdf | pure Python, so it runs anywhere (PyMuPDF's native DLL was blocked on the development machine) and keeps the page structure |
| NumPy + rank-bm25 instead of a vector DB | ≤ a few hundred chunks per tenant; exact search is fast; isolation sits in one SQL `WHERE`; fewer moving parts |
| OpenAI JSON mode + Pydantic validation | structured outputs with one retry on invalid JSON |
| No LangChain/LangGraph | the pipeline is ~10 explicit steps; plain `async` code is easier to read, test and debug than a framework graph. `asyncio.gather` provides the parallelism |
| React + Vite + Tailwind | fast development, strict TypeScript |

## Likely questions and answers

**Why is RAG needed?** The LLM doesn't know the organization's private policies, and they change. Retrieval
supplies the current text, limits the answer to it, and gives us page-level citations.

**Why not let the LLM decide eligibility?** It isn't reproducible, can be talked into things, and tends to fill
gaps ("probably meets attendance"). Decisions must be auditable: each Boolean decision is logged with its input,
rule, source and outcome, and gives the same result every time.

**But the LLM still extracts the rules. Couldn't it hallucinate one?** Each rule must include a verbatim quote
from a labelled passage. `ground_policy` drops any rule whose quote isn't found in that passage (exact match or
≥80% token overlap). In production I'd extract rules at upload time and have an admin approve them.

**How does decomposition work?** `QuestionAnalysis` returns the question type, a target category, sub-questions
and search queries. Comparison questions search once per option. Decision questions become one Boolean task per
rule condition.

**How does parallel execution work?** Stage 1 runs `asyncio.gather` over `asyncio.to_thread(evaluate_condition, …)`,
one task per condition. Stage 2 runs Choice and the per-category Scores concurrently. Exceptions are caught per
task and become `ERROR`, so one failure doesn't sink the others. A test proves the concurrency with injected delays.

**How are results combined?** Three-valued logic: any FALSE → not eligible; otherwise any UNKNOWN/ERROR →
insufficient information (needs review, lists what's missing); otherwise eligible. FALSE outranks UNKNOWN
because one unmet hard requirement decides regardless of the unknowns.

**How are citations generated?** Passages are labelled S1…Sn in the prompt and the LLM returns the labels it
used. The server maps labels to `document_name — Page N` from the chunk rows. The model never writes a file name,
so it can't invent a citation. Chunks never cross pages, so each label maps to exactly one page.

**How do you avoid answering when the knowledge base lacks the information?** Three layers: (1) a Classification
model on retrieval scores (vector similarity plus keyword coverage). NONE returns the fixed message without an
LLM call. (2) The answer LLM can return `answerable=false`. (3) The prompt forbids outside knowledge.

**How is multi-tenancy enforced?** The organization never comes from the client: it's taken from the user's
database row (admin) or a token lookup (public). Every query filters by `organization_id`, including the
retrieval corpus query itself. Another tenant's document id returns 404. The tests cover cross-tenant retrieval,
answers, get/delete/replace, admin access with an assistant token, and a forged `organization_id` in the body.

**Token security?** Assistant tokens are 256-bit random values with no meaning, stored server-side. Regenerating
replaces the value, so the old URL dies immediately. They aren't JWTs, so they can't pass dashboard
authentication. Dashboard JWTs carry a `jti`; logout stores it in `revoked_tokens`.

**What happens if OpenAI is down?** `ResilientLanguageModel` catches `AIServiceError` per step, runs the local
heuristic model for that step, and the response is flagged `degraded`. Upload-time embedding failures return a
503 with a clear message, and nothing is half-stored.

**How would you scale it?** pgvector + HNSW and row-level security; background ingestion workers; Redis for rate
limits and caches; rules extracted once per document version; streaming answers; per-tenant usage quotas.

**What would you do differently with more time?** An admin rules editor (review extracted rules); conversation
memory so a visitor can answer "needs review" follow-ups; an evaluation harness against the real LLM; allowed
embed domains via CSP `frame-ancestors`.

## Honest caveats to state if asked
- "System 1" here is a custom deterministic Python engine, not an external framework such as Laya.
- The offline `local` LLM is regex-based and only covers common phrasings; it exists for tests and outage fallback.
- The automated tests use the offline providers. Run the sample questions against the real OpenAI model yourself before the interview, so you can speak to its behaviour.
- The JWT is stored in `localStorage` (acceptable for an MVP; httpOnly cookies in production).
