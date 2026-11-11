"""Persona behavioral simulation engine for compounding failure dynamics."""

from prism.simulator.user import (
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
    "BehavioralAction",
    "PersonaSimulator",
    "StepSimulationResult",
    "TrajectorySimulationResult",
    "UserBehavioralState",
    "create_trajectory_evaluator",
    "simulate_step",
    "simulate_trajectory",
]
