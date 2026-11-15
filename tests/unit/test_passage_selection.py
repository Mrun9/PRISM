"""Regression test suite for evidence passage selection, budgeting, and claim verification."""

from __future__ import annotations

import httpx
import pytest

from prism.contracts.assumption import Assumption, AssumptionCategory, AssumptionPriority
from prism.contracts.budget import BudgetLimits, RunBudget
from prism.contracts.passage import (
    ClaimVerificationVerdict,
    ContentCache,
    EvidenceRelationship,
    RelevanceCache,
    SelectedPassage,
)
from prism.contracts.product import FeatureSpec, ProductIdea
from prism.contracts.scenario import FailureStep, FailureTrajectory, TerminalOutcome
from prism.investigator.engine import ReActInvestigator
from prism.investigator.selector import PassageSelector
from prism.memory.evidence_store import EvidenceStore
from prism.providers.mock import MockLLMProvider
from prism.simulator.critic import CritiqueCode, ReflexionCritic
from prism.tools.web_search import WebSearchError, WebSearchTool


@pytest.fixture
def hotel_smart_lock_product() -> ProductIdea:
    return ProductIdea(
        id="prod_hotel_key",
        name="Offline Mobile Hotel Key",
        one_liner="Unlocks hotel doors using BLE without internet access",
        description="Allows guests to unlock room doors directly via Bluetooth even if hotel Wi-Fi and cell service fail.",
        features=(
            FeatureSpec(
                id="f_ble",
                name="BLE Key Provisioning",
                description="Stores signed cryptographic tokens locally for offline room door access.",
            ),
        ),
    )


@pytest.fixture
def offline_access_assumption(hotel_smart_lock_product: ProductIdea) -> Assumption:
    return Assumption(
        id="asm_offline_access",
        product_id=hotel_smart_lock_product.id,
        category=AssumptionCategory.OPERATIONS_AND_SCALABILITY,
        statement="Hotel room keys work reliably without internet connectivity",
        criticality=AssumptionPriority.HIGH,
    )


def test_regression_case_1_irrelevant_page_with_matching_keywords(
    hotel_smart_lock_product: ProductIdea, offline_access_assumption: Assumption
):
    """Case 1: An irrelevant page containing many matching keywords (hotel, room, key) is excluded."""
    selector = PassageSelector(relevance_threshold=0.35)
    booking_page_text = (
        "Luxury Hotel Room Key Reservation Portal. Book now for our best room rate! "
        "Select your check-in time, enter credit card details at checkout, and enjoy our non-refundable rates. "
        "Every hotel room key includes complimentary breakfast and parking reservation."
    )
    raw_page = (
        "https://reservations.hotel.com/book",
        "Hotel Room Key Reservation & Booking",
        booking_page_text,
        "hash_booking_123",
    )

    budget = RunBudget()
    selected, rejected = selector.select_passages_for_assumption(
        offline_access_assumption, hotel_smart_lock_product, [raw_page], budget
    )

    assert len(selected) == 0
    assert len(rejected) == 1
    assert rejected[0].evidence_relationship == EvidenceRelationship.IRRELEVANT
    assert rejected[0].rejection_reason == "unrelated_transactional_or_booking_content"


def test_regression_case_2_useful_contradictory_source(
    hotel_smart_lock_product: ProductIdea, offline_access_assumption: Assumption
):
    """Case 2: A useful contradictory source is correctly audited as Contradicted."""
    critic = ReflexionCritic(evidence_store=EvidenceStore(":memory:"))
    contradictory_text = (
        "Field benchmarks dispute claims that hotel mobile keys fail offline. "
        "Cryptographic credentials cached in the smartphone secure enclave authenticate "
        "over Bluetooth Low Energy even during prolonged cellular or cloud outages, "
        "refuting the claim that internet disconnection causes lockouts."
    )
    passage = SelectedPassage(
        passage_id="psg_door_crypto_dispute",
        source_url="https://security.example.org/hotel-locks-paper",
        title="Offline Mobile Key Security Analysis",
        exact_text=contradictory_text,
        content_hash="hash_contra_456",
        relevance_score=0.88,
        evidence_relationship=EvidenceRelationship.DIRECT,
        matched_mechanism="offline, bluetooth, credential",
        token_count=45,
    )

    trajectory = FailureTrajectory(
        id="traj_lockout",
        trigger_assumption_id=offline_access_assumption.id,
        title="Offline Lockout Cascade",
        severity=0.8,
        plausibility_score=0.7,
        supporting_evidence_ids=("psg_door_crypto_dispute",),
        steps=(
            FailureStep(
                step_number=1,
                actor="Guest",
                event_description="Guest attempts to unlock room while smartphone has no cellular connection",
                direct_consequence="The hotel door locks out the guest because the key requires online verification",
                emotional_or_friction_impact="Guest is stranded outside their room",
                supporting_passage_ids=("psg_door_crypto_dispute",),
            ),
        ),
        terminal_outcome=TerminalOutcome.USER_CHURN_OR_DISUSE,
    )

    mock_provider = MockLLMProvider()
    batch = critic.verify_claims_batched(
        trajectory=trajectory,
        passages=[passage],
        provider=mock_provider,
    )

    assert len(batch.verifications) == 1
    v = batch.verifications[0]
    assert v.passage_id == "psg_door_crypto_dispute"
    assert v.verdict == ClaimVerificationVerdict.CONTRADICTED
    assert "disputes" in v.rationale.lower() or "contradicts" in v.rationale.lower()
    assert len(v.supporting_quote) > 0


def test_regression_case_3_cascade_partial_support(hotel_smart_lock_product: ProductIdea):
    """Case 3: A source supporting only the first step of a cascade leaves subsequent steps Unknown."""
    critic = ReflexionCritic(evidence_store=EvidenceStore(":memory:"))
    motor_passage = SelectedPassage(
        passage_id="psg_motor_gear_jam",
        source_url="https://hardware.example.org/pet-feeder-teardown",
        title="Dispenser Gear Analysis",
        exact_text="The dispensing motor gear repeatedly jammed when kibble diameter exceeded 12 millimeters.",
        content_hash="hash_motor_jam",
        relevance_score=0.85,
        evidence_relationship=EvidenceRelationship.DIRECT,
        matched_mechanism="jam, motor",
        token_count=22,
    )

    trajectory = FailureTrajectory(
        id="traj_cascade",
        trigger_assumption_id="asm_motor_dispense",
        title="Feeder Motor Jam Cascade",
        severity=0.7,
        plausibility_score=0.8,
        supporting_evidence_ids=("psg_motor_gear_jam",),
        steps=(
            FailureStep(
                step_number=1,
                actor="Motor",
                event_description="Motor gear jams when dispensing large kibble pellets",
                direct_consequence="Dispenser wheel halts mid-rotation",
                emotional_or_friction_impact="Meal delivery is stopped",
                supporting_passage_ids=("psg_motor_gear_jam",),
            ),
            FailureStep(
                step_number=2,
                actor="Pet",
                event_description="Hungry dog aggressively rams the feeder chassis",
                direct_consequence="The feeder chassis tips over and spills food across kitchen",
                emotional_or_friction_impact="Owner cleanup burden",
                supporting_passage_ids=(),  # Ungrounded subsequent step
            ),
            FailureStep(
                step_number=3,
                actor="Battery",
                event_description="Spilled AA batteries short circuit against metal water bowl",
                direct_consequence="Electrical sparks ignite surrounding area",
                emotional_or_friction_impact="Catastrophic property damage",
                supporting_passage_ids=(),  # Ungrounded subsequent step
            ),
        ),
        terminal_outcome=TerminalOutcome.PRODUCT_BACKFIRE,
    )

    batch = critic.verify_claims_batched(
        trajectory=trajectory,
        passages=[motor_passage],
        provider=MockLLMProvider(),
    )

    assert len(batch.verifications) == 3
    assert batch.verifications[0].step_number == 1
    assert batch.verifications[0].verdict == ClaimVerificationVerdict.SUPPORTED
    assert batch.verifications[1].step_number == 2
    assert batch.verifications[1].verdict == ClaimVerificationVerdict.UNKNOWN
    assert batch.verifications[2].step_number == 3
    assert batch.verifications[2].verdict == ClaimVerificationVerdict.UNKNOWN


def test_regression_case_4_novel_product_with_no_relevant_results():
    """Case 4: Novel product with no relevant results returns explicit hypothesis disclaimer."""
    novel_product = ProductIdea(
        id="prod_telepathy_pet",
        name="Telepathic Pet Collar",
        one_liner="Translates animal thoughts into audible human speech",
        description="Reads pet neural oscillations using quantum microwave sensors.",
        features=(),
    )
    novel_assumption = Assumption(
        id="asm_quantum_sensors",
        product_id=novel_product.id,
        category=AssumptionCategory.OPERATIONS_AND_SCALABILITY,
        statement="Quantum microwave sensors safely read canine neural patterns",
    )

    investigator = ReActInvestigator(
        provider=MockLLMProvider(),
        tools={},
        budget=RunBudget(),
    )
    result = investigator.investigate(novel_assumption, novel_product)

    assert len(result.harvested_evidence) == 0
    assert len(result.selected_passages) == 0
    assert (
        "No relevant supporting source was found within the search budget."
        in result.assessment.critique_notes
    )
    assert "This scenario is a hypothesis." in result.assessment.critique_notes


def test_regression_case_5_duplicate_pages_and_repeated_assumptions(
    hotel_smart_lock_product: ProductIdea,
):
    """Case 5: Content cache deduplicates duplicate pages, and relevance cache isolates decisions by assumption."""
    content_cache = ContentCache()
    relevance_cache = RelevanceCache()
    selector = PassageSelector(content_cache=content_cache, relevance_cache=relevance_cache)

    page_text = (
        "Smart hotel door locks require periodic battery replacement. When battery levels drop "
        "below 15%, the Bluetooth Low Energy radio experiences erratic connection drops and timeout "
        "failures during guest unlock attempts."
    )
    content_hash = "sha256_battery_page"

    # Step A: Cache content
    content_cache.set("https://locks.example.org/battery", content_hash, page_text)
    assert content_cache.get("https://locks.example.org/battery", content_hash) == page_text

    # Step B: Score for Assumption 1 (Battery depletion)
    asm1 = Assumption(
        id="asm_battery",
        product_id=hotel_smart_lock_product.id,
        category=AssumptionCategory.OPERATIONS_AND_SCALABILITY,
        statement="Door lock battery lasts for entire guest stay without depletion",
    )
    page_tuple = ("https://locks.example.org/battery", "Lock Battery Life", page_text, content_hash)
    selected_1, _ = selector.select_passages_for_assumption(
        asm1, hotel_smart_lock_product, [page_tuple], RunBudget()
    )
    assert len(selected_1) == 1
    assert selected_1[0].evidence_relationship == EvidenceRelationship.DIRECT

    # Step C: Score same passage for Assumption 2 (User key sharing)
    asm2 = Assumption(
        id="asm_sharing",
        product_id=hotel_smart_lock_product.id,
        category=AssumptionCategory.USER_BEHAVIOR,
        statement="Guests voluntarily share digital access keys with trusted family members",
    )
    # The relevance cache for asm1 must not bleed into asm2
    selected_2, _rejected_2 = selector.select_passages_for_assumption(
        asm2, hotel_smart_lock_product, [page_tuple], RunBudget()
    )
    # The passage is about battery drain, not key sharing
    assert (
        len(selected_2) == 0 or selected_2[0].evidence_relationship != EvidenceRelationship.DIRECT
    )


def test_regression_case_6_exhausted_budgets_and_blocked_search_providers():
    """Case 6: Exhausted budgets and blocked search providers halt immediately without runaway loops."""
    limits = BudgetLimits(
        max_search_queries_per_product=1,
        max_pages_fetched_per_product=1,
        max_model_calls=2,
    )
    budget = RunBudget(limits=limits)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="Rate limited")

    tool = WebSearchTool(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        budget=budget,
        backend="duckduckgo",
    )

    with pytest.raises(WebSearchError):
        tool.execute("smart lock failure")

    assert len(tool.errors) >= 1
    assert not budget.can_search()
    # Attempting another search immediately raises budget exhaustion error
    with pytest.raises(WebSearchError, match="budget exhausted"):
        tool.execute("another query")


def test_regression_case_7_invented_citation_ids(hotel_smart_lock_product: ProductIdea):
    """Case 7: Invented citation IDs trigger validation critique and unknown verification."""
    store = EvidenceStore(":memory:")
    critic = ReflexionCritic(evidence_store=store)

    trajectory = FailureTrajectory(
        id="traj_invented_citation",
        trigger_assumption_id="asm_offline",
        title="Invented Citation Cascade",
        severity=0.5,
        plausibility_score=0.4,
        supporting_evidence_ids=("psg_hallucinated_fake_999",),
        steps=(
            FailureStep(
                step_number=1,
                actor="Lock",
                event_description="Lock mechanism times out",
                direct_consequence="Door stays shut",
                emotional_or_friction_impact="Frustration",
                supporting_passage_ids=("psg_hallucinated_fake_999",),
            ),
        ),
        terminal_outcome=TerminalOutcome.USER_CHURN_OR_DISUSE,
    )

    critique = critic.audit(trajectory)
    unresolved_findings = [
        f for f in critique.findings if f.code == CritiqueCode.UNRESOLVED_CITATION
    ]
    assert len(unresolved_findings) >= 1
    assert "psg_hallucinated_fake_999" in critique.unresolved_evidence_ids

    # Batched claim verifier returns Unknown for missing passage
    batch = critic.verify_claims_batched(
        trajectory=trajectory,
        passages=[],  # Empty supplied passages
        provider=MockLLMProvider(),
    )
    assert len(batch.verifications) == 1
    assert batch.verifications[0].verdict == ClaimVerificationVerdict.UNKNOWN
    assert "not found" in batch.verifications[0].rationale


def test_regression_case_8_evidence_exceeding_token_limit_trimmed(
    hotel_smart_lock_product: ProductIdea, offline_access_assumption: Assumption
):
    """Case 8: Evidence passages exceeding the context limit (1,200 tokens) are trimmed."""
    selector = PassageSelector()
    limits = BudgetLimits(
        max_passages_sent_per_assumption=5,
        max_evidence_tokens_per_call=200,  # Tight context token limit for testing
    )
    budget = RunBudget(limits=limits)

    # 4 distinct paragraphs, each ~80 tokens directly matching assumption terms and failure mechanisms
    p1 = "First failure report. " + (
        "The hotel room key Bluetooth Low Energy radio experienced repeated timeouts during unlock. "
        * 4
    )
    p2 = "Second failure report. " + (
        "The hotel room key battery drained rapidly in freezing temperatures preventing unlock. "
        * 4
    )
    p3 = "Third failure report. " + (
        "The offline hotel room key cryptographic credential expired prematurely causing lockouts. "
        * 4
    )
    p4 = "Fourth failure report. " + (
        "The hotel room key mechanical latch jammed due to misalignment in the door frame. " * 4
    )

    full_text = f"{p1}\n\n{p2}\n\n{p3}\n\n{p4}"
    raw_page = ("https://locks.example.org/analysis", "Lock Analysis", full_text, "hash_heavy_123")

    selected, rejected = selector.select_passages_for_assumption(
        offline_access_assumption, hotel_smart_lock_product, [raw_page], budget
    )

    total_tokens = sum(p.token_count for p in selected)
    assert total_tokens <= 200
    assert len(selected) >= 1
    assert any(r.rejection_reason == "exceeds_context_token_budget" for r in rejected)
