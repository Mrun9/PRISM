# Empirical Benchmark Evaluation Summary (105 runs)

## Real-World Physical Metrics (No Synthetic 1-100 Scores)

| Rank | System | Evaluated Products | Total Risks Generated | Max Risks / Product | Mode Causal Depth (steps) | Cascading Ratio (% multi-step) | Mode Categories Covered (/6) | Brief Entity Grounding (terms/risk) | Avg Latency (s) | Cost / Product | Total Cost |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **PRISM** | 15 | 75 | 5 | **2 steps** | **68.0%** | 2 / 6 | 5.1 terms | 146.7s | $0.0000 | $0.0000 |
| **2** | **PRISM-no_help** | 15 | 75 | 5 | **1 step** | **58.7%** | 2 / 6 | 4.9 terms | 77.1s | $0.0000 | $0.0000 |
| **3** | **Gemini 3.8 Flash (High)** | 15 | 75 | 5 | **1 step** | **32.0%** | 3 / 6 | 3.7 terms | 56.2s | $0.0032 | $0.0486 |
| **4** | **llama-3.3-70b-instruct** | 15 | 75 | 5 | **1 step** | **24.0%** | 2 / 6 | 2.5 terms | 25.5s | $0.0007 | $0.0109 |
| **5** | **GPT-OSS 120B** | 15 | 75 | 5 | **1 step** | **13.3%** | 4 / 6 | 2.9 terms | 5.4s | $0.0023 | $0.0345 |
| **6** | **Claude Sonnet 4.6 (Thinking)** | 15 | 75 | 5 | **1 step** | **12.0%** | 4 / 6 | 5.3 terms | 50.9s | $0.0904 | $1.3559 |
| **7** | **Claude Opus 4.6 (Thinking)** | 15 | 75 | 5 | **1 step** | **8.0%** | 4 / 6 | 5.8 terms | 52.2s | $0.4715 | $7.0720 |
