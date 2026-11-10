"""Deduplication and semantic redundancy filter for extracted assumptions."""

from __future__ import annotations

import re
from collections.abc import Sequence

from prism.contracts.assumption import Assumption, AssumptionPriority

STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "of", "to", "in", "on", "for",
    "with", "at", "by", "from", "as", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "can", "could", "will", "would", "should",
    "it", "its", "that", "this", "these", "those", "user", "users", "product", "app",
}

PRIORITY_WEIGHTS = {
    AssumptionPriority.CRITICAL: 4,
    AssumptionPriority.HIGH: 3,
    AssumptionPriority.MEDIUM: 2,
    AssumptionPriority.LOW: 1,
}


def _tokenize(text: str) -> set[str]:
    """Extract filtered normalized tokens from text."""
    words = re.findall(r"\b[a-z0-9]+\b", text.lower())
    return {w for w in words if w not in STOP_WORDS and len(w) > 1}


def calculate_jaccard_similarity(text_a: str, text_b: str) -> float:
    """Calculate token-level Jaccard similarity between two statements."""
    tokens_a = _tokenize(text_a)
    tokens_b = _tokenize(text_b)
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = tokens_a.intersection(tokens_b)
    union = tokens_a.union(tokens_b)
    return len(intersection) / len(union)


def are_assumptions_redundant(
    a: Assumption, b: Assumption, similarity_threshold: float = 0.55
) -> bool:
    """Determine whether two assumptions convey effectively the same underlying risk."""
    sim = calculate_jaccard_similarity(a.statement, b.statement)

    # If the text is nearly identical across any category, they are redundant
    if sim >= 0.70:
        return True

    # If in the same category and shares high similarity
    if a.category == b.category and sim >= similarity_threshold:
        return True

    # If they share related features and high similarity
    shared_features = set(a.related_features).intersection(set(b.related_features))
    return bool(shared_features and sim >= similarity_threshold)


def deduplicate_assumptions(
    assumptions: Sequence[Assumption], similarity_threshold: float = 0.55
) -> list[Assumption]:
    """Filter out semantically redundant assumptions, preserving the highest priority and detail."""
    unique: list[Assumption] = []

    for candidate in assumptions:
        matched_idx: int | None = None
        for i, existing in enumerate(unique):
            if are_assumptions_redundant(candidate, existing, similarity_threshold):
                matched_idx = i
                break

        if matched_idx is None:
            unique.append(candidate)
        else:
            # Merge with existing
            existing = unique[matched_idx]
            # Union related features
            merged_features = sorted(set(existing.related_features + candidate.related_features))
            # Keep higher criticality
            higher_priority = (
                candidate.criticality
                if PRIORITY_WEIGHTS.get(candidate.criticality, 0)
                > PRIORITY_WEIGHTS.get(existing.criticality, 0)
                else existing.criticality
            )
            # Choose more descriptive/detailed statement
            chosen_statement = (
                candidate.statement
                if len(candidate.statement) > len(existing.statement)
                else existing.statement
            )

            unique[matched_idx] = Assumption(
                id=existing.id,
                product_id=existing.product_id,
                category=existing.category,
                statement=chosen_statement,
                criticality=higher_priority,
                status=existing.status,
                related_features=merged_features,
                confidence_score=existing.confidence_score,
            )

    return unique
