"""Grounding Assessment and Evidence Scoring logic."""

from __future__ import annotations

from collections.abc import Sequence

from prism.contracts.assumption import Assumption, ValidationStatus
from prism.contracts.evidence import EvidenceItem, GroundingAssessment, GroundingLevel


def evaluate_grounding(
    assumption: Assumption,
    evidence_items: Sequence[EvidenceItem],
    critique_notes: str = "",
) -> tuple[GroundingAssessment, ValidationStatus, float]:
    """Score empirical evidence strength, assign GroundingLevel, and determine ValidationStatus.

    Returns:
        (GroundingAssessment, updated ValidationStatus, confidence_score)
    """
    if not evidence_items:
        assessment = GroundingAssessment(
            subject_id=assumption.id,
            evidence_items=[],
            grounding_level=GroundingLevel.NO_EVIDENCE_FOUND,
            critique_notes=critique_notes or "No empirical analog evidence found to corroborate or refute.",
        )
        return assessment, ValidationStatus.VULNERABLE, 0.2

    # Filter by relevance threshold
    high_relevance_items = [e for e in evidence_items if e.relevance_score >= 0.75]
    avg_relevance = sum(e.relevance_score for e in evidence_items) / len(evidence_items)

    # Analyze textual sentiment/direction from evidence items
    negative_friction_indicators = [
        "abandon", "infuriating", "waste", "failed", "broke", "complaint", "false",
        "deleted", "hated", "unreliable", "drop", "annoy", "stale", "died", "degrade",
    ]

    friction_signals = 0
    for item in evidence_items:
        text = f"{item.title_or_context} {item.content}".lower()
        if any(term in text for term in negative_friction_indicators):
            friction_signals += 1

    friction_ratio = friction_signals / len(evidence_items)

    # Determine grounding level and status
    if len(high_relevance_items) >= 2 or (len(high_relevance_items) >= 1 and avg_relevance >= 0.88):
        grounding_level = GroundingLevel.STRONG_EVIDENCE
        # If strong empirical evidence demonstrates users suffer friction/abandonment,
        # the assumption is proven fragile and VULNERABLE to post-launch failure
        if friction_ratio >= 0.40:
            updated_status = ValidationStatus.VULNERABLE
            confidence = min(0.95, 0.75 + (avg_relevance * 0.2))
            default_critique = (
                f"Strong empirical evidence across {len(evidence_items)} sources shows consistent "
                f"user friction or failure analogs."
            )
        else:
            updated_status = ValidationStatus.GROUNDED
            confidence = min(0.90, 0.70 + (avg_relevance * 0.2))
            default_critique = "Empirical data supports feasibility under tested operational conditions."
    elif evidence_items:
        grounding_level = GroundingLevel.ANECDOTAL
        updated_status = ValidationStatus.VULNERABLE if friction_ratio > 0.3 else ValidationStatus.UNINVESTIGATED
        confidence = 0.50 + (avg_relevance * 0.2)
        default_critique = "Anecdotal evidence found with limited sample size; warrants live pilot validation."
    else:
        grounding_level = GroundingLevel.NO_EVIDENCE_FOUND
        updated_status = ValidationStatus.VULNERABLE
        confidence = 0.2
        default_critique = "No direct empirical evidence found."

    assessment = GroundingAssessment(
        subject_id=assumption.id,
        evidence_items=list(evidence_items),
        grounding_level=grounding_level,
        critique_notes=critique_notes or default_critique,
    )

    return assessment, updated_status, round(confidence, 2)
