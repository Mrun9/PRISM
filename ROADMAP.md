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
- [x] **TASK-3.1**: Scenario Tree Structure & Monte Carlo / LATS Node Expansion (`src/prism/explorer/tree.py`).
- [x] **TASK-3.2**: Persona-based Simulation Engine (`src/prism/simulator/user.py`): Simulates cascading failure dynamics under friction and edge cases.
- [x] **TASK-3.3**: Trajectory Evaluator & Value Function (`src/prism/explorer/value.py`): Scores failure likelihood, severity, and branch diversity.

---

## Sprint 4: Reflexion Critic & Investigation Replanning
- [x] **TASK-4.1**: Reflexion Critic (`src/prism/simulator/critic.py`): Audits citations, evidence direction, structural validity, and optionally claim support against the Evidence Store.
- [x] **TASK-4.2**: Replanning Controller (`src/prism/orchestrator/replanner.py`): Sends bounded gap-focused directives to an evidence search callback, persists results, and re-audits without auto-citing them.

---

## Sprint 5: Stress-Test Synthesis & Validation Report
- [x] **TASK-5.1**: Synthesis Engine (`src/prism/synthesizer/report_builder.py`): Aggregates audited trajectories, assumptions, and evidence into reports; preserves unverified hypotheses and audit findings, validates reference/snapshot consistency, and measures citation support without predicting market outcomes.
- [x] **TASK-5.2**: Experiment Generator (`src/prism/synthesizer/experiments.py`): Pairs every risk with a concrete low-cost screening proposal, observable metric, and explicitly proposed decision rule ("What to test next").
- [x] **TASK-5.3**: Markdown, JSON, and readable CLI exporters (`src/prism/synthesizer/exporters.py`); offline `prism synthesize` / `prism export` commands (`src/prism/cli.py`) and `[project.scripts]` entry point. Synthetic example: `resources/sample_synthesis.json`.

Sprint 5 public API (`prism.synthesizer`): `SynthesisInput`, `build_report`,
`critical_metric`, `generate_experiment`, `to_markdown`, `to_json`, `to_cli`.
See `STATE.md` for modified files and verification. Next: **TASK-7.1**.

---

## Sprint 6: Benchmark & Evaluation Suite
- [x] **TASK-6.1**: Benchmark Dataset Runner (`benchmarks/run_evals.py`): Runs both tracks on arbitrary `ProductIdea` profiles, with structured risk outputs and saved audit traces. Mock mode is a smoke test, not an empirical comparison.
- [x] **TASK-6.2**: Quantitative Metrics (`benchmarks/metrics.py`): Calculates source-verified citation grounding, category diversity, causal depth, and unverified/flagged scenario rate. Rates pool scenario counts across products; semantic hallucination prevalence still requires an independent claim-level judge.
- [x] **TASK-6.3**: Budgeted Evidence Selection Architecture:
  - Shared `RunBudget` (`src/prism/contracts/budget.py`) with configurable limits, pre-call reservation, and hard-stops.
  - Passage-level evidence contracts (`src/prism/contracts/passage.py`): `SelectedPassage`, `EvidenceRelationship` (`Direct`, `Analogous`, `Background`, `Irrelevant`), `ClaimVerificationItem`, `ClaimVerificationBatch`.
  - Assumption-specific `PassageSelector` (`src/prism/investigator/selector.py`) with mechanism cues, negative transactional noise filtering, content caching (`ContentCache`), relevance caching (`RelevanceCache`), and context token budgeting.
  - Step-level citations (`FailureStep.supporting_passage_ids`, `RiskStepDraft.supporting_passage_ids`) validated in `ReflexionCritic` and benchmark runner.
  - Bounded batched claim verification (`verify_claims_batched`) with stop-word filtered lexical verification and LLM auditing.
  - Unit tests in `tests/unit/test_passage_selection.py` and `tests/unit/test_web_search.py`.
- [x] **TASK-6.4**: Execution Resilience, Atomic Checkpointing & Live Review Audit:
  - Error recovery preserving completed scenarios on model timeouts or budget exhaustion.
  - Screening hypothesis fallback when generation fails without crashing execution.
  - Atomic product checkpointing writing to `benchmark_checkpoint.json`.
  - Regression test suites in `tests/unit/test_resilience.py` and `tests/unit/test_review_fixes.py` (351 passing tests).

---

## Sprint 7 / Phase 2 (Post-Sprint 6): Durable Orchestration & Model Fine-Tuning
> **Sequencing Principle:** Complete Sprint 5 (end-to-end synthesis & CLI) and Sprint 6 (quantitative benchmark baseline) in pure Python first before introducing outer orchestration wrappers or model fine-tuning.

- [ ] **TASK-7.1 — Thin LangGraph Outer Wrapper (Optional Orchestrator)**:
  - Keep core PRISM modules (`assumption_engine`, `investigator`, `explorer`, `simulator`, `orchestrator`, `synthesizer`) pure Python/Pydantic without rewriting domain algorithms.
  - Wrap only the 5 top-level pipeline stages (`extract` -> `investigate` -> `explore` -> `critique/replan` -> `synthesize`) in a thin LangGraph `StateGraph` (`src/prism/orchestrator/graph.py`) backed by `SqliteSaver` for crash recovery and `interrupt()` before synthesis for human-in-the-loop citation review and trace visualization.
  - Store only JSON-serializable Pydantic models/IDs in graph state; keep `EvidenceStore` external via `db_path`.
- [ ] **TASK-7.2 — Curated Dataset Expansion & Trace Logging**:
  - Stream/sample external corpora into local gitignored storage (`data/`) rather than committing raw multi-GB archives, and expand `resources/sample_products.json` with held-out evaluation splits.
  - Target public datasets (mapped to `EvidenceSourceType`):
    - **Hardware / Consumer Products (`APP_REVIEWS`, `COMPLAINT_DATASET`):** [McAuley-Lab/Amazon-Reviews-2023](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023) ([Docs](https://amazon-reviews-2023.github.io/)) — stream subsets `raw_review_Electronics`, `raw_review_Cell_Phones_and_Accessories`, `raw_review_Appliances` + `raw_meta_*` (1–2 star vulnerability vs. 4–5 star feasibility/contradictory examples).
    - **App Store UX Friction & Bug Reports (`APP_REVIEWS`):** Maalej & Panichella labeled app review datasets (MAST / Mendeley Data replication packages), [Amiri/Google-Play-Reviews-for-Sentiment-Analysis](https://huggingface.co/datasets/Amiri/Google-Play-Reviews-for-Sentiment-Analysis), and [Gopalatius/google-play-review](https://huggingface.co/datasets/Gopalatius/google-play-review).
    - **Workflow, Service & Safety Failure Narratives (`COMPLAINT_DATASET`):** [CFPB Consumer Complaint Database](https://www.consumerfinance.gov/data-research/consumer-complaints/) ([API](https://cfpb.github.io/api/ccdb/api.html), HF mirror [claritystorm/cfpb-consumer-complaints](https://huggingface.co/datasets/claritystorm/cfpb-consumer-complaints)), [determined-ai/customers-complaints](https://huggingface.co/datasets/determined-ai/customers-complaints), and [emperor-mew/nhtsa-complaints](https://huggingface.co/datasets/emperor-mew/nhtsa-complaints).
  - Log verified teacher-model `(prompt, structured_output)` traces from Sprint 6 runs into JSONL for supervised fine-tuning / preference tuning (targeting assumption extraction, LATS step generation, and critic claim verification — not deterministic `PersonaSimulator` math).
- [ ] **TASK-7.3 — Open-Model Fine-Tuning & Benchmark Comparison**:
  - Fine-tune a smaller open model (e.g., Llama 3.1 8B / Qwen via LoRA on GPU) using the curated trace dataset and serve via an OpenAI-compatible endpoint (`NavigatorProvider(base_url=...)`).
  - Benchmark against the Sprint 6 baseline (`benchmarks/run_evals.py`) on source-verified grounding, diversity, structured-output validity, and the unverified/flagged scenario proxy; add an independent claim-level judge before reporting semantic hallucination rates.
- [ ] **TASK-7.4 — Interactive Peer Evaluation Dashboard (FastAPI + React)**:
  - Build a decoupled client-server web interface for seamless peer evaluation without script re-execution crashes:
    - **Backend (`src/prism/api/`)**: Lightweight FastAPI server consuming `ProductIdea`, running the pipeline asynchronously, and streaming live stage updates (Assumptions $\to$ Reviews $\to$ LATS Tree $\to$ Critique $\to$ Report) via Server-Sent Events (SSE).
    - **Frontend (`frontend/`)**: React (Vite + Tailwind) dashboard allowing peers to input novel product ideas, inspect live branching trees, explore cited analog evidence, and interact with the final Stress-Test Report (risk radar, cascading failure flowcharts, and pilot experiment matrix).
