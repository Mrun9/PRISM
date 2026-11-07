# PRISM Session State & Handoff Manifest

> **Single Source of Truth (NVIDIA Context-Compaction SSSM Pattern)**
> Paper: *"You Don't Need Long Context"* (Belcak et al., NVIDIA, Nov 2026)
> Keep context < 8k tokens. Load only this note + target `skills/<skill>/SKILL.md`.

## 1. Active Status
- **Current Milestone**: Sprint 0 - Harness Engineering & Scaffolding
- **Active Task**: `TASK-0.5` (Agent Skills & Harness Implementation)
- **Last Active Agent**: Antigravity
- **Date**: 2026-11-07T13:05:00-05:00

## 2. Established Ground Truth Facts
- Strict Pydantic v2 schemas in `src/prism/contracts/` act as immutable data interfaces across all agents.
- Harness engineering structure installed with declarative tools in `resources/tools.yaml`.
- Benchmark test products established in `resources/sample_products.json` (`prod_laundry_app`, `prod_smart_backpack`).
- 6 standardized Agent Skills defined in `skills/*/SKILL.md` for progressive context disclosure.
- NVIDIA-style semantic context compactor implemented in `src/prism/harness/context_compactor.py`.
- 100% of unit tests pass (9 tests in < 0.8s).

## 3. Modified / Created Files
- `docs/HARNESS_ENGINEERING.md`: Architecture spec for context compaction and skills.
- `skills/session-handoff/SKILL.md`: NVIDIA compaction protocol & Codex ↔ Antigravity relay rules.
- `skills/assumption-extraction/SKILL.md`: Assumption taxonomy & extraction rubrics.
- `skills/evidence-investigation/SKILL.md`: ReAct patterns & query formulation.
- `skills/scenario-tree-lats/SKILL.md`: Language Agent Tree Search & compounding failure algorithm.
- `skills/reflexion-critique/SKILL.md`: Grounding audit against evidence store.
- `skills/report-synthesis/SKILL.md`: Executive report & pilot experiment design.
- `resources/tools.yaml`: Declarative tool definitions & mock modes.
- `resources/sample_products.json`: Canonical reference products for deterministic evals.
- `src/prism/harness/`: Context compactor and benchmark runner.
- `tests/unit/test_harness.py`: Unit tests for compaction & benchmark loader.

## 4. Architectural Notes & Invariants
- When alternating to Codex or Antigravity, **never load the entire repository into context**.
- Load **ONLY**: `STATE.md` + `skills/<target>/SKILL.md`. This maintains token overhead < 1,500 tokens instead of 50k+.
- Before handoff, run the verification command. Both pytest and ruff must be clean.

## 5. Next Task for Alternating Agent (Codex or Antigravity)
- **Next Task ID**: `TASK-1.1` - LLM Provider Interface & Deterministic Mock Engine
- **Target Files**:
  - `src/prism/providers/base.py`: Abstract Base Class for LLMs (`generate_text`, `generate_structured[T]`).
  - `src/prism/providers/mock.py`: Deterministic mock provider configured with canned responses for offline test execution.
  - `tests/unit/test_providers.py`: Unit test verifying provider interface and schema compliance.
- **Verification Command**:
  ```bash
  .venv/bin/pytest tests/unit/ && .venv/bin/ruff check src tests
  ```
