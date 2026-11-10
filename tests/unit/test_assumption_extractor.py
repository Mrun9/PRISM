"""Unit tests for the Human-Centered Assumption Extractor."""

from __future__ import annotations

import pytest

from prism.assumption_engine import (
    AssumptionExtractionBatch,
    AssumptionExtractor,
    RawAssumptionItem,
)
from prism.contracts.assumption import AssumptionCategory, AssumptionPriority
from prism.contracts.product import FeatureSpec, Persona, ProductIdea
from prism.providers.mock import MockLLMProvider


@pytest.fixture
def sample_product():
    persona = Persona(
        id="p_student",
        name="Dorm Student",
        role_or_context="Undergraduate living in an 8-story dorm",
        friction_tolerance=0.35,
        behavioral_tendencies=["Carries heavy basket", "Hates wasted trips"],
    )
    feature = FeatureSpec(
        id="feat_live_status",
        name="Live Status Display",
        description="Shows real-time washer/dryer vacancy",
        critical_dependencies=["Basement Wi-Fi", "Vibration sensor pucks"],
    )
    return ProductIdea(
        id="prod_laundry",
        name="Campus Laundry Real-Time Availability App",
        one_liner="Check dorm washer and dryer vacancy from your phone.",
        description="Mobile app tracking dorm laundry machines.",
        target_personas=[persona],
        features=[feature],
        operational_context="Spotty basement Wi-Fi; peak Sunday hours.",
    )


def test_extractor_pass_1_only_when_sufficient(sample_product):
    mock_provider = MockLLMProvider()

    pass_1_items = [
        RawAssumptionItem(
            category=AssumptionCategory.TRUST_AND_PERCEPTION,
            statement="Students trust that a machine marked vacant is empty.",
            criticality=AssumptionPriority.CRITICAL,
            related_features=["feat_live_status"],
        ),
        RawAssumptionItem(
            category=AssumptionCategory.USER_BEHAVIOR,
            statement="Students check status right before walking down stairs.",
            criticality=AssumptionPriority.HIGH,
            related_features=["feat_live_status"],
        ),
        RawAssumptionItem(
            category=AssumptionCategory.USABILITY_AND_ACCESSIBILITY,
            statement="Students can interpret cycle countdown accurately while multi-tasking.",
            criticality=AssumptionPriority.MEDIUM,
            related_features=["feat_live_status"],
        ),
        RawAssumptionItem(
            category=AssumptionCategory.USER_BEHAVIOR,
            statement="Students remove their clothes within 5 minutes of cycle completion.",
            criticality=AssumptionPriority.HIGH,
            related_features=["feat_live_status"],
        ),
    ]

    mock_provider.queue_structured(AssumptionExtractionBatch(assumptions=pass_1_items))

    extractor = AssumptionExtractor(provider=mock_provider, min_assumptions=4)
    results = extractor.extract(sample_product)

    assert len(results) == 4
    # Ensure only 1 LLM call was made (no Pass 2 backfill needed)
    assert len(mock_provider.calls) == 1
    assert "Human-Centered Risk Decomposer" in mock_provider.calls[0]["system_prompt"]


def test_extractor_adaptive_pass_2_triggering(sample_product):
    mock_provider = MockLLMProvider()

    # Pass 1 only returns 2 human assumptions (below threshold of 4)
    pass_1_items = [
        RawAssumptionItem(
            category=AssumptionCategory.USER_BEHAVIOR,
            statement="Students trust the app vacancy badge.",
            criticality=AssumptionPriority.CRITICAL,
            related_features=["feat_live_status"],
        ),
        RawAssumptionItem(
            category=AssumptionCategory.USER_BEHAVIOR,
            statement="Students carry heavy baskets and refuse to climb back up.",
            criticality=AssumptionPriority.HIGH,
            related_features=["feat_live_status"],
        ),
    ]

    # Pass 2 backfills operational/sensor assumptions
    pass_2_items = [
        RawAssumptionItem(
            category=AssumptionCategory.OPERATIONS_AND_SCALABILITY,
            statement="Basement Wi-Fi maintains packet delivery despite concrete walls.",
            criticality=AssumptionPriority.HIGH,
            related_features=["feat_live_status"],
        ),
        RawAssumptionItem(
            category=AssumptionCategory.FUNCTIONALITY_EDGE_CASES,
            statement="Vibration sensor pucks distinguish active spin cycles from ambient basement vibrations.",
            criticality=AssumptionPriority.HIGH,
            related_features=["feat_live_status"],
        ),
    ]

    mock_provider.queue_structured(AssumptionExtractionBatch(assumptions=pass_1_items))
    mock_provider.queue_structured(AssumptionExtractionBatch(assumptions=pass_2_items))

    extractor = AssumptionExtractor(provider=mock_provider, min_assumptions=4)
    results = extractor.extract(sample_product)

    assert len(results) == 4
    # Verify that both Pass 1 and Pass 2 were invoked
    assert len(mock_provider.calls) == 2
    assert "Systemic & Operational Gap Auditor" in mock_provider.calls[1]["system_prompt"]
    # Verify both categories exist
    categories = {a.category for a in results}
    assert AssumptionCategory.USER_BEHAVIOR in categories
    assert AssumptionCategory.OPERATIONS_AND_SCALABILITY in categories


def test_extractor_permits_honest_scarcity(sample_product):
    mock_provider = MockLLMProvider()

    # Pass 1 returns 2 assumptions
    pass_1_items = [
        RawAssumptionItem(
            category=AssumptionCategory.USER_BEHAVIOR,
            statement="Users walk down stairs expecting empty machines.",
            criticality=AssumptionPriority.HIGH,
            related_features=["feat_live_status"],
        ),
        RawAssumptionItem(
            category=AssumptionCategory.TRUST_AND_PERCEPTION,
            statement="Users believe the sensor is 100% accurate.",
            criticality=AssumptionPriority.CRITICAL,
            related_features=["feat_live_status"],
        ),
    ]

    # Pass 2 honestly finds no further gaps (empty list)
    pass_2_items: list[RawAssumptionItem] = []

    mock_provider.queue_structured(AssumptionExtractionBatch(assumptions=pass_1_items))
    mock_provider.queue_structured(AssumptionExtractionBatch(assumptions=pass_2_items))

    extractor = AssumptionExtractor(provider=mock_provider, min_assumptions=4)
    results = extractor.extract(sample_product)

    # It respects honest scarcity and does not hallucinate filler items
    assert len(results) == 2


@pytest.mark.anyio
async def test_extractor_async(sample_product):
    mock_provider = MockLLMProvider()
    items = [
        RawAssumptionItem(
            category=AssumptionCategory.USER_BEHAVIOR,
            statement="Async extracted assumption.",
            criticality=AssumptionPriority.HIGH,
            related_features=["feat_live_status"],
        )
    ]
    mock_provider.queue_structured(AssumptionExtractionBatch(assumptions=items))
    mock_provider.queue_structured(AssumptionExtractionBatch(assumptions=[]))

    extractor = AssumptionExtractor(provider=mock_provider, min_assumptions=4)
    results = await extractor.extract_async(sample_product)
    assert len(results) == 1
    assert results[0].statement == "Async extracted assumption."
