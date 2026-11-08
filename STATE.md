# PRISM Session State & Handoff Manifest

> **Single Source of Truth (NVIDIA Context-Compaction SSSM Pattern)**
> Paper: *"You Don't Need Long Context"* (Belcak et al., NVIDIA, Nov 2026)
> Keep context < 8k tokens. Load only this note + target `skills/<skill>/SKILL.md`.

## 1. Active Status
- **Current Milestone**: Sprint 0 - Scaffolding, Harness, Contracts & BDD Setup
- **Active Task**: `TASK-0.6` Completed (Cucumber / BDD Test Suite with `pytest-bdd`)
- **Next Task**: `TASK-1.1` (LLM Provider Interface & Deterministic Mock Engine)
- **Last Updated**: 2026-11-07T21:54:00-05:00

## 2. Established Ground Truth Facts
- Strict Pydantic v2 schemas in `src/prism/contracts/` act as immutable data interfaces across all modules.
- Harness engineering structure installed with declarative tools in `resources/tools.yaml`.
- Benchmark test products established in `resources/sample_products.json` (`prod_laundry_app`, `prod_smart_backpack`).
- 6 standardized Agent Skills defined in `skills/*/SKILL.md` for progressive context disclosure.
- NVIDIA-style semantic context compactor implemented in `src/prism/harness/context_compactor.py`.
- **BDD / Cucumber Testing Framework** installed with `pytest-bdd`:
  - Human-readable Gherkin feature file: `tests/features/campus_laundry_simulation.feature`.
  - Executable step definitions: `tests/step_defs/test_campus_laundry_simulation.py`.
- 100% of unit & BDD tests pass (10 tests in 0.07s).

## 3. Modified / Created Files
- `tests/features/campus_laundry_simulation.feature`: Gherkin BDD scenario for student trust collapse.
- `tests/step_defs/test_campus_laundry_simulation.py`: Step definition glue connecting Gherkin to PRISM contracts.
- `pyproject.toml`: Added `pytest-bdd>=7.0.0` to dev dependencies.

## 4. Architectural Notes & Invariants
- When testing human behavior and product failure dynamics, prefer Gherkin BDD scenarios in `tests/features/`.
- Fast mechanical logic, schemas, and math belong in `tests/unit/`.
- All tests must pass: `.venv/bin/pytest && .venv/bin/ruff check src tests`.

## 5. Next Task for Incoming Agent (Claude / Codex / Antigravity)
- **Next Task ID**: `TASK-1.1` - LLM Provider Interface & Deterministic Mock Engine
- **Target Files**:
  - `src/prism/providers/base.py`: Abstract Base Class for LLMs (`generate_text`, `generate_structured[T]`).
  - `src/prism/providers/mock.py`: Deterministic mock provider configured with canned responses for offline test execution.
  - `tests/unit/test_providers.py`: Unit test verifying provider interface and schema compliance.
- **Verification Command**:
  ```bash
  .venv/bin/pytest && .venv/bin/ruff check src tests
  ```
