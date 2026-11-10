"""Deduplication and semantic redundancy filter for extracted assumptions."""

from __future__ import annotations

import re
from collections.abc import Sequence

from prism.contracts.assumption import Assumption, AssumptionPriority, ValidationStatus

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
    """Determine whether two assumptions convey effectively the same underlying risk.

    Guarantees:
    - Never merges across different products.
    - Never merges across different risk taxonomy categories.
    - Requires high lexical similarity and matching dependencies if features are declared.
    """
    if a.product_id != b.product_id:
        return False

    if a.category != b.category:
        return False

    sim = calculate_jaccard_similarity(a.statement, b.statement)
    if sim < similarity_threshold:
        return False

    # If both have declared features and similarity is not very high (< 0.75),
    # require at least one shared feature
    if a.related_features and b.related_features and sim < 0.75:
        shared_features = set(a.related_features).intersection(set(b.related_features))
        if not shared_features:
            return False

    return True


def _merge_cluster(cluster: list[Assumption]) -> Assumption:
    """Merge a cluster of redundant assumptions into a single canonical record with provenance."""
    # Canonical ID: prefer highest priority, then longest statement
    cluster.sort(
        key=lambda a: (
            PRIORITY_WEIGHTS.get(a.criticality, 0),
            len(a.statement),
        ),
        reverse=True,
    )
    primary = cluster[0]

    all_features: set[str] = set()
    all_source_ids: set[str] = set()
    alternate_statements: set[str] = set()

    for item in cluster:
        all_features.update(item.related_features)
        all_source_ids.add(item.id)
        if item.source_assumption_ids:
            all_source_ids.update(item.source_assumption_ids)
        if item.statement != primary.statement:
            alternate_statements.add(item.statement)
        if item.alternate_statements:
            alternate_statements.update(item.alternate_statements)

    # Status priority: VULNERABLE / REFUTED > GROUNDED > UNINVESTIGATED
    chosen_status = primary.status
    if any(a.status == ValidationStatus.REFUTED for a in cluster):
        chosen_status = ValidationStatus.REFUTED
    elif any(a.status == ValidationStatus.VULNERABLE for a in cluster):
        chosen_status = ValidationStatus.VULNERABLE
    elif any(a.status == ValidationStatus.GROUNDED for a in cluster):
        chosen_status = ValidationStatus.GROUNDED

    # Max confidence score if present
    scores = [a.confidence_score for a in cluster if a.confidence_score is not None]
    max_score = max(scores) if scores else primary.confidence_score

    return Assumption(
        id=primary.id,
        product_id=primary.product_id,
        category=primary.category,
        statement=primary.statement,
        criticality=primary.criticality,
        status=chosen_status,
        related_features=tuple(sorted(all_features)),
        source_assumption_ids=tuple(sorted(all_source_ids)),
        alternate_statements=tuple(sorted(alternate_statements)),
        confidence_score=max_score,
    )


def deduplicate_assumptions(
    assumptions: Sequence[Assumption], similarity_threshold: float = 0.55
) -> list[Assumption]:
    """Filter out semantically redundant assumptions using cluster-based component aggregation.

    Guarantees order-independent merging and complete provenance retention.
    """
    if not assumptions:
        return []

    n = len(assumptions)
    # Adjacency list for connected components
    adj: dict[int, list[int]] = {i: [] for i in range(n)}

    for i in range(n):
        for j in range(i + 1, n):
            if are_assumptions_redundant(assumptions[i], assumptions[j], similarity_threshold):
                adj[i].append(j)
                adj[j].append(i)

    visited: set[int] = set()
    clusters: list[list[Assumption]] = []

    for i in range(n):
        if i not in visited:
            component = []
            queue = [i]
            visited.add(i)
            while queue:
                curr = queue.pop(0)
                component.append(assumptions[curr])
                for neighbor in adj[curr]:
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append(neighbor)
            clusters.append(component)

    return [_merge_cluster(cluster) for cluster in clusters]
