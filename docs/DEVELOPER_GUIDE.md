# PRISM Developer & Multi-Agent Workflow Guide

This guide documents the development workflow for building and extending PRISM using AI coding assistants (including **Claude / Claude Code**, **OpenAI Codex**, **Google Antigravity**, **Cursor**, or custom agent runners).

---

## 1. The Poly-Agent Design Philosophy

PRISM's codebase is intentionally engineered for seamless multi-agent and cross-model collaboration:

1. **Contract-First Interfaces (`src/prism/contracts/`)**:
   All communication across modules occurs via strict Pydantic v2 data models. No agent can introduce loose dictionaries, untyped returns, or breaking interface changes without failing unit tests.
2. **Deterministic Test Gate**:
   Every development turn must leave `.venv/bin/pytest` green and `.venv/bin/ruff check src tests` clean before moving to the next task.
3. **SSSM Context Compaction (`STATE.md`)**:
   To minimize token overhead (inspired by NVIDIA's *"You Don't Need Long Context"*, Belcak et al., 2026), agents should not load thousands of lines of conversational history. Instead, each session loads **only** the current `STATE.md` and the relevant skill under `skills/`.

---

## 2. Standard Session Workflow (Any Agent)

Whether working with Claude, Codex, Antigravity, or Cursor:

```
┌────────────────────────────────┐
│   Step 1: Read STATE.md        │  <-- Read active task and invariants (< 1k tokens)
└───────────────┬────────────────┘
                │
┌───────────────▼────────────────┐
│   Step 2: Read Target SKILL    │  <-- Read skills/<target_task>/SKILL.md
└───────────────┬────────────────┘
                │
┌───────────────▼────────────────┐
│   Step 3: Implement Code/Test  │  <-- Write logic in src/ and tests in tests/
└───────────────┬────────────────┘
                │
┌───────────────▼────────────────┐
│   Step 4: Verify via Test Gate │  <-- Run .venv/bin/pytest && .venv/bin/ruff check
└───────────────┬────────────────┘
                │
┌───────────────▼────────────────┐
│   Step 5: Update STATE.md      │  <-- Record progress and next task ID
└────────────────────────────────┘
```

---

## 3. Universal Agent Prompt Template

When switching to any coding agent (Claude, Codex, Antigravity, etc.), use this clean, token-efficient prompt:

```text
I am developing the PRISM project.
1. Read STATE.md to inspect current milestone, active task, and invariants.
2. Read the relevant skill file: skills/<target_skill>/SKILL.md.
3. Complete the active task specified in STATE.md.
4. Verify your changes pass all tests and lint checks:
   .venv/bin/pytest tests/unit/ && .venv/bin/ruff check src tests
5. Update STATE.md with completed items, modified files, and the next task ID.
```
