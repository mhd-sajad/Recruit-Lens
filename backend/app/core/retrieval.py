"""Searches one resume by meaning and by keyword, in memory.

A search is built from the passages of a single resume, so it cannot return anyone else's text.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import bm25s
import numpy as np

from app.core.embeddings import BaseEmbedder
from app.core.passages import Passage, units

# Below this similarity, and with no shared word, a passage is not about the question.
# shortcut: chosen by hand for MiniLM, set it from labelled pairs in checkpoint 10.
MIN_SIMILARITY = 0.35
RRF_K = 60


@dataclass(frozen=True)
class Hit:
    passage: Passage
    similarity: float
    keyword_score: float


class ResumeSearch:
    """Hybrid search over the passages of one resume."""

    def __init__(self, passages: Sequence[Passage], embedder: BaseEmbedder) -> None:
        self.passages = list(passages)
        self._embedder = embedder
        if self.passages:
            texts = [f"{p.section}: {p.text}" for p in self.passages]
            self._vectors = embedder.embed_texts(texts)
            self._bm25 = bm25s.BM25()
            self._bm25.index(bm25s.tokenize(texts, show_progress=False), show_progress=False)

    def search(self, query: str, top_k: int = 5, closest: bool = False) -> list[Hit]:
        """Best passages first. Empty when none is clearly about the query, unless `closest` is set."""
        if not self.passages or not query.strip():
            return []
        similarity = self._vectors @ self._embedder.embed_query(query)
        keyword = np.zeros(len(self.passages))
        words = bm25s.tokenize([query], show_progress=False, return_ids=False)[0]
        if words:
            keyword = self._bm25.get_scores(words)

        # Reciprocal rank fusion. A passage with no shared word gets no keyword credit.
        fused = np.zeros(len(self.passages))
        for scores, floor in ((similarity, -np.inf), (keyword, 0.0)):
            for rank, i in enumerate(np.argsort(-scores, kind="stable")):
                if scores[i] > floor:
                    fused[i] += 1 / (RRF_K + rank + 1)
        ranked = [
            Hit(self.passages[i], float(similarity[i]), float(keyword[i]))
            for i in np.argsort(-fused, kind="stable")
        ]
        if not closest:
            ranked = [h for h in ranked if h.similarity >= MIN_SIMILARITY or h.keyword_score > 0]
        return ranked[:top_k]

    def closest_line(self, query: str) -> tuple[int, int, float] | None:
        """The line closest in meaning: its start, end and similarity."""
        spans = [
            (p, a, b)
            for h in self.search(query, top_k=3)
            for p in [h.passage]
            for a, b in units(p.text)
        ]
        if not spans:
            return None
        vectors = self._embedder.embed_texts([p.text[a:b] for p, a, b in spans])
        scores = vectors @ self._embedder.embed_query(query)
        best = int(np.argmax(scores))
        p, a, b = spans[best]
        return p.start + a, p.start + b, float(scores[best])
