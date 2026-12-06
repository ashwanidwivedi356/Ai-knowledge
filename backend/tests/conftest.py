"""Test configuration.

The tests run the real application: FastAPI routes, SQLAlchemy + SQLite, PDF parsing,
chunking, hybrid retrieval, the decision engine and the full /api/ask pipeline.
The only substitutions are offline providers (configured, not mocked):
  * LLM_PROVIDER=local        -> deterministic heuristic language model
  * EMBEDDING_PROVIDER=local  -> deterministic hashing embedder
so the suite needs no network access or API key.
"""

import os
import sys
import tempfile
import uuid
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="akda-tests-"))
os.environ.update({
    "ENVIRONMENT": "test",
    "DATABASE_URL": f"sqlite:///{(_TMP / 'test.db').as_posix()}",
    "STORAGE_DIR": str(_TMP / "uploads"),
    "LLM_PROVIDER": "local",
    "EMBEDDING_PROVIDER": "local",
    "OPENAI_API_KEY": "",
    "JWT_SECRET_KEY": "test-secret-key-for-pytest-only-0123456789",
    "ASK_RATE_LIMIT_PER_MINUTE": "10000",
    "LOG_LEVEL": "WARNING",
})

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
SAMPLE_DIR = REPO_ROOT / "sample_data"
sys.path.insert(0, str(BACKEND_DIR / "scripts"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from generate_sample_data import ORGANIZATIONS  # noqa: E402
from simple_pdf import build_pdf  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def register(client: TestClient, org_name: str) -> dict:
    email = f"admin-{uuid.uuid4().hex[:10]}@example.com"
    resp = client.post("/api/auth/register", json={
        "organization_name": org_name, "full_name": "Test Admin", "email": email, "password": "Passw0rd!123"})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    return {"email": email, "password": "Passw0rd!123", "headers": {"Authorization": f"Bearer {body['access_token']}"},
            "organization_id": body["organization"]["id"]}


def upload(client: TestClient, headers: dict, filename: str, data: bytes):
    return client.post("/api/documents/upload", headers=headers,
                       files={"file": (filename, data, "application/pdf")})


def simple_pdf(pages: int = 1, text: str = "Sample policy text for testing.") -> bytes:
    return build_pdf([[f"# Page {i + 1}", text] for i in range(pages)])


@pytest.fixture
def org(client):
    """A fresh, empty organization."""
    return register(client, f"Org {uuid.uuid4().hex[:6]}")


@pytest.fixture(scope="session")
def demo_orgs(client):
    """Organization A (Greenfield University) and B (Nimbus Technologies) with their sample PDFs."""
    result = {}
    for folder, (name, documents) in ORGANIZATIONS.items():
        account = register(client, name)
        for filename in documents:
            resp = upload(client, account["headers"], filename, (SAMPLE_DIR / folder / filename).read_bytes())
            assert resp.status_code == 201, resp.text
        assistant = client.get("/api/assistant", headers=account["headers"]).json()
        account["token"] = assistant["token"]
        result[folder] = account
    return result


def ask(client: TestClient, token: str, question: str):
    return client.post("/api/ask", json={"token": token, "question": question})
