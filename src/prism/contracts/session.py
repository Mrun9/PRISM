"""Data contracts for Human-in-the-Loop (HITL) sessions and assumption auditing."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum

from pydantic import Field

from prism.contracts.assumption import Assumption
from prism.contracts.base import PrismContract
from prism.contracts.evidence import EvidenceItem
from prism.contracts.product import ProductIdea
from prism.contracts.report import StressTestReport


class SessionStatus(str, Enum):
    """Execution lifecycle state of a Human-in-the-Loop PRISM session."""

    DRAFT_ASSUMPTIONS = "draft_assumptions"  # Paused for human inspection & curation
    INVESTIGATING = "investigating"
    SIMULATING = "simulating"
    COMPLETED = "completed"
    FAILED = "failed"


class AssumptionAction(str, Enum):
    """Categorization of human or automated modifications to session assumptions."""

    AUTO_EXTRACTED = "auto_extracted"
    ADDED_BY_HUMAN = "added_by_human"
    UPDATED_BY_HUMAN = "updated_by_human"
    DELETED_BY_HUMAN = "deleted_by_human"
    TARGETED_GENERATION = "targeted_generation"


class AssumptionAuditEntry(PrismContract):
    """Immutable audit record of a human or model mutation to assumptions."""

    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    action: AssumptionAction
    assumption_id: str
    details: str


class PrismSession(PrismContract):
    """Comprehensive state of a Human-in-the-Loop stress-testing session."""

    session_id: str
    product: ProductIdea
    status: SessionStatus = Field(default=SessionStatus.DRAFT_ASSUMPTIONS)
    assumptions: tuple[Assumption, ...] = Field(default_factory=tuple)
    audit_trail: tuple[AssumptionAuditEntry, ...] = Field(default_factory=tuple)
    evidence_gathered: tuple[EvidenceItem, ...] = Field(default_factory=tuple)
    report: StressTestReport | None = None
    error_message: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
