"""Small synthetic pipeline snapshots shared by unit and behavioral tests."""

from datetime import UTC, datetime

from prism.contracts import (
    Assumption,
    AssumptionCategory,
    EvidenceItem,
    EvidenceSourceType,
    FailureStep,
    FailureTrajectory,
    ScenarioTree,
    TerminalOutcome,
)
from prism.memory.evidence_store import EvidenceStore
from prism.simulator import ReflexionCritic
from prism.synthesizer import SynthesisInput

STAMP = datetime(2026, 11, 12, tzinfo=UTC)


def synthesis_bundle() -> SynthesisInput:
    assumption = Assumption(
        id="a-status",
        product_id="laundry",
        category=AssumptionCategory.TRUST_AND_PERCEPTION,
        statement="Students trust the displayed washer availability",
    )
    evidence = EvidenceItem(
        id="e-status",
        source_type=EvidenceSourceType.APP_REVIEWS,
        source_reference="synthetic://laundry-review",
        title_or_context="Synthetic laundry review",
        content="The app displayed vacant but the washer was occupied.",
        harvested_at=STAMP,
    )
    trajectory = FailureTrajectory(
        id="t-status",
        trigger_assumption_id=assumption.id,
        title="Stale status wastes a trip",
        steps=(
            FailureStep(
                step_number=1,
                actor="Student",
                event_description="Student follows a vacant status",
                direct_consequence="Student arrives at an occupied washer",
                emotional_or_friction_impact="Trust declines after the wasted trip",
            ),
        ),
        terminal_outcome=TerminalOutcome.TRUST_EROSION,
        severity=0.8,
        plausibility_score=0.6,
        supporting_evidence_ids=(evidence.id,),
    )
    uncited = trajectory.model_copy(
        update={
            "id": "t-uncited",
            "title": "Unverified repeat of the status scenario",
            "supporting_evidence_ids": (),
        }
    )
    tree = ScenarioTree(
        root_product_id="laundry", trajectories=(trajectory, uncited), total_branches_explored=4
    )
    with EvidenceStore() as store:
        store.add_item(evidence)
        critique = ReflexionCritic(store).audit_tree(tree)
    return SynthesisInput(
        product_name="Campus Laundry",
        tree=tree,
        critique=critique,
        assumptions=(assumption,),
        evidence=(evidence,),
        generated_at=STAMP,
    )
