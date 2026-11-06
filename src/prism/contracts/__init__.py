"""PRISM Domain Data Contracts.

This package defines the strictly-typed Pydantic schemas shared across all
investigation, simulation, and evaluation modules.
"""

from prism.contracts.assumption import Assumption, AssumptionCategory, AssumptionPriority
from prism.contracts.evidence import EvidenceItem, EvidenceSourceType, GroundingAssessment
from prism.contracts.product import FeatureSpec, Persona, ProductIdea
from prism.contracts.report import RiskToValidate, StressTestReport, ValidationExperiment
from prism.contracts.scenario import FailureStep, FailureTrajectory, ScenarioTree, TerminalOutcome

__all__ = [
    "Assumption",
    "AssumptionCategory",
    "AssumptionPriority",
    "EvidenceItem",
    "EvidenceSourceType",
    "FailureStep",
    "FailureTrajectory",
    "FeatureSpec",
    "GroundingAssessment",
    "Persona",
    "ProductIdea",
    "RiskToValidate",
    "ScenarioTree",
    "StressTestReport",
    "TerminalOutcome",
    "ValidationExperiment",
]
