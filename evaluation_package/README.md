# PRISM Evaluation Package (`CGN 6905 – Agentic AI for Civil Engineers`)

Self-contained, verified, reproducible evidence package supporting the 4-page final project report on **PRISM (Product Risk Identification and Simulation for Markets)**. All quantitative claims, hypothesis tests, tables, and publication-grade vector figures are deterministically computed from immutable repository artifacts.

---

## Quick Reproduction

From `/Volumes/Projects/PRISM` (or from inside the unpacked self-contained ZIP package root):

```bash
.venv/bin/python evaluation_package/scripts/build_evaluation_package.py
.venv/bin/python evaluation_package/scripts/generate_figures.py
.venv/bin/pytest -q
```

---

## Key Evaluation Clarifications

1. **Padding Reduction Direction Verified:** Enabling external research (`PRISM-No-Help -> PRISM`) reduces runner-inserted `Residual Risk` padding slots from **`32/250` (`12.8%`) to `14/250` (`5.6%`)** — an `-18` slot reduction (**`-56.25%` / `-56.3%`**, `p_raw = 6.83e-04`, Holm-adjusted `p_holm_16 = 4.78e-03`).
2. **`68.0%` (`N=50` Export) vs. `91.4%` (`N=35` Reconstructed Trace):**
   - `68.0%` (`170/250` slots; `72.0%` = `170/236` non-padded) measures regex `CAUSAL_REGEX` (`steps >= 2`) over all 50 exported benchmark JSONs (affected by the `"trajectories"` vs. `"failure_trajectories"` key bug in `run_benchmark_50.py`).
   - `91.4%` (`160/175` slots; `96.4%` = `160/166` non-padded; `94.2%` = `178/189` raw trace trajectories) measures deterministic `len(steps) >= 2` over reconstructed bug-fixed 5-slot outputs from intact `P16–P50` traces (`N=35`; `P01–P15` lack saved traces).
3. **Claude Opus Exclusion:** Claude Opus 4.6 (`claude-opus-4-6-thinking`, `N=15` partial P01–P15 legacy run) is **excluded from all six-system comparisons (`300` runs = `50` × `6`), tables, figures, and cost/latency rankings**.
4. **Metric Classification & Multiple Comparisons:** [`METHODOLOGY.md`](file:///Volumes/Projects/PRISM/evaluation_package/METHODOLOGY.md) classifies deterministic vs. heuristic/regex vs. internal LLM-audited vs. qualitative human-inspected metrics, explicitly enumerates unperformed semantic evaluations (no answer-key Recall@5 on blind briefs, no blinded external LLM-judge/PE grading, no `3×` repeats), and reports exact Holm-Bonferroni (`p_holm`) and Benjamini-Hochberg (`q_bh`) corrections.

---

## Package Directory Structure

- **Master Narrative & Audit Documents**
  - [`EVIDENCE_SYNTHESIS.md`](file:///Volumes/Projects/PRISM/evaluation_package/EVIDENCE_SYNTHESIS.md) — Maps all 11 required evidence points and a 4-page layout budget to verified metrics, tables, figures, and citations.
  - [`METHODOLOGY.md`](file:///Volumes/Projects/PRISM/evaluation_package/METHODOLOGY.md) — Study 1–3 design, exact logged model registry, metric epistemology table, unperformed semantic checks, `68.0%` vs. `91.4%` comparison, Wilcoxon/bootstrap + Holm-Bonferroni/BH-FDR stats, and SHA-256 verification.
  - [`TRUSTWORTHINESS_SAFETY_AUDIT.md`](file:///Volumes/Projects/PRISM/evaluation_package/TRUSTWORTHINESS_SAFETY_AUDIT.md) — NIST AI RMF 1.0 audit (`Govern, Map, Measure, Manage`) and 6 verified defects/mitigations.
  - [`QUALITATIVE_CASE_STUDIES.md`](file:///Volumes/Projects/PRISM/evaluation_package/QUALITATIVE_CASE_STUDIES.md) — Verbatim cross-system infrastructure comparisons, Disaster Evacuation live trace, and held-out recall cases.
  - [`references.bib`](file:///Volumes/Projects/PRISM/evaluation_package/references.bib) — Verified BibTeX bibliography (13 entries).
- **Verified Summary & Scripts**
  - [`scripts/build_evaluation_package.py`](file:///Volumes/Projects/PRISM/evaluation_package/scripts/build_evaluation_package.py) — SHA-256 verifier, Holm/BH + bootstrap calculator, trace reconstructor, CSV/MD/LaTeX exporter.
  - [`scripts/generate_figures.py`](file:///Volumes/Projects/PRISM/evaluation_package/scripts/generate_figures.py) — Headless Chrome vector PDF / 2x PNG / SVG renderer.
  - [`data/verified_evaluation_summary.json`](file:///Volumes/Projects/PRISM/evaluation_package/data/verified_evaluation_summary.json) — Machine-readable summary (`300` primary 6-cohort runs, `35` intact traces, `16`-product civil subset, secondary runs, Opus excluded).
- **Publication Tables (`.csv`, `.md`, and `.tex` `booktabs` fragments in `tables/`)**
  - Table 1: [`table1_architecture_inventory.md`](file:///Volumes/Projects/PRISM/evaluation_package/tables/table1_architecture_inventory.md) / [`.tex`](file:///Volumes/Projects/PRISM/evaluation_package/tables/table1_architecture_inventory.tex)
  - Table 2: [`table2_cohort_comparison_n50.md`](file:///Volumes/Projects/PRISM/evaluation_package/tables/table2_cohort_comparison_n50.md) / [`.tex`](file:///Volumes/Projects/PRISM/evaluation_package/tables/table2_cohort_comparison_n50.tex)
  - Table 3 & 3b: [`table3_ablation_detail_levels.md`](file:///Volumes/Projects/PRISM/evaluation_package/tables/table3_ablation_detail_levels.md) / [`.tex`](file:///Volumes/Projects/PRISM/evaluation_package/tables/table3_ablation_detail_levels.tex) / [`table3b_paired_stats_n50.tex`](file:///Volumes/Projects/PRISM/evaluation_package/tables/table3b_paired_stats_n50.tex)
  - Table 4: [`table4_civil_infra_subset_n16.md`](file:///Volumes/Projects/PRISM/evaluation_package/tables/table4_civil_infra_subset_n16.md) / [`.tex`](file:///Volumes/Projects/PRISM/evaluation_package/tables/table4_civil_infra_subset_n16.tex)
  - Table 5: [`table5_trace_telemetry_and_audit.md`](file:///Volumes/Projects/PRISM/evaluation_package/tables/table5_trace_telemetry_and_audit.md) / [`.tex`](file:///Volumes/Projects/PRISM/evaluation_package/tables/table5_trace_telemetry_and_audit.tex)
- **Publication Figures (`.svg`, 2x `.png`, and vector `.pdf` in `figures/`)**
  - [`fig1_system_architecture.pdf`](file:///Volumes/Projects/PRISM/evaluation_package/figures/fig1_system_architecture.pdf)
  - [`fig2_model_comparison_tradeoff.pdf`](file:///Volumes/Projects/PRISM/evaluation_package/figures/fig2_model_comparison_tradeoff.pdf)
  - [`fig3_ablation_and_retrieval_funnel.pdf`](file:///Volumes/Projects/PRISM/evaluation_package/figures/fig3_ablation_and_retrieval_funnel.pdf)
  - [`fig4_civil_case_study_and_trust.pdf`](file:///Volumes/Projects/PRISM/evaluation_package/figures/fig4_civil_case_study_and_trust.pdf)
- **Self-Contained Benchmark Inputs, 300 Raw Responses, Traces & Consolidated Scores (`PRISM_final_report_package.zip`)**
  - The archive [`/Volumes/Projects/PRISM/PRISM_final_report_package.zip`](file:///Volumes/Projects/PRISM/PRISM_final_report_package.zip) additionally bundles original benchmark inputs (`benchmark_inputs_50.json`, `benchmark_cases.json`, protocol READMEs), all **300** original `N=50 × 6` response JSONs (`Opus` excluded), all **35** intact `P16–P50` PRISM execution traces, consolidated score reports/receipts, Study 2 & Study 3 scorecards/workspace JSONs, and evaluation scripts (`benchmarks/*.py`, `metrics.py`, `heuristic_judge.py`) with a ZIP SHA-256 verification manifest (`MANIFEST.sha256`).
