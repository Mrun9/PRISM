# PRISM Session State & Handoff Manifest

> **Single Source of Truth (NVIDIA Context-Compaction SSSM Pattern)**
> Paper: *"You Don't Need Long Context"* (Belcak et al., NVIDIA, Nov 2026)
> Keep context < 8k tokens. Load only this note + target `skills/<skill>/SKILL.md`.

## 1. Active Status
- **Current Milestone**: Sprint 3 in progress; LATS tree search implemented
- **Completed Tasks**:
  - `TASK-1.1`: Base LLM Provider, Mock Provider, and UF NaviGator Provider (`httpx`-based REST client).
  - `TASK-1.2`: SQLite Evidence Memory Store with FTS5 keyword indexing.
  - `TASK-1.3`: Declarative Tool Interface and `MockSearchTool` with seeded human failure evidence.
  - `TASK-2.1`: Human-Centered Assumption Extractor with Option A -> Option B adaptive backfill, anti-hallucination honest scarcity, and semantic Jaccard deduplication.
  - `TASK-2.2` & `TASK-2.3`: ReAct Evidence Investigator Engine (`src/prism/investigator/engine.py`) with deep configurable iteration depth, early termination on conclusive signals, SQLite evidence persistence, and Grounding Scorer (`src/prism/investigator/grounding.py`).
  - `TASK-3.1`: Provider-independent LATS tree search with immutable scenario prefixes, UCT selection, bounded expansion/rollout, global risk backpropagation, and seeded randomness.
- **Active Task**: `TASK-3.2` (Persona-based Simulation Engine; not yet implemented)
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
- 120 unit & BDD tests pass, including 68 focused LATS tests; Ruff lint and formatting pass. No type checker is configured. Search boundaries recheck step numbering after unvalidated Pydantic copies, and extreme numeric inputs fail clearly.

## 3. Modified / Created Files
- `src/prism/explorer/tree.py`: Scenario prefix, search node, and LATS engine.
- `src/prism/explorer/__init__.py`: Public package exports.
- `tests/unit/test_lats_tree.py`: Deterministic search, math, invariants, bounds, and error tests.
- `ROADMAP.md`: Updated task registry.
- `STATE.md`: Current handoff and collaborator conventions.

## 4. Architectural Notes & Invariants
- When testing human behavior and product failure dynamics, prefer Gherkin BDD scenarios in `tests/features/`.
- Fast mechanical logic, schemas, and math belong in `tests/unit/`.
- All tests must pass: `.venv/bin/pytest && .venv/bin/ruff check src tests`.

## 5. Next Task
- **Next Task ID**: `TASK-3.2` - Persona-based Simulation Engine (`src/prism/simulator/user.py`)
- **Focus**: Supply plausible single-step `ScenarioState` extensions, preserving assumption/persona, step history, and evidence IDs. Search bounds candidate consumption (including duplicates), trajectory depth, and evaluation count.
- **TASK-3.3 follow-up**: Implement the normalized risk evaluator, including incomplete-path scoring and grounded severity/plausibility needed to construct existing `FailureTrajectory` / `ScenarioTree` deliverables. Neither TASK-3.2 nor TASK-3.3 is implemented yet.
- **Verification Command**:
  ```bash
  .venv/bin/pytest && .venv/bin/ruff check src tests
  ```
