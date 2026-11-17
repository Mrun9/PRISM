"""PRISM Domain Data Contracts.

This package defines the strictly-typed Pydantic schemas shared across all
investigation, simulation, and evaluation modules.
"""

from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
    AssumptionPriority,
    ValidationStatus,
)
from prism.contracts.base import PrismContract
from prism.contracts.budget import BudgetLimits, BudgetUsage, RunBudget
from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    EvidenceSourceType,
    GroundingAssessment,
    GroundingLevel,
    calculate_source_fingerprint,
)
from prism.contracts.passage import (
    ClaimVerificationBatch,
    ClaimVerificationItem,
    ClaimVerificationVerdict,
    EvidenceRelationship,
    SelectedPassage,
    create_passage_id,
)
from prism.contracts.product import MAX_TARGET_PERSONAS, FeatureSpec, Persona, ProductIdea
from prism.contracts.report import (
    CitationAuditResult,
    RiskToValidate,
    StressTestReport,
    ValidationExperiment,
)
from prism.contracts.scenario import FailureStep, FailureTrajectory, ScenarioTree, TerminalOutcome
from prism.contracts.session import (
    AssumptionAction,
    AssumptionAuditEntry,
    PrismSession,
    SessionStatus,
)

__all__ = [
    "MAX_TARGET_PERSONAS",
    "Assumption",
    "AssumptionAction",
    "AssumptionAuditEntry",
    "AssumptionCategory",
    "AssumptionPriority",
    "BudgetLimits",
    "BudgetUsage",
    "CitationAuditResult",
    "ClaimVerificationBatch",
    "ClaimVerificationItem",
    "ClaimVerificationVerdict",
    "EvidenceDirection",
    "EvidenceItem",
    "EvidenceRelationship",
    "EvidenceSourceType",
    "FailureStep",
    "FailureTrajectory",
    "FeatureSpec",
    "GroundingAssessment",
    "GroundingLevel",
    "Persona",
    "PrismContract",
    "PrismSession",
    "ProductIdea",
    "RiskToValidate",
    "RunBudget",
    "ScenarioTree",
    "SelectedPassage",
    "SessionStatus",
    "StressTestReport",
    "TerminalOutcome",
    "ValidationExperiment",
    "ValidationStatus",
    "calculate_source_fingerprint",
    "create_passage_id",
]
