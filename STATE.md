# PRISM Session State & Handoff Manifest

> **Single Source of Truth (NVIDIA Context-Compaction SSSM Pattern)**
> Paper: *"You Don't Need Long Context"* (Belcak et al., NVIDIA, Nov 2026)
> Keep context < 8k tokens. Load only this note + target `skills/<skill>/SKILL.md`.

## 1. Active Status
- **Current Milestone**: Sprint 3 complete (LATS tree search, persona simulator, and trajectory value evaluator implemented); ready for Sprint 4
- **Completed Tasks**:
  - `TASK-1.1`: Base LLM Provider, Mock Provider, and UF NaviGator Provider (`httpx`-based REST client).
  - `TASK-1.2`: SQLite Evidence Memory Store with FTS5 keyword indexing.
  - `TASK-1.3`: Declarative Tool Interface and `MockSearchTool` with seeded human failure evidence.
  - `TASK-2.1`: Human-Centered Assumption Extractor with Option A -> Option B adaptive backfill, anti-hallucination honest scarcity, and semantic Jaccard deduplication.
  - `TASK-2.2` & `TASK-2.3`: ReAct Evidence Investigator Engine (`src/prism/investigator/engine.py`) with deep configurable iteration depth, early termination on conclusive signals, SQLite evidence persistence, and Grounding Scorer (`src/prism/investigator/grounding.py`).
  - `TASK-3.1`: Provider-independent LATS tree search with immutable scenario prefixes, UCT selection, bounded expansion/rollout, global risk backpropagation, and seeded randomness.
  - `TASK-3.2`: Dynamic persona behavioral simulation engine (`src/prism/simulator/user.py`) with compounding cognitive load, tolerance-calibrated physical friction, nonlinear trust decay, explicit verified trust recovery, terminal-aware trajectory folding, behavioral disposition escalation, and a strict terminal/incomplete `ScenarioState` evaluator adapter for LATS.
  - `TASK-3.3`: Deterministic, explainable trajectory evaluator and value function (`src/prism/explorer/value.py`) with immutable `PrismContract` config/result breakdown models, evidence-store/fingerprint grounding, TASK-3.2 behavioral risk integration, peer-level branch diversity, deterministic SHA-256 trajectory IDs/titles, and grounded `FailureTrajectory`/`ScenarioTree` aggregation.
- **Active Task**: `TASK-4.1` (Reflexion Critic)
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
- Trajectory evaluator (`prism.explorer`) additionally exports:
  - Config & status contracts: `DEFAULT_POLICY_VERSION`, `EvidenceSupportStatus`, `TerminalOutcomeSeverityConfig`, `CriticalityWeightConfig`, `ValidationStatusPriorConfig`, `BehavioralActionRiskConfig`, `TrajectoryEvaluatorConfig`.
  - Evaluation & tree contracts: `EvidenceEvaluation`, `TrajectoryScoreBreakdown`, `TrajectoryEvaluation`, `ScenarioTreeEvaluation`.
  - Evaluator & helpers: `TrajectoryEvaluator`, `build_trajectory_id`, `build_trajectory_title`, `compute_pairwise_diversity`, `compute_branch_diversity`, `collect_search_endpoints`.
- Key TASK-3.3 invariants:
  - All config/result models inherit `PrismContract` (`frozen=True`, `extra="forbid"`), reject `bool`, `NaN`, `Inf`, and overflow ints, and clamp all scores to finite `[0.0, 1.0]`.
  - State-level evaluation keeps `branch_diversity_score=None`; `as_lats_evaluator()` depends only on the evaluated state; diversity is computed strictly with explicit peer trajectories or at the `ScenarioTree` boundary (duplicate branches get `0.0`).
  - Evidence scoring deduplicates IDs and collapses same-source excerpts via canonical `source_fingerprint` (`evaluate_grounding`); missing or unverified evidence scores `0.0` and stays explicitly marked (`MISSING`/`UNVERIFIED`/`PARTIAL`).
  - Only confirmed terminal states with `>= 1` step become `FailureTrajectory` objects, preserving assumption ID, steps, terminal outcome, and evidence IDs verbatim; `ScenarioTree.total_branches_explored` always requires explicit search metadata.
- 191 unit & BDD tests pass, including 37 focused trajectory-value unit tests and 1 end-to-end LATS -> simulator -> evaluator -> ScenarioTree BDD scenario; Ruff lint and formatting pass. No type checker is configured.

## 3. Modified / Created Files
- `src/prism/explorer/value.py`: Trajectory evaluator, config/breakdown/tree contracts, evidence audit, diversity metrics, and `FailureTrajectory`/`ScenarioTree` builders.
- `src/prism/explorer/__init__.py`: Updated public exports for TASK-3.1 and TASK-3.3.
- `tests/unit/test_trajectory_value.py`: 37 deterministic unit and adversarial tests for TASK-3.3.
- `tests/features/trajectory_evaluation.feature`: BDD scenario covering LATS -> simulator -> value evaluator -> `ScenarioTree`.
- `tests/step_defs/test_trajectory_evaluation.py`: Step definitions for trajectory evaluation BDD scenario.
- `ROADMAP.md`: Marked TASK-3.3 complete.
- `STATE.md`: Updated status, public API, invariants, test count, and next task (`TASK-4.1`).

## 4. Architectural Notes & Invariants
- When testing human behavior and product failure dynamics, prefer Gherkin BDD scenarios in `tests/features/`.
- Fast mechanical logic, schemas, and math belong in `tests/unit/`.
- All tests and lint/format checks must pass: `.venv/bin/pytest -v && .venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests`.

## 5. Next Task
- **Next Task ID**: `TASK-4.1` - Reflexion Critic (`src/prism/simulator/critic.py`)
- **Focus**: Audits generated `FailureTrajectory` and `ScenarioTree` deliverables against the `EvidenceStore` to flag ungrounded/implausible claims and feed gaps to replanning (`TASK-4.2`).
- **Verification Command**:
  ```bash
  .venv/bin/pytest -v && .venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests
  ```
