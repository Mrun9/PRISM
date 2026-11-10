# PRISM: Project Roadmap & Task Registry

This registry defines atomic, self-contained units of work designed for modular, test-driven development using **Harness Engineering** and **Agent Skills**.

---

## Sprint 0: Scaffolding, Contracts, Harness & Agent Skills
- [x] **TASK-0.1**: Git init, directory tree, `.gitignore`, `pyproject.toml`.
- [x] **TASK-0.2**: Environment setup (`.venv`, `pytest`, `pydantic`, `ruff`).
- [x] **TASK-0.3**: Pydantic Domain Contracts (`src/prism/contracts/`):
  - `product.py` (`ProductIdea`, `Persona`, `FeatureSpec`)
  - `assumption.py` (`Assumption`, `AssumptionCategory`, `AssumptionPriority`)
  - `evidence.py` (`EvidenceItem`, `EvidenceSourceType`, `GroundingAssessment`)
  - `scenario.py` (`FailureNode`, `FailureTrajectory`, `ScenarioTree`)
  - `report.py` (`ValidationExperiment`, `StressTestReport`)
- [x] **TASK-0.4**: Contract unit tests in `tests/unit/test_contracts.py`.
- [x] **TASK-0.5**: Harness Engineering & Agent Skills Setup:
  - NVIDIA Context Compaction & SSSM Architecture (`docs/HARNESS_ENGINEERING.md`)
  - 6 Modular Agent Skills (`skills/*/SKILL.md`)
  - Resources catalog (`resources/tools.yaml`, `resources/sample_products.json`)
  - Context compactor & benchmark harness (`src/prism/harness/`)
  - Harness unit tests (`tests/unit/test_harness.py`).

---

## Sprint 1: LLM Gateway & Evidence Memory Store
- [x] **TASK-1.1**: LLM Base Provider, Deterministic Mock Provider & UF NaviGator Provider (`src/prism/providers/base.py`, `src/prism/providers/mock.py`, `src/prism/providers/navigator.py`).
- [x] **TASK-1.2**: Evidence Memory Store (`src/prism/memory/evidence_store.py`): SQLite metadata store + Full-Text Search (FTS5).
- [x] **TASK-1.3**: Tool System Interface (`src/prism/tools/base.py`) & Mock Search Tool (`src/prism/tools/mock_search.py`).

---

## Sprint 2: Assumption Decomposer & ReAct Investigator
- [x] **TASK-2.1**: Human-Centered Assumption Extraction Engine (`src/prism/assumption_engine/extractor.py`) with adaptive Option A -> Option B backfill and deduplication.
- [x] **TASK-2.2**: ReAct Investigator (`src/prism/investigator/engine.py`): Think-Act-Observe loop that queries evidence tools to validate or refute vulnerable assumptions with deep configurable limit.
- [x] **TASK-2.3**: Grounding & Risk Scorer (`src/prism/investigator/grounding.py`): Scores evidence strength and flags ungrounded vulnerabilities.

---

## Sprint 3: LATS Scenario Tree & Simulation Engine
- [ ] **TASK-3.1**: Scenario Tree Structure & Monte Carlo / LATS Node Expansion (`src/prism/explorer/tree.py`).
- [ ] **TASK-3.2**: Persona-based Simulation Engine (`src/prism/simulator/user.py`): Simulates cascading failure dynamics under friction and edge cases.
- [ ] **TASK-3.3**: Trajectory Evaluator & Value Function (`src/prism/explorer/value.py`): Scores failure likelihood, severity, and branch diversity.

---

## Sprint 4: Reflexion Critic & Investigation Replanning
- [ ] **TASK-4.1**: Reflexion Critic (`src/prism/simulator/critic.py`): Audits failure scenarios against the Evidence Store to detect hallucinations and plausibility gaps.
- [ ] **TASK-4.2**: Replanning Controller (`src/prism/orchestrator/replanner.py`): Steers investigation into unexplored failure modes when gaps are found.

---

## Sprint 5: Stress-Test Synthesis & Validation Report
- [ ] **TASK-5.1**: Synthesis Engine (`src/prism/synthesizer/report_builder.py`): Aggregates grounded failure paths into an executive stress-test report.
- [ ] **TASK-5.2**: Experiment Generator (`src/prism/synthesizer/experiments.py`): Formulates low-cost pilot validation experiments ("What to test next").
- [ ] **TASK-5.3**: Exporters (Markdown, JSON, Pretty CLI output in `src/prism/cli.py`).

---

## Sprint 6: Benchmark & Evaluation Suite
- [ ] **TASK-6.1**: Benchmark Dataset Runner (`benchmarks/run_evals.py`): Runs PRISM and baseline LLM prompts against standard product profiles (Smart Backpack, Campus Laundry App, etc.).
- [ ] **TASK-6.2**: Quantitative Metrics (`benchmarks/metrics.py`): Calculates relevance, diversity, evidence grounding %, and hallucination rate.
