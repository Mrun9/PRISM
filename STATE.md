# PRISM Session State & Handoff Manifest

> **Single Source of Truth (NVIDIA Context-Compaction SSSM Pattern)**
> Paper: *"You Don't Need Long Context"* (Belcak et al., NVIDIA, Nov 2026)
> Keep context < 8k tokens. Load only this note + target `skills/<skill>/SKILL.md`.

## 1. Active Status
- **Current Milestone**: Sprint 6 benchmark audit fixes implemented; ready for Sprint 7 after a source-verified live evaluation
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
  - `TASK-5.1`: Deterministic report synthesis with exact audit coverage, reference/snapshot validation, hypothesis labeling, and citation-based grounding rate.
  - `TASK-5.2`: Concrete low-cost screening experiments paired with every risk; proposed thresholds, sample sizes, budgets, and durations are explicitly not empirical findings.
  - `TASK-5.3`: Markdown/JSON/terminal exporters and offline `prism synthesize` / `prism export` commands with console entry point.
  - `TASK-6.1`: Benchmark Dataset Runner (`benchmarks/run_evals.py`) executing Track A (PRISM multi-stage) and Track B (Baseline Zero-Shot LLM) on benchmark reference profiles (`prod_laundry_app`, `prod_smart_backpack`).
  - `TASK-6.2`: Quantitative Metrics Suite (`benchmarks/metrics.py`) computing evidence grounding %, taxonomy Shannon entropy across 6 dimensions, compounding failure depth, and hallucination / false-alarm rate with comparative scorecards.
- **Active Task**: Sprint 6 benchmark review and generalized runner hardening
- **Working Branch**: `main` (local uncommitted changes)
- **Last Updated**: 2026-11-14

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
- Synthesis public API (`prism.synthesizer`): `SynthesisInput`, `build_report`, `critical_metric`, `generate_experiment`, `to_markdown`, `to_json`, `to_cli`. CLI entry point: `prism.cli:main`.
- Sprint 5 invariants:
  - Retain original assumptions, evidence, trajectories, and citation IDs; all scenarios remain hypotheses. Every unique trajectory gets one measurable risk and one proposed experiment. Multi-step decision metrics measure the final observable consequence and log earlier steps as diagnostics.
  - Identical duplicate IDs collapse; conflicting IDs, cross-product records, missing assumptions, incomplete/extraneous audits, invalid steps, and changed resolved evidence snapshots raise `ValueError`.
  - Grounding rate is the number of unique trajectories passing both the supplied audit and a fresh citation audit divided by all unique supplied trajectories (zero for empty input). Unsupported, contradictory, missing, and uncited evidence never silently improves grounding.
  - Audit findings remain visible in the executive summary and every export. No market failure probability or semantic-certification claim is generated. Experiment defaults are screening proposals, not launch criteria.
  - `TreeCritique` lacks a trajectory content digest and semantic-verifier provenance: callers must re-audit after scenario text changes. Synthesis checks evidence snapshots but cannot detect changed text retaining the same IDs/citations.
  - Reports persist one citation audit decision per trajectory; export checks exact coverage, one risk and experiment per trajectory, and a grounding rate derived from those decisions. Older reports lacking citation audit decisions require re-synthesis.
  - Renderers are pure; JSON round-trips the report, Markdown escapes input text while preserving apostrophes, and terminal output removes control characters. CLI validates input before writing output and returns 2 on errors.
- Sprint 6 Benchmark & Evaluation Suite:
  - Benchmark CLI runner (`benchmarks/run_evals.py`) executes Track A (PRISM extraction, investigation, provider-generated scenarios, LATS, critique, synthesis) and Track B (structured baseline prompt) on arbitrary `ProductIdea` profiles; no product-name special cases.
  - Quantitative metrics (`benchmarks/metrics.py`) evaluate:
    - Evidence Grounding Rate (%): Citations passing a fresh audit and an explicit manual source-verification gate; the bundled synthetic dataset has no verified source URLs, so its empirical grounding score is zero.
    - Taxonomy Diversity: Shannon entropy and dimension coverage across the 6 `AssumptionCategory` enums.
    - Compounding Failure Depth: Actual generated step distribution and cascading ratio (steps >= 2), with no fixed baseline depth.
    - Legacy `hallucination_rate` JSON key: Unverified/flagged scenario proxy, not semantic hallucination prevalence.
  - Both tracks retain parsed outputs and audit findings in the scorecard trace. JSON stdout is one document. Aggregate rates pool scenario counts.
  - Offline `--provider mock` is explicitly a deterministic fixture smoke test. Live `--provider navigator` uses the UF cluster and excludes the bundled synthetic examples from prompts; a corrected three-product live run was completed on 2026-11-14 with no source-verified records.
- 306 unit & BDD tests, Ruff lint/formatting, and `mypy` (`src`, `benchmarks`) pass after Sprint 6 changes.
- Wheel packaging guard and clean wheel build workflow (`setup.py`, `scripts/build_wheel.py`, `scripts/clean_workspace.py`) exclude macOS AppleDouble `._*` artifacts on exFAT mounts.
- Safe CLI file replacement implemented via `Path.samefile()` detection (catching identical paths, symlinks, and hard links) and atomic temp-file replacement (`_atomic_write_text`).
- Strict cross-field validation added to `StressTestReport` via `@model_validator(mode="after")` enforcing unique IDs, complete risk/experiment coverage, product scoping, and grounding-rate agreement with persisted citation decisions.
- Isolated virtual environment installation and the installed `prism` console script were verified: synthetic bundle -> JSON report -> Markdown and terminal exports.

## 3. Modified / Created Files
- `benchmarks/__init__.py`: Benchmark suite package initialization.
- `benchmarks/metrics.py`: Quantitative metrics suite (entropy, depth, grounding, hallucination, scorecards).
- `benchmarks/run_evals.py`: CLI dataset runner executing PRISM and baseline tracks.
- `benchmarks/results/.gitkeep`: Tracked directory for benchmark run artifacts.
- `.gitignore`: Ignore benchmark generated JSON and Markdown result artifacts while retaining `.gitkeep`.
- `tests/unit/test_benchmarks.py`: 15 unit and integration tests covering all metrics, edge cases, deltas, formatters, and runner execution.
- `src/prism/synthesizer/report_builder.py`: `SynthesisInput`, report aggregation, identity/snapshot checks, audit disclosure, and risk pairing.
- `src/prism/synthesizer/experiments.py`: Stable IDs, observable metrics, and category-specific low-cost screening proposals; tabletop-only proposals for safety/compliance scenarios.
- `src/prism/synthesizer/exporters.py`: Pure Markdown, JSON, and readable terminal exporters with provenance and audit gaps.
- `src/prism/synthesizer/__init__.py`: Public synthesis API exports.
- `src/prism/cli.py`: Offline synthesis/export commands, samefile/hardlink collision detection, atomic destination replacement, and input/output error handling.
- `src/prism/contracts/report.py`: Cross-field validation enforcing ID uniqueness, relational consistency, product scoping, and grounding-rate honesty.
- `setup.py`: Packaging guard patching setuptools `_file_with_extension` and `WheelFile` to exclude macOS AppleDouble artifacts during wheel builds on exFAT.
- `scripts/build_wheel.py`, `scripts/clean_workspace.py`: Standalone utilities for building clean wheels and purging AppleDouble files.
- `pyproject.toml`: `[project.scripts]` entry `prism = "prism.cli:main"`.
- `tests/unit/test_synthesis.py`: Aggregation, evidence honesty, identity/snapshot errors, immutability, and experiment tests.
- `tests/unit/test_report_cli.py`: Export content/escaping, CLI success/error paths, JSON round trips, and fresh-process imports.
- `tests/synthesis_fixtures.py`: Shared synthetic pipeline snapshot for unit and behavioral tests.
- `tests/features/report_synthesis.feature`, `tests/step_defs/test_report_synthesis.py`: Laundry report BDD scenario with cited and uncited hypotheses.
- `resources/sample_synthesis.json`: Explicitly synthetic, reproducible CLI demonstration bundle.
- `README.md`: Installation, public API, CLI usage, schema expectations, and grounding limitations.
- `docs/SPRINT_CHECKLISTS_AND_PRODUCT_SPEC.md`: Executable offline Sprint 5 verification command.
- `ROADMAP.md`, `STATE.md`: Sprint 5 completion, public exports, modified files, verification, and TASK-6.1 handoff.

## 4. Architectural Notes & Invariants
- When testing human behavior and product failure dynamics, prefer Gherkin BDD scenarios in `tests/features/`.
- Fast mechanical logic, schemas, and math belong in `tests/unit/`.
- All tests, type checks, and lint/format checks must pass: `.venv/bin/pytest -v && .venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests && .venv/bin/mypy src`.

## 5. Next Task
- **Next Task ID**: `TASK-7.1` - Thin LangGraph Outer Wrapper (`src/prism/orchestrator/graph.py`)
- **Focus**: Preserve pure Python stage implementations while adding durable orchestration. Before making performance claims, collect item-level source-verified evidence and run the live Sprint 6 evaluation.
- **Verification Command**:
  ```bash
  PYTHONPATH=src .venv/bin/python -c "import prism.synthesizer, prism.cli"
  .venv/bin/pytest -v && .venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests && .venv/bin/mypy src
  ```
