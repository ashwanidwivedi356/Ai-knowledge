from sqlalchemy import func, select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import DocumentChunk
from tests.conftest import SAMPLE_DIR, build_pdf, simple_pdf, upload


def test_valid_upload_extracts_pages_and_chunks(client, org):
    data = (SAMPLE_DIR / "organization_a" / "Scholarship_Rules.pdf").read_bytes()
    resp = upload(client, org["headers"], "Scholarship_Rules.pdf", data)
    assert resp.status_code == 201, resp.text
    doc = resp.json()
    assert doc["page_count"] == 5
    assert doc["chunk_count"] >= 5
    assert doc["status"] == "ready"

    listing = client.get("/api/documents", headers=org["headers"]).json()
    assert listing["document_count"] == 1
    assert listing["limits"] == {"max_documents": 10, "max_pages_per_pdf": 20, "max_pdf_size_mb": 10}
    assert listing["remaining_slots"] == 9

    with SessionLocal() as db:
        pages = set(db.scalars(select(DocumentChunk.page_number).where(DocumentChunk.document_id == doc["id"])))
        orgs = set(db.scalars(select(DocumentChunk.organization_id).where(DocumentChunk.document_id == doc["id"])))
    assert pages == {1, 2, 3, 4, 5}
    assert orgs == {org["organization_id"]}  # every chunk is tagged with its tenant


def test_rejects_non_pdf_extension(client, org):
    resp = upload(client, org["headers"], "notes.txt", b"hello")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "invalid_file_type"


def test_rejects_fake_pdf(client, org):
    resp = upload(client, org["headers"], "fake.pdf", b"this is not really a pdf")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "invalid_pdf"


def test_rejects_corrupted_pdf(client, org):
    resp = upload(client, org["headers"], "broken.pdf", b"%PDF-1.4\n" + b"\x00garbage" * 50)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] in {"corrupted_pdf", "empty_pdf"}


def test_rejects_empty_file(client, org):
    resp = upload(client, org["headers"], "empty.pdf", b"")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "empty_file"


def test_rejects_pdf_without_text(client, org):
    resp = upload(client, org["headers"], "blank.pdf", build_pdf([[""]]))
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "no_text"


def test_rejects_file_over_10_mb(client, org):
    data = b"%PDF-1.4\n" + b"0" * (10 * 1024 * 1024 + 10)
    resp = upload(client, org["headers"], "huge.pdf", data)
    assert resp.status_code == 413
    assert "10 MB" in resp.json()["error"]["message"]


def test_rejects_pdf_over_20_pages(client, org):
    resp = upload(client, org["headers"], "long.pdf", simple_pdf(pages=21))
    assert resp.status_code == 400
    body = resp.json()["error"]
    assert body["code"] == "too_many_pages"
    assert "21 pages" in body["message"]


def test_accepts_exactly_20_pages(client, org):
    assert upload(client, org["headers"], "twenty.pdf", simple_pdf(pages=20)).status_code == 201


def test_document_count_limit(client, org):
    limit = get_settings().max_documents_per_org
    for i in range(limit):
        assert upload(client, org["headers"], f"doc{i}.pdf", simple_pdf(text=f"Document number {i}.")).status_code == 201
    resp = upload(client, org["headers"], "one-too-many.pdf", simple_pdf())
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "document_limit_reached"

    # Replacing an existing document is still allowed at the limit.
    first = client.get("/api/documents", headers=org["headers"]).json()["documents"][0]
    replaced = client.put(f"/api/documents/{first['id']}", headers=org["headers"],
                          files={"file": ("replacement.pdf", simple_pdf(text="New version."), "application/pdf")})
    assert replaced.status_code == 200, replaced.text
    assert client.get("/api/documents", headers=org["headers"]).json()["document_count"] == limit


def test_duplicate_filename_rejected(client, org):
    assert upload(client, org["headers"], "same.pdf", simple_pdf()).status_code == 201
    resp = upload(client, org["headers"], "same.pdf", simple_pdf())
    assert resp.status_code == 409


def test_path_in_filename_is_stripped(client, org):
    resp = upload(client, org["headers"], "../../etc/evil.pdf", simple_pdf())
    assert resp.status_code == 201
    assert resp.json()["filename"] == "evil.pdf"


def test_delete_removes_document_chunks_and_file(client, org):
    doc = upload(client, org["headers"], "to-delete.pdf", simple_pdf(pages=3)).json()
    stored = list((get_settings().storage_dir / org["organization_id"]).glob("*.pdf"))
    assert stored

    assert client.delete(f"/api/documents/{doc['id']}", headers=org["headers"]).status_code == 204
    assert client.get(f"/api/documents/{doc['id']}", headers=org["headers"]).status_code == 404
    with SessionLocal() as db:
        remaining = db.scalar(select(func.count()).select_from(DocumentChunk)
                              .where(DocumentChunk.document_id == doc["id"]))
    assert remaining == 0
    assert not list((get_settings().storage_dir / org["organization_id"]).glob("*.pdf"))


def test_no_public_route_serves_documents(client, org):
    doc = upload(client, org["headers"], "private.pdf", simple_pdf()).json()
    for path in [f"/api/documents/{doc['id']}/download", f"/uploads/{org['organization_id']}",
                 f"/data/uploads/{org['organization_id']}"]:
        assert client.get(path).status_code in (401, 404, 405)
