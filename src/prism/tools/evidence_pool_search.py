"""Indexed retrieval of analog leads from a curated evidence store."""

from __future__ import annotations

import re
from typing import Any

from prism.contracts.evidence import EvidenceItem, EvidenceSourceType
from prism.memory.evidence_store import EvidenceStore
from prism.tools.base import BaseTool


class EvidencePoolSearchTool(BaseTool):
    """Search the held-in corpus without treating ingestion as source verification."""

    id = "web_search"
    name = "Held-In Analog Evidence Search"
    description = "Searches indexed public-corpus analog leads for product failure mechanisms."
    category = "retrieval"

    def __init__(self, store: EvidenceStore) -> None:
        self.store = store
        self.evidence_pool: list[EvidenceItem] = []
        self.call_history: list[dict[str, Any]] = []

    def execute(
        self,
        query: str = "",
        num_results: int = 5,
        source_type: EvidenceSourceType | None = None,
        **kwargs: Any,
    ) -> list[EvidenceItem]:
        self.call_history.append(
            {
                "query": query,
                "num_results": num_results,
                "source_type": source_type,
                "kwargs": kwargs,
            }
        )
        if num_results <= 0 or not query.strip():
            return []

        terms = list(dict.fromkeys(re.findall(r"[a-zA-Z0-9]{3,}", query.lower())))[:8]
        candidates: list[EvidenceItem] = []
        if len(terms) >= 2:
            # Prefer matches with both product/context terms or both mechanism
            # terms. A broad OR query alone tends to surface generic reviews.
            for pair in (terms[:2], terms[-2:]):
                candidates.extend(
                    self.store.search(
                        query=" ".join(pair),
                        source_type=source_type,
                        limit=30,
                        match_all=True,
                    )
                )
        candidates.extend(self.store.search(query=query, source_type=source_type, limit=100))
        candidates = list({item.id: item for item in candidates}.values())

        def coverage(item: EvidenceItem) -> tuple[int, int]:
            title = item.title_or_context.lower()
            body = item.content.lower()
            return (
                sum(term in title for term in terms) * 2 + sum(term in body for term in terms),
                sum(term in title for term in terms),
            )

        candidates.sort(key=coverage, reverse=True)
        selected: list[EvidenceItem] = []
        seen_sources: set[str] = set()
        for item in candidates:
            if item.source_fingerprint in seen_sources:
                continue
            seen_sources.add(item.source_fingerprint)
            selected.append(item)
            if len(selected) >= num_results:
                break
        known_ids = {item.id for item in self.evidence_pool}
        self.evidence_pool.extend(item for item in selected if item.id not in known_ids)
        return selected
