"""Mock search and review harvesting tool for offline investigations."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from prism.contracts.evidence import EvidenceItem, EvidenceSourceType
from prism.tools.base import BaseTool

DEFAULT_SEEDED_EVIDENCE = [
    EvidenceItem(
        id="seed_laundry_1",
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference="https://apps.apple.com/app/laundryview/id321",
        title_or_context="Campus Laundry Monitoring Reviews",
        content="App claims washer is free, but sensor failed to detect wet clothes left inside. Walked down 4 flights of stairs for nothing. Infuriating.",
        relevance_score=0.95,
        harvested_at=datetime.now(UTC),
    ),
    EvidenceItem(
        id="seed_laundry_2",
        source_type=EvidenceSourceType.FORUM_COMMUNITY,
        source_reference="https://reddit.com/r/dormlife/comments/laundry_sensor_drops",
        title_or_context="Reddit r/dormlife",
        content="Dorm basement has zero cellular and flaky dorm Wi-Fi. The laundry IoT hub disconnects for 20-30 mins at a time, showing stale empty status.",
        relevance_score=0.90,
        harvested_at=datetime.now(UTC),
    ),
    EvidenceItem(
        id="seed_backpack_1",
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference="https://amazon.com/product-reviews/smart-bag",
        title_or_context="Smart Luggage & Bag Reviews",
        content="False alarm went off in the airport terminal buzzing loudly because my aluminum laptop blocked the RFID signal to my keys. Disabled the feature immediately.",
        relevance_score=0.92,
        harvested_at=datetime.now(UTC),
    ),
    EvidenceItem(
        id="seed_backpack_2",
        source_type=EvidenceSourceType.COMPLAINT_DATASET,
        source_reference="https://reviews.io/company/smart-gear",
        title_or_context="Consumer Product Complaints",
        content="Users don't want to charge their backpack every 3 days. Once battery dies, it's just an overpriced heavy regular backpack.",
        relevance_score=0.85,
        harvested_at=datetime.now(UTC),
    ),
    EvidenceItem(
        id="seed_hci_trust_1",
        source_type=EvidenceSourceType.RESEARCH_PAPER,
        source_reference="ACM CHI: Human-Automation Trust Collapse Dynamics",
        title_or_context="Behavioral HCI Studies",
        content="Users exhibit asymmetric trust decay: two consecutive false-positive availability notifications degrade user reliance by over 60%, leading to permanent workaround behavior.",
        relevance_score=0.98,
        harvested_at=datetime.now(UTC),
    ),
]


class MockSearchTool(BaseTool):
    """Offline retrieval fixture populated with synthetic analog examples."""

    id = "web_search"
    name = "Mock Evidence & Review Search Tool"
    description = "Searches offline analog examples for deterministic tests."
    category = "retrieval"

    def __init__(self, seeded_items: list[EvidenceItem] | None = None) -> None:
        self.evidence_pool: list[EvidenceItem] = list(
            DEFAULT_SEEDED_EVIDENCE if seeded_items is None else seeded_items
        )
        self.call_history: list[dict[str, Any]] = []

    def add_evidence(self, item: EvidenceItem) -> None:
        """Register a new evidence item to the pool."""
        self.evidence_pool.append(item)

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

        query_terms = [t.lower() for t in query.split()] if query else []
        matches: list[tuple[float, EvidenceItem]] = []

        for item in self.evidence_pool:
            if source_type and item.source_type != source_type:
                continue

            text_corpus = f"{item.title_or_context} {item.content}".lower()
            term_hits = sum(1 for term in query_terms if term in text_corpus)

            # Score is based on hit density and intrinsic relevance
            score = (
                (term_hits * 0.5) + (item.relevance_score * 0.5)
                if query_terms
                else item.relevance_score
            )
            if not query_terms or term_hits > 0:
                matches.append((score, item))

        # Sort descending by calculated score
        matches.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in matches[:num_results]]
