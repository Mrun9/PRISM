# PRISM: Product Risk Identification and Simulation for Markets

> **Stress-test a product idea before the market does.**
> PRISM is an evidence-grounded agentic AI system for pre-launch risk discovery. Instead of generating generic, unsupported risk lists, PRISM extracts core assumptions, gathers empirical market/review evidence, explores branching failure trajectories via Monte Carlo / Language Agent Tree Search (LATS), simulates friction, and produces actionable validation pilots.

---

## Architecture Overview

```
Product Concept ──► [Assumption Extractor]
                             │
                             ▼
                    [ReAct Investigator] ◄──► [Evidence Store (Reviews, Complaints, Web)]
                             │
                             ▼
                    [LATS Scenario Explorer] (Branching Event Chains)
                             │
                             ▼
                    [Reflexion Critic] ── (Detects gaps & hallucination) ──► [Replanner]
                             │
                             ▼
                    [Stress-Test Report] ──► "Risks to Validate" & Pilot Experiments
```

---

## Dual-Agent (Codex ↔ Antigravity) Protocol

This repository is designed for alternating development between **OpenAI Codex** and **Antigravity**.

### Operating Instructions
1. **Always read `STATE.md` first**: This contains the current sprint, active task, and recent context.
2. **Strict Domain Contracts**: All shared data models live in `src/prism/contracts/`. Never modify contracts without updating `docs/CONTRACTS.md` and corresponding tests.
3. **Verification Command**:
   ```bash
   .venv/bin/pytest && .venv/bin/ruff check src tests
   ```
4. **Session Handoff**: When finishing work in either tool, update `STATE.md` with:
   - What was accomplished.
   - Any architectural notes.
   - The exact next task for the alternating agent.

---

## Development Setup

```bash
# Activate virtual environment
source .venv/bin/activate

# Run test suite
pytest

# Run linter & formatter
ruff check src tests
ruff format src tests
```
