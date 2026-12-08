# PRISM consolidated comparison

265 product-system evaluations; 1325 risks. Opus excluded.

Sonnet: 50 unique envelope product IDs and 250 risks. All 35 added responses pass the required schema. Original product 9 has response product_id b50_tire_camera rather than b50_09_tire_camera; preserved without correction. Thus only 49 expected IDs occur inside Sonnet responses. Product 30 risk 3 retains extra trigger_detail. Unknown manual telemetry remains null.

Across all systems: 264/265 pass required schema and 263/265 pass strict schema. No duplicate product-system records. Primary original single-product comparison excludes product 9 for every system (14 strictly matched products); a separate 15-product sensitivity uses original envelope attribution and flags the malformed response.

Research-enabled PRISM is missing products 16–50. Matched comparisons are ready; the complete 300-evaluation / 1,500-risk target is not complete.

## original_single_product_strict_matched

Matched products: 14. Protocols must be reported separately.

| System | N | Mean causal steps | Cascade % | Categories /6 | Grounding terms/risk | Required / strict format | Falsifiability /100 | Latency s (N) | Estimated cost/product (N) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gemini | 14 | 1.37 | 30.0 | 3.36 | 3.59 | 14 / 14 | 60.14 | 56.29 (14) | $0.003248 (14) |
| gpt-oss | 14 | 1.13 | 12.9 | 3.07 | 2.83 | 14 / 14 | 53.43 | 5.50 (14) | $0.002304 (14) |
| llama-3.3-70b-instruct | 14 | 1.24 | 24.3 | 2.43 | 2.53 | 14 / 14 | 39.43 | 25.50 (14) | $0.000721 (14) |
| prism-no-help | 14 | 1.83 | 57.1 | 2.07 | 4.76 | 14 / 14 | 53.43 | 77.27 (14) | N/A |
| prism | 14 | 1.93 | 68.6 | 2.29 | 4.97 | 14 / 14 | 54.43 | 150.62 (14) | N/A |
| sonnet | 14 | 1.11 | 10.0 | 4.57 | 5.24 | 14 / 14 | 67.86 | 50.86 (14) | $0.090452 (14) |
## original_15_envelope_attribution_sensitivity

Matched products: 15. Protocols must be reported separately.

| System | N | Mean causal steps | Cascade % | Categories /6 | Grounding terms/risk | Required / strict format | Falsifiability /100 | Latency s (N) | Estimated cost/product (N) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gemini | 15 | 1.39 | 32.0 | 3.33 | 3.68 | 15 / 15 | 59.80 | 56.18 (15) | $0.003237 (15) |
| gpt-oss | 15 | 1.13 | 13.3 | 3.07 | 2.87 | 15 / 15 | 54.13 | 5.42 (15) | $0.002301 (15) |
| llama-3.3-70b-instruct | 15 | 1.24 | 24.0 | 2.40 | 2.55 | 15 / 15 | 39.20 | 25.45 (15) | $0.000724 (15) |
| prism-no-help | 15 | 1.85 | 58.7 | 2.07 | 4.89 | 15 / 15 | 53.53 | 77.05 (15) | N/A |
| prism | 15 | 1.92 | 68.0 | 2.27 | 5.07 | 15 / 15 | 54.33 | 146.73 (15) | N/A |
| sonnet | 15 | 1.13 | 12.0 | 4.53 | 5.29 | 14 / 14 | 67.00 | 50.93 (15) | $0.090393 (15) |
## extended_35_batched_sonnet

Matched products: 35. Protocols must be reported separately.

| System | N | Mean causal steps | Cascade % | Categories /6 | Grounding terms/risk | Required / strict format | Falsifiability /100 | Latency s (N) | Estimated cost/product (N) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| gemini | 35 | 1.28 | 25.7 | 3.89 | 4.02 | 35 / 35 | 50.89 | 54.32 (35) | $0.003040 (35) |
| gpt-oss | 35 | 1.25 | 24.0 | 3.34 | 2.42 | 35 / 35 | 51.34 | 6.38 (35) | $0.002369 (35) |
| llama-3.3-70b-instruct | 35 | 1.25 | 25.1 | 2.31 | 2.59 | 35 / 35 | 38.74 | 24.48 (35) | $0.000715 (35) |
| prism-no-help | 35 | 1.85 | 65.1 | 2.23 | 4.94 | 35 / 35 | 54.06 | 75.50 (35) | N/A |
| sonnet | 35 | 1.10 | 9.7 | 3.66 | 6.50 | 35 / 34 | 58.09 | N/A | N/A |

## Interpretation and provenance

These are deterministic text heuristics, not validated measures of real causal quality. Causal steps count regex markers (capped at four); arrows may match overlapping patterns. Taxonomy uses six keyword sets, defaulting unmatched risks to hardware. Grounding counts brief token overlap; falsifiability checks empirical verbs, metric patterns, and length. Required validity uses the runner plus explicit types and nonempty strings; strict validity additionally rejects extra fields.

The stock judge CLI includes Opus and turns null telemetry into zero. This consolidation calls its scoring functions directly, excludes Opus, calls its otherwise-unused falsifiability function, and preserves null telemetry. The original judge and score files are unchanged.

Original costs are token-rate estimates rather than verified charges. PRISM and PRISM-No-Help contain zero cost derived from all-zero token usage: preserved in source records but treated as unavailable in comparisons. They do not establish actual model or research/tool costs. Manual model identity is user attributed; exact thinking settings, original prompt and context independence are unverified. Batch source snapshots preserve complete Library text reads, not byte-identical original uploads; direct downloads failed DNS. Only Markdown/HTML artifacts and surrounding prose were removed. Generated risk text was not rewritten.

Runner-created padding risks detected: 37 (included and flagged in scored records).

## Resume research-enabled PRISM

From the repository root:

```sh
.venv/bin/python benchmarks/run_benchmark_50.py --models prism --count 50 --output-dir benchmarks/results/benchmark_50_blind/full --run-number 1 --workers 1
```

Default skip-existing behavior returns successful run-1 files without rewriting them. The 15 existing PRISM records are successful, so this executes only products 16–50. Do not add --no-skip-existing. The runner refreshes benchmark_summary.json/.md, which include all original systems, including Opus; use the consolidated comparison for the Opus-free evaluation. Archive those summaries before running if their exact bytes must remain unchanged.

For a resume that also preserves original summary files, use .venv/bin/python benchmarks/resume_research_16_50.py instead. It calls the existing runner per product, skips successful records, refuses to replace any existing unsuccessful file, and does not write summaries.

After resuming, rerun this consolidation to update matched comparisons. API-backed research runs were not launched as part of this consolidation.
