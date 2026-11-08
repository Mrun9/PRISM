# PRISM Session State & Handoff Manifest

> **Single Source of Truth (NVIDIA Context-Compaction SSSM Pattern)**
> Paper: *"You Don't Need Long Context"* (Belcak et al., NVIDIA, Nov 2026)
> Keep context < 8k tokens. Load only this note + target `skills/<skill>/SKILL.md`.

## 1. Active Status
- **Current Milestone**: Sprint 0 - Scaffolding, Harness & Agent Skills
- **Active Task**: `TASK-0.5` Completed
- **Next Task**: `TASK-1.1` (LLM Provider Interface & Deterministic Mock Engine)
- **Last Updated**: 2026-11-07T21:40:00-05:00

## 2. Established Ground Truth Facts
- Strict Pydantic v2 schemas in `src/prism/contracts/` act as immutable data interfaces across all modules.
- Harness engineering structure installed with declarative tools in `resources/tools.yaml`.
- Benchmark test products established in `resources/sample_products.json` (`prod_laundry_app`, `prod_smart_backpack`).
- 6 standardized Agent Skills defined in `skills/*/SKILL.md` for progressive context disclosure.
- NVIDIA-style semantic context compactor implemented in `src/prism/harness/context_compactor.py`.
- 100% of unit tests pass (9 tests in < 0.2s).

## 3. Modified / Created Files
- `README.md`: Academic & professional project documentation.
- `docs/DEVELOPER_GUIDE.md`: Poly-agent developer instructions (Claude, Codex, Antigravity, Cursor).
- `docs/HARNESS_ENGINEERING.md`: Architecture spec for context compaction and skills.
- `skills/session-handoff/SKILL.md`: NVIDIA compaction protocol & agent relay rules.
- `skills/`: Modular skills for progressive context disclosure.
- `resources/tools.yaml` & `resources/sample_products.json`: Tools and benchmark fixtures.
- `src/prism/harness/`: Context compactor and benchmark runner.
- `tests/unit/test_harness.py`: Unit tests for compaction & benchmark loader.

## 4. Architectural Notes & Invariants
- When starting a development session with any AI agent (Claude, Codex, Antigravity), **never load the entire repository into context**.
- Load **ONLY**: `STATE.md` + `skills/<target>/SKILL.md`. This maintains token overhead < 1,500 tokens.
- Before committing: run the verification command. Both pytest and ruff must be 100% clean.

## 5. Next Task for Incoming Agent (Claude / Codex / Antigravity)
- **Next Task ID**: `TASK-1.1` - LLM Provider Interface & Deterministic Mock Engine
- **Target Files**:
  - `src/prism/providers/base.py`: Abstract Base Class for LLMs (`generate_text`, `generate_structured[T]`).
  - `src/prism/providers/mock.py`: Deterministic mock provider configured with canned responses for offline test execution.
  - `tests/unit/test_providers.py`: Unit test verifying provider interface and schema compliance.
- **Verification Command**:
  ```bash
  .venv/bin/pytest tests/unit/ && .venv/bin/ruff check src tests
  ```
