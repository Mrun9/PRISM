# Table 2: Comparative Evaluation Across 50 Blind Product Briefs (300 Runs, 1,500 Risk Slots)

| System | N | Req/Strict Valid | Padding Slots | Cascading (5-Slot) | Cascading (Non-Pad) | Mean Steps (Mode) | Brief Terms/Risk | Falsifiability (/100) | Heuristic Cats (/6) | Triad Sep (/100) | Mean Latency (s) | Est. Cost/Prod |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| PRISM (Research-Enabled) | 50 | 50/50 | 14/250 | 68.0% | 72.0% | 1.90 (mode 2) | 5.14 | 54.6 | 2.30 | 5.6 | 100.8 (n=50) | N/A* |
| PRISM-No-Help (Ablation) | 50 | 50/50 | 32/250 | 63.2% | 72.5% | 1.85 (mode 2) | 4.93 | 53.9 | 2.18 | 12.8 | 76.0 (n=50) | N/A* |
| Llama 3.3 70B (Zero-Shot) | 50 | 50/50 | 0/250 | 24.8% | 24.8% | 1.25 (mode 1) | 2.58 | 38.9 | 2.34 | 90.1 | 24.8 (n=50) | $0.0007 (n=50) |
| Gemini 3.8 Flash (High) | 50 | 50/50 | 0/250 | 27.6% | 27.6% | 1.31 (mode 1) | 3.92 | 53.6 | 3.72 | 90.8 | 54.9 (n=50) | $0.0031 (n=50) |
| GPT-OSS 120B | 50 | 50/50 | 0/250 | 20.8% | 20.8% | 1.22 (mode 1) | 2.56 | 52.2 | 3.26 | 93.9 | 6.1 (n=50) | $0.0023 (n=50) |
| Claude Sonnet 4.6 | 50 | 49/48 | 0/250 | 10.4% | 10.4% | 1.11 (mode 1) | 6.14 | 60.8 | 3.92 | 85.4 | 50.9 (n=15) | $0.0904 (n=15) |

> **Notes:** `PRISM` (`prism-research-enabled`) and `PRISM-No-Help` (`prism-input-only`) share the `llama-3.3-70b-instruct` backbone with the zero-shot Llama 3.3 baseline. Claude Opus 4.6 (`claude-opus-4-6-thinking`) ran only on `P01–P15` (`N=15`) and is excluded from all six-system (`N=50`) comparisons. **Metric distinction (`68.0%` vs `91.4%`):** All 50 exported PRISM/PRISM-No-Help JSONs suffered a key-lookup export bug (`trajectories` vs `failure_trajectories`), yielding regex-based `68.0%` (`170/250`, or `72.0%` = `170/236` non-padded) across `N=50`. On intact `P16–P50` traces (`N=35`; `P01–P15` lack saved traces), deterministic reconstruction yields **`91.4%`** (`160/175` 5-slot; **`96.4%`** = `160/166` non-padded), Triad Sep **`56.6/100`**, and **`4.14/6`** native `AssumptionCategory` coverage. Adding research cuts runner padding by **56.3%** (`32/250` -> `14/250`). Sonnet ran single-product via `agy` on `P01–P15` (`$0.0904/prod`, `50.9s`) and via `manual_five_product_batch` on `P16–P50` (telemetry null).
