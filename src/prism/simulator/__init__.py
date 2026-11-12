"""Persona behavioral simulation engine for compounding failure dynamics."""

from prism.simulator.critic import (
    CritiqueCode,
    CritiqueFinding,
    ReflexionCritic,
    TrajectoryCritique,
    TreeCritique,
)
from prism.simulator.user import (
    MAX_CONSECUTIVE_FAILURES,
    BehavioralAction,
    PersonaSimulator,
    StepSimulationResult,
    TrajectorySimulationResult,
    UserBehavioralState,
    create_trajectory_evaluator,
    simulate_step,
    simulate_trajectory,
)

__all__ = [
    "MAX_CONSECUTIVE_FAILURES",
    "BehavioralAction",
    "CritiqueCode",
    "CritiqueFinding",
    "PersonaSimulator",
    "ReflexionCritic",
    "StepSimulationResult",
    "TrajectoryCritique",
    "TrajectorySimulationResult",
    "TreeCritique",
    "UserBehavioralState",
    "create_trajectory_evaluator",
    "simulate_step",
    "simulate_trajectory",
]
