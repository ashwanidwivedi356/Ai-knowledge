# Requirement checklist

Each requirement from the assignment brief, where it's implemented, and how it's verified.
"Test" refers to `backend/tests/`. "Live" means it was also exercised over real HTTP with the server running.

| # | Requirement | Status | Implementation | Verified by |
|---|---|---|---|---|
| 1 | Multi-tenant SaaS; each org has an isolated KB + assistant | ✅ | `organization_id` on every tenant table; `api/deps.py`, `rag/retriever.py` | `test_tenant_isolation.py` |
| 2 | Create account, log in, dashboard | ✅ | `/api/auth/*`, `AuthPages.tsx`, `DashboardLayout.tsx` | `test_auth.py`, live |
| 2 | Manage KB, assistant URL, embed code | ✅ | `KnowledgeBasePage.tsx`, `AssistantPage.tsx` | `test_documents.py`, `test_assistant.py` |
| 3 | Max 10 PDFs / 20 pages / 10 MB with meaningful errors | ✅ | `pdf_processor.py`, `document_service.py`, `routes.py` | `test_document_count_limit`, `test_rejects_pdf_over_20_pages`, `test_rejects_file_over_10_mb` |
| 3 | View, delete, replace documents | ✅ | `GET/DELETE/PUT /api/documents/{id}` | `test_delete_removes_…`, replace in `test_document_count_limit` |
| 3 | Knowledge processing with document + page reference | ✅ | page-aware chunker; chunk rows store `document_name` and `page_number` | `test_valid_upload_extracts_pages_and_chunks` |
| 3 | Unique assistant URL; token exposes nothing; works without login | ✅ | `security.generate_assistant_token`, `/assistant/:token` | `test_token_reveals_nothing…`, `test_public_info_endpoint` |
| 3 | Iframe or JS embed; dashboard provides the code | ✅ | `assistant_service.to_out`, `public/widget.js`, `demo/embed_demo.html` | `test_assistant_created_at_registration_with_embed_code`, live |
| 4 | Visitor chat, no account, sources like "File.pdf — Page 4" | ✅ | `PublicAssistantPage.tsx`, `ChatPanel.tsx`, `RetrievedChunk.citation_label` | `test_sample_question[*]` |
| 5 | Pipeline: tenant → retrieval → understanding → decision → answer + refs | ✅ | `services/ask_service.py` (returned as `pipeline` trace) | `test_multi_decision_question_pipeline_shape` |
| 6 | LLM understands and decomposes | ✅ | `llm/openai_model.analyze_question` → `QuestionAnalysis` | pipeline trace |
| 6 | Independent structured decisions, System 1 models | ✅ | `decision_engine/models.py` | `test_decision_engine.py` |
| 6 | Parallel processing of independent decisions | ✅ | `decision_engine/executor.py` (`asyncio.gather`) | `test_boolean_decisions_run_in_parallel` |
| 6 | Decisions combined into an overall result | ✅ | `decision_engine/aggregator.py` | `test_aggregation_*` |
| 6 | LLM turns the result into natural language | ✅ | `generate_answer` with DECISION RESULT block | A4/A5/B4/B5 |
| 7 | At least two decision types | ✅ (4) | Boolean, Choice, Score, Classification | `test_decision_engine.py` |
| 8 | Not a single LLM prompt; LLM / System 1 / app logic separated | ✅ | separate modules; trace labels each step's component | `test_multi_decision_question_pipeline_shape` |
| 9 | Grounded answers; explicit "not found"; no invention | ✅ | evidence gate, `answerable` flag, rule grounding check, app-side citations | A8, B7, X1, X2 |
| 10 | Direct / policy / procedural / multi-condition / comparison / no-answer | ✅ | `sample_data/test_questions.json` | `test_sample_question[*]` |
| 11 | `POST /api/ask` with token + question | ✅ | `routes.ask` | live + tests |
| 11 | Admin APIs authenticated; tokens validated server-side | ✅ | `get_current_user`, `resolve_public_token` | `test_admin_endpoints_require_authentication` |
| 11 | Private documents not exposed | ✅ | private storage dir, no download route | `test_no_public_route_serves_documents` |
| 11 | Assistant token can't access the dashboard | ✅ | tokens aren't JWTs | `test_assistant_token_cannot_access_admin_api` |
| 11 | Cross-org document retrieval impossible; isolation tested explicitly | ✅ | SQL-level filter | `test_tenant_isolation.py` (8 tests) |
| 12 | Dashboard: account, KB, assistant (URL, regenerate, embed), usage | ✅ | 4 dashboard pages | `test_regenerating_token_invalidates_the_old_one`, analytics tests |
| 13 | Errors: invalid PDF, limits, invalid token, empty question, no knowledge, LLM failure, decision failure, processing failure | ✅ | `core/errors.py` + per-case codes; resilient LLM; isolated decision errors; transactional upload | corresponding tests |
| 15A | Repo: source, `.env.example`, schema/migrations, sample data, README, no secrets | ✅ | `backend/.env.example`, `migrations/`, `sample_data/`, `.gitignore` | — |
| 15B | End-to-end working application | ✅ | — | live run: register → upload → URL → ask (CORS) → decision → regenerate → analytics → logout |
| 16 | Demo video | 📝 script | `docs/DEMO_SCRIPT.md` | **you record it** |
| 17 | README sections | ✅ | `README.md` | — |
| 18 | Test data: 2 orgs, 2–3 PDFs each, 10+ questions, 2+ multi-condition, 1+ multi-decision, 1+ unanswerable | ✅ | 2 orgs, 2 + 3 PDFs, 17 questions, 5 multi-condition, 2 unanswerable + 2 cross-tenant | `test_ask_pipeline.py` |

## Not verified in this environment
* **OpenAI path.** No API key was available. Its code is straightforward (`llm/openai_model.py`, prompts in
  `llm/prompts.py`), but run the sample questions with a real key before recording the demo.
* **Docker Compose.** Written but not run (Docker isn't installed on the development machine).
* **Frontend in a real browser.** It type-checks, builds, and its dev server served the pages, and every API call
  it makes was exercised over HTTP. Click through it once yourself.
