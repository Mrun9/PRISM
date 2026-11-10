"""BDD / Cucumber step definitions for ReAct Evidence Investigation & Grounding."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
    AssumptionPriority,
    ValidationStatus,
)
from prism.contracts.evidence import GroundingLevel
from prism.contracts.product import FeatureSpec, Persona, ProductIdea
from prism.investigator import ReActDecision, ReActInvestigator
from prism.memory.evidence_store import EvidenceStore
from prism.providers.mock import MockLLMProvider
from prism.tools.mock_search import MockSearchTool

scenarios("../features/evidence_investigation.feature")


@pytest.fixture
def bdd_investigate_context():
    return {
        "store": EvidenceStore(":memory:"),
        "tool": MockSearchTool(),
    }


@given(parsers.parse('an uninvestigated assumption "{statement}"'))
def init_uninvestigated_assumption(bdd_investigate_context, statement: str):
    assumption = Assumption(
        id="asm_test_trust",
        product_id="prod_laundry",
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement=statement,
        criticality=AssumptionPriority.CRITICAL,
        status=ValidationStatus.UNINVESTIGATED,
        related_features=["feat_live_status"],
    )
    bdd_investigate_context["assumption"] = assumption


@given("a campus laundry product concept")
def init_laundry_concept(bdd_investigate_context):
    persona = Persona(
        id="p_student",
        name="College Student",
        role_or_context="Dorm dweller",
        friction_tolerance=0.35,
    )
    feature = FeatureSpec(
        id="feat_live_status",
        name="Live Status Display",
        description="Shows real-time washer/dryer vacancy",
        critical_dependencies=["Basement Wi-Fi", "IoT vibration sensors"],
    )
    product = ProductIdea(
        id="prod_laundry",
        name="Campus Laundry App",
        one_liner="Check laundry status before heading down.",
        description="Dorm laundry tracker.",
        target_personas=[persona],
        features=[feature],
    )
    bdd_investigate_context["product"] = product


@when("the ReAct investigator queries analog review tools")
def run_react_investigation(bdd_investigate_context):
    provider = MockLLMProvider()
    d1 = ReActDecision(
        thought="Search for analog laundry monitoring apps and sensor disconnects",
        tool_name="web_search",
        query="laundry sensor drops Wi-Fi",
        is_conclusive=False,
    )
    d2 = ReActDecision(
        thought="Conclude based on discovered washer false vacancy reviews",
        tool_name="web_search",
        query="laundry washer free complaints",
        is_conclusive=True,
        critique_summary="Analog reviews confirm sensor latency causes severe user friction.",
    )
    provider.queue_structured(d1)
    provider.queue_structured(d2)

    investigator = ReActInvestigator(
        provider=provider,
        tools={"web_search": bdd_investigate_context["tool"]},
        evidence_store=bdd_investigate_context["store"],
        max_iterations=4,
    )
    bdd_investigate_context["result"] = investigator.investigate(
        bdd_investigate_context["assumption"], bdd_investigate_context["product"]
    )
    bdd_investigate_context["assumption"] = bdd_investigate_context["result"].assumption


@then("it should harvest empirical evidence of user complaints")
def verify_harvested_evidence(bdd_investigate_context):
    result = bdd_investigate_context["result"]
    assert len(result.harvested_evidence) >= 1
    assert any(
        "stairs" in e.content.lower() or "washer" in e.content.lower()
        for e in result.harvested_evidence
    )


@then("it should store the evidence in the SQLite memory store")
def verify_store_persistence(bdd_investigate_context):
    store = bdd_investigate_context["store"]
    assert store.count() >= 1


@then(parsers.parse('the assumption status should be updated to "{status}"'))
def verify_updated_status(bdd_investigate_context, status: str):
    assumption = bdd_investigate_context["assumption"]
    assert assumption.status.value == status


@then(parsers.parse('the grounding assessment should be "{level}"'))
def verify_grounding_level(bdd_investigate_context, level: str):
    result = bdd_investigate_context["result"]
    assert result.assessment.grounding_level == GroundingLevel(level)


@given(
    parsers.parse(
        "an assumption undergoing investigation with a maximum of {max_iter:d} iterations"
    )
)
def setup_early_termination_context(bdd_investigate_context, max_iter: int):
    assumption = Assumption(
        id="asm_early_test",
        product_id="prod_test",
        category=AssumptionCategory.USER_BEHAVIOR,
        statement="Users always recharge battery promptly.",
        criticality=AssumptionPriority.HIGH,
    )
    product = ProductIdea(
        id="prod_test",
        name="Test Bag",
        one_liner="Smart bag.",
        description="Smart bag.",
    )
    bdd_investigate_context["assumption"] = assumption
    bdd_investigate_context["product"] = product
    bdd_investigate_context["max_iterations"] = max_iter


@when("the investigator finds multiple high-relevance evidence items on early iterations")
def run_early_exit_investigation(bdd_investigate_context):
    provider = MockLLMProvider()
    # Query that immediately matches multiple high relevance items in seeded pool
    d1 = ReActDecision(
        thought="Query laundry sensor complaints",
        tool_name="web_search",
        query="laundry sensor",
        is_conclusive=False,
    )
    provider.queue_structured(d1)

    investigator = ReActInvestigator(
        provider=provider,
        tools={"web_search": bdd_investigate_context["tool"]},
        evidence_store=bdd_investigate_context["store"],
        max_iterations=bdd_investigate_context["max_iterations"],
    )
    bdd_investigate_context["early_result"] = investigator.investigate(
        bdd_investigate_context["assumption"], bdd_investigate_context["product"]
    )


@then("the investigation should terminate early without running unnecessary queries")
def verify_early_exit(bdd_investigate_context):
    result = bdd_investigate_context["early_result"]
    # Total iterations executed should be strictly less than the max_iterations (4)
    assert len(result.steps) < bdd_investigate_context["max_iterations"]
