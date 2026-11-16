"""Evidence and Grounding data contracts."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from enum import Enum
from urllib.parse import urlparse

from pydantic import AwareDatetime, Field

from prism.contracts.base import PrismContract


class EvidenceSourceType(str, Enum):
    """Source classification for empirical grounding."""

    APP_REVIEWS = "APP_REVIEWS"
    COMPLAINT_DATASET = "COMPLAINT_DATASET"
    FORUM_COMMUNITY = "FORUM_COMMUNITY"
    WEB_SEARCH = "WEB_SEARCH"
    RESEARCH_PAPER = "RESEARCH_PAPER"
    INDUSTRY_BENCHMARK = "INDUSTRY_BENCHMARK"


class EvidenceDirection(str, Enum):
    """Directional classification of evidence relative to product feasibility or risk."""

    SUPPORTS_VULNERABILITY = "SUPPORTS_VULNERABILITY"
    SUPPORTS_FEASIBILITY = "SUPPORTS_FEASIBILITY"
    NEUTRAL = "NEUTRAL"
    CONTRADICTORY = "CONTRADICTORY"


class GroundingLevel(str, Enum):
    """Level of empirical backing found for a claim."""

    STRONG_EVIDENCE = "STRONG_EVIDENCE"
    ANECDOTAL = "ANECDOTAL"
    CONTRADICTORY = "CONTRADICTORY"
    NO_EVIDENCE_FOUND = "NO_EVIDENCE_FOUND"


def normalize_source_reference(source_reference: str) -> str:
    """Canonicalize a source reference (URL, paper DOI/title, citation) to an independent source identifier."""
    ref = source_reference.strip().lower()
    if "://" in ref or ref.startswith(
        ("http://", "https://", "synthetic://", "arxiv://", "doi://")
    ):
        try:
            parsed = urlparse(ref)
            netloc = parsed.netloc.lower().removeprefix("www.")
            path = parsed.path.rstrip("/")
            return f"{parsed.scheme}://{netloc}{path}"
        except (ValueError, AttributeError):
            pass
    return re.sub(r"\s+", " ", ref)


def calculate_source_fingerprint(source_reference: str, content: str = "") -> str:
    """Compute deterministic SHA-256 fingerprint for an independent empirical source entity.

    The fingerprint is derived strictly from the canonicalized source reference (e.g. URL,
    publication, or repository domain) rather than the excerpt content, guaranteeing that multiple
    quotes from the same source do not artificially inflate independent evidence counts.
    """
    canonical_source = normalize_source_reference(source_reference)
    return hashlib.sha256(canonical_source.encode("utf-8")).hexdigest()[:16]


class EvidenceItem(PrismContract):
    """A harvested piece of real-world evidence used to ground risk hypotheses."""

    id: str = Field(min_length=1, description="Unique identifier for the evidence snippet")
    source_type: EvidenceSourceType = Field(description="Origin channel of this evidence")
    source_reference: str = Field(
        min_length=1, description="URL, paper citation, or dataset identifier"
    )
    title_or_context: str = Field(
        min_length=1, description="Context or product domain of the evidence"
    )
    content: str = Field(min_length=1, description="Extracted textual evidence or quote")
    domain: str = Field(default="", description="Product domain of the source record")
    taxonomy_category: str = Field(default="", description="Failure taxonomy category")
    verified: bool = Field(default=False, description="Whether source provenance was verified")
    relevance_score: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description="Relevance to the target assumption/scenario",
    )
    direction: EvidenceDirection = Field(
        default=EvidenceDirection.SUPPORTS_VULNERABILITY,
        description="Empirical finding direction",
    )
    source_fingerprint: str = Field(
        default="",
        description="Deterministic hash to detect duplicate scrape sources",
    )
    harvested_at: AwareDatetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="Timezone-aware timestamp when the item was harvested",
    )

    def model_post_init(self, context: object, /) -> None:
        """Automatically populate source_fingerprint if not provided."""
        if not self.source_fingerprint:
            object.__setattr__(
                self,
                "source_fingerprint",
                calculate_source_fingerprint(self.source_reference, self.content),
            )


class GroundingAssessment(PrismContract):
    """Audit outcome linking an assumption or failure path to empirical evidence."""

    subject_id: str = Field(
        min_length=1, description="ID of the assumption or failure trajectory assessed"
    )
    evidence_items: tuple[EvidenceItem, ...] = Field(
        default_factory=tuple,
        description="Supporting or refuting evidence items",
    )
    grounding_level: GroundingLevel = Field(description="Confidence rating of empirical grounding")
    critique_notes: str = Field(
        min_length=1,
        description="Reflexion notes explaining why this claim is supported or unsubstantiated",
    )
