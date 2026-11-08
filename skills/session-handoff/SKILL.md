---
name: session-handoff
description: Compacts agent execution traces into a high-density Semantic State Note (NVIDIA SSSM pattern) and manages multi-agent development sessions (Claude, Codex, Antigravity, Cursor).
---

# Session Handoff & Context Compaction Skill

This skill implements the **NVIDIA "You Don't Need Long Context" (Belcak et al., 2026)** paradigm:
Rather than carrying large, noisy conversation histories across development sessions, any incoming agent (Claude, Codex, Antigravity, Cursor) reads a **compressed semantic note**, performs its action within a minimal token window (< 8k tokens), updates the state note, and hands off cleanly.

## The Semantic Handoff Note Structure

Every handoff note written to `STATE.md` adheres to this bounded schema:

```markdown
# Current Sprint & Active Task ID
# Established Facts (Ground Truth created so far)
# Modified / Created Files (Exact paths)
# Blockers & Open Architectural Invariants
# Next Actionable Micro-Task & Deterministic Verification Command
```

## Universal Agent Protocol
1. Read `STATE.md` and only the relevant skill file under `skills/`. Do not scan the entire repo or past conversation history.
2. Execute the single assigned task in `STATE.md`.
3. Run the verification command: `.venv/bin/pytest tests/unit/ && .venv/bin/ruff check src tests`.
4. Update `STATE.md` with:
   - What changed.
   - Any new contracts or invariants.
   - The exact next task for the next session.
