# Demo video script (about 12 minutes)

**Before recording**
- Set `OPENAI_API_KEY` in `backend/.env` (`LLM_PROVIDER=openai`, `EMBEDDING_PROVIDER=openai`). Start from a fresh
  database: delete `backend/data/` or use a new SQLite path.
- `python scripts/seed_demo.py`, then start the backend (`python -m uvicorn app.main:app --port 8000`) and the
  frontend (`npm run dev`).
- Open tabs: the landing page, `demo/embed_demo.html`, and a terminal in `backend/`.
- Keep `sample_data/test_questions.json` open so you can copy questions from it.
- Do one dry run: ask A4, A5, B4 and B5 and check that the verdicts match the expected ones.

---

### 1. Introduction (0:00–0:45)
> "This is KnowledgeDesk, a multi-tenant assistant that organizations build from their own PDFs. The point isn't
> just chat over PDFs: questions that need a decision are split so the LLM handles language, deterministic
> System 1 models make the individual decisions in parallel, and application code combines them. Every answer
> cites a document and page."

### 2. Architecture (0:45–3:00)
Show the README's architecture diagram and the `/api/ask` sequence diagram.
- Frontend: React SPA for the dashboard and the public chat page; `widget.js` for embedding.
- Backend: FastAPI. Tenants come only from the JWT's user row (admin) or a server-side assistant-token lookup (public).
- Knowledge base: pypdf extraction by page → page-aware chunks → embeddings + BM25 → retrieval filtered by `organization_id` in SQL.
- LLM: four narrow tasks (analyze, extract rules, extract facts, write the answer), all returning validated JSON.
- System 1: Boolean, Choice, Score and Classification models, pure Python, typed, parallel.
- App logic: grounding check, three-valued aggregation, no-answer gate, citations, logging.

### 3. Registration and dashboard (3:00–4:00)
- Register "Demo College" live, which lands on the Knowledge Base page. Mention that the assistant and token were
  created at registration.
- Overview: stat cards and the getting-started checklist.

### 4. Upload and manage PDFs (4:00–5:30)
- Drag in `Scholarship_Rules.pdf`: progress bar, then the row with pages, size and passages.
- Show validation: upload a `.txt` file (error) and mention the 20-page / 10 MB / 10-document limits, which are
  enforced on the server.
- Replace a document, then delete it.

### 5. Assistant URL and embedding (5:30–6:45)
- Assistant page: the URL ("random token, no organization data, no dashboard access"), the iframe and script
  embed codes, the live preview.
- Paste the URL into `demo/embed_demo.html`: the inline iframe plus the floating button.

### 6. Questions with references (6:45–8:00)
In the embedded chat (log in as Greenfield or use the seeded URL):
- A1 "What are the library opening hours?" → answer + *Student_Handbook.pdf — Page 3*.
- A3 procedural → steps.
- A7 comparison → mention that the question was decomposed into one search per scholarship.
- A8 cafeteria menu → "could not find sufficient information". "The evidence gate decided there was nothing
  relevant, so the LLM was never asked to answer."

### 7. Multi-decision flow (8:00–10:30) — the core of the assignment
Ask **A4**: *"Am I eligible for the Merit Scholarship if I am in my second year, my CGPA is 8.5, and I already
receive a sports scholarship?"*
- Point at the decision card: four conditions — Met, Met, **Not met**, Unknown → Not eligible.
- Open **How this answer was produced** and walk through it:
  1. LLM: classified as an eligibility decision, target Merit Scholarship.
  2. Retrieval: organization-scoped.
  3. System 1 classification: evidence sufficient.
  4. LLM: rule extraction, producing *data* (attribute, operator, threshold, source quote), not a verdict.
  5. App: grounding check, so every rule is traceable to a page.
  6. LLM: fact extraction; attendance wasn't mentioned, so it's null and never guessed.
  7. System 1: N Boolean decisions in parallel, then Choice + Score in parallel.
  8. App: three-valued aggregation, where one hard FALSE decides.
  9. LLM: explains the verdict without re-deciding it.
- Ask **A6** (third year, CGPA 9.1): "Missing facts give *needs review* with a list of what to provide, not a guess."
- Optional: show `decision_execution_logs` rows, the audit trail.

### 8. Multi-tenant isolation (10:30–11:30)
- Nimbus's assistant: B4 parental leave → Eligible, with *Leave_Policy.pdf — Page 3*.
- Greenfield's assistant: ask the same parental-leave question → not found.
- Terminal: `python -m pytest tests/test_tenant_isolation.py -v`.

### 9. Tests and wrap-up (11:30–12:30)
- `python -m pytest`: 82 passing. Mention that it runs offline with real retrieval and the real decision engine.
- Usage page: counts, including "needs review".
- Close with two or three production improvements: pgvector, rules extracted at upload and approved by admins,
  background processing.
