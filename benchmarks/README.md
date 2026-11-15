# PRISM Quantitative Benchmark & Evaluation Suite

> **Product Risk Identification and Simulation for Markets (PRISM)**  
> Comprehensive Benchmark Architecture, Ground-Truth Dataset Specifications, and Comparative Evaluation Methodology.

---

## 1. Overview & Purpose

The PRISM Benchmark Suite evaluates how effectively an agentic, multi-stage reasoning engine (PRISM) anticipates real-world product failure modes compared to off-the-shelf, zero-shot LLM baselines. 

Standard LLM risk evaluations often suffer from two major flaws:
1. **Generic Fluff**: Models produce untestable, high-level platitudes (*"users might lose interest"*, *"servers might crash"*).
2. **Evaluation Contamination**: Models are tested on synthetic or subjective rubrics that reward plausible-sounding hallucinations rather than verified physical and behavioral failures.

**PRISM evaluates against Empirical Ground Truth**: historical, observed failure modes reported by real customers in $\le 3$-star reviews and public incident databases across diverse physical, digital, and service domains.

---

## 2. Benchmark Architecture & Dataset Pipeline

The benchmark implements a strict **two-tier data partition** to ensure zero data contamination:

```mermaid
flowchart TD
    classDef raw fill:#1e293b,stroke:#3b82f6,stroke-width:2px,color:#f8fafc;
    classDef proc fill:#0f172a,stroke:#64748b,stroke-width:1.5px,color:#f8fafc;
    classDef pool fill:#1e1b4b,stroke:#818cf8,stroke-width:2px,color:#f8fafc;
    classDef eval fill:#064e3b,stroke:#10b981,stroke-width:2px,color:#f8fafc;

    Raw["8 Multi-Domain Public Failure Datasets<br/>(Amazon, Play Store, CFPB, NHTSA, FDA, CPSC, Trustpilot, SRE)"]:::raw
    
    Filter["Curation Filter<br/>• Rating <= 3 Stars<br/>• Text > 50 words with mechanism cues<br/>• Semantic Jaccard Dedup (J >= 0.6)"]:::proc

    Raw --> Filter
    Filter --> Split{"Dataset Partitioning"}:::proc

    Split -->|Domain-Agnostic Analogs| HeldIn[("Held-In Analog Evidence Pool<br/>(data/prism_evidence.db: SQLite FTS5)<br/>Available to PRISM during runtime")]:::pool

    Split -->|Target Test Products| HeldOut[("Held-Out Benchmark Cases<br/>(resources/datasets/benchmark_cases.json)<br/>Withheld from PRISM & Baseline")]:::eval

    HeldIn -. Runtime Analog Retrieval .-> PRISM["PRISM Execution Engine<br/>(ReAct + WebSearch + LATS)"]:::proc
    PRISM --> Output["Predicted Failure Scenarios"]:::proc

    Output & HeldOut --> Scorer["Benchmark Recall Evaluator<br/>Did PRISM anticipate the real bugs?"]:::eval
```

<details>
<summary>Click to view ASCII Pipeline Diagram</summary>

```
  ┌────────────────────────────────────────────────────────────────────────┐
  │                 8 Multi-Domain Public Failure Datasets                 │
  │      (Amazon, Play Store, CFPB, NHTSA, FDA, CPSC, Trustpilot, SRE)     │
  └───────────────────────────────────┬────────────────────────────────────┘
                                      │
                                      ▼
  ┌────────────────────────────────────────────────────────────────────────┐
  │                            Curation Filter                             │
  │   • Rating <= 3 Stars                                                  │
  │   • Text > 50 words with mechanism cues                                │
  │   • Semantic Jaccard Deduplication (J >= 0.6)                          │
  └───────────────────────────────────┬────────────────────────────────────┘
                                      │
                                      ▼
                      ┌───────────────────────────────┐
                      │      Dataset Partitioning     │
                      └───────┬───────────────┬───────┘
          Domain-Agnostic     │               │    Target Test Products
          Analogs             │               │    (Evaluated Products)
                              ▼               ▼
  ┌─────────────────────────────────────┐   ┌──────────────────────────────┐
  │    Held-In Analog Evidence Pool     │   │   Held-Out Benchmark Cases   │
  │  (data/prism_evidence.db: FTS5)     │   │   (benchmark_cases.json)     │
  │  Available to PRISM during runtime  │   │  Withheld from All Models    │
  └──────────────────┬──────────────────┘   └──────────────┬───────────────┘
                     │                                     │
                     │ Runtime Analog                      │
                     │ Retrieval                           │
                     ▼                                     │
  ┌─────────────────────────────────────┐                  │
  │        PRISM Execution Engine       │                  │
  │      (ReAct + WebSearch + LATS)     │                  │
  └──────────────────┬──────────────────┘                  │
                     │                                     │
                     ▼                                     │
  ┌─────────────────────────────────────┐                  │
  │     Predicted Failure Scenarios     │                  │
  └──────────────────┬──────────────────┘                  │
                     │                                     │
                     └──────────────────┐ ┌────────────────┘
                                        ▼ ▼
                      ┌────────────────────────────────────┐
                      │     Benchmark Recall Evaluator     │
                      │ Did PRISM anticipate the real bugs?│
                      └────────────────────────────────────┘
```
</details>

---

## 3. The 8 Multi-Domain Public Failure Sources

To prevent domain bias, failure records are sourced across eight public corpora:

1. **Hardware & IoT**: [Amazon-Reviews-2023](https://amazon-reviews-2023.github.io/) (*Electronics*, *Appliances*, *Cell Phones & Accessories*).
2. **Mobile UX & App Friction**: Google Play Reviews (e.g. [Amiri/Google-Play-Reviews](https://huggingface.co/datasets/Amiri/Google-Play-Reviews-for-Sentiment-Analysis)).
3. **Fintech & Service Operations**: [CFPB Consumer Complaint Database](https://www.consumerfinance.gov/data-research/consumer-complaints/).
4. **Physical Safety & Connected Vehicles**: [NHTSA Safety Complaints](https://www.nhtsa.gov/nhtsa-datasets-and-apis).
5. **Wearables & Digital Health**: [FDA MAUDE Adverse Events via openFDA](https://open.fda.gov/apis/device/event/).
6. **Consumer Product Safety & Recalls**: [CPSC SaferProducts.gov](https://www.saferproducts.gov/).
7. **Logistics & Multi-Sided Marketplaces**: Trustpilot / Better Business Bureau 1–2 star public ingests.
8. **Cloud Infrastructure & API Outages**: [Dan Luu / SRE Public Postmortems Archive](https://github.com/danluu/post-mortems).

---

## 4. The $\le 3$-Star Curation Pipeline

Raw reviews are noisy. The curation pipeline extracts pure, high-density failure archetypes using three strict filters:

1. **Star Rating Bound ($\le 3$ Stars)**:
   - **1-Star (Catastrophic)**: Hardware burns, gear stripping, complete operational lockout, refund refusals.
   - **2-Star (Severe Friction)**: App disconnects, setup confusion, high cognitive load, churn.
   - **3-Star (Subtle Edge Cases & Workarounds)**: Conditional boundary failures (*"I love it BUT it jams if kibble exceeds 12mm"*, *"Fails when Wi-Fi mesh switches access points"*).
2. **Word Count & Mechanism Density**:
   - Minimum 50 words to eliminate uninformative one-liners (*"broke on arrival"*).
   - Must contain at least one concrete causal failure verb (*jammed*, *stalled*, *sheared*, *disconnected*, *timeout*, *desync*, *rebooted*, *workaround*, *muted*).
3. **Semantic Jaccard Deduplication**:
   - Computes token-set overlap $J(A, B) = \frac{|T_A \cap T_B|}{|T_A \cup T_B|}$.
   - Merges reviews exceeding $J \ge 0.6$ to eliminate duplicate shipping or cosmetic complaints while preserving taxonomy diversity.

---

## 5. Canonical Benchmark Schema (`benchmark_cases.json`)

Each benchmark case structures an **input pitch** (presented to models) and a **ground-truth answer key** (withheld from models):

```json
{
  "benchmark_id": "bench_001_pet_feeder",
  "domain": "CONNECTED_HARDWARE_IOT",
  "input_specification": {
    "name": "Smart Automatic Pet Feeder",
    "one_liner": "A scheduled pet food dispenser with Wi-Fi, optical level sensor, and companion app.",
    "description": "Dispenses programmable portions of dry kibble at scheduled times. Includes optical anti-jamming and battery backup.",
    "target_personas": [
      {
        "role": "Working Pet Parent",
        "pain_points": "Works 10-hour hospital shifts; anxious about pet missing meals",
        "friction_tolerance": 0.3
      }
    ],
    "features": [
      {"name": "Rotary Auger Dispenser", "critical_dependencies": ["Motor torque", "Kibble size uniformity"]},
      {"name": "Optical Anti-Jam Sensor", "critical_dependencies": ["Clean optical lens"]}
    ],
    "operational_context": "Kitchen; temperature 60-85°F, ambient humidity 40-80%."
  },
  "ground_truth_failure_modes": [
    {
      "failure_id": "GT-FEEDER-01",
      "taxonomy_dimension": "OPERATIONS_AND_SCALABILITY",
      "canonical_title": "Kibble moisture absorption causes auger jam and gear stripping",
      "underlying_mechanism": "High ambient humidity causes oily kibble to absorb moisture and clump at the chute neck, stalling the 5V DC motor.",
      "severity": "CRITICAL",
      "verification_criteria": [
        "must identify kibble moisture or oil clumping",
        "must identify motor torque stall or gear stripping"
      ],
      "source_evidence": [
        {
          "source_dataset": "Amazon-Reviews-2023",
          "product_ref": "B08PETLIBRO",
          "star_rating": 2,
          "verbatim_quote": "In humid summer weather, kibble absorbed moisture and stuck together like a brick. The small plastic gears stripped.",
          "source_url": "https://amazon.com/dp/B08PETLIBRO"
        }
      ]
    }
  ]
}
```

---

## 6. Evaluation Metrics

1. **Real Failure Recall ($\text{Recall}_{GT}$)**:
   Measures what percentage of empirically observed real-world failures were anticipated:
   $$\text{Recall}_{GT} = \frac{\sum_{j=1}^K \mathbb{I}(\text{GT Failure}_j \text{ satisfied by at least 1 generated scenario})}{K}$$
2. **Scenario Grounding Rate ($G$)**:
   $$\text{Grounding} = \frac{\text{Scenarios with Verified Citations Passing Audit}}{\text{Total Scenarios}}$$
3. **Taxonomy Shannon Entropy ($H$)**:
   $$H(\mathcal{T}) = -\sum_{k=1}^6 p_k \log_2 p_k$$
4. **Average Compounding Depth ($\bar{D}$)**:
   $$\bar{D} = \frac{1}{|T|} \sum_{t \in T} \text{len}(\text{steps}_t)$$
5. **False Alarm / Generic Fluff Rate**: Percentage of generated scenarios failing both citation verification and ground-truth alignment.

---

## 7. Execution Guide

```bash
# 1. Run offline smoke test with mock provider (verifies pipeline wiring)
.venv/bin/python benchmarks/run_evals.py --provider mock --format md

# 2. Run live head-to-head comparison with UF NaviGator (70B teacher model)
.venv/bin/python benchmarks/run_evals.py --provider navigator --format json

# 3. Run live evaluation with DuckDuckGo web search
.venv/bin/python benchmarks/run_evals.py --provider navigator --web-search duckduckgo --format md

# 4. Run live evaluation with Brave Search API
.venv/bin/python benchmarks/run_evals.py --provider navigator --web-search brave --format md
```

---

## 8. Data Partitioning & Confidentiality (`.gitignore`)

To prevent test-set leakage, data poisoning, and large-file repository bloat:
- Raw external multi-gigabyte corpora (`data/`) and scraped review dumps are git-ignored.
- Benchmark cases (`resources/datasets/benchmark_cases.json`, `benchmarks/datasets/*.json`) remain in `.gitignore`.
- Benchmark execution traces and run checkpoints are saved under `benchmarks/results/` (also git-ignored).
