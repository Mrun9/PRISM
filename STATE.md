# PRISM Session State & Handoff Manifest

> **Single Source of Truth (NVIDIA Context-Compaction SSSM Pattern)**
> Paper: *"You Don't Need Long Context"* (Belcak et al., NVIDIA, Nov 2026)
> Keep context < 8k tokens. Load only this note + target `skills/<skill>/SKILL.md`.

## 1. Active Status
- **Current Milestone**: Sprint 2 - Assumption Decomposer & ReAct Investigator
- **Completed Tasks**:
  - `TASK-1.1`: Base LLM Provider, Mock Provider, and UF NaviGator Provider (`httpx`-based REST client).
  - `TASK-1.2`: SQLite Evidence Memory Store with FTS5 keyword indexing.
  - `TASK-1.3`: Declarative Tool Interface and `MockSearchTool` with seeded human failure evidence.
  - `TASK-2.1`: Human-Centered Assumption Extractor with Option A -> Option B adaptive backfill, anti-hallucination honest scarcity, and semantic Jaccard deduplication.
- **Active Task**: `TASK-2.2` (ReAct Evidence Investigator Engine)
- **Last Updated**: 2026-11-09T21:14:00-05:00

## 2. Established Ground Truth Facts
- Strict Pydantic v2 schemas in `src/prism/contracts/` act as immutable data interfaces across all modules.
- Multi-model LLM abstraction implemented in `src/prism/providers/` (`BaseLLMProvider`, `NavigatorProvider`, `MockLLMProvider`).
- SQLite EvidenceStore with full-text search (FTS5) operational in `src/prism/memory/evidence_store.py`.
- Base tool contract and seeded mock review harvester in `src/prism/tools/`.
- Assumption engine implemented with:
  - Option A: Primary human-behavioral and trust friction extraction.
  - Option B: Adaptive systemic and infrastructure gap backfill.
  - Semantic Jaccard deduplication and priority merging in `src/prism/assumption_engine/dedup.py`.
  - Anti-hallucination "honest scarcity" directive preserving authentic sparse assumptions.
- 100% of unit & BDD tests pass (35 tests in 0.25s).

## 3. Modified / Created Files
- `src/prism/assumption_engine/extractor.py`: AssumptionExtractor class.
- `src/prism/assumption_engine/dedup.py`: Semantic similarity and deduplication logic.
- `src/prism/assumption_engine/__init__.py`: Package exports.
- `tests/unit/test_assumption_dedup.py`: Deduplication unit tests.
- `tests/unit/test_assumption_extractor.py`: Extractor unit tests.
- `ROADMAP.md`: Updated task registry.

## 4. Architectural Notes & Invariants
- When testing human behavior and product failure dynamics, prefer Gherkin BDD scenarios in `tests/features/`.
- Fast mechanical logic, schemas, and math belong in `tests/unit/`.
- All tests must pass: `.venv/bin/pytest && .venv/bin/ruff check src tests`.

## 5. Next Task
- **Next Task ID**: `TASK-2.2` - ReAct Investigator (`src/prism/investigator/engine.py`)
- **Focus**: Think-Act-Observe investigation loop harvesting real-world evidence from tools to validate/refute assumptions.
- **Verification Command**:
  ```bash
  .venv/bin/pytest && .venv/bin/ruff check src tests
  ```
