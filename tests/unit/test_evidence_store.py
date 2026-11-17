"""Unit tests for SQLite EvidenceStore."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

import pytest

from prism.contracts.evidence import EvidenceDirection, EvidenceItem, EvidenceSourceType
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


def test_snapshot_preserves_index_and_is_independent(store, sample_items):
    store.add_items(sample_items)
    with store.snapshot() as snapshot:
        assert snapshot.count() == 3
        assert snapshot.search("laundry")
        assert snapshot.verified_source_ids() == set()
        snapshot.clear()
        assert snapshot.count() == 0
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


def test_evidence_store_migration_from_old_schema(tmp_path):
    old_db_file = tmp_path / "old_schema_test.db"
    conn = sqlite3.connect(str(old_db_file))
    conn.execute(
        """
        CREATE TABLE evidence (
            id TEXT PRIMARY KEY,
            source_type TEXT NOT NULL,
            source_reference TEXT NOT NULL,
            title_or_context TEXT NOT NULL,
            content TEXT NOT NULL,
            relevance_score REAL NOT NULL,
            harvested_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        INSERT INTO evidence VALUES (
            'ev_legacy_1',
            'APP_REVIEWS',
            'https://example.com/legacy_review',
            'Legacy Context',
            'App was unreliable and crashed constantly.',
            0.88,
            '2026-11-10T00:00:00Z'
        )
        """
    )
    conn.commit()
    conn.close()

    # Opening with EvidenceStore must automatically add missing columns
    store = EvidenceStore(old_db_file)
    assert store.count() == 1

    legacy_item = store.get_item("ev_legacy_1")
    assert legacy_item is not None
    assert legacy_item.id == "ev_legacy_1"
    assert legacy_item.direction == EvidenceDirection.SUPPORTS_VULNERABILITY
    # Model post-init calculates the deterministic fingerprint from canonical source
    assert bool(legacy_item.source_fingerprint)

    # Full-text search must successfully find the legacy row via backfilled FTS index
    search_results = store.search("unreliable crashed")
    assert len(search_results) == 1
    assert search_results[0].id == "ev_legacy_1"

    # Adding a new item with direction and fingerprint must succeed seamlessly
    new_item = EvidenceItem(
        id="ev_new_2",
        source_type=EvidenceSourceType.FORUM_COMMUNITY,
        source_reference="https://reddit.com/r/dorm/123",
        title_or_context="Reddit Review",
        content="Sensor battery died within 2 weeks.",
        relevance_score=0.91,
        direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
        source_fingerprint="reddit_thread_123",
        harvested_at=datetime.now(UTC),
    )
    store.add_item(new_item)
    assert store.count() == 2

    retrieved = store.get_item("ev_new_2")
    assert retrieved is not None
    assert retrieved.direction == EvidenceDirection.SUPPORTS_VULNERABILITY
    assert retrieved.source_fingerprint == "reddit_thread_123"
    assert retrieved.domain == ""
    assert retrieved.taxonomy_category == ""
    assert retrieved.verified is False
    store.close()


def test_migration_adds_domain_taxonomy_and_verified_columns(tmp_path):
    """Verify automatic schema migration for databases created before TASK-7.1."""
    legacy_db_file = tmp_path / "pre_sprint7_evidence.db"
    conn = sqlite3.connect(legacy_db_file)
    conn.execute(
        """
        CREATE TABLE evidence (
            id TEXT PRIMARY KEY,
            source_type TEXT NOT NULL,
            source_reference TEXT NOT NULL,
            title_or_context TEXT NOT NULL,
            content TEXT NOT NULL,
            relevance_score REAL NOT NULL,
            direction TEXT NOT NULL DEFAULT 'SUPPORTS_VULNERABILITY',
            source_fingerprint TEXT NOT NULL DEFAULT '',
            harvested_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        INSERT INTO evidence VALUES (
            'ev_pre7_1',
            'APP_REVIEWS',
            'https://example.com/feeder',
            'Pet Feeder Review',
            'Motor jammed on large pellets.',
            0.92,
            'SUPPORTS_VULNERABILITY',
            'source_hash_123',
            '2026-11-12T00:00:00Z'
        )
        """
    )
    conn.commit()
    conn.close()

    # Opening must automatically execute ALTER TABLE for domain, taxonomy_category, verified
    store = EvidenceStore(legacy_db_file)
    assert store.count() == 1

    # Check that legacy record has safe default values for new columns
    legacy_item = store.get_item("ev_pre7_1")
    assert legacy_item is not None
    assert legacy_item.domain == ""
    assert legacy_item.taxonomy_category == ""
    assert legacy_item.verified is False

    # Insert a new record leveraging the newly added columns
    new_catalog_item = EvidenceItem(
        id="catalog_curated_001",
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference="https://amazon.com/dp/B08PETLIBRO",
        title_or_context="Amazon Feeder Review",
        content="Gear stripped due to humidity kibble moisture clumping.",
        domain="Connected Hardware",
        taxonomy_category="OPERATIONS_AND_SCALABILITY",
        verified=True,
        relevance_score=0.95,
        direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
    )
    store.add_item(new_catalog_item)
    assert store.count() == 2

    # Verify new item retrieves with all new attributes preserved
    retrieved = store.get_item("catalog_curated_001")
    assert retrieved is not None
    assert retrieved.domain == "Connected Hardware"
    assert retrieved.taxonomy_category == "OPERATIONS_AND_SCALABILITY"
    assert retrieved.verified is True

    # Search must find both legacy and newly added items
    assert len(store.search("jammed")) >= 1
    assert len(store.search("humidity")) >= 1

    store.close()
