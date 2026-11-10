# PRISM Session State & Handoff Manifest

> **Single Source of Truth (NVIDIA Context-Compaction SSSM Pattern)**
> Paper: *"You Don't Need Long Context"* (Belcak et al., NVIDIA, Nov 2026)
> Keep context < 8k tokens. Load only this note + target `skills/<skill>/SKILL.md`.

## 1. Active Status
- **Current Milestone**: Sprint 1 Completed -> Advancing to Sprint 2 (Assumption Decomposer & ReAct Investigator)
- **Completed Tasks**:
  - `TASK-1.1`: Base LLM Provider, Mock Provider, and UF NaviGator Provider (`httpx`-based REST client).
  - `TASK-1.2`: SQLite Evidence Memory Store with FTS5 keyword indexing.
  - `TASK-1.3`: Declarative Tool Interface and `MockSearchTool` with seeded human failure evidence.
- **Active Task**: `TASK-2.1` (Human-Centered Assumption Extraction Engine)
- **Last Updated**: 2026-11-09T19:02:00-05:00

## 2. Established Ground Truth Facts
- Strict Pydantic v2 schemas in `src/prism/contracts/` act as immutable data interfaces across all modules.
- Multi-model LLM abstraction implemented in `src/prism/providers/`:
  - `BaseLLMProvider`: text & Pydantic structured output contracts.
  - `NavigatorProvider`: connects to UF AI NaviGator gateway (`https://api.navigator.rc.ufl.edu/v1`) using `httpx`.
  - `MockLLMProvider`: deterministic offline testing engine.
- SQLite EvidenceStore with full-text search (FTS5) operational in `src/prism/memory/evidence_store.py`.
- Base tool contract and seeded mock review harvester in `src/prism/tools/`.
- 100% of unit & BDD tests pass (28 tests in 0.29s).

## 3. Modified / Created Files
- `src/prism/providers/base.py`: Provider interface and JSON markdown parsing.
- `src/prism/providers/mock.py`: Deterministic mock provider with call recording.
- `src/prism/providers/navigator.py`: Direct UF NaviGator HTTP client via `httpx`.
- `src/prism/providers/__init__.py`: Factory `get_provider()`.
- `src/prism/memory/evidence_store.py`: SQLite FTS5 evidence repository.
- `src/prism/memory/__init__.py`: Memory package exports.
- `src/prism/tools/base.py`: BaseTool abstract class.
- `src/prism/tools/mock_search.py`: Seeded evidence retrieval tool.
- `src/prism/tools/__init__.py`: Tools package exports.
- `tests/unit/test_providers.py`: Provider unit tests.
- `tests/unit/test_evidence_store.py`: Evidence store unit tests.
- `tests/unit/test_tools.py`: Tool unit tests.
- `pyproject.toml`: Added `httpx>=0.27.0`.

## 4. Architectural Notes & Invariants
- When testing human behavior and product failure dynamics, prefer Gherkin BDD scenarios in `tests/features/`.
- All tests must pass: `.venv/bin/pytest && .venv/bin/ruff check src tests`.

## 5. Next Task
- **Next Task ID**: `TASK-2.1` - Assumption Extraction Engine (`src/prism/assumption_engine/extractor.py`)
- **Focus**: Human-centered assumption decomposition across 6 risk taxonomy dimensions (User Behavior, Trust & Perception, Operations & Scalability, Functionality Edge Cases, Pricing & Competition, Usability & Accessibility).
- **Verification Command**:
  ```bash
  .venv/bin/pytest && .venv/bin/ruff check src tests
  ```
