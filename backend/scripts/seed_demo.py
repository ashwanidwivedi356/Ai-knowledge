"""Create the two demo organizations and load their sample PDFs.

    python scripts/seed_demo.py

Idempotent: existing demo accounts are reused and already-uploaded documents are skipped.
Uses the same services as the API, against the database configured in .env.
"""

import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR / "scripts"))

from sqlalchemy import select  # noqa: E402

from app import models  # noqa: E402, F401
from app.core.config import get_settings  # noqa: E402
from app.core.errors import ConflictError  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models import Assistant, User  # noqa: E402
from app.rag.embeddings import get_embedder  # noqa: E402
from app.schemas.common import RegisterRequest  # noqa: E402
from app.services.auth_service import register_organization  # noqa: E402
from app.services.document_service import DocumentService  # noqa: E402
from generate_sample_data import ORGANIZATIONS, OUT_DIR, write_all  # noqa: E402

DEMO_PASSWORD = "Demo@12345"
DEMO_EMAILS = {"organization_a": "admin@greenfield.example.com", "organization_b": "admin@nimbus.example.com"}


async def main() -> None:
    settings = get_settings()
    if settings.auto_create_tables:
        Base.metadata.create_all(engine)
    if not all((OUT_DIR / folder / name).exists() for folder, (_, docs) in ORGANIZATIONS.items() for name in docs):
        write_all()

    embedder = get_embedder()
    print(f"Embedding model: {embedder.model_name}\n")
    with SessionLocal() as db:
        for folder, (org_name, documents) in ORGANIZATIONS.items():
            email = DEMO_EMAILS[folder]
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                user, _ = register_organization(db, RegisterRequest(
                    organization_name=org_name, full_name="Demo Admin", email=email, password=DEMO_PASSWORD))
            service = DocumentService(db, settings, embedder)
            for filename in documents:
                try:
                    await service.upload(user.organization_id, filename, (OUT_DIR / folder / filename).read_bytes())
                    print(f"  uploaded {filename}")
                except ConflictError:
                    print(f"  {filename} already present")
            token = db.scalar(select(Assistant.token).where(Assistant.organization_id == user.organization_id))
            print(f"{org_name}\n  login:     {email} / {DEMO_PASSWORD}\n"
                  f"  assistant: {settings.frontend_url.rstrip('/')}/assistant/{token}\n")


if __name__ == "__main__":
    asyncio.run(main())
