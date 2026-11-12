# PRISM: Product Risk Identification and Simulation for Markets

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)

> **Stress-test product ideas before the market does.**
> PRISM is an evidence-grounded agentic framework for pre-launch risk discovery. Instead of generating speculative, unsupported risk lists, PRISM extracts latent assumptions, harvests empirical market/review evidence, explores compounding failure trajectories using Language Agent Tree Search (LATS), and synthesizes quantifiable validation pilots.

---

## 1. Problem Statement

Pre-launch product brainstorming frequently suffers from two systemic flaws:
1. **Human Optimism Bias**: Teams assume user behavior, sensor reliability, and operational stability without edge-case testing.
2. **Generic LLM Risk Lists**: Off-the-shelf chatbots produce shallow, repetitive, and ungrounded bullet points ("users might not like it", "servers might crash").

**PRISM turns risk brainstorming into an iterative, evidence-grounded investigation engine.** It does not attempt to predict whether a product will succeed; instead, it identifies **what critical thresholds must be validated before launch**.

---

## 2. System Architecture

![PRISM System Architecture](docs/images/architecture.png)

<details>
<summary>Click to view ASCII Pipeline Diagram</summary>

```
  ┌────────────────────────────────────────────────────────┐
  │              Product Concept Specification             │
  └───────────────────────────┬────────────────────────────┘
                              │
                              ▼
  ┌────────────────────────────────────────────────────────┐
  │         1. Assumption Extraction Engine                │
  │     (Decomposes into 6 Risk Taxonomy Dimensions)       │
  └───────────────────────────┬────────────────────────────┘
                              │
               ┌──────────────┴──────────────┐
               ▼                             ▼
  ┌───────────────────────────┐    ┌───────────────────────┐
  │ 2. Grounded ReAct Engine  │◄──►│ Empirical Evidence    │
  │   (Think-Act-Observe)     │    │ Store (Reviews/Web)   │
  └────────────┬──────────────┘    └───────────┬───────────┘
               │                               │
               ▼                               │
  ┌───────────────────────────┐                │
  │ 3. LATS Scenario Explorer │◄───────────────┘
  │   (Branching Tree Search) │
  └────────────┬──────────────┘
               │
               ▼
  ┌───────────────────────────┐    Gaps Found (Replan)
  │ 4. Simulator & Critic     ├──────────────────────────┐
  │   (Friction & Grounding)  │                          │
  └────────────┬──────────────┘                          │
               │ Validated                               │
               ▼                                         │
  ┌───────────────────────────┐                          │
  │ 5. Stress-Test Synthesis  │                          │
  │   (Risks & Pilot Matrix)  │                          │
  └────────────┬──────────────┘                          ▼
               │                            ┌───────────────────────┐
               ▼                            │ Re-query Investigator │
  ┌───────────────────────────┐             └───────────────────────┘
  │ Actionable Deliverable    │
  │ (Pre-Launch Risk Report)  │
  └───────────────────────────┘
```
</details>

### Core Pipeline Stages

| Stage | Module | Methodology |
| :--- | :--- | :--- |
| **1. Assumption Extraction** | `src/prism/contracts/assumption.py` | Decomposes concepts into 6 risk domains: *User Behavior, Trust & Perception, Operations & Scalability, Functionality Edge Cases, Pricing & Competition, Usability & Accessibility*. |
| **2. ReAct Investigation** | `src/prism/investigator/` | Queries consumer reviews, complaint databases, and domain analogs to gather empirical evidence. |
| **3. LATS Scenario Search** | `src/prism/explorer/` | Explores compounding, multi-step failure branches ($s_0 \to a_0 \to s_1 \dots \to s_{terminal}$) using Monte Carlo / Language Agent Tree Search. |
| **4. Reflexion Critic** | `src/prism/simulator/critic.py` | Audits failure trajectories against harvested evidence, filtering out hallucinations and implausible edge cases. |
| **5. Synthesis & Report** | `src/prism/contracts/report.py` | Formulates **"Risks to Validate"** (boundary threshold questions) and paired **Validation Experiments** (Pilots, Wizard of Oz tests). |

---

## 3. Evaluation & Research Criteria

PRISM is evaluated on its ability to produce superior risk discovery compared to general-purpose conversational models:

- **Scenario Grounding Rate**: Percentage of failure claims directly backed by verifiable empirical sources.
- **Scenario Diversity**: Breadth of failure modes uncovered across all six taxonomy dimensions.
- **Compounding Depth**: Ability to model realistic cascading failures rather than isolated point errors.
- **Hallucination / False Alarm Rate**: Rate of unsubstantiated or implausible failure assertions.

---

## 4. Quickstart

### Prerequisites
- Python 3.11+
- Virtual environment (`venv`)

### Installation & Testing

```bash
# Clone the repository
git clone https://github.com/Mrun9/PRISM.git
cd PRISM

# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies and dev tools
pip install pydantic pytest ruff

# Run the test suite
pytest

# Run linter and formatter checks
ruff check src tests
ruff format --check src tests
```

---

## 5. Project Structure

```text
PRISM/
├── docs/                        # Architecture specs and schema contracts
│   ├── ARCHITECTURE.md          # Algorithmic formulations
│   ├── CONTRACTS.md             # Strict Pydantic v2 data models
│   └── HARNESS_ENGINEERING.md   # Context-compaction & state design
├── skills/                      # Modular agent skills for progressive execution
├── resources/                   # Declarative tool schemas and benchmark datasets
│   ├── tools.yaml               # Tool registry (search, review scrapers)
│   └── sample_products.json     # Benchmark reference products
├── src/
│   └── prism/
│       ├── contracts/           # Immutable domain data models
│       ├── harness/             # Context compactor and benchmark runner
│       ├── providers/           # Model-agnostic LLM providers
│       ├── investigator/        # ReAct search & grounding engine
│       ├── explorer/            # LATS branching scenario generator
│       ├── orchestrator/        # Bounded replanning controller
│       └── simulator/           # User persona simulator & Reflexion critic
└── tests/                       # Unit and integration test suites
```

---

## 6. Roadmap & Phase 2 Plan

Active sprints (Sprints 1–6) and post-Sprint 6 extensions—including the **thin LangGraph outer wrapper** (`SqliteSaver` checkpointing + `interrupt()` HITL review without modifying core Python modules) and **dataset expansion / open-model fine-tuning** benchmarked against Sprint 6 baselines—are tracked in [`ROADMAP.md`](ROADMAP.md).
