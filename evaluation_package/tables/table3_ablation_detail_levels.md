# Table 3: Controlled Backbone & Retrieval Ablation Across Specification Detail Levels (Llama 3.3 70B Backbone, N=50)

| Brief Detail | System | Padding Slots | Cascading % | Mean Steps | Brief Terms/Risk | Heuristic Cats (/6) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| Sparse (N=10) | Llama 3.3 70B (Zero-Shot) | 0/50 | 24.0% | 1.24 | 1.32 | 2.60 |
| Sparse (N=10) | PRISM-No-Help (Ablation) | 11/50 | 50.0% | 1.62 | 3.08 | 1.90 |
| Sparse (N=10) | PRISM (Research-Enabled) | 3/50 | 66.0% | 1.74 | 3.76 | 2.30 |
| Medium (N=20) | Llama 3.3 70B (Zero-Shot) | 0/100 | 16.0% | 1.16 | 2.29 | 2.35 |
| Medium (N=20) | PRISM-No-Help (Ablation) | 10/100 | 70.0% | 1.93 | 5.06 | 2.35 |
| Medium (N=20) | PRISM (Research-Enabled) | 2/100 | 67.0% | 1.92 | 5.38 | 2.45 |
| Detailed (N=20) | Llama 3.3 70B (Zero-Shot) | 0/100 | 34.0% | 1.34 | 3.50 | 2.20 |
| Detailed (N=20) | PRISM-No-Help (Ablation) | 11/100 | 63.0% | 1.88 | 5.72 | 2.15 |
| Detailed (N=20) | PRISM (Research-Enabled) | 9/100 | 70.0% | 1.97 | 5.59 | 2.15 |

## Paired Statistical Tests (N=50 Products, Wilcoxon Signed-Rank + 5,000-Resample 95% Bootstrap CI + Holm-Bonferroni & BH-FDR)

| Comparison | Metric | Mean Delta | 95% Bootstrap CI | Wilcoxon W | Raw p-value | Holm p (16 tests) | BH q (16 tests) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| PRISM vs Llama 3.3 Zero-Shot | Cascading Rate | +0.432 | [+0.324, +0.540] | 95.0 | 2.37e-07 | 2.84e-06 | 7.58e-07 |
| PRISM vs Llama 3.3 Zero-Shot | Brief Terms/Risk | +2.560 | [+2.164, +2.944] | 12.0 | 1.55e-09 | 2.17e-08 | 8.28e-09 |
| PRISM vs Llama 3.3 Zero-Shot | Padding Slots/Prod | +0.280 | [+0.160, +0.400] | 0 | 1.83e-04 | 1.83e-03 | 3.25e-04 |
| PRISM vs Llama 3.3 Zero-Shot | Falsifiability (/100) | +15.740 | [+12.840, +18.940] | 0 | 5.13e-10 | 8.21e-09 | 5.32e-09 |
| PRISM vs PRISM-No-Help (Ablation) | Cascading Rate | +0.048 | [-0.024, +0.124] | 236.0 | 1.93e-01 | 3.94e-01 | 2.06e-01 |
| PRISM vs PRISM-No-Help (Ablation) | Brief Terms/Risk | +0.212 | [-0.096, +0.508] | 402.5 | 1.31e-01 | 3.94e-01 | 1.50e-01 |
| PRISM vs PRISM-No-Help (Ablation) | Padding Slots/Prod | -0.360 | [-0.540, -0.180] | 31.5 | 6.83e-04 | 4.78e-03 | 9.93e-04 |
| PRISM vs PRISM-No-Help (Ablation) | Falsifiability (/100) | +0.720 | [+0.360, +1.080] | 31.5 | 6.83e-04 | 4.78e-03 | 9.93e-04 |
| PRISM vs Claude Sonnet 4.6 | Cascading Rate | +0.576 | [+0.504, +0.648] | 0 | 6.65e-10 | 9.97e-09 | 5.32e-09 |
| PRISM vs Claude Sonnet 4.6 | Brief Terms/Risk | -0.996 | [-1.636, -0.388] | 355.5 | 1.06e-02 | 4.22e-02 | 1.30e-02 |
| PRISM vs Claude Sonnet 4.6 | Padding Slots/Prod | +0.280 | [+0.160, +0.400] | 0 | 1.83e-04 | 1.83e-03 | 3.25e-04 |
| PRISM vs Claude Sonnet 4.6 | Falsifiability (/100) | -6.140 | [-10.200, -2.140] | 133.0 | 4.76e-03 | 2.38e-02 | 6.35e-03 |
| PRISM vs Gemini 3.8 Flash | Cascading Rate | +0.404 | [+0.312, +0.496] | 31.0 | 3.67e-08 | 4.77e-07 | 1.47e-07 |
| PRISM vs Gemini 3.8 Flash | Brief Terms/Risk | +1.220 | [+0.736, +1.680] | 171.5 | 3.24e-05 | 3.56e-04 | 8.64e-05 |
| PRISM vs Gemini 3.8 Flash | Padding Slots/Prod | +0.280 | [+0.160, +0.400] | 0 | 1.83e-04 | 1.83e-03 | 3.25e-04 |
| PRISM vs Gemini 3.8 Flash | Falsifiability (/100) | +1.060 | [-2.760, +4.680] | 342.5 | 6.83e-01 | 6.83e-01 | 6.83e-01 |

> **Padding Ablation Verification:** Enabling research (`PRISM-No-Help` -> `PRISM`) reduces runner-inserted `Residual Risk` padding slots from **`32/250` (`12.8%`) to `14/250` (`5.6%`)** (`-18` slots, **`-56.25%` / `-56.3%` rounded**, `p_raw = 6.83e-04`, `p_holm = 4.78e-03`, `q_bh = 9.93e-04`). Multiple-comparison correction was applied across the 16 focal confirmatory/ablative tests above (`m=16`).
