# PRISM Harness Engineering & Context-Compaction Architecture

> **Inspired by NVIDIA Research: "You Don't Need Long Context" (Belcak et al., Nov 2026)**
> Rather than relying on monolithic 128k–1M token context windows—which suffer from quadratic KV-cache cost penalties (3.6×–7× per generated token), "lost in the middle" attention drift, and high latency—PRISM uses **Harness Engineering**, **Agent Skills (`SKILL.md`)**, and **Semantic State Compaction**.

---

## 1. The Core Scientific Premise

Frontier coding agents do **not** require unbroken multi-turn histories to solve complex, long-horizon software engineering tasks. NVIDIA's empirical findings show:
1. **Compaction Matching Full-History Accuracy**: Agents compressing history into structured semantic handoff notes and clearing raw tool traces achieve identical SWE-bench accuracy to infinite-context models while using 75% fewer tokens.
2. **Selective Tool Retrieval over Token Hoarding**: Instead of dumping entire files or 100 search results into prompt context, agents dynamically grep/slice exact lines and discard raw payloads.
3. **Semantic State Space Model (SSSM)**: The filesystem and compact state notes act as persistent external memory; context windows remain lean (< 8k-16k tokens) for maximum decoding speed and token efficiency.

---

## 2. Harness Components in PRISM

```
PRISM Repository
├── skills/                     # Progressive context disclosure (SKILL.md)
│   ├── session-handoff/        # NVIDIA compaction & dual-agent relay rules
│   ├── assumption-extraction/  # Assumption taxonomy & extraction rubrics
│   ├── evidence-investigation/ # ReAct search patterns & evidence schemas
│   ├── scenario-tree-lats/     # LATS tree search & trajectory rollout
│   ├── reflexion-critique/     # Grounding audit & hallucination filter
│   └── report-synthesis/       # Stress-test report & pilot experiment design
├── resources/                  # External tools catalog & benchmark products
│   ├── tools.yaml              # Declarative tool definitions & mock modes
│   └── sample_products.json    # Standard test cases for deterministic evals
├── harness/                    # Runtime compaction & evaluation engine
│   ├── context_compactor.py    # Generates semantic handoff notes & trims history
│   └── eval_runner.py          # Benchmark runner (accuracy, tokens, grounding)
└── STATE.md                    # Living SSSM semantic state note (< 100 lines)
```

---

## 3. How Codex & Antigravity Interact via the Harness

When Codex or Antigravity boots up:
1. **Context Initialization**: Loads **ONLY** `STATE.md` (the semantic handoff note) and the specific `skills/<target>/SKILL.md`. Prompt size: **~1,200 tokens** instead of 40,000+ tokens.
2. **Action Execution**: Executes code changes and runs the test harness (`.venv/bin/pytest`).
3. **Compaction & Handoff**: Updates `STATE.md` with the new delta, discarding conversational clutter.
