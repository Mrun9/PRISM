"""Evidence and Grounding data contracts."""

from datetime import UTC, datetime
from enum import Enum

from pydantic import BaseModel, Field


class EvidenceSourceType(str, Enum):
    """Source classification for empirical grounding."""

    APP_REVIEWS = "APP_REVIEWS"
    COMPLAINT_DATASET = "COMPLAINT_DATASET"
    FORUM_COMMUNITY = "FORUM_COMMUNITY"
    WEB_SEARCH = "WEB_SEARCH"
    RESEARCH_PAPER = "RESEARCH_PAPER"
    INDUSTRY_BENCHMARK = "INDUSTRY_BENCHMARK"


class GroundingLevel(str, Enum):
    """Level of empirical backing found for a claim."""

    STRONG_EVIDENCE = "STRONG_EVIDENCE"
    ANECDOTAL = "ANECDOTAL"
    CONTRADICTORY = "CONTRADICTORY"
    NO_EVIDENCE_FOUND = "NO_EVIDENCE_FOUND"


class EvidenceItem(BaseModel):
    """A harvested piece of real-world evidence used to ground risk hypotheses."""

    id: str = Field(description="Unique identifier for the evidence snippet")
    source_type: EvidenceSourceType = Field(description="Origin channel of this evidence")
    source_reference: str = Field(description="URL, paper citation, or dataset identifier")
    title_or_context: str = Field(description="Context or product domain of the evidence")
    content: str = Field(description="Extracted textual evidence or quote")
    relevance_score: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description="Relevance to the target assumption/scenario",
    )
    harvested_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="Timestamp when the item was harvested",
    )


class GroundingAssessment(BaseModel):
    """Audit outcome linking an assumption or failure path to empirical evidence."""

    subject_id: str = Field(description="ID of the assumption or failure trajectory assessed")
    evidence_items: list[EvidenceItem] = Field(
        default_factory=list,
        description="Supporting or refuting evidence items",
    )
    grounding_level: GroundingLevel = Field(description="Confidence rating of empirical grounding")
    critique_notes: str = Field(
        description="Reflexion notes explaining why this claim is supported or unsubstantiated"
    )
