"""Tenant-scoped hybrid retrieval: vector cosine + BM25, fused with Reciprocal Rank Fusion.

Tenant isolation is enforced in the SQL query itself: the corpus for a search is
loaded with `WHERE organization_id = :org_id`, so chunks from other organizations
never reach the scoring code. With the assignment's limits (10 PDFs x 20 pages)
an organization has at most a few hundred chunks, so exact in-memory scoring with
NumPy is fast and avoids running a separate vector database.
"""

from dataclasses import dataclass, field

import numpy as np
from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentChunk, DocumentStatus
from app.rag.embeddings import Embedder, embedding_input
from app.rag.text import tokenize

RRF_K = 60


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_name: str
    page_number: int
    text: str
    vector_score: float = 0.0
    keyword_score: float = 0.0  # BM25, normalised to 0..1 within the query
    keyword_coverage: float = 0.0  # share of the query's content words found in the chunk
    fused_score: float = 0.0
    matched_queries: list[str] = field(default_factory=list)

    @property
    def citation_label(self) -> str:
        return f"{self.document_name} — Page {self.page_number}"


@dataclass
class _Corpus:
    rows: list[DocumentChunk]
    matrix: np.ndarray
    tokens: list[set[str]]
    bm25: BM25Okapi


class HybridRetriever:
    def __init__(self, db: Session, embedder: Embedder):
        self.db = db
        self.embedder = embedder

    def _load_corpus(self, organization_id: str) -> _Corpus | None:
        stmt = (
            select(DocumentChunk)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.organization_id == organization_id,
                Document.organization_id == organization_id,
                Document.status == DocumentStatus.READY,
                DocumentChunk.embedding_model == self.embedder.model_name,
            )
            .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
        )
        rows = list(self.db.scalars(stmt))
        if not rows:
            return None
        matrix = np.asarray([r.embedding for r in rows], dtype=np.float32)
        tokenized = [tokenize(embedding_input(r.document_name, r.text)) for r in rows]
        return _Corpus(
            rows=rows,
            matrix=matrix,
            tokens=[set(t) for t in tokenized],
            bm25=BM25Okapi([t or ["_"] for t in tokenized]),
        )

    async def _score(self, corpus: _Corpus, query: str) -> list[RetrievedChunk]:
        query_vec = np.asarray((await self.embedder.embed([query]))[0], dtype=np.float32)
        cosine = corpus.matrix @ query_vec

        query_tokens = tokenize(query)
        bm25 = corpus.bm25.get_scores(query_tokens) if query_tokens else np.zeros(len(corpus.rows))
        bm25_max = float(np.max(bm25)) if len(bm25) and np.max(bm25) > 0 else 1.0
        unique_query_tokens = set(query_tokens)

        vector_rank = {int(i): r for r, i in enumerate(np.argsort(-cosine))}
        keyword_rank = {int(i): r for r, i in enumerate(np.argsort(-bm25))}

        results: list[RetrievedChunk] = []
        for i, row in enumerate(corpus.rows):
            coverage = (
                len(unique_query_tokens & corpus.tokens[i]) / len(unique_query_tokens)
                if unique_query_tokens
                else 0.0
            )
            fused = 1.0 / (RRF_K + vector_rank[i] + 1)
            if bm25[i] > 0:
                fused += 1.0 / (RRF_K + keyword_rank[i] + 1)
            results.append(
                RetrievedChunk(
                    chunk_id=row.id,
                    document_id=row.document_id,
                    document_name=row.document_name,
                    page_number=row.page_number,
                    text=row.text,
                    vector_score=round(float(cosine[i]), 4),
                    keyword_score=round(float(bm25[i]) / bm25_max, 4),
                    keyword_coverage=round(coverage, 4),
                    fused_score=fused,
                    matched_queries=[query],
                )
            )
        results.sort(key=lambda c: c.fused_score, reverse=True)
        return results

    async def search(self, organization_id: str, query: str, top_k: int) -> list[RetrievedChunk]:
        return await self.search_many(organization_id, [query], top_k)

    async def search_many(self, organization_id: str, queries: list[str], top_k: int) -> list[RetrievedChunk]:
        """Search several (sub-)queries and merge, keeping each chunk's best scores.

        Used after question decomposition: e.g. a comparison question is searched
        once per compared item so both sides are represented in the context.
        """
        corpus = self._load_corpus(organization_id)
        if corpus is None:
            return []
        merged: dict[str, RetrievedChunk] = {}
        for query in dict.fromkeys(q.strip() for q in queries if q and q.strip()):
            for chunk in (await self._score(corpus, query))[:top_k]:
                existing = merged.get(chunk.chunk_id)
                if existing is None:
                    merged[chunk.chunk_id] = chunk
                    continue
                existing.vector_score = max(existing.vector_score, chunk.vector_score)
                existing.keyword_score = max(existing.keyword_score, chunk.keyword_score)
                existing.keyword_coverage = max(existing.keyword_coverage, chunk.keyword_coverage)
                existing.fused_score += chunk.fused_score
                existing.matched_queries.append(query)
        ranked = sorted(merged.values(), key=lambda c: c.fused_score, reverse=True)
        return ranked[: max(top_k, top_k * min(len(queries), 2))]
