"""BDD step definitions for Sprint 4 Reflexion Critique and Replanning."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    EvidenceSourceType,
    GroundingLevel,
)
from prism.contracts.scenario import FailureStep, FailureTrajectory, ScenarioTree, TerminalOutcome
from prism.memory.evidence_store import EvidenceStore
from prism.orchestrator import ReplanningController
from prism.simulator import CritiqueCode, ReflexionCritic

scenarios("../features/reflexion_critique.feature")


@pytest.fixture
def critique_context():
    store = EvidenceStore(":memory:")
    try:
        yield {"store": store}
    finally:
        store.close()


def _step(number: int, event: str, consequence: str) -> FailureStep:
    return FailureStep(
        step_number=number,
        event_description=event,
        actor="Dorm Student",
        direct_consequence=consequence,
        emotional_or_friction_impact="Trust declines after wasted effort",
    )


@given("a ScenarioTree containing one grounded failure trajectory and two ungrounded trajectories")
def given_mixed_scenario_tree(critique_context):
    store: EvidenceStore = critique_context["store"]
    store.add_items(
        (
            EvidenceItem(
                id="ev_grounded_1",
                source_type=EvidenceSourceType.APP_REVIEWS,
                source_reference="https://apps.apple.com/app/laundryview/id321",
                title_or_context="LaundryView reviews",
                content="App marked washer vacant while wet clothes remained inside.",
                relevance_score=0.92,
                direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
            ),
            EvidenceItem(
                id="ev_grounded_2",
                source_type=EvidenceSourceType.FORUM_COMMUNITY,
                source_reference="https://reddit.com/r/dormlife/comments/sensor_drop",
                title_or_context="Dorm forum",
                content="Basement Wi-Fi drops leave stale machine status for 20 minutes.",
                relevance_score=0.88,
                direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
            ),
        )
    )

    grounded = FailureTrajectory(
        id="traj_grounded",
        trigger_assumption_id="asm_vacancy_trust",
        title="Stale vacancy causes wasted basement trip",
        steps=(
            _step(1, "Sensor drops in basement", "App keeps displaying washer as vacant"),
            _step(2, "Student carries laundry down", "All washers are physically occupied"),
        ),
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        severity=0.85,
        plausibility_score=0.8,
        supporting_evidence_ids=("ev_grounded_1", "ev_grounded_2"),
    )
    unresolved = FailureTrajectory(
        id="traj_unresolved",
        trigger_assumption_id="asm_push_alert",
        title="Delayed cycle-complete notification",
        steps=(_step(1, "Notification arrives 20 minutes late", "Clothes sit wet and re-washed"),),
        terminal_outcome=TerminalOutcome.USER_CHURN_OR_DISUSE,
        severity=0.65,
        plausibility_score=0.5,
        supporting_evidence_ids=("ev_missing_ref",),
    )
    uncited = FailureTrajectory(
        id="traj_uncited",
        trigger_assumption_id="asm_qr_scan",
        title="QR code damaged on damp washer",
        steps=(_step(1, "Detergent moisture peels QR sticker", "Student cannot start wash cycle"),),
        terminal_outcome=TerminalOutcome.OPERATIONAL_BOTTLENECK,
        severity=0.70,
        plausibility_score=0.55,
        supporting_evidence_ids=(),
    )
    critique_context["tree"] = ScenarioTree(
        root_product_id="prod_laundry_bdd",
        trajectories=(grounded, unresolved, uncited),
        total_branches_explored=6,
    )


@when(
    parsers.parse(
        "the reflexion critic audits the tree and the bounded replanner runs with max_queries {max_queries:d}"
    )
)
def when_critic_and_replanner_run(critique_context, max_queries: int):
    store: EvidenceStore = critique_context["store"]
    critic = ReflexionCritic(store)
    dispatched = []

    def search_gaps(directive):
        dispatched.append(directive)
        if directive.trajectory_id == "traj_unresolved":
            return (
                EvidenceItem(
                    id="ev_new_notif",
                    source_type=EvidenceSourceType.APP_REVIEWS,
                    source_reference="https://play.google.com/store/apps/details?id=laundry",
                    title_or_context="Android laundry complaints",
                    content="Push alerts frequently arrive 15-30 minutes after spin ends.",
                    relevance_score=0.86,
                    direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
                ),
            )
        return (
            EvidenceItem(
                id="ev_new_qr",
                source_type=EvidenceSourceType.COMPLAINT_DATASET,
                source_reference="https://complaints.example.com/dorm-qr",
                title_or_context="Campus facility logs",
                content="Humid laundry rooms cause QR stickers to peel within two weeks.",
                relevance_score=0.84,
                direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
            ),
        )

    result = ReplanningController(critic, search_gaps, max_queries=max_queries).run(
        critique_context["tree"]
    )
    critique_context["result"] = result
    critique_context["dispatched"] = dispatched


@then("the grounded trajectory passes the audit while ungrounded trajectories are flagged")
def then_grounded_vs_flagged(critique_context):
    before = critique_context["result"].before
    assert before.grounded_trajectory_ids == ("traj_grounded",)
    by_id = {item.trajectory_id: item for item in before.trajectories}
    assert by_id["traj_grounded"].assessment.grounding_level == GroundingLevel.STRONG_EVIDENCE
    assert CritiqueCode.UNRESOLVED_CITATION in {f.code for f in by_id["traj_unresolved"].findings}
    assert CritiqueCode.MISSING_CITATION in {f.code for f in by_id["traj_uncited"].findings}


@then("the replanner issues bounded search directives and persists newly found evidence")
def then_directives_and_persisted(critique_context):
    result = critique_context["result"]
    store: EvidenceStore = critique_context["store"]
    assert len(result.directives) == 2
    assert [d.trajectory_id for d in result.directives] == ["traj_unresolved", "traj_uncited"]
    assert result.new_evidence_ids == ("ev_new_notif", "ev_new_qr")
    assert store.get_item("ev_new_notif") is not None
    assert store.get_item("ev_new_qr") is not None


@then(
    "uncited trajectories remain ungrounded until new evidence is explicitly reviewed and attached"
)
def then_uncited_remains_ungrounded(critique_context):
    after = critique_context["result"].after
    assert after.grounded_trajectory_ids == ("traj_grounded",)
    by_id = {item.trajectory_id: item for item in after.trajectories}
    assert not by_id["traj_unresolved"].grounded
    assert not by_id["traj_uncited"].grounded
