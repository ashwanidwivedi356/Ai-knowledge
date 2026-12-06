"""Page-aware chunking.

Chunks never cross page boundaries, so every chunk maps to exactly one page and
citations like "Scholarship_Rules.pdf — Page 4" are always precise.
"""

import re
from dataclasses import dataclass

from app.rag.pdf_processor import PageText

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?:;])\s+|\n+")


@dataclass(frozen=True)
class TextChunk:
    page_number: int
    chunk_index: int
    text: str


def _split_units(text: str) -> list[str]:
    return [u.strip() for u in _SENTENCE_SPLIT.split(text) if u and u.strip()]


def chunk_pages(pages: list[PageText], chunk_size: int, overlap: int) -> list[TextChunk]:
    chunks: list[TextChunk] = []
    index = 0
    for page in pages:
        units = _split_units(page.text)
        current: list[str] = []
        current_len = 0
        for unit in units:
            # A single over-long sentence is hard-split.
            while len(unit) > chunk_size:
                head, unit = unit[:chunk_size], unit[chunk_size - overlap:]
                if current:
                    chunks.append(TextChunk(page.page_number, index, " ".join(current)))
                    index += 1
                    current, current_len = [], 0
                chunks.append(TextChunk(page.page_number, index, head))
                index += 1
            if current and current_len + len(unit) + 1 > chunk_size:
                chunks.append(TextChunk(page.page_number, index, " ".join(current)))
                index += 1
                # Carry trailing sentences forward as overlap.
                carried: list[str] = []
                carried_len = 0
                for prev in reversed(current):
                    if carried_len + len(prev) > overlap:
                        break
                    carried.insert(0, prev)
                    carried_len += len(prev) + 1
                current, current_len = carried, carried_len
            current.append(unit)
            current_len += len(unit) + 1
        if current:
            chunks.append(TextChunk(page.page_number, index, " ".join(current)))
            index += 1
    return chunks
