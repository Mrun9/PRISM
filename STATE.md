# PRISM Session State & Handoff Manifest

> **Single Source of Truth (NVIDIA Context-Compaction SSSM Pattern)**
> Paper: *"You Don't Need Long Context"* (Belcak et al., NVIDIA, Nov 2026)
> Keep context < 8k tokens. Load only this note + target `skills/<skill>/SKILL.md`.

## 1. Active Status
- **Current Milestone**: Sprint 2 Completed -> Advancing to Sprint 3 (LATS Scenario Tree & Simulation Engine)
- **Completed Tasks**:
  - `TASK-1.1`: Base LLM Provider, Mock Provider, and UF NaviGator Provider (`httpx`-based REST client).
  - `TASK-1.2`: SQLite Evidence Memory Store with FTS5 keyword indexing.
  - `TASK-1.3`: Declarative Tool Interface and `MockSearchTool` with seeded human failure evidence.
  - `TASK-2.1`: Human-Centered Assumption Extractor with Option A -> Option B adaptive backfill, anti-hallucination honest scarcity, and semantic Jaccard deduplication.
  - `TASK-2.2` & `TASK-2.3`: ReAct Evidence Investigator Engine (`src/prism/investigator/engine.py`) with deep configurable iteration depth, early termination on conclusive signals, SQLite evidence persistence, and Grounding Scorer (`src/prism/investigator/grounding.py`).
- **Active Task**: `TASK-3.1` (Language Agent Tree Search / LATS Scenario Explorer)
- **Last Updated**: 2026-11-09T21:22:00-05:00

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
- 100% of unit & BDD tests pass (40 tests in 0.27s).

## 3. Modified / Created Files
- `src/prism/investigator/engine.py`: ReActInvestigator engine.
- `src/prism/investigator/grounding.py`: Grounding assessment evaluator.
- `src/prism/investigator/__init__.py`: Package exports.
- `tests/unit/test_investigator.py`: Investigator unit tests.
- `ROADMAP.md`: Updated task registry.

## 4. Architectural Notes & Invariants
- When testing human behavior and product failure dynamics, prefer Gherkin BDD scenarios in `tests/features/`.
- Fast mechanical logic, schemas, and math belong in `tests/unit/`.
- All tests must pass: `.venv/bin/pytest && .venv/bin/ruff check src tests`.

## 5. Next Task
- **Next Task ID**: `TASK-3.1` - LATS Scenario Explorer (`src/prism/explorer/tree.py`)
- **Focus**: Language Agent Tree Search exploring branching compounding failure trajectories ($s_0 \to a_0 \to s_1 \dots \to s_{terminal}$) rooted in vulnerable assumptions and persona friction dynamics.
- **Verification Command**:
  ```bash
  .venv/bin/pytest && .venv/bin/ruff check src tests
  ```
