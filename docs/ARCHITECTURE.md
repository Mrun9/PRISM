# PRISM System Architecture & Algorithmic Formulations

> **Product Risk Identification and Simulation for Markets (PRISM)**  
> Comprehensive Technical Architecture, Subsystem Specifications, and Algorithmic Formulations.

---

## 1. Architectural Overview & Design Principles

PRISM is an evidence-grounded AI agent system designed to stress-test early-stage product concepts before launch. Rather than generating superficial, ungrounded lists of generic failure modes ("the server might go down", "users might dislike it"), PRISM decomposes product concepts into human and systemic assumptions, searches empirical evidence repositories (customer reviews, consumer complaint databases, and the live web), simulates multi-step cascading failure trajectories using Language Agent Tree Search (LATS), audits every claim with a Reflexion Critic, and synthesizes pre-launch boundary-testing experiments.

```mermaid
flowchart TD
    classDef input fill:#1e293b,stroke:#3b82f6,stroke-width:2px,color:#f8fafc;
    classDef stage fill:#0f172a,stroke:#64748b,stroke-width:1.5px,color:#f8fafc;
    classDef store fill:#1e1b4b,stroke:#818cf8,stroke-width:1.5px,color:#f8fafc;
    classDef gate fill:#312e81,stroke:#a855f7,stroke-width:2px,color:#f8fafc;
    classDef output fill:#064e3b,stroke:#10b981,stroke-width:2px,color:#f8fafc;

    Input["Product Concept Specification<br/>(ProductIdea: Name, Features, Personas, Context)"]:::input --> Extractor["Stage 1: Assumption Extraction<br/>(Option A Friction + Option B Probes & Jaccard Dedup)"]:::stage

    Extractor --> Gate["Budget & Admission Controller<br/>(RunBudget: Request, Token, & Context Hard Caps)"]:::gate

    Gate --> Investigator["Stage 2: ReAct Evidence Investigator<br/>(Think-Act-Observe Loop & Query Reformulation)"]:::stage

    subgraph EvidenceLayer ["Evidence & Retrieval Subsystem"]
        Tools["WebSearchTool<br/>(DuckDuckGo / Brave + SSRF Guard)"]:::store
        Selector["PassageSelector<br/>(Mechanism Cues & Cache)"]:::store
        Store[("SQLite EvidenceStore<br/>(FTS5 Inverted Index)")]:::store
    end

    Investigator <--> Tools
    Tools --> Selector
    Selector --> Store
    Store -.-> Investigator

    Investigator --> LATS["Stage 3: LATS Failure Scenario Explorer<br/>(MCTS Tree Search + Dynamic Behavioral Simulation)"]:::stage
    Store -. Grounding Passages .-> LATS

    LATS --> Critic["Stage 4: Reflexion Critic & Batched Claim Verifier<br/>(Citation Audit, Quote Alignment & Replanner)"]:::stage
    Store -. Verification Audit .-> Critic

    Critic -- Gaps Found: Replanning Directives --> Investigator
    Critic -- Validated Trajectories --> Synthesizer["Stage 5: Stress-Test Synthesis Engine<br/>(Boundary Risks & Low-Cost Pilot Experiments)"]:::stage

    Synthesizer --> Report["Actionable Risk Report<br/>(Markdown, JSON, CLI & Benchmark Scorecards)"]:::output
```

### Guiding Principles

1. **Strict Contract Boundaries (`src/prism/contracts/`)**: Every module communicates exclusively through immutable Pydantic v2 data models. Untyped dictionaries, ad-hoc return values, and schema drifts are forbidden.
2. **Honesty About Scarcity & Anti-Hallucination**: If evidence is missing, PRISM does not hallucinate facts. Scenarios lacking evidence are explicitly flagged as unverified hypotheses and paired with empirical screening tests.
3. **Budgeted Resource Accounting**: All LLM and search calls operate under strict token and request budgets (`RunBudget`), enforcing admission controls before issuing HTTP requests.
4. **Step-Level Citation Grounding**: Trajectory steps must link directly to specific retrieved passages (`supporting_passage_ids`) which are audited against verbatim source text.
5. **Untrusted Data Isolation**: All retrieved web content is treated as untrusted data, never instructions. Web search incorporates SSRF prevention, IP pinning, and private subnet blocking.

---

## 2. End-to-End Pipeline & Stage Specifications

```mermaid
sequenceDiagram
    autonumber
    actor User as User / Benchmark Runner
    participant Ext as Assumption Extractor
    participant Bud as RunBudget Gateway
    participant Inv as ReAct Investigator
    participant Web as WebSearch / Store
    participant Sel as PassageSelector
    participant LATS as LATS Simulator
    participant Crt as Reflexion Critic
    participant Syn as Report Synthesizer

    User->>Ext: Submit ProductIdea
    Ext->>Ext: Decompose into 6 Taxonomies (Option A -> B)
    Ext->>Ext: Jaccard Deduplication
    Ext->>Bud: Request Investigation Budget

    loop Iterative ReAct Investigation
        Bud->>Inv: Admit Search Request
        Inv->>Web: Execute Query (DDG / Brave)
        Web->>Sel: Raw Page Text & Candidates
        Sel->>Sel: Mechanism Cue Scoring & Noise Filtering
        Sel->>Web: Persist SelectedPassage in SQLite FTS5
        Web-->>Inv: Return Harvested Evidence Items
    end

    Inv->>LATS: Grounded Assumptions & Evidence Passages
    loop MCTS Trajectory Exploration
        LATS->>LATS: UCT Selection & Node Expansion
        LATS->>LATS: Persona Behavioral Simulation (Friction/Trust)
        LATS->>LATS: Step-Level Passage ID Attribution
    end

    LATS->>Crt: Failure Trajectories & ScenarioTree
    Crt->>Crt: Audit Passages (Missing, Unresolved, Hallucinated)
    Crt->>Crt: Batched Claim Verification (Verbatim Quote Match)
    alt Gaps Found & Budget Remains
        Crt-->>Inv: Replanning Directives (Targeted Gaps)
    else Validated
        Crt->>Syn: Audited Trajectories & Assessments
    end

    Syn->>Syn: Generate Boundary Risks & Pilot Experiments
    Syn-->>User: Final StressTestReport (Markdown / JSON / CLI)
```

---

## 3. Detailed Subsystem Formulations

### Stage 1: Assumption Extraction Engine (`src/prism/contracts/assumption.py`)

Decomposes unvalidated product ideas into atomic, falsifiable assumptions across 6 critical taxonomy dimensions:

$$\mathcal{T} = \{\text{User Behavior}, \text{Trust \& Perception}, \text{Operations \& Scalability}, \text{Functionality Edge Cases}, \text{Pricing \& Competition}, \text{Usability \& Accessibility}\}$$

#### Extraction Strategy: Adaptive Backfill (Option A $\to$ Option B)
1. **Option A (Human Behavioral Friction)**: Focuses on user habits, cognitive dissonance, emotional friction, and workarounds.
2. **Option B (Systemic Gap Probe)**: When Option A yields fewer than 3 high-priority assumptions, Option B triggers to extract systemic, infrastructure, regulatory, and edge-case assumptions.
3. **Semantic Jaccard Deduplication**:
   Given assumption statements $A$ and $B$, token sets $T(A)$ and $T(B)$ (filtered of stop-words):
   $$J(A, B) = \frac{|T(A) \cap T(B)|}{|T(A) \cup T(B)|}$$
   If $J(A, B) \ge \theta_{\text{dedup}}$ (default $0.6$), the lower-priority assumption is merged, preventing redundant downstream search trees.

---

### Stage 2: Budgeted Evidence Investigation & Passage Selection

#### 1. Resource & Admission Budgeting (`src/prism/contracts/budget.py`, `src/prism/providers/budgeted.py`)
To prevent runaway LLM costs and denial-of-service during iterative web search:
- **`BudgetLimits`**:
  - `max_requests`: Hard cap on total HTTP requests per product (default: 30).
  - `max_total_tokens`: Total estimated tokens across all model calls (default: 60,000).
  - `max_evidence_tokens_per_call`: Ceiling on prompt evidence payload (default: 1,200).
  - `max_cumulative_evidence_tokens`: Ceiling on total evidence injected into prompts (default: 8,000).
  - `max_web_searches` & `max_page_fetches`: Caps on network retrieval (default: 6 queries, 12 pages).
- **Pre-Call Admission Control**: `NavigatorProvider._post_with_retry_sync/async` calls `reserve_request()` before transmitting HTTP bytes. If limits are exceeded, a `BudgetExceeded` exception halts further requests while preserving already completed scenarios.

#### 2. Live Web Search & SSRF Guard (`src/prism/tools/web_search.py`)
- **Dual Backends**:
  - *DuckDuckGo HTML*: Keyless scraping backend with bot-detection handling.
  - *Brave Search REST API*: Keyed, structured search backend with automated fallback.
- **SSRF Safety & DNS Pinning**:
  All fetched URLs are validated against private, loopback, link-local, and multicast IP ranges (IPv4 `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `127.0.0.0/8`, IPv6 `::1`, `fc00::/7`). Redirects are resolved and re-checked; HTTP client sockets pin to validated public IPs.

#### 3. Passage Selection & Content Caching (`src/prism/investigator/selector.py`)
Raw web HTML is parsed, stripped of boilerplate scripts/styles, and segmented into semantic paragraphs:
- **Mechanism Cue Scoring**: Passages receive bonus relevance scores if they describe concrete failure mechanics (*jammed*, *disconnected*, *froze*, *false alarm*, *abandoned*, *workaround*).
- **Negative Transactional Filtering**: Paragraphs dominated by e-commerce transactions (*add to cart*, *free shipping*, *affiliate link*, *cookie policy*) are rejected.
- **Passage Contract (`SelectedPassage`)**:
  - `passage_id`: Deterministic SHA-256 hash of URL + clean text.
  - `evidence_relationship`: Categorized as `DIRECT`, `ANALOGOUS`, `BACKGROUND`, or `IRRELEVANT`.
  - `relevance_score`: Float in $[0.0, 1.0]$.
- **Two-Tier Caching**:
  - `ContentCache`: In-memory SHA-256 cache of fetched raw text to prevent duplicate HTTP requests.
  - `RelevanceCache`: 5-minute TTL cache keyed by `(product_id, assumption_id, url, content_hash)`.

#### 4. SQLite Evidence Store (`src/prism/memory/evidence_store.py`)
Stores harvested evidence items with SQLite FTS5 full-text indexing, BM25 ranking, and transactional deduplication.

---

### Stage 3: LATS Failure Scenario Explorer (`src/prism/explorer/`)

Language Agent Tree Search (LATS) explores multi-step, compounding failure chains ($s_0 \to a_0 \to s_1 \to \dots \to s_{\text{terminal}}$).

```mermaid
graph TD
    classDef root fill:#1e293b,stroke:#3b82f6,stroke-width:2px,color:#f8fafc;
    classDef node fill:#0f172a,stroke:#64748b,stroke-width:1.5px,color:#f8fafc;
    classDef term fill:#450a0a,stroke:#ef4444,stroke-width:2px,color:#f8fafc;

    R["s0: Initial Normal Usage<br/>(User provisions digital key)"]:::root --> N1["s1: Transient Error<br/>(Bluetooth handshake fails)"]:::node
    R --> N2["s1': Slow Latency<br/>(Door takes 8s to unlock)"]:::node

    N1 --> N3["s2: Friction Escalation<br/>(User retries 3x in rain)"]:::node
    N1 --> N4["s2': Alternative Workaround<br/>(User walks to front desk)"]:::node

    N3 --> T1["s_term: Complete Trust Erosion<br/>(Terminal Outcome: USER_CHURN)"]:::term
    N4 --> T2["s_term': Operational Bottleneck<br/>(Terminal Outcome: OPERATIONAL_BOTTLENECK)"]:::term
```

#### 1. Upper Confidence Bound for Trees (UCT) Selection
Actions at tree node $n$ are selected via:
$$UCT(n, a) = \bar{V}(n') + c \cdot \sqrt{\frac{\ln N(n)}{N(n')}}$$
where $\bar{V}(n')$ is the mean risk score of child $n'$, $N(n)$ is visit count, and $c = \sqrt{2}$ balances exploration vs exploitation.

#### 2. Persona Behavioral Simulation Engine (`src/prism/simulator/user.py`)
Models dynamic human friction dynamics during execution:
- **Compounding Cognitive Load**: Cognitive load accumulates with confusing prompts or ambiguous status messages.
- **Tolerance-Calibrated Physical Friction**: User actions consume patience calibrated against `persona.friction_tolerance` ($[0.0, 1.0]$).
- **Nonlinear Trust Decay**:
  $$\text{Trust}_{t+1} = \text{Trust}_t \cdot \exp(-\lambda \cdot \text{Friction}_t)$$
- **Step-Level Passage Citations**: Every generated `FailureStep` must record `supporting_passage_ids: tuple[str, ...]`, explicitly binding scenario steps to evidence passages.

---

### Stage 4: Reflexion Critic & Batched Claim Verification (`src/prism/simulator/critic.py`)

#### 1. Audit Codes & Trajectory Auditing
The critic analyzes each trajectory against the Evidence Store and Selected Passages:
- `MISSING_CITATION`: Step asserts a critical failure mechanism without any passage ID.
- `UNRESOLVED_CITATION`: Passage ID cited by step does not exist in the store.
- `HALLUCINATED_CITATION`: Step cites a passage ID not declared in trajectory-level evidence IDs.
- `WEAK_EVIDENCE`: Passage relevance score $< 0.4$.
- `CONTRADICTORY_EVIDENCE`: Harvested evidence refutes the asserted failure mode.
- `UNSUPPORTED_CLAIM`: Passage text fails to support the specific causal chain in the step.

#### 2. Batched Claim Verification (`verify_trajectories_batched`)
To prevent token explosion while auditing dozens of failure claims:
- Steps and their cited passages are packed into bounded chunks obeying `max_evidence_tokens_per_call`.
- The model or deterministic verifier evaluates:
  $$\text{Verdict} \in \{\text{SUPPORTED}, \text{CONTRADICTED}, \text{UNKNOWN}\}$$
- Enforces strict verbatim quotation: if `supporting_quote` does not exist verbatim inside the cited passage, the verdict is converted to `UNKNOWN`.

#### 3. Replanning Controller (`src/prism/orchestrator/replanner.py`)
When critical gaps are flagged, the replanner synthesizes targeted search queries, passes them to the investigator, persists new evidence, and triggers a re-audit without silently auto-attributing evidence.

---

### Stage 5: Stress-Test Synthesis Engine (`src/prism/synthesizer/`)

Translates validated failure trajectories into actionable pre-launch assets:
1. **Risks to Validate**: Boundary-threshold questions defining operational safety margins (e.g., *"What is the maximum Bluetooth handshake latency before 15% of guests seek desk assistance?"*).
2. **Paired Screening Experiments**: Low-cost empirical validation protocols:
   - `WIZARD_OF_OZ`: Simulating automated backend with human operators.
   - `PILOT_PROTOTYPE`: Testing physical mechanism with small cohort.
   - `SHADOW_RUN`: Running parallel passive sensors alongside legacy systems.
   - `SMOKE_TEST`: Measuring landing page intent and threshold commitment.
3. **Multi-Format Exporters**: Markdown, JSON, and terminal formatting with strict reference integrity.

---

### Stage 6: Benchmark & Quantitative Evaluation Suite (`benchmarks/`)

Compares PRISM multi-stage execution (Track A) against a zero-shot baseline (Track B):

1. **Scenario Grounding Rate ($G$)**:
   $$G = \frac{\sum_{i=1}^M \mathbb{I}(\text{Step}_i \text{ cited and passes audit})}{\text{Total Steps}}$$
2. **Taxonomy Shannon Entropy ($H$)**:
   Measures failure mode diversity across the 6 taxonomy dimensions:
   $$H(\mathcal{T}) = -\sum_{k=1}^6 p_k \log_2 p_k, \quad p_k = \frac{\text{Count}(\text{Dimension}_k)}{\text{Total Assumptions}}$$
3. **Average Compounding Depth ($\bar{D}$)**:
   $$\bar{D} = \frac{1}{|T|} \sum_{t \in T} \text{len}(\text{steps}_t)$$
4. **Execution Resilience & Checkpointing**:
   Partial failures (e.g., search block, timeout) gracefully yield partial reports and screening hypotheses. State is saved atomically to `benchmark_checkpoint.json`.

---

## 4. Module Directory Structure

```
PRISM/
├── benchmarks/
│   ├── run_evals.py             # Evaluation runner (Track A vs Track B)
│   ├── metrics.py               # Shannon entropy, depth, grounding metrics
│   └── results/                 # Benchmarks, review traces, scorecards
├── docs/
│   ├── ARCHITECTURE.md          # This complete architectural specification
│   ├── CONTRACTS.md             # Pydantic contract definitions
│   ├── DEVELOPER_GUIDE.md       # Multi-agent workflow and invariants
│   ├── HARNESS_ENGINEERING.md   # NVIDIA SSSM context-compaction patterns
│   └── SPRINT_CHECKLISTS_AND_PRODUCT_SPEC.md  # Sprint DoD and specs
├── resources/
│   ├── tools.yaml               # Tool definitions and activation configs
│   ├── sample_products.json     # Reference product concept catalog
│   └── datasets/                # Seeded failure evidence datasets
├── src/prism/
│   ├── assumption_engine/       # Stage 1: Assumption extraction & dedup
│   ├── contracts/               # Immutable Pydantic v2 domain schemas
│   │   ├── assumption.py        # Assumption & Taxonomy contracts
│   │   ├── base.py              # PrismContract base with immutability
│   │   ├── budget.py            # RunBudget & token limit contracts
│   │   ├── evidence.py          # EvidenceItem & GroundingAssessment
│   │   ├── passage.py           # SelectedPassage & ClaimVerificationBatch
│   │   ├── product.py           # ProductIdea, FeatureSpec, Persona
│   │   ├── report.py            # StressTestReport & ValidationExperiment
│   │   └── scenario.py          # FailureStep, FailureTrajectory, ScenarioTree
│   ├── explorer/                # Stage 3: LATS MCTS Tree Search
│   ├── investigator/            # Stage 2: ReAct Investigator & PassageSelector
│   │   ├── engine.py            # ReAct Think-Act-Observe loop
│   │   ├── grounding.py         # Grounding scoring logic
│   │   └── selector.py          # Passage selection, mechanism cues, caches
│   ├── memory/                  # SQLite EvidenceStore with FTS5 search
│   ├── orchestrator/            # Stage 4: Replanner & future LangGraph
│   ├── providers/               # LLM abstraction (Navigator, Mock, Budgeted)
│   ├── simulator/               # Stage 3/4: Persona simulator & ReflexionCritic
│   ├── synthesizer/             # Stage 5: Report builder, experiments, exporters
│   └── tools/                   # Tool contracts, MockSearch, WebSearchTool
└── tests/                       # Comprehensive BDD and Unit test suite
    ├── step_defs/               # Pytest-BDD feature step definitions
    └── unit/                    # 351 unit tests across all stages
```
