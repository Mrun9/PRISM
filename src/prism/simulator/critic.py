"""Evidence-backed critique of generated failure trajectories (TASK-4.1)."""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum

from pydantic import Field

from prism.contracts.base import PrismContract
from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    GroundingAssessment,
    GroundingLevel,
)
from prism.contracts.scenario import FailureTrajectory, ScenarioTree
from prism.memory.evidence_store import EvidenceStore


class CritiqueCode(str, Enum):
    MISSING_CITATION = "MISSING_CITATION"
    UNRESOLVED_CITATION = "UNRESOLVED_CITATION"
    WEAK_EVIDENCE = "WEAK_EVIDENCE"
    CONTRADICTORY_EVIDENCE = "CONTRADICTORY_EVIDENCE"
    UNSUPPORTED_CLAIM = "UNSUPPORTED_CLAIM"
    INVALID_TRAJECTORY = "INVALID_TRAJECTORY"


class CritiqueFinding(PrismContract):
    code: CritiqueCode
    trajectory_id: str = Field(min_length=1)
    detail: str = Field(min_length=1)
    step_number: int | None = Field(default=None, ge=1)


class TrajectoryCritique(PrismContract):
    trajectory_id: str = Field(min_length=1)
    assessment: GroundingAssessment
    resolved_evidence_ids: tuple[str, ...]
    unresolved_evidence_ids: tuple[str, ...]
    findings: tuple[CritiqueFinding, ...]

    @property
    def grounded(self) -> bool:
        return not self.findings and self.assessment.grounding_level in (
            GroundingLevel.ANECDOTAL,
            GroundingLevel.STRONG_EVIDENCE,
        )


class TreeCritique(PrismContract):
    product_id: str = Field(min_length=1)
    trajectories: tuple[TrajectoryCritique, ...]

    @property
    def grounded_trajectory_ids(self) -> tuple[str, ...]:
        return tuple(item.trajectory_id for item in self.trajectories if item.grounded)


ClaimVerifier = Callable[[str, tuple[EvidenceItem, ...]], bool | None]


class ReflexionCritic:
    """Audit citations and directional evidence; optionally verify individual claims.

    A missing verifier means semantic claim support is unknown, never silently verified.
    The verifier returns True, False, or None (unknown) for each claim.
    """

    def __init__(
        self, evidence_store: EvidenceStore, *, claim_verifier: ClaimVerifier | None = None
    ):
        if not isinstance(evidence_store, EvidenceStore):
            raise TypeError("evidence_store must be an EvidenceStore")
        if claim_verifier is not None and not callable(claim_verifier):
            raise TypeError("claim_verifier must be callable or None")
        self.evidence_store = evidence_store
        self.claim_verifier = claim_verifier

    def audit(self, trajectory: FailureTrajectory) -> TrajectoryCritique:
        if not isinstance(trajectory, FailureTrajectory):
            raise TypeError("trajectory must be a FailureTrajectory")
        findings: list[CritiqueFinding] = []

        def flag(code: CritiqueCode, detail: str, step_number: int | None = None) -> None:
            findings.append(
                CritiqueFinding(
                    code=code, trajectory_id=trajectory.id, detail=detail, step_number=step_number
                )
            )

        ids = tuple(dict.fromkeys(trajectory.supporting_evidence_ids))
        items: list[EvidenceItem] = []
        unresolved: list[str] = []
        if not ids:
            flag(CritiqueCode.MISSING_CITATION, "No evidence IDs cited.")
        for item_id in ids:
            item = self.evidence_store.get_item(item_id)
            if item is None or item.id != item_id:
                unresolved.append(item_id)
                flag(CritiqueCode.UNRESOLVED_CITATION, f"Evidence ID {item_id!r} is unresolved.")
            else:
                items.append(item)

        # Check independent source direction without fabricating an Assumption contract.
        unique: dict[str, EvidenceItem] = {}
        for item in items:
            fp = item.source_fingerprint or item.id
            previous = unique.get(fp)
            if previous is None or item.relevance_score > previous.relevance_score:
                unique[fp] = item
        relevant = tuple(item for item in unique.values() if item.relevance_score >= 0.70)
        vulnerable = tuple(
            item for item in relevant if item.direction == EvidenceDirection.SUPPORTS_VULNERABILITY
        )
        opposing = tuple(
            item
            for item in relevant
            if item.direction
            in (EvidenceDirection.SUPPORTS_FEASIBILITY, EvidenceDirection.CONTRADICTORY)
        )
        if not vulnerable:
            flag(
                CritiqueCode.WEAK_EVIDENCE, "No relevant independent source supports this failure."
            )
        if opposing:
            flag(CritiqueCode.CONTRADICTORY_EVIDENCE, "Relevant evidence disputes this failure.")
        if not trajectory.steps or any(
            step.step_number != index for index, step in enumerate(trajectory.steps, start=1)
        ):
            flag(CritiqueCode.INVALID_TRAJECTORY, "Failure steps must be nonempty and consecutive.")

        if self.claim_verifier is not None:
            for step in trajectory.steps:
                for claim in (step.event_description, step.direct_consequence):
                    verdict = self.claim_verifier(claim, tuple(items))
                    if verdict is False:
                        flag(
                            CritiqueCode.UNSUPPORTED_CLAIM,
                            f"Unsupported claim: {claim}",
                            step.step_number,
                        )
                    elif verdict is not None and verdict is not True:
                        raise TypeError("claim_verifier must return bool or None")

        if opposing:
            level = GroundingLevel.CONTRADICTORY
        elif len(vulnerable) >= 2:
            level = GroundingLevel.STRONG_EVIDENCE
        elif vulnerable:
            level = GroundingLevel.ANECDOTAL
        else:
            level = GroundingLevel.NO_EVIDENCE_FOUND
        assessment = GroundingAssessment(
            subject_id=trajectory.id,
            evidence_items=tuple(items),
            grounding_level=level,
            critique_notes="; ".join(f.detail for f in findings)
            or "Citations resolve to relevant vulnerability evidence.",
        )
        return TrajectoryCritique(
            trajectory_id=trajectory.id,
            assessment=assessment,
            resolved_evidence_ids=tuple(item.id for item in items),
            unresolved_evidence_ids=tuple(unresolved),
            findings=tuple(findings),
        )

    def audit_tree(self, tree: ScenarioTree) -> TreeCritique:
        if not isinstance(tree, ScenarioTree):
            raise TypeError("tree must be a ScenarioTree")
        return TreeCritique(
            product_id=tree.root_product_id,
            trajectories=tuple(self.audit(item) for item in tree.trajectories),
        )
