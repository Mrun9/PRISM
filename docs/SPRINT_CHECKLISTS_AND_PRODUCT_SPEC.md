# PRISM: Sprint-by-Sprint Verification Checklist & Product Specification

> **Definition of Done (DoD), Verification Commands, and Product Visual Specifications**  
> Single source of truth for sprint deliverables, verification test gates, and report visual designs.

---

## 1. Summary of Sprint Milestones

| Sprint | Dates | Milestone / Working Deliverable | Key Deliverables & Contracts | Verification Command & Status |
| :--- | :--- | :--- | :--- | :--- |
| **Sprint 0** | Nov 6–9 | **Foundations, Contracts & BDD** | `src/prism/contracts/`, `skills/`, `docs/HARNESS_ENGINEERING.md` | `.venv/bin/pytest tests/unit/test_contracts.py tests/unit/test_harness.py` (Pass) |
| **Sprint 1** | Nov 10–11 | **UF NaviGator & SQLite Store** | `src/prism/providers/navigator.py`, `src/prism/memory/evidence_store.py` (FTS5) | `.venv/bin/pytest tests/unit/test_providers.py tests/unit/test_evidence_store.py` (Pass) |
| **Sprint 2** | Nov 12–13 | **Assumption Engine & ReAct** | `src/prism/assumption_engine/extractor.py`, `src/prism/investigator/engine.py` | `.venv/bin/pytest tests/unit/test_assumption_extractor.py tests/unit/test_investigator.py` (Pass) |
| **Sprint 3** | Nov 14–15 | **LATS & Persona Simulation** | `src/prism/explorer/tree.py`, `src/prism/simulator/user.py`, `src/prism/explorer/value.py` | `.venv/bin/pytest tests/unit/test_lats_tree.py tests/unit/test_user_simulator.py` (Pass) |
| **Sprint 4** | Nov 16–17 | **Reflexion Critic & Replanner** | `src/prism/simulator/critic.py`, `src/prism/orchestrator/replanner.py` | `.venv/bin/pytest tests/unit/test_sprint4.py tests/step_defs/test_reflexion_critique.py` (Pass) |
| **Sprint 5** | Nov 18 | **Report Synthesis & CLI** | `src/prism/synthesizer/report_builder.py`, `src/prism/cli.py` (`prism synthesize`) | `PYTHONPATH=src .venv/bin/python -m prism.cli synthesize resources/sample_synthesis.json` (Pass) |
| **Sprint 6.1–6.2** | Nov 19–20 | **Benchmark Suite & Metrics** | `benchmarks/run_evals.py`, `benchmarks/metrics.py` (Shannon entropy, depth, grounding) | `.venv/bin/pytest tests/unit/test_benchmarks.py` (Pass) |
| **Sprint 6.3** | Nov 14–15 | **Budgeted Evidence Selection** | `RunBudget`, `SelectedPassage`, `PassageSelector`, `WebSearchTool`, step-level citations | `.venv/bin/pytest tests/unit/test_passage_selection.py tests/unit/test_web_search.py` (Pass) |
| **Sprint 6.4** | Nov 15 | **Resilience & Checkpointing** | Partial execution recovery, hypothesis fallback, atomic checkpointing, live review fixes | `.venv/bin/pytest tests/unit/test_resilience.py tests/unit/test_review_fixes.py` (Pass) |
| **Sprint 7.1** | Nov 16 | **Multi-Domain Dataset Ingestion** | Curate 12 public failure datasets (21,691 empirical records in `data/prism_evidence.db`) | `python scripts/inspect_evidence_pool.py --summary` (Pass) |
| **Sprint 7.2** | Nov 16 | **Ground-Truth Benchmark Suite** | Canonical benchmark schema (`resources/datasets/benchmark_cases.json`) & Real Failure Recall scorer | `.venv/bin/python benchmarks/run_evals.py --benchmark-suite benchmark_cases.json` (Pass) |
| **Sprint 7.3** | Nov 16 | **Human-in-the-Loop Session Orchestrator** | `PrismSessionManager` & SQLite `SessionStore` (`src/prism/orchestrator/session.py`), HITL assumption editor (add/edit/delete/targeted-gen), pause/resume execution | `.venv/bin/pytest tests/unit/test_session.py tests/step_defs/test_human_in_the_loop.py` (Pass) |
| **Sprint 7.4** | Next | **Teacher Traces & LoRA Tuning** | JSONL teacher traces from 70B runs & 8B parameter LoRA fine-tuning recipe | `python scripts/train_lora.py` |
| **Sprint 7.5** | Next | **Peer Evaluation Web UI** | FastAPI SSE backend (`src/prism/api/`) + React (Vite+Tailwind) interactive dashboard | `uvicorn src.prism.api.server:app` / `npm run test` |

---

## 2. Sprint-by-Sprint Definition of Done (DoD) Checklists

### Sprint 0: Foundations, Contracts & Harness
- [x] Strict Pydantic v2 domain models implemented in `src/prism/contracts/` (`product.py`, `assumption.py`, `evidence.py`, `scenario.py`, `report.py`).
- [x] Immutability enforced via `PrismContract` (`frozen=True`, `extra="forbid"`).
- [x] NVIDIA SSSM context-compaction harness architecture established in `docs/HARNESS_ENGINEERING.md`.
- [x] Modular Agent Skills authored in `skills/*/SKILL.md` (6 core skills).
- [x] Unit tests passing in `tests/unit/test_contracts.py` and `tests/unit/test_harness.py`.

### Sprint 1: LLM Gateway & Evidence Memory Store
- [x] Base model-agnostic provider interface in `src/prism/providers/base.py`.
- [x] Deterministic `MockLLMProvider` in `src/prism/providers/mock.py` for reproducible offline testing.
- [x] High-performance `NavigatorProvider` in `src/prism/providers/navigator.py` using `httpx` with auto-loaded `.env` credentials, live UF endpoint (`ai.ufl.edu`), and retry backoff.
- [x] SQLite evidence store in `src/prism/memory/evidence_store.py` with FTS5 inverted full-text search, BM25 ranking, and transactional deduplication.
- [x] Unit tests passing in `tests/unit/test_providers.py` and `tests/unit/test_evidence_store.py`.

### Sprint 2: Assumption Decomposer & ReAct Investigator
- [x] Human-centered assumption extraction in `src/prism/assumption_engine/extractor.py` across 6 risk taxonomy dimensions.
- [x] Dual-path adaptive backfill: Option A (human behavioral friction) with Option B (systemic gap probes).
- [x] Stop-word filtered semantic Jaccard deduplication to eliminate redundant assumptions.
- [x] ReAct Think-Act-Observe investigative loop in `src/prism/investigator/engine.py` with iterative tool execution and early termination.
- [x] Grounding evaluator in `src/prism/investigator/grounding.py` categorizing assumptions into `GROUNDED`, `VULNERABLE`, or `REFUTED`.
- [x] Unit tests passing in `tests/unit/test_assumption_extractor.py` and `tests/unit/test_investigator.py`.

### Sprint 3: LATS Scenario Tree & Simulation Engine
- [x] Language Agent Tree Search (LATS) in `src/prism/explorer/tree.py` with Monte Carlo tree search, immutable scenario states, and UCT selection.
- [x] Dynamic persona behavioral simulation in `src/prism/simulator/user.py` modeling compounding cognitive load, physical friction calibration, and nonlinear trust decay.
- [x] Deterministic trajectory evaluator in `src/prism/explorer/value.py` computing failure severity, likelihood, and peer branch diversity.
- [x] Unit tests passing in `tests/unit/test_lats_tree.py` and `tests/unit/test_user_simulator.py`.

### Sprint 4: Reflexion Critic & Replanning
- [x] Trajectory and tree auditor in `src/prism/simulator/critic.py` detecting missing, unresolved, weak, or contradictory evidence.
- [x] Independent source validation preventing self-corroborating or circular citations.
- [x] Bounded replanning controller in `src/prism/orchestrator/replanner.py` executing gap-focused investigation directives, persisting new evidence, and triggering re-audits.
- [x] Unit tests passing in `tests/unit/test_sprint4.py` and BDD tests passing in `tests/step_defs/test_reflexion_critique.py`.

### Sprint 5: Stress-Test Synthesis & Offline CLI
- [x] Deterministic synthesis engine in `src/prism/synthesizer/report_builder.py` aggregating audited trajectories, assumptions, and evidence into `StressTestReport`.
- [x] Experiment generator in `src/prism/synthesizer/experiments.py` pairing every risk with a concrete low-cost screening proposal (`WIZARD_OF_OZ`, `PILOT_PROTOTYPE`, `SHADOW_RUN`, `SMOKE_TEST`).
- [x] Exporters for Markdown, JSON, and terminal in `src/prism/synthesizer/exporters.py`.
- [x] Offline console CLI entry point in `src/prism/cli.py` (`prism synthesize`, `prism export`).
- [x] Unit tests passing in `tests/unit/test_synthesis.py` and `tests/unit/test_report_cli.py`.

### Sprint 6.1 & 6.2: Benchmark Evaluation Suite & Quantitative Metrics
- [x] Head-to-head evaluation runner in `benchmarks/run_evals.py` comparing Track A (PRISM multi-stage) against Track B (Zero-Shot Baseline).
- [x] Generalized runner accepting arbitrary `ProductIdea` definitions with support for up to 10 personas.
- [x] Quantitative metrics suite in `benchmarks/metrics.py`:
  - Scenario Grounding Rate (item-level source verification gate)
  - Taxonomy Shannon Entropy across 6 dimensions
  - Average Compounding Failure Depth
  - Unverified / Flagged Scenario Rate
- [x] Comparative scorecards exported to Markdown and JSON with pooled rates across scenarios.
- [x] Unit tests passing in `tests/unit/test_benchmarks.py`.

### Sprint 6.3: Budgeted Evidence Selection Architecture
- [x] Resource limits contract in `src/prism/contracts/budget.py` (`RunBudget`, `BudgetLimits`, `BudgetUsage`, `RequestReservation`, `BudgetExceeded`).
- [x] Passage-level contracts in `src/prism/contracts/passage.py` (`SelectedPassage`, `EvidenceRelationship`, `ClaimVerificationItem`, `ClaimVerificationBatch`).
- [x] Step-level citation tracking: `FailureStep.supporting_passage_ids: tuple[str, ...]` and automatic trajectory evidence linking in `src/prism/contracts/scenario.py`.
- [x] `PassageSelector` in `src/prism/investigator/selector.py` with mechanism cue scoring, negative transactional noise filtering, `ContentCache` (SHA-256), and `RelevanceCache` (5-minute TTL).
- [x] `WebSearchTool` in `src/prism/tools/web_search.py` with DuckDuckGo and Brave backends, candidate page inspection, and SSRF / private IP / DNS pinning protection.
- [x] `BudgetedProvider` in `src/prism/providers/budgeted.py` and pre-call request reservation checks in `NavigatorProvider`.
- [x] Token-bounded batched claim verification in `ReflexionCritic.verify_trajectories_batched` requiring verbatim quotes.
- [x] Unit tests passing in `tests/unit/test_passage_selection.py` and `tests/unit/test_web_search.py`.

### Sprint 6.4: Evaluation Resilience, Atomic Checkpointing & Live Review Audit
- [x] Error recovery preserving completed scenarios on model timeouts, schema validation retries, or budget exhaustion.
- [x] Screening hypothesis fallback: when generation fails, unverified screening hypotheses and proposed tests are generated rather than crashing.
- [x] Atomic product checkpointing writing to `benchmark_checkpoint.json` after each product run.
- [x] Safe JSON serialization handling datetime conversions across all nested contracts.
- [x] Live web search review conducted on November 15, 2026 across 3 product domains with published audit traces (`benchmarks/results/review_2026_11_15/`).
- [x] Regression test suite in `tests/unit/test_resilience.py` and `tests/unit/test_review_fixes.py` (351 total tests passing).

### Sprint 7: Durable Orchestration, Dataset Expansion & Peer-Evaluation UI
- [x] **TASK-7.1 — Multi-Domain Failure Dataset Ingestion & Curation Pipeline**:
  - Implemented `scripts/ingest_catalogs.py` and `scripts/build_full_evidence_pool.py` curating 12 public failure sources (Amazon Reviews 2023, Google Play 1-3 star, CFPB Complaints, NHTSA EV defects, FDA MAUDE devices, CPSC SaferProducts, Trustpilot, SRE postmortems, Yelp, Steam, NIST CVEs).
  - Scaled `data/prism_evidence.db` to **21,691 empirical failure records** indexed in SQLite FTS5.
  - Built `scripts/inspect_evidence_pool.py` and verified source audit boundaries.
- [x] **TASK-7.2 — Canonical Ground-Truth Benchmark Suite**:
  - Created `resources/datasets/benchmark_cases.json` structuring test cases with `input_specification`, `ground_truth_failure_modes`, and held-out evaluation targets.
  - Implemented **Real Failure Recall %** ($\text{Recall}_{GT}$) in `benchmarks/run_evals.py` and `benchmarks/metrics.py`.
- [x] **TASK-7.3 — Human-in-the-Loop Session Orchestrator & Assumption Editor**:
  - Implement direct session management (`src/prism/orchestrator/session.py`) and SQLite `SessionStore` without graph wrapper bloat.
  - Support multi-stage session states: `DRAFT_ASSUMPTIONS` (paused for human review), `INVESTIGATING`, `SIMULATING`, `COMPLETED`, `FAILED`.
  - Provide human-in-the-loop mutation operations:
    - `add_assumption(statement, category, priority)`: inject custom manual concerns.
    - `update_assumption(id, statement, priority)`: edit wording or adjust risk priorities.
    - `delete_assumption(id)`: prune irrelevant or generic assumptions.
    - `generate_targeted_assumptions(focus_topic)`: prompt AI to extract specialized assumptions around a specific human concern.
  - Provide `run_pipeline(session_id)` to resume and run live research (Serper Google search + 21k evidence pool), LATS tree simulation, semantic citation audit, and report synthesis on the approved assumptions.
  - Implement full BDD Cucumber feature `tests/features/human_in_the_loop.feature` and step definitions `tests/step_defs/test_human_in_the_loop.py`.
- [ ] **TASK-7.4 — Teacher Trace Logging & Open-Model LoRA Fine-Tuning**:
  - Log verified teacher-model `(prompt, structured_output)` pairs from 70B runs into JSONL.
  - Train an open 8B model (Llama-3.1-8B) via LoRA specifically on ReAct search generation, Pydantic adherence, and assumption extraction.
- [ ] **TASK-7.5 — Interactive Peer Evaluation Dashboard**:
  - Backend: FastAPI server (`src/prism/api/`) streaming live stage updates (Assumptions $\to$ Reviews $\to$ LATS Tree $\to$ Critique $\to$ Report) via Server-Sent Events (SSE).
  - Frontend: React (Vite + Tailwind) dashboard allowing peers to input novel concepts, inspect live branching trees, explore cited analog evidence, and interact with the Pre-Launch Risk Report.

---

## 3. Product Visual Specification & Report Schemas

### Executive Dossier Layout (`StressTestReport`)

When exported to Markdown or rendered in the dashboard, the report presents a structured, executive-ready assessment:

```
================================================================================
                    PRISM PRE-LAUNCH STRESS-TEST REPORT
================================================================================
Product Concept: Campus Laundry IoT
One-Liner: Live washer/dryer availability and automated cycle notifications.
Status: COMPLETED_WITH_WARNINGS (3 Grounded Risks, 1 Screening Hypothesis)
--------------------------------------------------------------------------------

1. EXECUTIVE RISK RADAR (Taxonomy Breakdown)
   - User Behavior:           [██████████] High Friction (Manual override habit)
   - Trust & Perception:      [████████  ] Moderate Risk (Ghost availability)
   - Operations & Scale:      [██████    ] Moderate Risk (Sensor battery drain)
   - Functionality Edges:     [████      ] Low Risk (Sub-basement Wi-Fi dropout)
   - Pricing & Competition:   [██        ] Low Risk
   - Usability/Accessibility: [██████    ] Moderate Risk (App fatigue)

2. CASCADING FAILURE TRAJECTORIES (LATS Explored Paths)
   Trajectory #1: "Ghost Availability Queue Churn" (Risk Value: 0.84)
   ├─ Step 1: Sensor indicates machine empty while physical basket sits inside.
   │  └─ [Cited Passage: web_feeder_01 | "Sensors frequently miss manual blockages"]
   ├─ Step 2: Student walks down 4 flights of stairs carrying heavy laundry basket.
   │  └─ [Emotional Impact: Frustration (+40% cognitive load, patience drops 0.4)]
   ├─ Step 3: Student finds machine occupied, cannot cancel reservation in time.
   │  └─ [Emotional Impact: Severe trust decay, vows not to rely on app]
   └─ Terminal Outcome: USER_CHURN_OR_DISUSE

3. PAIRED SCREENING EXPERIMENTS ("What to test before launch")
   Risk: Ghost availability causing wasted student trips.
   ├─ Experiment Type: WIZARD_OF_OZ PILOT
   ├─ Observable Metric: Rate of false-empty alerts per 100 laundry cycles.
   ├─ Boundary Threshold: Must remain < 3% during peak Sunday hours.
   └─ Target Cohort: 40 dorm residents over a 14-day observation window.
================================================================================
```

### Benchmark Scorecard Layout (`benchmarks/run_evals.py`)

When evaluated against the held-out ground-truth benchmark suite:

```
========================================================================================
                          PRISM BENCHMARK EVALUATION SCORECARD
========================================================================================
Product Test Case: Smart Automatic Pet Feeder (bench_001_pet_feeder)
Total Real-World Ground-Truth Failures: 3
----------------------------------------------------------------------------------------
Metric                           | Baseline Zero-Shot LLM | PRISM Multi-Stage (LATS)
---------------------------------|------------------------|-----------------------------
1. Real Failure Recall           | 33.3% (1/3 caught)     | 100.0% (3/3 caught)
   - GT-FAIL-01 (Kibble jam)     | ❌ Missed (generic)    | ✅ Identified (Auger torque)
   - GT-FAIL-02 (Dust & Fatigue) | ❌ Missed              | ✅ Identified (Sensor blind)
   - GT-FAIL-03 (Timer desync)   | ✅ Caught (Power blip) | ✅ Identified (RTC loss)
2. Average Compounding Depth     | 1.0 steps (flat)       | 3.2 steps (cascading)
3. Taxonomy Shannon Entropy      | 0.82 bits (shallow)    | 2.45 bits (diverse)
4. Empirical Grounding Rate      | 0.0% (0 sources)       | 88.9% (verified citations)
5. Actionable Pilots Proposed    | 0                      | 3 concrete screening tests
========================================================================================
Summary: PRISM anticipated 3x more real-world failure modes than Baseline Zero-Shot,
with 100% citation grounding and specific physical boundary-screening experiments.
========================================================================================
```

---

## 4. Master Verification Test Gates

Every commit and pull request must satisfy all four test gates:

```bash
# Gate 1: Full Unit & BDD Test Suite (351 tests)
.venv/bin/pytest -v

# Gate 2: Code Linting & Style Rules
.venv/bin/ruff check src benchmarks tests

# Gate 3: Formatting Conformance
.venv/bin/ruff format --check src benchmarks tests

# Gate 4: Static Type Consistency
.venv/bin/mypy src
```
