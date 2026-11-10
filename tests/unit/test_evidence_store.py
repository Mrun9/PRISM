"""Unit tests for SQLite EvidenceStore."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from prism.contracts.evidence import EvidenceItem, EvidenceSourceType
from prism.memory.evidence_store import EvidenceStore


@pytest.fixture
def store():
    return EvidenceStore(":memory:")


@pytest.fixture
def sample_items():
    now = datetime.now(UTC)
    return [
        EvidenceItem(
            id="ev_laundry_review_1",
            source_type=EvidenceSourceType.APP_REVIEWS,
            source_reference="https://apps.apple.com/app/dorm-laundry/id123",
            title_or_context="Campus Laundry App Reviews",
            content="App said washer 4 was open, carried my basket 3 flights of stairs only to find someone clothes in it. Deleted the app.",
            relevance_score=0.95,
            harvested_at=now,
        ),
        EvidenceItem(
            id="ev_laundry_forum_2",
            source_type=EvidenceSourceType.FORUM_COMMUNITY,
            source_reference="https://reddit.com/r/college/comments/laundry_woes",
            title_or_context="Reddit Student Life",
            content="Basement Wi-Fi is so bad that laundry sensors constantly report false vacancies.",
            relevance_score=0.88,
            harvested_at=now,
        ),
        EvidenceItem(
            id="ev_smart_bag_3",
            source_type=EvidenceSourceType.COMPLAINT_DATASET,
            source_reference="https://complaints.consumerfinance.gov/bag1",
            title_or_context="Smart Luggage Failures",
            content="Built-in battery died during a rainstorm, lock remained engaged and couldn't open bag.",
            relevance_score=0.75,
            harvested_at=now,
        ),
    ]


def test_add_and_get_item(store):
    item = EvidenceItem(
        id="test_1",
        source_type=EvidenceSourceType.WEB_SEARCH,
        source_reference="https://example.com/test",
        title_or_context="Test Context",
        content="Testing empirical evidence storage.",
        relevance_score=0.8,
    )
    store.add_item(item)
    assert store.count() == 1

    fetched = store.get_item("test_1")
    assert fetched is not None
    assert fetched.id == "test_1"
    assert fetched.title_or_context == "Test Context"
    assert fetched.source_type == EvidenceSourceType.WEB_SEARCH


def test_batch_add_and_count(store, sample_items):
    store.add_items(sample_items)
    assert store.count() == 3


def test_search_by_query_fts(store, sample_items):
    store.add_items(sample_items)

    # Search for laundry stairs experience
    results = store.search("stairs basket")
    assert len(results) >= 1
    assert results[0].id == "ev_laundry_review_1"
    assert "flights of stairs" in results[0].content


def test_search_with_source_type_filter(store, sample_items):
    store.add_items(sample_items)

    # Search only forums
    results = store.search(source_type=EvidenceSourceType.FORUM_COMMUNITY)
    assert len(results) == 1
    assert results[0].id == "ev_laundry_forum_2"


def test_search_with_min_relevance(store, sample_items):
    store.add_items(sample_items)

    # Search with high relevance threshold
    results = store.search(min_relevance=0.90)
    assert len(results) == 1
    assert results[0].id == "ev_laundry_review_1"


def test_clear_and_persistent_file(tmp_path, sample_items):
    db_file = tmp_path / "test_evidence.db"
    file_store = EvidenceStore(db_file)
    file_store.add_items(sample_items)
    assert file_store.count() == 3
    file_store.close()

    # Re-open same file to verify persistence
    reopened = EvidenceStore(db_file)
    assert reopened.count() == 3

    reopened.clear()
    assert reopened.count() == 0
    reopened.close()
