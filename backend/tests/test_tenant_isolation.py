"""Explicit multi-tenant isolation tests (assignment section 11)."""

import asyncio

from app.db.session import SessionLocal
from app.rag.embeddings import get_embedder
from app.rag.retriever import HybridRetriever
from tests.conftest import ask, register


def _retrieve(org_id: str, query: str):
    with SessionLocal() as db:
        return asyncio.run(HybridRetriever(db, get_embedder()).search(org_id, query, top_k=20))


def test_retrieval_only_returns_own_organization_chunks(demo_orgs):
    a, b = demo_orgs["organization_a"], demo_orgs["organization_b"]
    a_docs = {"Scholarship_Rules.pdf", "Student_Handbook.pdf"}
    b_docs = {"Leave_Policy.pdf", "Remote_Work_Policy.pdf", "Travel_Expense_Policy.pdf"}

    # Ask each tenant's retriever about the OTHER tenant's topic: nothing foreign may come back.
    a_hits = _retrieve(a["organization_id"], "parental leave weeks full-time employees")
    b_hits = _retrieve(b["organization_id"], "merit scholarship minimum CGPA")
    assert a_hits and {h.document_name for h in a_hits} <= a_docs
    assert b_hits and {h.document_name for h in b_hits} <= b_docs


def test_assistant_a_cannot_answer_from_b_documents(client, demo_orgs):
    a, b = demo_orgs["organization_a"], demo_orgs["organization_b"]
    question = "What is the per diem for domestic travel?"
    from_b = ask(client, b["token"], question).json()
    from_a = ask(client, a["token"], question).json()
    assert from_b["status"] == "answered" and "3,000" in from_b["answer"]
    assert from_a["status"] == "no_answer"
    assert "3,000" not in from_a["answer"]
    assert all(not r["citation"].startswith("Travel_Expense_Policy.pdf") for r in from_a["references"])


def test_assistant_b_cannot_answer_from_a_documents(client, demo_orgs):
    a, b = demo_orgs["organization_a"], demo_orgs["organization_b"]
    question = "What are the library opening hours?"
    assert ask(client, a["token"], question).json()["status"] == "answered"
    assert ask(client, b["token"], question).json()["status"] == "no_answer"


def test_document_listing_is_scoped(client, demo_orgs):
    a, b = demo_orgs["organization_a"], demo_orgs["organization_b"]
    a_names = {d["filename"] for d in client.get("/api/documents", headers=a["headers"]).json()["documents"]}
    b_names = {d["filename"] for d in client.get("/api/documents", headers=b["headers"]).json()["documents"]}
    assert a_names == {"Scholarship_Rules.pdf", "Student_Handbook.pdf"}
    assert b_names == {"Leave_Policy.pdf", "Remote_Work_Policy.pdf", "Travel_Expense_Policy.pdf"}


def test_cannot_read_or_delete_other_organizations_document(client, demo_orgs):
    attacker = register(client, "Attacker Org")
    victim_doc = client.get("/api/documents", headers=demo_orgs["organization_b"]["headers"]).json()["documents"][0]

    assert client.get(f"/api/documents/{victim_doc['id']}", headers=attacker["headers"]).status_code == 404
    assert client.delete(f"/api/documents/{victim_doc['id']}", headers=attacker["headers"]).status_code == 404
    replace = client.put(f"/api/documents/{victim_doc['id']}", headers=attacker["headers"],
                         files={"file": ("x.pdf", b"%PDF-1.4 fake", "application/pdf")})
    assert replace.status_code in (400, 404)
    # still there for its owner
    owner = demo_orgs["organization_b"]["headers"]
    assert client.get(f"/api/documents/{victim_doc['id']}", headers=owner).status_code == 200


def test_assistant_token_cannot_access_admin_api(client, demo_orgs):
    token = demo_orgs["organization_a"]["token"]
    for path in ["/api/documents", "/api/assistant", "/api/analytics/overview", "/api/auth/me"]:
        resp = client.get(path, headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 401, path


def test_organization_id_in_request_is_ignored(client, demo_orgs):
    """A visitor cannot pick a tenant: extra fields such as organization_id have no effect."""
    a, b = demo_orgs["organization_a"], demo_orgs["organization_b"]
    resp = client.post("/api/ask", json={"token": a["token"], "organization_id": b["organization_id"],
                                         "question": "What is the per diem for domestic travel?"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "no_answer"


def test_analytics_are_scoped(client, demo_orgs):
    fresh = register(client, "Fresh Analytics Org")
    overview = client.get("/api/analytics/overview", headers=fresh["headers"]).json()
    assert overview["total_questions"] == 0 and overview["recent_questions"] == []
