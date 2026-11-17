"""Unit tests for the ReAct Investigator and Grounding Evaluator."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
    AssumptionPriority,
    ValidationStatus,
)
from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    EvidenceSourceType,
    GroundingLevel,
)
from prism.contracts.product import FeatureSpec, Persona, ProductIdea
from prism.investigator import ReActDecision, ReActInvestigator, evaluate_grounding
from prism.memory.evidence_store import EvidenceStore
from prism.providers.mock import MockLLMProvider
from prism.tools.evidence_pool_search import EvidencePoolSearchTool
from prism.tools.mock_search import MockSearchTool


@pytest.fixture
def sample_product_and_assumption():
    persona = Persona(
        id="p_student",
        name="Dorm Student",
        role_or_context="Undergraduate living in an 8-story dorm",
        friction_tolerance=0.35,
        behavioral_tendencies=["Carries heavy basket"],
    )
    feature = FeatureSpec(
        id="feat_live_status",
        name="Live Status Display",
        description="Shows real-time washer/dryer vacancy",
        critical_dependencies=["Basement Wi-Fi", "Vibration sensor pucks"],
    )
    product = ProductIdea(
        id="prod_laundry",
        name="Campus Laundry Real-Time Availability App",
        one_liner="Check dorm washer and dryer vacancy from your phone.",
        description="Mobile app tracking dorm laundry machines.",
        target_personas=[persona],
        features=[feature],
        operational_context="Spotty basement Wi-Fi; peak Sunday hours.",
    )
    assumption = Assumption(
        id="asm_live_vacancy_trust",
        product_id=product.id,
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement="Students trust that a machine shown as vacant in the app is physically empty.",
        criticality=AssumptionPriority.CRITICAL,
        status=ValidationStatus.UNINVESTIGATED,
        related_features=["feat_live_status"],
    )
    return product, assumption


def test_evaluate_grounding_no_evidence(sample_product_and_assumption):
    _, assumption = sample_product_and_assumption
    assessment, status, conf = evaluate_grounding(assumption, [])
    assert assessment.grounding_level == GroundingLevel.NO_EVIDENCE_FOUND
    assert status == ValidationStatus.UNINVESTIGATED
    assert conf < 0.5


def test_evaluate_grounding_feasibility(sample_product_and_assumption):
    _, assumption = sample_product_and_assumption
    items = [
        EvidenceItem(
            id="ev_f1",
            source_type=EvidenceSourceType.RESEARCH_PAPER,
            source_reference="ACM Paper",
            title_or_context="HCI Study",
            content="Empirical trial demonstrates 98% user satisfaction with automated status.",
            relevance_score=0.92,
            direction=EvidenceDirection.SUPPORTS_FEASIBILITY,
            harvested_at=datetime.now(UTC),
        ),
        EvidenceItem(
            id="ev_f2",
            source_type=EvidenceSourceType.INDUSTRY_BENCHMARK,
            source_reference="IoT Benchmark",
            title_or_context="Smart Campus Report",
            content="Students consistently adopted the vacancy sensor workflow without complaint.",
            relevance_score=0.88,
            direction=EvidenceDirection.SUPPORTS_FEASIBILITY,
            harvested_at=datetime.now(UTC),
        ),
    ]
    assessment, status, conf = evaluate_grounding(assumption, items)
    assert assessment.grounding_level == GroundingLevel.STRONG_EVIDENCE
    assert status == ValidationStatus.GROUNDED
    assert conf >= 0.85


def test_evaluate_grounding_contradictory(sample_product_and_assumption):
    _, assumption = sample_product_and_assumption
    items = [
        EvidenceItem(
            id="ev_c1",
            source_type=EvidenceSourceType.APP_REVIEWS,
            source_reference="Review 1",
            title_or_context="App Review",
            content="Sensor drops Wi-Fi constantly.",
            relevance_score=0.91,
            direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
            harvested_at=datetime.now(UTC),
        ),
        EvidenceItem(
            id="ev_c2",
            source_type=EvidenceSourceType.INDUSTRY_BENCHMARK,
            source_reference="Benchmark 2",
            title_or_context="Hardware Benchmark",
            content="Vibration puck sensors achieved 99.4% uptime in dorm basements.",
            relevance_score=0.91,
            direction=EvidenceDirection.SUPPORTS_FEASIBILITY,
            harvested_at=datetime.now(UTC),
        ),
    ]
    assessment, status, _ = evaluate_grounding(assumption, items)
    assert assessment.grounding_level == GroundingLevel.CONTRADICTORY
    assert status == ValidationStatus.CONTRADICTORY


def test_react_investigator_rejects_unknown_tools(sample_product_and_assumption):
    product, assumption = sample_product_and_assumption
    provider = MockLLMProvider()
    d1 = ReActDecision(
        thought="Attempt to use an unregistered tool",
        tool_name="non_existent_tool",
        query="test query",
        is_conclusive=False,
    )
    provider.queue_structured(d1)
    provider.queue_structured(d1)
    provider.queue_structured(d1)

    investigator = ReActInvestigator(
        provider=provider,
        tools={"web_search": MockSearchTool()},
        max_iterations=4,
    )
    result = investigator.investigate(assumption, product)
    assert any(s.error_message and "Unknown tool" in s.error_message for s in result.steps)


def test_evaluate_grounding_strong_friction(sample_product_and_assumption):
    _, assumption = sample_product_and_assumption
    items = [
        EvidenceItem(
            id="ev_1",
            source_type=EvidenceSourceType.APP_REVIEWS,
            source_reference="LaundryView review",
            title_or_context="App Store",
            content="App failed to detect wet clothes. Walked down stairs for nothing and deleted app.",
            relevance_score=0.95,
            harvested_at=datetime.now(UTC),
        ),
        EvidenceItem(
            id="ev_2",
            source_type=EvidenceSourceType.FORUM_COMMUNITY,
            source_reference="Reddit",
            title_or_context="Reddit r/dorm",
            content="Basement Wi-Fi dropped, showing stale vacant status and causing massive complaints.",
            relevance_score=0.90,
            harvested_at=datetime.now(UTC),
        ),
    ]
    assessment, status, conf = evaluate_grounding(assumption, items)
    assert assessment.grounding_level == GroundingLevel.STRONG_EVIDENCE
    assert status == ValidationStatus.VULNERABLE
    assert conf >= 0.85


def test_react_investigator_reaches_deep_limit_or_stops_early(sample_product_and_assumption):
    product, assumption = sample_product_and_assumption
    provider = MockLLMProvider()
    store = EvidenceStore(":memory:")
    tool = MockSearchTool()

    # Pre-program ReAct decisions
    d1 = ReActDecision(
        thought="Search for dorm laundry sensor disconnects",
        tool_name="web_search",
        query="laundry sensor drops Wi-Fi",
        is_conclusive=False,
    )
    d2 = ReActDecision(
        thought="Sufficient evidence gathered demonstrating trust decay",
        tool_name="web_search",
        query="laundry washer free complaints",
        is_conclusive=True,
        critique_summary="Analog reviews confirm sensor latency causes severe user friction.",
    )

    provider.queue_structured(d1)
    provider.queue_structured(d2)

    investigator = ReActInvestigator(
        provider=provider,
        tools={"web_search": tool},
        evidence_store=store,
        max_iterations=4,
    )

    result = investigator.investigate(assumption, product)

    assert len(result.harvested_evidence) >= 1
    assert result.assumption.status == ValidationStatus.VULNERABLE
    assert result.assumption.confidence_score is not None
    # Stored in evidence memory store
    assert store.count() >= 1


def test_pool_leads_do_not_ground_unverified_assumption(sample_product_and_assumption):
    product, assumption = sample_product_and_assumption
    provider = MockLLMProvider()
    provider.queue_structured(
        ReActDecision(
            thought="Look for a similar sensor failure",
            query="laundry sensor",
            is_conclusive=True,
        )
    )
    with EvidenceStore(":memory:") as store:
        store.add_item(
            EvidenceItem(
                id="analog_1",
                source_type=EvidenceSourceType.APP_REVIEWS,
                source_reference="https://example.com/product/washer",
                title_or_context="Laundry sensor review",
                content="The laundry sensor reported a vacant washer when it was full.",
                verified=False,
            )
        )
        investigator = ReActInvestigator(
            provider=provider,
            tools={"web_search": EvidencePoolSearchTool(store)},
            evidence_store=store,
            max_iterations=1,
        )
        result = investigator.investigate(assumption, product)
        assert [item.id for item in result.harvested_evidence] == ["analog_1"]
        assert result.assessment.grounding_level == GroundingLevel.NO_EVIDENCE_FOUND
        assert result.assumption.status == ValidationStatus.UNINVESTIGATED


def test_react_investigator_hard_ceiling_clamping():
    investigator = ReActInvestigator(max_iterations=20)
    assert investigator.max_iterations <= 6


@pytest.mark.anyio
async def test_react_investigator_async(sample_product_and_assumption):
    product, assumption = sample_product_and_assumption
    provider = MockLLMProvider()
    tool = MockSearchTool()

    d1 = ReActDecision(
        thought="Query backpack battery complaints",
        tool_name="web_search",
        query="backpack battery dead",
        is_conclusive=True,
        critique_summary="Users dislike recharging smart backpacks.",
    )
    provider.queue_structured(d1)

    investigator = ReActInvestigator(
        provider=provider, tools={"web_search": tool}, max_iterations=3
    )
    result = await investigator.investigate_async(assumption, product)

    assert len(result.steps) >= 1
    assert result.assessment is not None


def test_multiple_excerpts_from_same_source_do_not_count_as_independent(
    sample_product_and_assumption,
):
    _, assumption = sample_product_and_assumption
    same_url = "https://www.reddit.com/r/dorm/comments/xyz123/laundry_failures"
    item1 = EvidenceItem(
        id="ev_sub_1",
        source_type=EvidenceSourceType.FORUM_COMMUNITY,
        source_reference=same_url,
        title_or_context="Reddit Thread",
        content="First excerpt: Walked down 4 flights of stairs and the washer was full of clothes.",
        relevance_score=0.95,
        direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
        harvested_at=datetime.now(UTC),
    )
    item2 = EvidenceItem(
        id="ev_sub_2",
        source_type=EvidenceSourceType.FORUM_COMMUNITY,
        source_reference=f"{same_url}/#comment-456",
        title_or_context="Reddit Thread",
        content="Second excerpt: App said it was free 2 minutes ago, totally inaccurate.",
        relevance_score=0.92,
        direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
        harvested_at=datetime.now(UTC),
    )

    # Both items must share the identical canonical source fingerprint
    assert item1.source_fingerprint == item2.source_fingerprint

    # Grounding evaluation must NOT award STRONG_EVIDENCE because there is only 1 independent source
    assessment, _, conf = evaluate_grounding(assumption, [item1, item2])
    assert assessment.grounding_level == GroundingLevel.ANECDOTAL
    assert assessment.grounding_level != GroundingLevel.STRONG_EVIDENCE
    assert conf < 0.75
