"""Okapi BM25 keyword scoring. See SPEC-05."""

from __future__ import annotations

import math
from collections import Counter

from support_agent.rag.text import tokenize


class BM25Index:
    """Score documents against a query with Okapi BM25.

    Use `support_agent.rag.text.tokenize` for both documents and queries.
    """

    def __init__(self, documents: list[str], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._n = len(documents)
        self._doc_freqs: list[Counter[str]] = []
        self._doc_lengths: list[int] = []
        doc_count: Counter[str] = Counter()

        for doc in documents:
            tokens = tokenize(doc)
            counts = Counter(tokens)
            self._doc_freqs.append(counts)
            self._doc_lengths.append(len(tokens))
            for term in counts:
                doc_count[term] += 1

        self._avg_len = sum(self._doc_lengths) / self._n if self._n else 0.0
        self._idf = {
            term: math.log(1.0 + (self._n - df + 0.5) / (df + 0.5))
            for term, df in doc_count.items()
        }

    def scores(self, query: str) -> list[float]:
        """Return one score per document, in the order the documents were given."""
        if not self._n or self._avg_len == 0.0:
            return [0.0] * self._n
        query_tokens = tokenize(query)
        if not query_tokens:
            return [0.0] * self._n

        results: list[float] = []
        for counts, doc_len in zip(self._doc_freqs, self._doc_lengths, strict=True):
            score = 0.0
            norm = self.k1 * (1.0 - self.b + self.b * doc_len / self._avg_len)
            for term in query_tokens:
                idf = self._idf.get(term)
                if idf is None:
                    continue
                tf = counts.get(term, 0)
                if tf == 0:
                    continue
                score += idf * (tf * (self.k1 + 1.0)) / (tf + norm)
            results.append(score)
        return results
