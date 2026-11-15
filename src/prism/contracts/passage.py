"""Passage-level evidence and batched claim verification contracts."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from enum import Enum
from threading import RLock
from urllib.parse import urlparse

from pydantic import AwareDatetime, Field

from prism.contracts.base import PrismContract
from prism.contracts.evidence import EvidenceDirection, EvidenceItem, EvidenceSourceType


class EvidenceRelationship(str, Enum):
    """Categorization of evidence relationship relative to product and assumption."""

    DIRECT = "Direct"
    ANALOGOUS = "Analogous"
    BACKGROUND = "Background"
    IRRELEVANT = "Irrelevant"


class ClaimVerificationVerdict(str, Enum):
    """Independent semantic claim verification verdict against cited passage."""

    SUPPORTED = "Supported"
    CONTRADICTED = "Contradicted"
    UNKNOWN = "Unknown"


class SelectedPassage(PrismContract):
    """Exact extracted textual passage with attribution, relationship, and token budget metadata."""

    passage_id: str = Field(min_length=1, description="Deterministic passage identifier")
    source_url: str = Field(min_length=1, description="Canonical destination URL")
    title: str = Field(min_length=1, description="Page or passage context title")
    exact_text: str = Field(min_length=1, description="Verbatim extracted passage excerpt")
    content_hash: str = Field(min_length=1, description="SHA-256 fingerprint of the full page/text")
    fetched_at: AwareDatetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="Timezone-aware retrieval timestamp",
    )
    relevance_score: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Lexical/mechanism relevance score against the assumption",
    )
    evidence_relationship: EvidenceRelationship = Field(
        default=EvidenceRelationship.IRRELEVANT,
        description="Direct, Analogous, Background, or Irrelevant",
    )
    evidence_direction: EvidenceDirection = EvidenceDirection.NEUTRAL
    rejection_reason: str | None = Field(
        default=None,
        description="Audit reason if excluded (e.g. 'below_relevance_threshold', 'budget_exceeded')",
    )
    matched_mechanism: str | None = Field(
        default=None,
        description="Failure mechanism or analog cues that qualified the passage",
    )
    token_count: int = Field(
        default=0,
        ge=0,
        description="Precomputed token size of exact_text for context budget packing",
    )
    source_domain: str = Field(
        default="",
        description="Canonical source hostname for syndication and duplicate detection",
    )

    def model_post_init(self, context: object, /) -> None:
        if not self.source_domain and self.source_url:
            parsed = urlparse(self.source_url)
            domain = parsed.netloc.lower().removeprefix("www.")
            object.__setattr__(self, "source_domain", domain)

    def to_evidence_item(self) -> EvidenceItem:
        """Convert to standard EvidenceItem for storage in SQLite EvidenceStore."""
        direction = self.evidence_direction
        return EvidenceItem(
            id=self.passage_id,
            source_type=EvidenceSourceType.WEB_SEARCH,
            source_reference=self.source_url,
            title_or_context=f"[{self.evidence_relationship.value}] {self.title}",
            content=self.exact_text,
            relevance_score=self.relevance_score,
            direction=direction,
        )


class ClaimVerificationItem(PrismContract):
    """Batched verification audit for a single scenario claim against a cited passage."""

    trajectory_id: str = ""
    step_number: int = Field(ge=1, description="Scenario step number being audited")
    claim: str = Field(min_length=1, description="Event or consequence statement")
    passage_id: str = Field(min_length=1, description="Cited passage ID")
    verdict: ClaimVerificationVerdict = Field(description="Supported, Contradicted, or Unknown")
    supporting_quote: str = Field(
        default="",
        description="Verbatim sentence from the cited passage demonstrating support/contradiction",
    )
    rationale: str = Field(
        min_length=1,
        description="Audit justification explaining the verdict within the passage scope",
    )


class ClaimVerificationBatch(PrismContract):
    """Bounded batch verification report evaluating multiple claim-passage citations."""

    verifications: list[ClaimVerificationItem] = Field(default_factory=list)


def create_passage_id(url: str, text: str) -> str:
    """Generate deterministic passage ID prefixed with 'psg_'."""
    digest = hashlib.sha256((url.strip() + "::" + text.strip()).encode()).hexdigest()[:16]
    return f"psg_{digest}"


class ContentCache:
    """Thread-safe cache storing fetched page texts by canonical URL and content hash."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._cache: dict[tuple[str, str], str] = {}

    def get(self, url: str, content_hash: str) -> str | None:
        with self._lock:
            return self._cache.get((url, content_hash))

    def set(self, url: str, content_hash: str, text: str) -> None:
        with self._lock:
            self._cache[(url, content_hash)] = text


class RelevanceCache:
    """Thread-safe cache storing relevance decisions by assumption, passage hash, and policy version."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._cache: dict[tuple[str, str, str], SelectedPassage] = {}

    def get(
        self, assumption_id: str, passage_hash: str, policy_version: str
    ) -> SelectedPassage | None:
        with self._lock:
            return self._cache.get((assumption_id, passage_hash, policy_version))

    def set(
        self, assumption_id: str, passage_hash: str, policy_version: str, passage: SelectedPassage
    ) -> None:
        with self._lock:
            self._cache[(assumption_id, passage_hash, policy_version)] = passage
