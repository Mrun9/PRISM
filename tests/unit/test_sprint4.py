"""Evidence critique and bounded investigation replanning tests."""

from __future__ import annotations

import pytest

from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    EvidenceSourceType,
    GroundingLevel,
)
from prism.contracts.scenario import FailureStep, FailureTrajectory, ScenarioTree, TerminalOutcome
from prism.memory.evidence_store import EvidenceStore
from prism.orchestrator import ReplanningController
from prism.simulator import CritiqueCode, ReflexionCritic, TreeCritique
from prism.tools.mock_search import MockSearchTool


def _trajectory(
    evidence_ids: tuple[str, ...] = ("ev-1",),
    *,
    trajectory_id: str = "traj-1",
    steps: tuple[FailureStep, ...] | None = None,
) -> FailureTrajectory:
    default_steps = (
        FailureStep(
            step_number=1,
            event_description="Status shows a free washer, but it is occupied",
            actor="Student",
            direct_consequence="Student makes a wasted trip",
            emotional_or_friction_impact="Trust drops",
        ),
    )
    return FailureTrajectory(
        id=trajectory_id,
        trigger_assumption_id="asm-1",
        title="Stale machine status",
        steps=default_steps if steps is None else steps,
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        severity=0.8,
        plausibility_score=0.7,
        supporting_evidence_ids=evidence_ids,
    )


def _item(
    item_id: str,
    direction: EvidenceDirection = EvidenceDirection.SUPPORTS_VULNERABILITY,
    *,
    relevance_score: float = 0.9,
    source_reference: str | None = None,
) -> EvidenceItem:
    return EvidenceItem(
        id=item_id,
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference=source_reference or f"https://example.com/{item_id}",
        title_or_context="Laundry app review",
        content="Status was stale and I made a wasted trip.",
        relevance_score=relevance_score,
        direction=direction,
    )


def test_critic_marks_missing_then_grounded_when_citation_resolves():
    with EvidenceStore() as store:
        critic = ReflexionCritic(store)
        missing = critic.audit(_trajectory())
        assert CritiqueCode.UNRESOLVED_CITATION in {f.code for f in missing.findings}
        assert missing.assessment.grounding_level == GroundingLevel.NO_EVIDENCE_FOUND
        store.add_item(_item("ev-1"))
        grounded = critic.audit(_trajectory())
        assert grounded.grounded
        assert grounded.assessment.subject_id == "traj-1"
        assert grounded.resolved_evidence_ids == ("ev-1",)


def test_critic_flags_missing_citations_weak_relevance_and_neutral_evidence():
    with EvidenceStore() as store:
        store.add_items(
            (
                _item("ev-low", relevance_score=0.5),
                _item("ev-neutral", EvidenceDirection.NEUTRAL, relevance_score=0.95),
            )
        )
        critic = ReflexionCritic(store)

        no_cite = critic.audit(_trajectory(()))
        assert {f.code for f in no_cite.findings} == {
            CritiqueCode.MISSING_CITATION,
            CritiqueCode.WEAK_EVIDENCE,
        }
        assert no_cite.assessment.grounding_level == GroundingLevel.NO_EVIDENCE_FOUND
        assert not no_cite.grounded

        low_rel = critic.audit(_trajectory(("ev-low",)))
        assert {f.code for f in low_rel.findings} == {CritiqueCode.WEAK_EVIDENCE}
        assert not low_rel.grounded

        neutral = critic.audit(_trajectory(("ev-neutral",)))
        assert {f.code for f in neutral.findings} == {CritiqueCode.WEAK_EVIDENCE}
        assert not neutral.grounded


def test_critic_deduplicates_same_source_before_promoting_to_strong_evidence():
    with EvidenceStore() as store:
        same_ref = "https://example.com/shared-thread"
        store.add_items(
            (
                _item("ev-1", source_reference=same_ref),
                _item("ev-2", source_reference=same_ref),
                _item("ev-3", source_reference="https://other.example.com/review"),
            )
        )
        critic = ReflexionCritic(store)

        same_source = critic.audit(_trajectory(("ev-1", "ev-2")))
        assert same_source.grounded
        assert same_source.assessment.grounding_level == GroundingLevel.ANECDOTAL

        independent = critic.audit(_trajectory(("ev-1", "ev-3")))
        assert independent.grounded
        assert independent.assessment.grounding_level == GroundingLevel.STRONG_EVIDENCE


def test_critic_flags_invalid_step_structures():
    with EvidenceStore() as store:
        store.add_item(_item("ev-1"))
        critic = ReflexionCritic(store)

        empty_steps = critic.audit(_trajectory(("ev-1",), steps=()))
        assert CritiqueCode.INVALID_TRAJECTORY in {f.code for f in empty_steps.findings}
        assert not empty_steps.grounded

        non_consecutive = critic.audit(
            _trajectory(
                ("ev-1",),
                steps=(
                    FailureStep(
                        step_number=2,
                        event_description="Skipped step 1",
                        actor="Student",
                        direct_consequence="Out-of-order step",
                        emotional_or_friction_impact="Confusion",
                    ),
                ),
            )
        )
        assert CritiqueCode.INVALID_TRAJECTORY in {f.code for f in non_consecutive.findings}
        assert not non_consecutive.grounded


def test_critic_flags_opposing_evidence_and_claim_checker_failures():
    with EvidenceStore() as store:
        store.add_items((_item("ev-1"), _item("ev-2", EvidenceDirection.SUPPORTS_FEASIBILITY)))
        critic = ReflexionCritic(
            store, claim_verifier=lambda claim, items: False if "wasted" in claim else None
        )
        report = critic.audit(_trajectory(("ev-1", "ev-2")))
        codes = {finding.code for finding in report.findings}
        assert CritiqueCode.CONTRADICTORY_EVIDENCE in codes
        assert CritiqueCode.UNSUPPORTED_CLAIM in codes
        assert report.assessment.grounding_level == GroundingLevel.CONTRADICTORY
        assert not report.grounded


def test_critic_audit_tree_tracks_grounded_trajectory_ids():
    with EvidenceStore() as store:
        store.add_item(_item("ev-1"))
        critic = ReflexionCritic(store)
        tree = ScenarioTree(
            root_product_id="prod-1",
            trajectories=(
                _trajectory(("ev-1",), trajectory_id="traj-grounded"),
                _trajectory(("missing",), trajectory_id="traj-ungrounded"),
            ),
            total_branches_explored=2,
        )
        tree_critique = critic.audit_tree(tree)
        assert isinstance(tree_critique, TreeCritique)
        assert tree_critique.product_id == "prod-1"
        assert tree_critique.grounded_trajectory_ids == ("traj-grounded",)


def test_critic_validation_errors():
    with pytest.raises(TypeError):
        ReflexionCritic("not-a-store")  # type: ignore[arg-type]

    with EvidenceStore() as store:
        with pytest.raises(TypeError):
            ReflexionCritic(store, claim_verifier="not-callable")  # type: ignore[arg-type]

        critic = ReflexionCritic(store, claim_verifier=lambda claim, items: 1)  # type: ignore[arg-type, return-value]
        with pytest.raises(TypeError):
            critic.audit(_trajectory(()))

        with pytest.raises(TypeError):
            critic.audit("not-a-trajectory")  # type: ignore[arg-type]

        with pytest.raises(TypeError):
            critic.audit_tree("not-a-tree")  # type: ignore[arg-type]


def test_replanner_searches_gap_and_reaudits_without_auto_citing():
    tree = ScenarioTree(
        root_product_id="prod-1", trajectories=(_trajectory(),), total_branches_explored=1
    )
    with EvidenceStore() as store:
        critic = ReflexionCritic(store)
        seen = []

        def search(directive):
            seen.append(directive)
            return (_item("ev-1"), _item("new-analog"))

        result = ReplanningController(critic, search, max_queries=1).run(tree)
        assert len(seen) == 1
        assert seen[0].trajectory_id == "traj-1"
        assert not result.before.trajectories[0].grounded
        assert result.after.trajectories[0].grounded
        assert result.new_evidence_ids == ("ev-1", "new-analog")
        assert store.get_item("new-analog") is not None


def test_replanner_keeps_uncited_new_evidence_out_of_grounding():
    tree = ScenarioTree(
        root_product_id="prod-1", trajectories=(_trajectory(()),), total_branches_explored=1
    )
    with EvidenceStore() as store:
        result = ReplanningController(
            ReflexionCritic(store), lambda directive: (_item("new-1"),)
        ).run(tree)
        assert not result.after.trajectories[0].grounded
        assert CritiqueCode.MISSING_CITATION in {
            f.code for f in result.after.trajectories[0].findings
        }


def test_replanner_respects_max_queries_dedups_ids_and_skips_grounded_tree():
    with EvidenceStore() as store:
        store.add_item(_item("ev-ok"))
        critic = ReflexionCritic(store)

        grounded_tree = ScenarioTree(
            root_product_id="prod-1",
            trajectories=(_trajectory(("ev-ok",), trajectory_id="traj-ok"),),
            total_branches_explored=1,
        )
        calls = 0

        def counting_search(directive):
            nonlocal calls
            calls += 1
            return (_item("unused"),)

        noop_result = ReplanningController(critic, counting_search).run(grounded_tree)
        assert calls == 0
        assert noop_result.directives == ()
        assert noop_result.new_evidence_ids == ()
        assert noop_result.after.grounded_trajectory_ids == ("traj-ok",)

        multi_tree = ScenarioTree(
            root_product_id="prod-1",
            trajectories=(
                _trajectory(("ev-ok",), trajectory_id="traj-ok"),
                _trajectory(("m1",), trajectory_id="traj-gap-1"),
                _trajectory(("m1",), trajectory_id="traj-gap-1"),
                _trajectory(("m2",), trajectory_id="traj-gap-2"),
            ),
            total_branches_explored=4,
        )
        controller = ReplanningController(critic, counting_search, max_queries=2)
        directives = controller.plan(multi_tree)
        assert [d.trajectory_id for d in directives] == ["traj-gap-1", "traj-gap-2"]


def test_replanner_with_mock_search_tool_and_validation_errors():
    with EvidenceStore() as store:
        critic = ReflexionCritic(store)
        tool = MockSearchTool()

        with pytest.raises(TypeError):
            ReplanningController("not-a-critic", lambda d: ())  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            ReplanningController(critic, "not-callable")  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            ReplanningController(critic, lambda d: (), max_queries=0)
        with pytest.raises(ValueError):
            ReplanningController(critic, lambda d: (), max_queries=True)

        controller = ReplanningController(critic, lambda d: tool.execute(query=d.query))
        tree = ScenarioTree(
            root_product_id="prod-1",
            trajectories=(_trajectory(("missing",)),),
            total_branches_explored=1,
        )
        result = controller.run(tree)
        assert len(tool.call_history) == 1
        assert result.new_evidence_ids
        assert store.get_item(result.new_evidence_ids[0]) is not None

        with pytest.raises(TypeError):
            controller.plan("not-a-tree")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            controller.plan(tree, critique="not-a-critique")  # type: ignore[arg-type]

        wrong_product = TreeCritique(product_id="other-prod", trajectories=())
        with pytest.raises(ValueError):
            controller.plan(tree, critique=wrong_product)

        unknown_traj = TreeCritique(
            product_id="prod-1",
            trajectories=(critic.audit(_trajectory(("missing",), trajectory_id="other-traj")),),
        )
        with pytest.raises(ValueError):
            controller.plan(tree, critique=unknown_traj)

        bad_search = ReplanningController(critic, lambda d: ("not-an-item",))  # type: ignore[arg-type, return-value]
        with pytest.raises(TypeError):
            bad_search.run(tree)
