"""Grounding Assessment and Evidence Scoring logic."""

from __future__ import annotations

from collections.abc import Sequence

from prism.contracts.assumption import Assumption, ValidationStatus
from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    GroundingAssessment,
    GroundingLevel,
)


def evaluate_grounding(
    assumption: Assumption,
    evidence_items: Sequence[EvidenceItem],
    critique_notes: str = "",
) -> tuple[GroundingAssessment, ValidationStatus, float]:
    """Score empirical evidence strength, assign GroundingLevel, and determine ValidationStatus.

    Uses independent source fingerprints and explicit EvidenceDirection classifications
    rather than fragile keyword matching.

    Returns:
        (GroundingAssessment, updated ValidationStatus, confidence_score)
    """
    if not evidence_items:
        assessment = GroundingAssessment(
            subject_id=assumption.id,
            evidence_items=(),
            grounding_level=GroundingLevel.NO_EVIDENCE_FOUND,
            critique_notes=critique_notes
            or "No empirical analog evidence found to corroborate or refute.",
        )
        return assessment, ValidationStatus.UNINVESTIGATED, 0.2

    # Deduplicate by unique source fingerprint
    unique_by_fingerprint: dict[str, EvidenceItem] = {}
    for item in evidence_items:
        # If fingerprint wasn't precomputed, item.source_fingerprint was set in post_init
        fp = item.source_fingerprint or item.id
        if fp not in unique_by_fingerprint or item.relevance_score > unique_by_fingerprint[fp].relevance_score:
            unique_by_fingerprint[fp] = item

    distinct_evidence = list(unique_by_fingerprint.values())
    relevant_items = [e for e in distinct_evidence if e.relevance_score >= 0.70]
    avg_relevance = (
        sum(e.relevance_score for e in relevant_items) / len(relevant_items)
        if relevant_items
        else 0.0
    )

    # Count directional evidence from independent sources
    vuln_sources = [
        e for e in relevant_items if e.direction == EvidenceDirection.SUPPORTS_VULNERABILITY
    ]
    feas_sources = [
        e for e in relevant_items if e.direction == EvidenceDirection.SUPPORTS_FEASIBILITY
    ]
    contra_sources = [
        e for e in relevant_items if e.direction == EvidenceDirection.CONTRADICTORY
    ]

    # Evaluate grounding thresholds
    if len(relevant_items) >= 2 or (len(relevant_items) >= 1 and avg_relevance >= 0.90):
        # Multiple strong independent sources
        if len(contra_sources) >= 1 or (len(vuln_sources) >= 1 and len(feas_sources) >= 1):
            grounding_level = GroundingLevel.CONTRADICTORY
            updated_status = ValidationStatus.CONTRADICTORY
            confidence = 0.75
            default_critique = (
                f"Contradictory findings across {len(relevant_items)} independent sources: "
                f"some analogs report operational viability while others report severe user friction."
            )
        elif len(vuln_sources) >= 2 or (len(vuln_sources) >= 1 and avg_relevance >= 0.88):
            grounding_level = GroundingLevel.STRONG_EVIDENCE
            updated_status = ValidationStatus.VULNERABLE
            confidence = min(0.98, 0.75 + (avg_relevance * 0.2))
            default_critique = (
                f"Strong empirical evidence across {len(vuln_sources)} independent sources confirms "
                f"users consistently encounter friction or failure under this assumption."
            )
        elif len(feas_sources) >= 2:
            grounding_level = GroundingLevel.STRONG_EVIDENCE
            updated_status = ValidationStatus.GROUNDED
            confidence = min(0.95, 0.70 + (avg_relevance * 0.2))
            default_critique = (
                f"Strong empirical evidence across {len(feas_sources)} independent sources indicates "
                f"the assumption is viable under tested operational conditions."
            )
        else:
            # Mostly neutral context
            grounding_level = GroundingLevel.ANECDOTAL
            updated_status = ValidationStatus.UNINVESTIGATED
            confidence = 0.50
            default_critique = (
                "Harvested evidence is largely descriptive or neutral, lacking clear directional signal."
            )

    elif relevant_items:
        # Single source or marginal relevance
        grounding_level = GroundingLevel.ANECDOTAL
        if vuln_sources:
            updated_status = ValidationStatus.VULNERABLE
            confidence = 0.60
            default_critique = "Anecdotal evidence indicates potential user friction; warrants live pilot validation."
        elif feas_sources:
            updated_status = ValidationStatus.GROUNDED
            confidence = 0.60
            default_critique = "Anecdotal evidence suggests feasibility with limited sample size."
        else:
            updated_status = ValidationStatus.UNINVESTIGATED
            confidence = 0.40
            default_critique = "Anecdotal evidence lacks definitive directional friction."
    else:
        grounding_level = GroundingLevel.NO_EVIDENCE_FOUND
        updated_status = ValidationStatus.UNINVESTIGATED
        confidence = 0.2
        default_critique = "No sufficiently relevant empirical analog evidence was discovered."

    assessment = GroundingAssessment(
        subject_id=assumption.id,
        evidence_items=tuple(distinct_evidence),
        grounding_level=grounding_level,
        critique_notes=critique_notes or default_critique,
    )

    return assessment, updated_status, round(confidence, 2)
