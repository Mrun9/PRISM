"""PRISM Assumption Extraction Engine package."""

from prism.assumption_engine.dedup import (
    are_assumptions_redundant,
    calculate_jaccard_similarity,
    deduplicate_assumptions,
)
from prism.assumption_engine.extractor import (
    AssumptionExtractionBatch,
    AssumptionExtractor,
    RawAssumptionItem,
)

__all__ = [
    "AssumptionExtractionBatch",
    "AssumptionExtractor",
    "RawAssumptionItem",
    "are_assumptions_redundant",
    "calculate_jaccard_similarity",
    "deduplicate_assumptions",
]
