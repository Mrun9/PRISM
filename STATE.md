# PRISM Session State & Handoff Manifest

> **Single Source of Truth (NVIDIA Context-Compaction SSSM Pattern)**
> Paper: *"You Don't Need Long Context"* (Belcak et al., NVIDIA, Nov 2026)
> Keep context < 8k tokens. Load only this note + target `skills/<skill>/SKILL.md`.

## 1. Active Status
- **Current Milestone**: Sprint 4 complete (evidence critic and bounded replanning implemented); ready for Sprint 5
- **Completed Tasks**:
  - `TASK-1.1`: Base LLM Provider, Mock Provider, and UF NaviGator Provider (`httpx`-based REST client).
  - `TASK-1.2`: SQLite Evidence Memory Store with FTS5 keyword indexing.
  - `TASK-1.3`: Declarative Tool Interface and `MockSearchTool` with seeded human failure evidence.
  - `TASK-2.1`: Human-Centered Assumption Extractor with Option A -> Option B adaptive backfill, anti-hallucination honest scarcity, and semantic Jaccard deduplication.
  - `TASK-2.2` & `TASK-2.3`: ReAct Evidence Investigator Engine (`src/prism/investigator/engine.py`) with deep configurable iteration depth, early termination on conclusive signals, SQLite evidence persistence, and Grounding Scorer (`src/prism/investigator/grounding.py`).
  - `TASK-3.1`: Provider-independent LATS tree search with immutable scenario prefixes, UCT selection, bounded expansion/rollout, global risk backpropagation, and seeded randomness.
  - `TASK-3.2`: Dynamic persona behavioral simulation engine (`src/prism/simulator/user.py`) with compounding cognitive load, tolerance-calibrated physical friction, nonlinear trust decay, explicit verified trust recovery, terminal-aware trajectory folding, behavioral disposition escalation, and a strict terminal/incomplete `ScenarioState` evaluator adapter for LATS.
  - `TASK-3.3`: Deterministic, explainable trajectory evaluator and value function (`src/prism/explorer/value.py`) with immutable `PrismContract` config/result breakdown models, evidence-store/fingerprint grounding, TASK-3.2 behavioral risk integration, peer-level branch diversity, deterministic SHA-256 trajectory IDs/titles, and grounded `FailureTrajectory`/`ScenarioTree` aggregation.
  - `TASK-4.1`: Evidence-backed trajectory/tree critic with explicit findings for missing, unresolved, weak, contradictory, unsupported, and structurally invalid claims.
  - `TASK-4.2`: Bounded evidence replanner with targeted directives, persistence, and re-audit; new evidence is never silently cited.
- **Active Task**: `TASK-5.1` (Synthesis Engine)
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
- Sprint 4 critic (`prism.simulator` exports `CritiqueCode`, `CritiqueFinding`, `TrajectoryCritique`, `TreeCritique`, `ReflexionCritic`) verifies citation IDs and evidence direction; semantic claims require an injected verifier and are otherwise left unverified rather than judged from keyword overlap.
- Replanner (`prism.orchestrator` exports `ReplanningController`, `ReplanningResult`, `SearchDirective`) searches once per flagged trajectory (up to `max_queries`), persists returned evidence, and re-audits. Newly found evidence remains uncited until reviewed and attached to a trajectory.
- 203 unit & BDD tests pass; Ruff lint/formatting and `mypy` (`src`) pass.

## 3. Modified / Created Files
- `src/prism/simulator/critic.py`: Evidence-backed trajectory and tree audits.
- `src/prism/simulator/__init__.py`: Public exports for critic contracts and `ReflexionCritic`.
- `src/prism/simulator/user.py`: Deferred `ScenarioState` runtime import to break the `prism.simulator` <-> `prism.explorer` circular import.
- `src/prism/orchestrator/__init__.py`: Public exports for replanning controller and contracts.
- `src/prism/orchestrator/replanner.py`: Bounded search directives and re-audits.
- `src/prism/providers/__init__.py`, `src/prism/providers/navigator.py`: Tightened env-var fallback typing for `mypy`.
- `pyproject.toml`: Added `mypy` to dev dependencies and `[tool.mypy]` configuration.
- `tests/unit/test_sprint4.py`: 11 unit and integration tests for critic and replanner behavior, validation, and edge cases.
- `tests/features/reflexion_critique.feature`: BDD scenario covering tree critique, bounded replanning, and non-auto-citation.
- `tests/step_defs/test_reflexion_critique.py`: Step definitions for Sprint 4 reflexion critique BDD scenario.
- `docs/SPRINT_CHECKLISTS_AND_PRODUCT_SPEC.md`: Updated Sprint 4 verification command paths.
- `ROADMAP.md`: Marked TASK-4.1 and TASK-4.2 complete.
- `STATE.md`: Updated status, public API, modified files, test count, and next task (`TASK-5.1`).

## 4. Architectural Notes & Invariants
- When testing human behavior and product failure dynamics, prefer Gherkin BDD scenarios in `tests/features/`.
- Fast mechanical logic, schemas, and math belong in `tests/unit/`.
- All tests, type checks, and lint/format checks must pass: `.venv/bin/pytest -v && .venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests && .venv/bin/mypy src`.

## 5. Next Task
- **Next Task ID**: `TASK-5.1` - Synthesis Engine (`src/prism/synthesizer/report_builder.py`)
- **Focus**: Aggregates audited failure trajectories into an executive stress-test report.
- **Verification Command**:
  ```bash
  .venv/bin/pytest -v && .venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests && .venv/bin/mypy src
  ```
