"""BDD coverage of evidence memory store indexing, retrieval, and snapshots."""

from __future__ import annotations

import pytest
from pytest_bdd import given, scenarios, then, when

from prism.contracts.evidence import EvidenceDirection, EvidenceItem, EvidenceSourceType
from prism.memory.evidence_store import EvidenceStore

scenarios("../features/evidence_memory_store.feature")


@pytest.fixture
def store_context():
    store = EvidenceStore(":memory:")
    yield {"store": store}
    store.close()


@given(
    "an in-memory evidence store with empirical failure records for pet feeders and smart devices"
)
def given_populated_store(store_context):
    store: EvidenceStore = store_context["store"]
    items = [
        EvidenceItem(
            id="ev_feeder_1",
            source_type=EvidenceSourceType.APP_REVIEWS,
            source_reference="https://example.com/feeder/1",
            title_or_context="Pet feeder review 1",
            content="The feeder motor stall occurred after continuous dispensing of large kibble.",
            direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
        ),
        EvidenceItem(
            id="ev_feeder_2",
            source_type=EvidenceSourceType.COMPLAINT_DATASET,
            source_reference="https://example.com/feeder/2",
            title_or_context="Pet feeder complaint",
            content="Feeder motor jammed and optical sensor was blinded by kibble dust.",
            direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
        ),
        EvidenceItem(
            id="ev_lock_1",
            source_type=EvidenceSourceType.APP_REVIEWS,
            source_reference="https://example.com/lock/1",
            title_or_context="Smart lock review",
            content="Smart lock auto-unlock feature unlocked too early and drained battery.",
            direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
        ),
    ]
    store.add_items(items)


@when('the investigator queries the store for "feeder motor stall"')
def when_query_store(store_context):
    store: EvidenceStore = store_context["store"]
    results = store.search("feeder motor stall", limit=5)
    store_context["results"] = results


@then("the search returns relevant failure items matching the keywords")
def then_check_results(store_context):
    results = store_context["results"]
    assert len(results) >= 1
    assert any("feeder motor" in item.content.lower() for item in results)


@then("duplicate items with identical content fingerprints are rejected")
def then_dedup_fingerprints(store_context):
    store: EvidenceStore = store_context["store"]
    count_before = store.count()
    first_item = store.get_item("ev_feeder_1")
    assert first_item is not None
    duplicate_item = EvidenceItem(
        id="ev_feeder_1",
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference="https://example.com/feeder/1",
        title_or_context="Pet feeder review 1 updated",
        content="The feeder motor stall occurred after continuous dispensing of large kibble.",
    )
    assert duplicate_item.source_fingerprint == first_item.source_fingerprint
    store.add_item(duplicate_item)
    assert store.count() == count_before


@then("an isolated snapshot can be queried without modifying the primary store")
def then_snapshot_isolated(store_context):
    store: EvidenceStore = store_context["store"]
    with store.snapshot() as snap:
        assert snap.count() == store.count()
        snap_results = snap.search("feeder motor", limit=5)
        assert len(snap_results) >= 1
        new_item = EvidenceItem(
            id="ev_snap_only",
            source_type=EvidenceSourceType.APP_REVIEWS,
            source_reference="https://example.com/snap",
            title_or_context="Snapshot item",
            content="Temporary snapshot failure record.",
        )
        snap.add_item(new_item)
        assert snap.count() == store.count() + 1
    assert store.count() == 3
