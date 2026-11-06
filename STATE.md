# PRISM Session State & Handoff Manifest

> **Single Source of Truth for Alternating Development between Codex and Antigravity.**
> Every session MUST start by reading this file and end by updating it.

---

## 1. Active Status
- **Current Milestone**: Milestone 1 - Core Contracts & Test Harness
- **Current Active Task**: `TASK-0.3` (Data Contracts Implementation)
- **Last Active Agent**: Antigravity
- **Date / Timestamp**: 2026-11-06T15:05:00-05:00

---

## 2. Completed Milestones & Tasks
- [x] **TASK-0.1**: Initialized Git repository, `.gitignore`, and `pyproject.toml`.
- [x] **TASK-0.2**: Established virtual environment (`.venv`) with `pydantic`, `pytest`, `ruff`.
- [x] **TASK-0.3**: Defined core domain contracts in `src/prism/contracts/` (`ProductIdea`, `Assumption`, `EvidenceItem`, `FailurePath`, `StressTestReport`).
- [x] **TASK-0.4**: Created test suite in `tests/unit/test_contracts.py` verifying serialization, validation, and domain constraints.

---

## 3. Next Exact Task for the Next Agent (Codex or Antigravity)
- **Assigned Task ID**: `TASK-1.1` - LLM Provider Interface & Mock Engine
- **Target Files**:
  - `src/prism/providers/base.py`: Abstract Base Class for LLMs (`generate_text`, `generate_structured[T]`).
  - `src/prism/providers/mock.py`: Deterministic mock provider configured with canned responses for tests.
  - `tests/unit/test_providers.py`: Unit test verifying provider interface and JSON schema adherence.
- **Verification Command to Run**:
  ```bash
  .venv/bin/pytest tests/unit/test_contracts.py tests/unit/test_providers.py
  ```

---

## 4. Architectural Invariants (DO NOT VIOLATE)
1. **Never alter existing contracts in `src/prism/contracts/` without updating `docs/CONTRACTS.md` and all tests.**
2. **Every task must have corresponding unit tests in `tests/unit/`.**
3. **No untested external network calls inside unit tests — use mock tools or fixtures.**
4. **Before committing: run `.venv/bin/pytest` and `.venv/bin/ruff check src tests`. Both must exit with code 0.**
