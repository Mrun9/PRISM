# PRISM Session State & Handoff Manifest

> **Single Source of Truth (NVIDIA Context-Compaction SSSM Pattern)**
> Paper: *"You Don't Need Long Context"* (Belcak et al., NVIDIA, Nov 2026)
> Keep context < 8k tokens. Load only this note + target `skills/<skill>/SKILL.md`.

## 1. Active Status
- **Current Milestone**: Sprint 3 in progress; LATS tree search and dynamic persona behavioral simulation engine implemented
- **Completed Tasks**:
  - `TASK-1.1`: Base LLM Provider, Mock Provider, and UF NaviGator Provider (`httpx`-based REST client).
  - `TASK-1.2`: SQLite Evidence Memory Store with FTS5 keyword indexing.
  - `TASK-1.3`: Declarative Tool Interface and `MockSearchTool` with seeded human failure evidence.
  - `TASK-2.1`: Human-Centered Assumption Extractor with Option A -> Option B adaptive backfill, anti-hallucination honest scarcity, and semantic Jaccard deduplication.
  - `TASK-2.2` & `TASK-2.3`: ReAct Evidence Investigator Engine (`src/prism/investigator/engine.py`) with deep configurable iteration depth, early termination on conclusive signals, SQLite evidence persistence, and Grounding Scorer (`src/prism/investigator/grounding.py`).
  - `TASK-3.1`: Provider-independent LATS tree search with immutable scenario prefixes, UCT selection, bounded expansion/rollout, global risk backpropagation, and seeded randomness.
  - `TASK-3.2`: Dynamic persona behavioral simulation engine (`src/prism/simulator/user.py`) with compounding cognitive load, tolerance-calibrated physical friction, nonlinear trust decay, explicit verified trust recovery, terminal-aware trajectory folding, behavioral disposition escalation, and a strict terminal/incomplete `ScenarioState` evaluator adapter for LATS.
- **Active Task**: `TASK-3.3` (Trajectory Evaluator & Value Function)
- **Last Updated**: 2026-11-11

## 2. Established Ground Truth Facts
- Strict Pydantic v2 schemas in `src/prism/contracts/` act as immutable data interfaces across all modules.
- Multi-model LLM abstraction implemented in `src/prism/providers/` (`BaseLLMProvider`, `NavigatorProvider`, `MockLLMProvider`).
- SQLite EvidenceStore with full-text search (FTS5) operational in `src/prism/memory/evidence_store.py`.
- Base tool contract and seeded mock review harvester in `src/prism/tools/`.
- Assumption engine implemented with Option A (human behavioral friction) and Option B (adaptive systemic gap probe) with semantic deduplication.
- ReAct investigation engine operational with:
  - Think-Act-Observe loop for analog review harvesting.
  - Deep iterative search with configurable limit and hard safety ceiling (max 6).
  - Early stopping when multiple high-relevance evidence items are collected.
  - Automatic `GroundingAssessment` generation and status update (`GROUNDED`, `VULNERABLE`, `REFUTED`).
- LATS exposes `ScenarioState`, `SearchNode`, and `LATSSearch` from `prism.explorer`.
- `LATSSearch(generate, evaluate, ...).search(initial_state)` returns the evaluated endpoint with highest mean risk; the full tree remains available as `root`.
- Search is synchronous, with injected generation/evaluation callables. Values are finite in [0, 1], higher means greater risk, and backup never alternates perspective.
- Terminal and incomplete cutoff paths are scored by the injected evaluator. No `FailureTrajectory` outcome, severity, or plausibility is fabricated.
- Default cycle identity uses the latest step's normalized event/actor/consequence/friction plus outcome; inject `state_key` for richer world-state identity. Separate branch histories remain distinct.
- Dynamic persona simulator exposes `UserBehavioralState`, `BehavioralAction`, `StepSimulationResult`, `TrajectorySimulationResult`, `PersonaSimulator`, and `create_trajectory_evaluator` from `prism.simulator`.
- 153 unit & BDD tests pass, including 68 focused LATS tests and 33 simulator tests; Ruff lint and formatting pass. No type checker is configured.

## 3. Modified / Created Files
- `src/prism/simulator/user.py`: Persona behavioral simulation engine, step transitions, trajectory simulation, and LATS evaluator adapter.
- `src/prism/simulator/__init__.py`: Public package exports for simulator module.
- `tests/unit/test_user_simulator.py`: Deterministic tests covering initialization, transition math, friction tolerance sensitivity, nonlinear compounding, justified recovery, behavioral escalation, bounded clamping, trajectory folding, and LATS integration.
- `src/prism/explorer/tree.py`: Scenario prefix, search node, and LATS engine.
- `src/prism/explorer/__init__.py`: Public package exports.
- `tests/unit/test_lats_tree.py`: Deterministic search, math, invariants, bounds, and error tests.
- `ROADMAP.md`: Updated task registry marking TASK-3.2 complete.
- `STATE.md`: Current handoff and collaborator conventions.

## 4. Architectural Notes & Invariants
- When testing human behavior and product failure dynamics, prefer Gherkin BDD scenarios in `tests/features/`.
- Fast mechanical logic, schemas, and math belong in `tests/unit/`.
- All tests must pass: `.venv/bin/pytest && .venv/bin/ruff check src tests`.

## 5. Next Task
- **Next Task ID**: `TASK-3.3` - Trajectory Evaluator & Value Function (`src/prism/explorer/value.py`)
- **Focus**: Scores failure likelihood, severity, and branch diversity to construct grounded `FailureTrajectory` and `ScenarioTree` deliverables from LATS search endpoints.
- **Verification Command**:
  ```bash
  .venv/bin/pytest && .venv/bin/ruff check src tests
  ```
