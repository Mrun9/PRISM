# Final PRISM evaluation: 50 products × 6 cohorts

This is the completed **300-record, 1,500-risk-slot** comparison. Opus is excluded. The older `comparison_report.md` and `comparison_metrics.json` describe an incomplete 265-record stage and are superseded by these `final_50_*` files.

## Exported five-slot results (N=50 per cohort)

| Cohort | Schema required/strict | Padding | Cascade | Mean/mode steps | Brief terms/risk | Falsifiability /100 | Cats /6 | Triad sep /100 | Mean runtime s (N) | Est. cost/product (N) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Gemini 3.8 Flash (High) | 50/50; 50/50 | 0/250 | 27.6% | 1.31/1 | 3.92 | 53.6 | 3.72 | 90.8 | 54.9 (50) | $0.003099 (50) |
| Claude Sonnet 4.6 | 49/50; 48/50 | 0/250 | 10.4% | 1.11/1 | 6.14 | 60.8 | 3.92 | 85.4 | 50.9 (15) | $0.090393 (15) |
| GPT-OSS 120B | 50/50; 50/50 | 0/250 | 20.8% | 1.22/1 | 2.56 | 52.2 | 3.26 | 93.9 | 6.1 (50) | $0.002349 (50) |
| Llama 3.3 70B | 50/50; 50/50 | 0/250 | 24.8% | 1.25/1 | 2.58 | 38.9 | 2.34 | 90.1 | 24.8 (50) | $0.000718 (50) |
| PRISM-No-Help | 50/50; 50/50 | 32/250 | 63.2% | 1.85/2 | 4.93 | 53.9 | 2.18 | 12.8 | 76.0 (50) | unavailable |
| Research-enabled PRISM | 50/50; 50/50 | 14/250 | 68.0% | 1.90/2 | 5.14 | 54.6 | 2.30 | 5.6 | 100.8 (50) | unavailable |

The machine-readable JSON includes every evaluated field: causal-step distributions, mechanism length, verb-and-metric ratio, entropy, unmatched taxonomy rate, median latency, token usage, non-padded sensitivity, detail/domain subsets, and paired tests.

## Evidence and runtime

The separate native PRISM trace study uses **265 trajectories across 50 products** (251 multi-step; 94.7%). It has 133/536 cited steps (24.8%), 81 fetched web pages, 186 pool leads, 298 selected and 523 rejected passages, 55 fetch errors, and 17 products with no fetched web page. Claim verdicts: {'Unknown': 499, 'Supported': 51}; mean audited grounding rate 1.8%. Pipeline status: {'complete': 9, 'partial': 41}.

**Trace provenance:** P01–P15 are independent PRISM run-2 research traces; P16–P50 are saved run-1 traces. The 50-product six-cohort table above uses the original run-1 exported results. These response units and run samples differ.

## Scoring and limitations

Required/strict schema and padding are deterministic checks. Cascade steps are regex counts capped at four; brief specificity is lexical overlap; falsifiability uses verb, metric, and length patterns; categories use six keyword groups; triad separation uses text overlap. Paired comparisons use Wilcoxon signed-rank, 5,000-resample paired bootstrap confidence intervals, and Holm/BH corrections as recorded in the linked machine-readable summary.

- Five-slot text metrics are deterministic regex/keyword heuristics, not expert judgments of causal correctness.
- All 50 PRISM exports have a trajectory key lookup bug; the exported cascade and triad metrics are damaged. Native trace metrics use different response units and must not be merged with exported five-slot comparisons.
- Original PRISM products 01-15 have no saved run-1 pipeline traces. The native 50-product study substitutes independent run-2 traces for those products.
- Sonnet products 16-50 were manually batched, with latency, cost, and thinking settings unavailable. Product 09 has a response ID mismatch; product 30 has an extra field.
- PRISM and PRISM-No-Help cost is unavailable. Other costs are estimates, not verified charges.
- The blind 50-product set has no answer key; no blind external LLM or human domain-expert judging was performed.
- Only one run-1 generation sample per product and cohort was collected; no repeated-sampling variance is available.

## Source and reproduction

`evaluation_package/data/verified_evaluation_summary.json` is the offline scoring output from `evaluation_package/scripts/build_evaluation_package.py`. `evaluation_package/data/prism_native_trace_50.json` is the separate trace audit from `evaluation_package/scripts/analyze_prism_traces_50.py`. This consolidation script validates 300 local records and all 50 native trace hashes without invoking a model, web search, or benchmark.
