"""Counterexamples from the live review must remain fixed."""

import json

import httpx
import pytest

from prism.contracts.assumption import Assumption, AssumptionCategory
from prism.contracts.budget import BudgetExceeded, BudgetLimits, RunBudget
from prism.contracts.passage import (
    ClaimVerificationBatch,
    ClaimVerificationItem,
    ClaimVerificationVerdict,
    EvidenceRelationship,
    SelectedPassage,
)
from prism.contracts.product import ProductIdea
from prism.contracts.scenario import FailureStep, FailureTrajectory, TerminalOutcome
from prism.investigator.selector import PassageSelector
from prism.memory.evidence_store import EvidenceStore
from prism.providers.budgeted import BudgetedProvider
from prism.providers.navigator import NavigatorProvider
from prism.simulator.critic import ReflexionCritic
from prism.tools.web_search import WebSearchTool


def passage(url="https://example.org/page"):
    return SelectedPassage(
        passage_id="p",
        source_url=url,
        title="Motor",
        exact_text="The motor jammed and stopped dispensing food.",
        content_hash="h",
        relevance_score=0.9,
        evidence_relationship=EvidenceRelationship.DIRECT,
    )


def test_relevant_passage_does_not_assert_vulnerability():
    assert passage().to_evidence_item().direction.value == "NEUTRAL"
    json.dumps(passage().model_dump(mode="json"))


def test_retry_is_admitted_before_every_http_request():
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(503)

    provider = NavigatorProvider(
        api_key="test",
        client=httpx.Client(transport=httpx.MockTransport(respond)),
        max_network_retries=1,
    )
    provider._compute_backoff_delay = lambda *args: 0
    budget = RunBudget(BudgetLimits(max_model_calls=1))
    wrapped = BudgetedProvider(provider, budget)
    try:
        with pytest.raises(BudgetExceeded):
            wrapped.generate_text("Hello")
        assert len(calls) == 1
        assert budget.usage.model_calls == 1
        assert json.loads(calls[0].content)["max_tokens"] == 1500
    finally:
        provider.close()


def test_repair_retry_counts_and_cannot_exceed_call_budget():
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "invalid json"}}]})

    provider = NavigatorProvider(
        api_key="test", client=httpx.Client(transport=httpx.MockTransport(respond))
    )
    try:
        with pytest.raises(BudgetExceeded):
            BudgetedProvider(
                provider, RunBudget(BudgetLimits(max_model_calls=1))
            ).generate_structured("Return a batch", ClaimVerificationBatch)
        assert len(calls) == 1
    finally:
        provider.close()


def test_verifier_rejects_fabricated_identity_and_quote():
    step = FailureStep(
        step_number=1,
        actor="Motor",
        event_description="Motor jams",
        direct_consequence="Food stops",
        emotional_or_friction_impact="Delay",
        supporting_passage_ids=("p",),
    )
    trajectory = FailureTrajectory(
        id="t",
        trigger_assumption_id="a",
        title="Jam",
        steps=(step,),
        terminal_outcome=TerminalOutcome.PRODUCT_BACKFIRE,
        severity=0.5,
        plausibility_score=0.5,
    )

    def respond(request):
        bad = ClaimVerificationBatch(
            verifications=[
                ClaimVerificationItem(
                    trajectory_id="t",
                    step_number=1,
                    claim="Motor jams. Direct consequence: Food stops",
                    passage_id="p",
                    verdict=ClaimVerificationVerdict.SUPPORTED,
                    supporting_quote="Invented quote",
                    rationale="Looks right",
                ),
                ClaimVerificationItem(
                    trajectory_id="fake",
                    step_number=999,
                    claim="Other",
                    passage_id="invented",
                    verdict=ClaimVerificationVerdict.SUPPORTED,
                    rationale="Fake",
                ),
            ]
        )
        return httpx.Response(
            200, json={"choices": [{"message": {"content": bad.model_dump_json()}}]}
        )

    provider = NavigatorProvider(
        api_key="test", client=httpx.Client(transport=httpx.MockTransport(respond))
    )
    try:
        with EvidenceStore() as store:
            result = ReflexionCritic(store).verify_claims_batched(trajectory, [passage()], provider)
        assert len(result.verifications) == 1
        assert result.verifications[0].verdict == ClaimVerificationVerdict.UNKNOWN
        assert result.verifications[0].trajectory_id == "t"
    finally:
        provider.close()


def test_failed_search_and_fetch_are_persisted_and_cache_saves_fetch():
    calls = []

    def respond(request):
        calls.append(request)
        if request.url.host == "html.duckduckgo.com":
            return httpx.Response(429)
        if request.url.path == "/bad":
            return httpx.Response(403)
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text="<p>" + ("Motor blockage prevents food delivery. " * 10) + "</p>",
        )

    tool = WebSearchTool(
        client=httpx.Client(transport=httpx.MockTransport(respond)),
        resolver=lambda *args: "93.184.216.34",
    )
    with pytest.raises(httpx.HTTPStatusError):
        tool.inspect_candidates("motor failure")
    with pytest.raises(httpx.HTTPStatusError):
        tool.fetch_page_content("https://example.org/bad")
    assert {e["stage"] for e in tool.errors} == {"search", "fetch"}
    first = tool.fetch_page_content("https://example.org/page")
    n = len(calls)
    assert tool.fetch_page_content("https://example.org/page") == first
    assert len(calls) == n


def test_general_reservation_product_and_cache_provenance():
    product = ProductIdea(
        id="r",
        name="Restaurant Waitlist",
        one_liner="Reservation alerts",
        description="Coordinates table reservations and booking notifications",
    )
    assumption = Assumption(
        id="a",
        product_id="r",
        category=AssumptionCategory.OPERATIONS_AND_SCALABILITY,
        statement="Reservation notifications arrive on time",
    )
    selector = PassageSelector(relevance_threshold=0.05)
    assert selector.rank_candidate_search_results(
        [("https://example.org/reservations", "Reservation notification failure")],
        assumption,
        product,
    )
    text = "Reservation notifications are delayed by stale cache updates and network latency. The queue fails to deliver table availability notices on time."
    first, _ = selector.select_passages_for_assumption(
        assumption, product, [("https://one.example.org", "One", text, "h")]
    )
    second, _ = selector.select_passages_for_assumption(
        assumption, product, [("https://two.example.org", "Two", text, "h")]
    )
    assert first and second
    assert second[0].source_url == "https://two.example.org"
    assert first[0].passage_id != second[0].passage_id
    budget = RunBudget()
    budget.record_call(1, 1, evidence_tokens=8000)
    selected, _ = selector.select_passages_for_assumption(
        assumption, product, [("https://one.example.org", "One", text, "h")], budget
    )
    assert not selected


def test_context_and_cumulative_evidence_checked_before_send():
    calls = []
    provider = NavigatorProvider(
        api_key="test",
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda request: (
                    calls.append(request)
                    or httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
                )
            )
        ),
    )
    budget = RunBudget()
    wrapped = BudgetedProvider(provider, budget)
    try:
        with pytest.raises(BudgetExceeded):
            wrapped.generate_text("Evidence", _evidence_tokens=1201)
        budget.record_call(1, 1, evidence_tokens=8000)
        with pytest.raises(BudgetExceeded):
            wrapped.generate_text("Evidence", _evidence_tokens=1)
        assert not calls
    finally:
        provider.close()


def test_investigator_stops_when_tool_limit_is_lower_than_run_limit():
    from prism.investigator.engine import ReActInvestigator
    from prism.providers.mock import MockLLMProvider

    provider = MockLLMProvider()
    tool = WebSearchTool(
        max_queries=1,
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, text="No results found")
            )
        ),
    )
    budget = RunBudget()
    product = ProductIdea(
        id="p", name="Feeder", one_liner="Feeds pets", description="Timed food dispenser"
    )
    assumption = Assumption(
        id="a",
        product_id="p",
        category=AssumptionCategory.USER_BEHAVIOR,
        statement="Owners refill the hopper",
    )
    result = ReActInvestigator(
        provider=provider, tools={tool.id: tool}, budget=budget, max_iterations=3
    ).investigate(assumption, product)
    assert len(provider.calls) == 1
    assert len(tool.call_history) == 1
    assert not result.harvested_evidence
