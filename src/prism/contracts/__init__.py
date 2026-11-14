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
from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    EvidenceSourceType,
    GroundingAssessment,
    GroundingLevel,
    calculate_source_fingerprint,
)
from prism.contracts.product import MAX_TARGET_PERSONAS, FeatureSpec, Persona, ProductIdea
from prism.contracts.report import (
    CitationAuditResult,
    RiskToValidate,
    StressTestReport,
    ValidationExperiment,
)
from prism.contracts.scenario import FailureStep, FailureTrajectory, ScenarioTree, TerminalOutcome

__all__ = [
    "MAX_TARGET_PERSONAS",
    "Assumption",
    "AssumptionCategory",
    "AssumptionPriority",
    "CitationAuditResult",
    "EvidenceDirection",
    "EvidenceItem",
    "EvidenceSourceType",
    "FailureStep",
    "FailureTrajectory",
    "FeatureSpec",
    "GroundingAssessment",
    "GroundingLevel",
    "Persona",
    "PrismContract",
    "ProductIdea",
    "RiskToValidate",
    "ScenarioTree",
    "StressTestReport",
    "TerminalOutcome",
    "ValidationExperiment",
    "ValidationStatus",
    "calculate_source_fingerprint",
]
