# PRISM Experimental Methodology, Protocol Disclosures & Construct-Validity Audit

> **December 2026 update:** The sections below document the preserved historical six-system export study. A separate native-trace audit now covers all 50 PRISM briefs: P01–P15 were rerun as run 2 with Serper and an in-memory evidence snapshot; P16–P50 use their saved run-1 traces. See `data/prism_native_trace_50.json` and `scripts/analyze_prism_traces_50.py`. The new report uses native trajectories and omits the damaged five-risk PRISM export score. The two studies use different response units and run provenance; their percentages should not be combined into a single paired comparison. Original run-1 responses remain unchanged.

This document specifies the reproducible experimental methodology underlying the PRISM evaluation package (`evaluation_package/`). All metrics, hypothesis tests, and trace reconstructions are generated non-destructively from immutable, checksummed repository artifacts via [`build_evaluation_package.py`](file:///Volumes/Projects/PRISM/evaluation_package/scripts/build_evaluation_package.py).

---

## 1. Study Design Overview

To evaluate PRISM against both off-the-shelf systems and its own ungrounded ablation under controlled conditions, the evaluation synthesizes three empirical studies:

1. **Study 1 — 50-Product Blind Comparative Benchmark & Retrieval Ablation (Primary Study):**
   - **Dataset:** [`benchmark_inputs_50.json`](file:///Volumes/Projects/PRISM/resources/datasets/benchmark_inputs_50.json), comprising **50 blind product/infrastructure briefs** across **10 domains** (5 products/domain: Home & Connected Devices, Mobility & Transportation, Health & Care, Education, Personal Finance, Workplace Software, Marketplaces & Services, Agriculture & Food Ops, Energy & Environment, and Civic & Public Services) stratified across three detail levels (**10 sparse, 20 medium, 20 detailed**).
   - **Shared Task & Schema:** Every system receives the identical blind prompt and product JSON (`run_benchmark_50.py`) and must emit `product_id` plus `5` ranked `risks` (`rank`, `title`, `trigger`, `mechanism`, `user_or_operator_consequence`, `assumptions`, `validation_test`).
   - **Six Final Cohorts (`300` primary records = `50` products × `6` systems = `1,500` risk slots):**

| Cohort Key | Exact `exact_model_name` (Logged) | Display Name(s) in Raw Files | Underlying Model / Retrieval Config | Settings / Execution Protocol |
| :--- | :--- | :--- | :--- | :--- |
| `prism` | `prism-research-enabled` | `PRISM` | `llama-3.3-70b-instruct` (NaviGator) + `prism_evidence.db` (`21,720` rows) + Web Search | `mode="research-enabled"`, `evidence_pool=True`, `web_search=True`; DuckDuckGo (`P01–P15`), Serper `max_queries=3, max_pages=2` + in-memory DB snapshot (`P16–P50`, `N=35` saved traces). |
| `prism-no-help` | `prism-input-only` | `PRISM-no_help` | `llama-3.3-70b-instruct` (NaviGator) + no external retrieval | `mode="input-only"`, `evidence_pool=False`, `web_search=False`. Controlled agentic-structure ablation on identical 70B backbone. |
| `llama-3.3-70b-instruct` | `llama-3.3-70b-instruct` | `llama-3.3-70b-instruct` | Single-shot `llama-3.3-70b-instruct` (NaviGator) | `temperature=0.2`, `max_tokens=2048`. Controlled zero-shot backbone baseline. |
| `gemini` | `gemini-3.8-flash-high` | `Gemini 3.8 Flash (High)` | `gemini-3.8-flash-high` via `agy` CLI | `effort="high"`, single-product JSON prompt (`P01–P50`). |
| `gpt-oss` | `gpt-oss-120b` | `GPT-OSS 120B` | `gpt-oss-120b` via NaviGator | `temperature=0.2`, `max_tokens=2048`, single-product JSON prompt (`P01–P50`). |
| `sonnet` | `claude-sonnet-4-6` | `Claude Sonnet 4.6 (Thinking)` (`P01–P15`); `Claude Sonnet 4.6 (manual batch; thinking unknown)` (`P16–P50`) | `claude-sonnet-4-6` via `agy` (`P01–P15`) & user-attributed manual 5-product batch (`P16–P50`) | `P01–P15`: `thinking=True` (`50.9s`, `$0.0904/prod`). `P16–P50`: `settings={}`, latency/cost `null` (`N=15` telemetry only). |

   - **Claude Opus Exclusion Policy:** **Claude Opus 4.6 (`claude-opus-4-6-thinking`) ran only on `P01–P15` (`N=15`) during early baseline prototyping and is completely excluded from all final six-system (`N=50`) comparisons, tables, figures, cost rankings, and hypothesis tests.**
   - **Civil & Infrastructure Domain Subset (`N=16`):** Focused CGN 6905 subset spanning Civic & Public Services (`5`), Energy & Environment (`5`), Mobility & Transportation (`5`), and automatic leak shutoff infrastructure (`b50_04_leak_valve`).

2. **Study 2 — Held-Out Ground-Truth Failure Recall (`benchmark_cases.json`, `N=3`):**
   - Evaluates recall against `7` documented real-world product failures (`GT-PET-*`, `GT-LAUNDRY-*`, `GT-BAG-*`) using PRISM's native live evaluation runner ([`run_evals.py`](file:///Volumes/Projects/PRISM/benchmarks/run_evals.py)) vs. single-shot `llama-3.3-70b-instruct` in [`benchmark_scorecard_20261116_032010_121450.json`](file:///Volumes/Projects/PRISM/benchmarks/results/benchmark_scorecard_20261116_032010_121450.json).

3. **Study 3 — Live Workspace Stress-Tests (`N=5`):**
   - End-to-end live execution artifacts in `data/workspace/`, notably civil/emergency engineering case [`run_6a6948c65ced41a7b8e5e7842a5d1ffd.json`](file:///Volumes/Projects/PRISM/data/workspace/run_6a6948c65ced41a7b8e5e7842a5d1ffd.json) (*Smart Navigation System for Disaster Evacuation*), auditing runtime resilience, Serper retrieval, and trajectory coherence outside the blind suite.

---

## 2. Measurement Epistemology: What Was & Was Not Validated

To avoid conflating deterministic telemetry with heuristic text scoring, every evaluation metric in this package is strictly classified below:

| Classification | Specific Metrics / Checks in Package | Source / Script | Key Scope & Caveat |
| :--- | :--- | :--- | :--- |
| **Deterministic** (Exact schema, arithmetic, trace structure, cryptography) | Required & strict JSON format checks; runner padding slot counts (`14/250` vs `32/250`); intact trace step counts (`len(steps) >= 2` -> `91.4%` / `94.2%`); native `AssumptionCategory` diversity & normalized Shannon entropy (`4.14/6`, `H_norm = 0.8764`); `PersonaSimulator` step-1 early truncation (`51/178 = 28.65%`); `ReflexionCritic` deterministic audit (`grounding_rate = 2.0%`); `PassageSelector` selection counts (`210/579 = 36.3%`); `RunBudget` call counts & token estimates; SHA-256 manifest checks (`248/248` & `50/50`); Wilcoxon, bootstrap CIs, Holm/BH corrections; wall-clock & token-rate cost arithmetic. | `build_evaluation_package.py`, `validator`, `critic.py`, `user.py` | Trace reconstruction & native categories apply strictly to `P16–P50` (`N=35`) because `P01–P15` lack saved full traces. Cost on NaviGator `PRISM` (`~$0.0179/prod` public-rate upper bound) is token-estimate normalized rather than vendor invoice billing. |
| **Heuristic / Regex** (`benchmarks/heuristic_judge.py`, `metrics.py`) | **5-slot exported cascading rate (`68.0%` on `N=50`)** & causal step count (`CAUSAL_REGEX`, capped 4); brief token overlap (`score_specificity_and_grounding`); falsifiability (`EMPIRICAL_VERBS` + `METRIC_PATTERNS`); heuristic 6-keyword taxonomy (`TAXONOMY_KEYWORDS` defaulting unmatched text to `HARDWARE_PHYSICAL`); triad `Jaccard` separation; Study 2 `ground_truth_recall` keyword overlap (`metrics.py`). | `heuristic_judge.py`, `metrics.py` | Sensitive to syntactic style (underscores Sonnet semicolon chains at `10.4%`), omits `"trials"` from `METRIC_PATTERNS` (`0.4%` PRISM `verb+metric`), defaults `46.0%` of PRISM exported risks to `HARDWARE_PHYSICAL`, and inherits the `run_benchmark_50.py` exporter key bug. |
| **Internal LLM-Audited (with Verbatim Substring Gate)** | Claim-passage verification (`386` targets -> `30 Supported`, `356 Unknown`, `0 Contradicted` across `P16–P50`) via `verify_claims_batch` (`llama-3.3-70b-instruct`). | `critic.py` (`lines 295–342`) | Every `Supported` verdict must pass a deterministic exact-substring check (`supporting_quote in exact_text`); however, no independent external LLM model judged output quality. |
| **Human-Validated** (Qualitative Investigation) | Manual author inspection of `P16–P50` civil/infra trace cases, Disaster Evacuation workspace trace (`prod_db3999e74ff8`), and Nov 15 engineering review (`benchmarks/results/review_2026_11_15/`). | `QUALITATIVE_CASE_STUDIES.md` | Qualitative engineering audit only—**not** a blinded multi-rater human study. |

### Requested / Planned Semantic Evaluations NOT Performed
Per [`inputs_50_README.md`](file:///Volumes/Projects/PRISM/benchmarks/inputs_50_README.md) (`Scoring plan`) and Study 1 constraints, the following semantic evaluations were **not performed** and remain future work:
1. **No Answer-Key Recall@5 / Precision@5 on the 50 Blind Products:** `benchmark_inputs_50.json` intentionally has no failure answer key; real-world outcome recall/precision was measured only on Study 2 (`benchmark_cases.json`, `N=3`).
2. **No Blinded External LLM-as-a-Judge Scoring:** No independent external LLM rubric evaluated semantic correctness, physical realism, or experiment quality across the `300` outputs.
3. **No Blinded Human Domain-Expert / Civil Engineer Grading:** No licensed civil/domain engineers scored the `300` outputs blindly or measured inter-rater agreement (Cohen's $\kappa$ / Fleiss' $\kappa$).
4. **No Semantic Embedding Equivalence Matching:** Neither Study 1 nor Study 2 computed dense embedding similarity or NLI entailment clustering between predicted risks and ground-truth modes.
5. **No `3×` Repeated Sampling (`run1`–`run3`):** Each cohort executed once (`run1`) per product due to API budget constraints.
6. **No Bug-Fixed Re-Run of `P01–P15`:** Consistent with the no-re-run constraint, `P01–P15` retain original exported JSONs rather than re-running `run_benchmark_50.py` after fixing the `"trajectories"` key bug.

---

## 3. Distinguishing `68.0%` (`N=50` Exported) vs. `91.4%` (`N=35` Trace-Reconstructed)

Both cascading metrics measure real, verifiable properties of PRISM's saved outputs, but they operate over **different denominators, sample subsets, and extraction rules**:

| Metric Variant | Subset (`N`) | Numerator / Denominator | Method & Data Source | Key Limitation |
| :--- | :---: | :---: | :--- | :--- |
| **Exported 5-Slot Cascade** (`68.0%`) | `N=50` (`P01–P50`) | **`170 / 250`** risk slots (**`170 / 236 = 72.0%`** non-padded) | `CAUSAL_REGEX` (`steps >= 2`) run on as-exported JSONs in `full/`. | `50/50` files suffer `run_benchmark_50.py` lines 329 & 422 looking up `"trajectories"` instead of `"failure_trajectories"`, falling back to template questions (Triad Sep `5.6/100`). |
| **Reconstructed 5-Slot Trace Cascade** (`91.4%`) | `N=35` (`P16–P50`) | **`160 / 175`** risk slots (**`160 / 166 = 96.4%`** non-padded) | Deterministic `len(steps) >= 2` over reconstructed 5-slot export from `traces/prism/` (`audited_report.failure_trajectories`). Reconstructed `CAUSAL_REGEX` = **`161/175 = 92.0%`**; Triad Sep = **`56.61/100`**. | Covers `P16–P50` (`N=35`) only; `P01–P15` (`N=15`) were executed prior to full trace capture and lack saved `pipeline_trace` objects. |
| **All Intact Trace Trajectories** (`94.2%`) | `N=35` (`P16–P50`) | **`178 / 189`** raw trajectories (mean `1.99` steps) | Deterministic `len(steps) >= 2` across all `failure_trajectories` generated before top-5 truncation/padding. | Counts all emitted tree trajectories (`5.4/prod`) rather than the 5-slot benchmark cap. |

---

## 4. Statistical Inference, Confidence Intervals & Multiple-Comparison Correction

1. **Cryptographic Integrity:** [`verify_manifests()`](file:///Volumes/Projects/PRISM/evaluation_package/scripts/build_evaluation_package.py) verifies **248 / 248** SHA-256 hashes in [`validation_report.json`](file:///Volumes/Projects/PRISM/benchmarks/results/benchmark_50_blind/full/consolidated/validation_report.json) and **50 / 50** SHA-256 hashes in [`prism_research_updated_sha256.json`](file:///Volumes/Projects/PRISM/benchmarks/results/benchmark_50_blind/full/consolidated/prism_research_updated_sha256.json).
2. **Padding Ablation Direction Verified:** Enabling research (`PRISM-No-Help` -> `PRISM`) reduces runner-inserted `Residual Risk` padding slots from **`32 / 250` (`12.8%`) to `14 / 250` (`5.6%`)**, an absolute reduction of **18 slots (`-0.360/prod`)** and relative reduction of **`56.25%` (`56.3%`)**. Across detail levels: Sparse **`11/50 -> 3/50`**, Medium **`10/100 -> 2/100`**, Detailed **`11/100 -> 9/100`**.
3. **Hypothesis Tests & Multiple-Comparison Adjustment Status:**
   - All paired contrasts report two-sided **Wilcoxon signed-rank** statistics (`W`, normal approximation with tie correction) and **5,000-resample paired bootstrap 95% CIs (`seed=42`)**.
   - **Multiple-comparison correction WAS applied** using both **Holm-Bonferroni step-down (`p_holm`)** family-wise error control and **Benjamini-Hochberg (`q_bh`)** false discovery rate across:
     - **Family A (`m = 16` focal `N=50` contrasts in Table 3):** All **13** individually significant contrasts remain significant after Holm-Bonferroni (`p_holm_16 <= 4.22e-02`, including `PRISM-No-Help -> PRISM` padding reduction at **`p_raw = 6.83e-04`, `p_holm_16 = 4.78e-03`** and `PRISM vs Llama 3.3 / Gemini / Sonnet` cascading lift at **`p_holm_16 <= 2.84e-06`**). Three contrasts remain non-significant (`PRISM vs PRISM-No-Help` overall 50-prod cascading `p_holm = 3.94e-01` and brief terms `p_holm = 3.94e-01`; `PRISM vs Gemini` falsifiability `p_holm = 6.83e-01`).
     - **Family B (`m = 8` trace-reconstructed `N=35` contrasts):** All 4 cascading lifts (`+0.657` to `+0.817`, **`p_holm_8 <= 3.77e-06`**) and native category lifts over Llama 3.3 (`+1.829`, **`p_holm_8 = 3.77e-06`**) and GPT-OSS (`+0.800`, **`p_holm_8 = 3.06e-03`**) survive correction; native category differences vs. Gemini (`p_holm_8 = 1.55e-01`) and Sonnet (`p_holm_8 = 1.55e-01`) are non-significant.
4. **Protocol & Cost Normalization Disclosures:** Sonnet single-product execution (`P01–P15`, `50.9s`, `$0.0904/prod`, `14/15` valid after `b50_09` mismatch `b50_tire_camera`) vs. manual 5-product batching (`P16–P50`, `telemetry null`, P30 extra `trigger_detail`) is preserved unmodified; matched `N=14` sensitivity confirms all conclusions. PRISM token cost (`~$0.0179/prod` upper-bound public `llama-3.3-70b-instruct` rate at `0.59/0.79` per 1M tokens across `13,516.5` est. prompt + `12,557.1` reserved completion tokens over `mean 8.37` calls on `P16–P50`) reflects internal NaviGator usage (`$0` direct billing).

---

## 5. Reproduction Commands

```bash
.venv/bin/python evaluation_package/scripts/build_evaluation_package.py
.venv/bin/python evaluation_package/scripts/generate_figures.py
.venv/bin/pytest -q
```
