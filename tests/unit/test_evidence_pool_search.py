"""Regression checks for indexed analog retrieval and source diversity."""

from __future__ import annotations

from prism.contracts.evidence import EvidenceItem, EvidenceSourceType
from prism.memory.evidence_store import EvidenceStore
from prism.tools.evidence_pool_search import EvidencePoolSearchTool


def test_pool_search_returns_relevant_independent_leads():
    with EvidenceStore(":memory:") as store:
        store.add_items(
            [
                EvidenceItem(
                    id="motor_1",
                    source_type=EvidenceSourceType.APP_REVIEWS,
                    source_reference="https://example.com/product/1",
                    title_or_context="Feeder review",
                    content="Feeder motor stalled and jammed.",
                ),
                EvidenceItem(
                    id="motor_2",
                    source_type=EvidenceSourceType.APP_REVIEWS,
                    source_reference="https://example.com/product/1",
                    title_or_context="Another feeder review",
                    content="Feeder motor jammed after a week.",
                ),
                EvidenceItem(
                    id="motor_3",
                    source_type=EvidenceSourceType.APP_REVIEWS,
                    source_reference="https://example.com/product/2",
                    title_or_context="Different feeder review",
                    content="Motor failed during a feeding cycle.",
                ),
                EvidenceItem(
                    id="noise",
                    source_type=EvidenceSourceType.APP_REVIEWS,
                    source_reference="https://example.com/product/3",
                    title_or_context="Camera review",
                    content="The camera image was blurry.",
                ),
            ]
        )
        tool = EvidencePoolSearchTool(store)
        results = tool.execute(query="feeder motor failure", num_results=3)
        assert len(results) == 2
        assert len({item.source_fingerprint for item in results}) == 2
        assert all(item.id != "noise" for item in results)
        assert len(tool.evidence_pool) == 2
        assert tool.execute(query="", num_results=3) == []
