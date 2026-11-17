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

```mermaid
flowchart TD
    classDef input fill:#1e293b,stroke:#3b82f6,stroke-width:2px,color:#f8fafc;
    classDef stage fill:#0f172a,stroke:#64748b,stroke-width:1.5px,color:#f8fafc;
    classDef store fill:#1e1b4b,stroke:#818cf8,stroke-width:1.5px,color:#f8fafc;
    classDef gate fill:#312e81,stroke:#a855f7,stroke-width:2px,color:#f8fafc;
    classDef output fill:#064e3b,stroke:#10b981,stroke-width:2px,color:#f8fafc;

    Input["Product Concept Specification<br/>(ProductIdea: Features, Personas, Context)"]:::input --> Extractor["1. Assumption Extractor<br/>(Option A Friction + Option B Probes & Jaccard Dedup)"]:::stage

    Extractor --> Gate["Budget & Admission Controller<br/>(RunBudget: Request, Token, & Context Hard Caps)"]:::gate

    Gate --> Investigator["2. Budgeted ReAct Investigator<br/>(Think-Act-Observe with Query Reformulation)"]:::stage

    subgraph Retrieval ["Evidence & Passage Selection"]
        WebTool["WebSearchTool<br/>(DuckDuckGo / Brave + SSRF Guard)"]:::store
        Selector["PassageSelector<br/>(Mechanism Cues & Dual Caches)"]:::store
        Store[("SQLite EvidenceStore<br/>(FTS5 Inverted Index)")]:::store
    end

    Investigator <--> WebTool
    WebTool --> Selector
    Selector --> Store
    Store -. Grounding Passages .-> Investigator

    Investigator --> LATS["3. LATS Scenario Explorer<br/>(MCTS Tree Search + Behavioral User Simulator)"]:::stage
    Store -. Step-Level Citations .-> LATS

    LATS --> Critic["4. Reflexion Critic & Batched Claim Verifier<br/>(Citation Audit, Verbatim Quotes, & Replanner)"]:::stage
    Store -. Audit Verification .-> Critic

    Critic -- Gaps Found: Replanning Directives --> Investigator
    Critic -- Validated Trajectories --> Synthesizer["5. Stress-Test Synthesis Engine<br/>(Boundary Risks & Low-Cost Pilot Experiments)"]:::stage

    Synthesizer --> Report["Actionable Pre-Launch Risk Report<br/>(Markdown, JSON, CLI & Benchmark Scorecards)"]:::output
```

<details>
<summary>Click to view ASCII Pipeline Diagram</summary>

```
  ┌────────────────────────────────────────────────────────┐
  │              Product Concept Specification             │
  │      (ProductIdea: Name, Features, Personas, Context)  │
  └───────────────────────────┬────────────────────────────┘
                              │
                              ▼
  ┌────────────────────────────────────────────────────────┐
  │         1. Assumption Extraction Engine                │
  │   - 6 Risk Taxonomy Dimensions                         │
  │   - Dual-path: Option A Friction -> Option B Probes    │
  │   - Semantic Jaccard Deduplication                     │
  └───────────────────────────┬────────────────────────────┘
                              │
                              ▼
  ┌────────────────────────────────────────────────────────┐
  │         Budget & Resource Admission Controller         │
  │   (RunBudget: Request, Token & Evidence Caps)          │
  └───────────────────────────┬────────────────────────────┘
                              │
               ┌──────────────┴──────────────┐
               ▼                             ▼
  ┌───────────────────────────┐    ┌───────────────────────┐
  │ 2. Budgeted ReAct Engine  │◄──►│ WebSearch & Passages  │
  │   - Think-Act-Observe     │    │ - DuckDuckGo / Brave  │
  │   - Query Reformulation   │    │ - SSRF & DNS Pinning  │
  │   - SQLite FTS5 Storage   │    │ - PassageSelector Cues│
  └────────────┬──────────────┘    └───────────┬───────────┘
               │                               │
               ▼                               │
  ┌───────────────────────────┐                │
  │ 3. LATS Scenario Explorer │◄───────────────┘
  │   - MCTS / UCT Search     │   Passage IDs per Step
  │   - Behavioral Simulation │   (supporting_passage_ids)
  └────────────┬──────────────┘
               │
               ▼
  ┌───────────────────────────┐    Gaps / Unresolved Passages
  │ 4. Simulator & Critic     ├──────────────────────────┐
  │   - Citation & Halluc.    │                          │
  │   - Batched Claim Verifier│                          │
  └────────────┬──────────────┘                          │
               │ Validated                               │
               ▼                                         │
  ┌───────────────────────────┐                          │
  │ 5. Stress-Test Synthesis  │                          │
  │   - Boundary-Test Risks   │                          │
  │   - Paired Pilot Matrix   │                          │
  └────────────┬──────────────┘                          ▼
               │                            ┌───────────────────────┐
               ▼                            │ Re-query Investigator │
  ┌───────────────────────────┐             └───────────────────────┘
  │ Actionable Deliverable    │
  │ (Pre-Launch Risk Report)  │
  └───────────────────────────┘
```
</details>

> [!NOTE]
> For formal algorithmic formulations, mathematical proofs, sequence diagrams, and detailed subsystem specifications, see [**`docs/ARCHITECTURE.md`**](docs/ARCHITECTURE.md).

### Core Pipeline Stages

| Stage | Module | Methodology |
| :--- | :--- | :--- |
| **1. Assumption Extraction** | `src/prism/assumption_engine/`<br/>`src/prism/contracts/assumption.py` | Decomposes concepts into 6 risk domains (*User Behavior, Trust & Perception, Operations & Scalability, Functionality Edge Cases, Pricing & Competition, Usability & Accessibility*) with Option A $\to$ B backfill and Jaccard deduplication. |
| **2. Budgeted Investigation & Passage Selection** | `src/prism/investigator/`<br/>`src/prism/contracts/budget.py`<br/>`src/prism/contracts/passage.py`<br/>`src/prism/tools/web_search.py` | Resource-capped ReAct loop (`RunBudget`, `BudgetedProvider`) querying live search (DuckDuckGo/Brave with SSRF guard). Filters noise via `PassageSelector` (mechanism cues, dual caches) and indexes in SQLite FTS5. |
| **3. LATS Scenario Search** | `src/prism/explorer/`<br/>`src/prism/simulator/user.py` | Explores compounding failure branches ($s_0 \to a_0 \to s_1 \dots \to s_{terminal}$) via UCT tree search with dynamic behavioral simulation (cognitive load, friction calibration, trust decay) and step-level passage citations. |
| **4. Reflexion Critic & Batched Verifier** | `src/prism/simulator/critic.py`<br/>`src/prism/orchestrator/replanner.py` | Audits trajectories for missing/unresolved/hallucinated citations and executes token-bounded batched claim verification against verbatim source quotes, triggering targeted replanning on gaps. |
| **5. Synthesis & Report** | `src/prism/synthesizer/` | Formulates **"Risks to Validate"** (boundary threshold questions) and paired **Validation Experiments** (Pilots, Wizard of Oz, Shadow Runs, Smoke Tests) exported to Markdown, JSON, and CLI. |

---

## 3. Evaluation & Research Criteria

The Sprint 6 runner compares structured outputs from PRISM and a baseline with the same audit rules. Offline mock runs check plumbing only; they cannot establish that one system performs better:

- **Scenario Grounding Rate**: Share of generated scenarios with citations that pass a fresh audit and explicit item-level source verification.
- **Scenario Diversity**: Breadth of failure modes uncovered across all six taxonomy dimensions.
- **Compounding Depth**: Ability to model realistic cascading failures rather than isolated point errors.
- **Unverified / Flagged Scenario Rate**: Share lacking verified sources or failing a citation audit. This is not a semantic hallucination rate.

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
pip install -e '.[dev]'

# Run the test suite
pytest

# Run linter and formatter checks
ruff check src tests
ruff format --check src tests
mypy src
```

### Synthesize and export a report (Sprint 5)

The CLI consumes saved, audited pipeline results without making network or LLM calls.
The included bundle is **synthetic demo data**, not empirical product evidence:

```bash
prism synthesize resources/sample_synthesis.json
prism synthesize resources/sample_synthesis.json --output report.json
prism export report.json --output report.md
```

Without installing the console entry point, use
`PYTHONPATH=src .venv/bin/python -m prism.cli` in place of `prism`.
`--format markdown|json|cli` selects a renderer; otherwise `.md`, `.json`, and `.txt`
output extensions select the format, with readable terminal output as the stdout default.
Invalid input or output errors return exit code 2. The input cannot also be the output.

Construct a real input bundle with `prism.synthesizer.SynthesisInput`: `product_name`,
`tree` (`ScenarioTree`), `critique` (`TreeCritique`), `assumptions`, `evidence`, and an
optional timezone-aware `generated_at`. Serialize it with `model_dump_json()`.
The Python API is `build_report(tree, critique, assumptions, evidence, *, product_name,
generated_at=None)`. It returns the immutable `StressTestReport`; `to_markdown`,
`to_json`, and `to_cli` render that contract without changing it.

Every unique trajectory gets a measurable risk question and a proposed low-cost test.
For multi-step scenarios, the decision metric targets the final observable consequence;
earlier steps are logged as diagnostic observations.
Unverified and contradictory scenarios remain labeled hypotheses, with audit findings
in the executive summary. Grounding rate is the fraction of unique trajectories that
pass both the supplied audit and a fresh citation check; it is neither a market failure
probability nor certification of semantic claims. Uncited evidence remains context.
JSON reports include one `citation_audits` decision per trajectory. Export validates
that these decisions, the grounding rate, and the risk/experiment coverage agree.
Reports saved before this field was added need to be synthesized again before export.
Duplicate identical records collapse; conflicting IDs, foreign products, missing
assumptions, incomplete audits, invalid steps, and changed evidence snapshots are rejected.

### Run the Sprint 6 benchmark

```bash
.venv/bin/python benchmarks/run_evals.py --provider mock --format json > /tmp/prism-smoke.json
.venv/bin/python benchmarks/run_evals.py --provider navigator --products-path products.json --evidence-path evidence.json --format json > /tmp/prism-live.json
```

`products.json` uses the `benchmark_products` list of `ProductIdea` records; there is no
product-name special case. Both tracks retain their parsed assumptions, risk drafts,
scenarios, and audit findings in the JSON trace. The mock provider derives smoke-test
statements from each product's features, dependencies, personas, and operating context;
it does not measure model quality. The included analog evidence is synthetic. For an
item to qualify for empirical grounding, an evidence record must have an item-level
`source_url` beginning with `https://` and `source_verified: true` after manual source
review. A passing citation audit is also required. The legacy JSON key
`hallucination_rate` now denotes the unverified/flagged scenario proxy; it is not an
independent semantic hallucination judgment. JSON stdout is a single document, and
aggregate rates are pooled by scenario count. The bundled synthetic examples are
excluded from live prompts; unverified catalog leads are labeled as such.

### Held-in analog evidence pool

When `data/prism_evidence.db` is present, a live NaviGator benchmark uses its SQLite
FTS5 index automatically, including when live web search is enabled. You can select another database with
`--evidence-path /path/to/evidence.db`. The investigator retrieves a small set of
source-diverse analog leads for each assumption alongside web passages; the baseline
receives the same retrieved leads and web passages. The bundled synthetic JSON remains
the default for mock smoke tests.

Corpus ingestion alone does not verify a source. Imported records default to
`verified=false`; only an explicit, manually reviewed `source_verified: true` input
sets the flag. The existing 21,691-record catalog was reset to unverified because its
builder previously marked every imported row verified, including rows with product-page
or dataset-level links. These records can suggest failure mechanisms, but they do not
count toward source-verified grounding until individual source links and claims are
reviewed. Check the counts with `python scripts/inspect_evidence_pool.py --summary`.

To collect sources from the live web without supplying a dataset:

```bash
.venv/bin/python benchmarks/run_evals.py --provider navigator \
  --products-path products.json --web-search duckduckgo --max-web-queries 6 --format json
```

DuckDuckGo HTML search needs no key but may block automated requests. The optional
`--web-search brave` backend uses `BRAVE_SEARCH_API_KEY` from the environment or project
`.env` loaded by NaviGator. Provider errors, blocked pages, and exhausted budgets are
recorded in `trace.web_search_errors`; failed retrieval never substitutes mock evidence.
Search is opt-in and remains off by default. `--max-web-queries` caps search requests
across the entire run; up to 12 candidate pages are fetched per run, with at most five
results returned per query. Public HTML/text pages are supported; PDFs and pages requiring
JavaScript or login are skipped. Search results may be older pages; publication freshness
is not guaranteed.

Each `trace.web_sources` record contains the final URL, title, fetched excerpt, query,
capture time, and SHA-256 hash of the extracted page text. Source links also appear in
Markdown and terminal output. Newly fetched records enter as neutral source candidates;
fetching a page verifies retrieval only. They are available to scenario generation and
the baseline, while empirical grounding still requires source review and a passing audit.
Retrieved text is treated as untrusted data. The program blocks private network targets,
validates redirect destinations, and pins source requests to the checked public address.

Re-audit after changing scenario text: `TreeCritique` does not store a trajectory digest
or semantic-verifier provenance, so synthesis cannot detect text edits retaining the same
IDs and citations. Sample sizes, budgets, durations, and zero-recurrence screening criteria
are explicit planning proposals, not evidence-derived thresholds or launch approval.

---

## 5. Project Structure

```text
PRISM/
├── docs/                        # Architecture specs and schema contracts
│   ├── ARCHITECTURE.md          # Comprehensive architecture & algorithmic formulations
│   ├── CONTRACTS.md             # Strict Pydantic v2 data models
│   ├── DEVELOPER_GUIDE.md       # Multi-agent workflow and invariants
│   ├── HARNESS_ENGINEERING.md   # Context-compaction & state design
│   └── SPRINT_CHECKLISTS_AND_PRODUCT_SPEC.md # Sprint DoD and verification specs
├── skills/                      # Modular agent skills for progressive execution
├── resources/                   # Declarative tool schemas and benchmark datasets
│   ├── tools.yaml               # Tool registry (search, review scrapers)
│   └── sample_products.json     # Benchmark reference products
├── src/
│   └── prism/
│       ├── assumption_engine/   # Option A/B extraction & semantic Jaccard deduplication
│       ├── contracts/           # Immutable domain schemas (budget, passage, scenario, etc.)
│       ├── harness/             # Context compactor and benchmark runner
│       ├── providers/           # Model-agnostic LLM providers & BudgetedProvider
│       ├── investigator/        # ReAct search, PassageSelector, caching, grounding
│       ├── explorer/            # LATS branching scenario generator
│       ├── orchestrator/        # Bounded replanning controller
│       ├── simulator/           # User persona simulator & Reflexion critic
│       ├── synthesizer/         # Reports, validation proposals, and exporters
│       ├── tools/               # Tool contracts, MockSearch, and WebSearchTool
│       └── cli.py               # Offline synthesis and export commands
└── tests/                       # Unit and integration test suites (351 passing tests)
```

---

## 6. Roadmap & Sprint Overview

| Sprint | Milestone / Working Deliverable | Key Outcomes | Status |
| :--- | :--- | :--- | :---: |
| **Sprint 0** | **Foundations & Contracts** | Strict Pydantic contracts, NVIDIA SSSM context compactor, BDD cucumber tests. | Complete |
| **Sprint 1** | **LLM Gateway & Memory** | Model-agnostic LLM providers (Mock & UF NaviGator) and SQLite Evidence Store with FTS5 search. | Complete |
| **Sprint 2** | **Assumptions & Investigation** | Option A/B assumption decomposition, ReAct Think-Act-Observe review harvester, and grounding scorer. | Complete |
| **Sprint 3** | **LATS & Persona Simulation** | UCT Language Agent Tree Search, persona friction/trust decay simulation, and branch diversity scoring. | Complete |
| **Sprint 4** | **Reflexion Critic & Replanning** | Citation & claim verification auditor and bounded investigation replanner (persisting new analog evidence). | Complete |
| **Sprint 5** | **Synthesis, Pilots & Hardened CLI** | Deterministic report synthesis, screening experiment proposals, offline CLI (`prism synthesize`/`export`). | Complete |
| **Sprint 6.1–6.2** | **Benchmark & Quantitative Metrics** | Head-to-head benchmark runner (`benchmarks/run_evals.py`), Shannon entropy, compounding depth, and grounding metrics (`benchmarks/metrics.py`). | Complete |
| **Sprint 6.3** | **Budgeted Evidence Selection** | `RunBudget` resource caps, `PassageSelector` mechanism cues & caching, `WebSearchTool` (DDG/Brave + SSRF guard), step-level citations, batched claim verifier. | Complete |
| **Sprint 6.4** | **Resilience & Checkpointing** | Graceful degradation under provider/search blocks, atomic checkpointing (`benchmark_checkpoint.json`), screening hypothesis fallbacks, 351 passing tests. | Complete |
| **Sprint 7.1–7.2** | **Catalog Scale & Ground Truth** | Ingested 21,691 empirical failure cases across 12 datasets; Canonical benchmark suite (`benchmark_cases.json`) and Real Failure Recall scorer. | Complete |
| **Sprint 7.3** | **Human-in-the-Loop Orchestrator** | SQLite-backed `PrismSessionManager` with human assumption control center (add/edit/delete/targeted AI generation) and paused execution. | Complete |
| **Sprint 7.4–7.5** | **Teacher Traces & Peer UI** | Open 8B model LoRA fine-tuning recipe and **FastAPI + React Peer Evaluation Dashboard**. | **Next** |

For the detailed task backlog, dataset catalogs, and implementation specifications, see [`ROADMAP.md`](ROADMAP.md) and [`STATE.md`](STATE.md).

### Evidence review and request budgets

Benchmark tracks share one product budget, including extraction and baseline requests.
NaviGator admits each actual HTTP attempt before sending it, including network and
structured-output retries. Requests are limited to the reserved completion size.
The defaults allow 30 requests and 60,000 estimated total tokens per product; evidence
context is limited to 1,200 estimated tokens per request and 8,000 cumulatively.
Budget exhaustion refuses the next request. Token and cost records are conservative
reservations/estimates; missing price configuration is not evidence of free usage.

Web passages remain neutral until their direction is assessed. Direct/Analogous labels
indicate relevance, not support for a failure. Claim verification checks returned
trajectory/step/claim/passage identities and verbatim quotes, batches only cited
passages, and converts invalid or missing verdicts to Unknown. Unknown and Contradicted
findings feed into the saved audited report before scoring. Both benchmark tracks use
this support policy. A model verdict remains an assessment requiring calibration.

Fetch failures and blocked searches appear in the retrieval trace. Successful pages are
reused for five minutes, without spending another page-fetch attempt. Relevance-cache
identity includes the product, assumption, source URL, content hash and policy version.

### Recovery when services are unavailable

A blocked web page is skipped and its retrieval error is retained. Model timeouts,
invalid model output, or exhausted request budgets preserve completed scenarios. If
extraction is unavailable, input-derived screening assumptions are used; if generation
fails, the affected assumption gets an explicitly unverified screening hypothesis and
a proposed test. Repeated generation failures stop further generation attempts for
that product. This fallback offers screening questions, not model-quality analysis or
verified conclusions. Legitimately empty successful model results remain empty.

Baseline outages are marked unavailable and do not discard the PRISM report. Execution
limitations appear in the audited report and `trace.recovery_issues`; `trace.status`
records partial completion. Each completed product is saved atomically to
`benchmark_checkpoint.json` before starting the next product.

The benchmark's terminal and Markdown output include the PRISM analysis and its
experiments, in addition to metrics. Standalone audited reports are saved under
`<output-dir>/reports/` as JSON and Markdown using safe hashed product filenames.
JSON benchmark output includes `analysis_status`, distinguishing a completed run
from an analysis completed with limitations. If Brave is selected without a key,
PRISM records that search was unavailable and continues without substituting web
evidence. These recovery cases return successful CLI output when a report is available.
