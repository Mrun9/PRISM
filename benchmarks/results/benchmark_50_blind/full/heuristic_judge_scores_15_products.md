# Deterministic Evaluation Summary (105 runs)

## 1. Actual Real-World Numbers (Physical Metrics)

| Rank | System | Evaluated Runs | Mean Causal Steps | Cascading Ratio (% multi-step) | Categories Covered (/6) | Quant Metric Tests (%) | Fluff Cliché Rate (%) | Avg Latency (s) | Avg Cost ($) |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **Claude Opus 4.6 (Thinking)** | 15 | 1.09 | 8.0% | 4.40 / 6 | 54.7% | 0.0% | 52.2s | $0.4715 |
| **2** | **Claude Sonnet 4.6 (Thinking)** | 15 | 1.13 | 12.0% | 4.53 / 6 | 42.7% | 0.0% | 50.9s | $0.0904 |
| **3** | **Gemini 3.8 Flash (High)** | 15 | 1.39 | 32.0% | 3.33 / 6 | 25.3% | 0.0% | 56.2s | $0.0032 |
| **4** | **GPT-OSS 120B** | 15 | 1.13 | 13.3% | 3.07 / 6 | 20.0% | 0.0% | 5.4s | $0.0023 |
| **5** | **PRISM** | 15 | 1.92 | 68.0% | 2.27 / 6 | 0.0% | 0.0% | 146.7s | $0.0000 |
| **6** | **PRISM-no_help** | 15 | 1.85 | 58.7% | 2.07 / 6 | 0.0% | 0.0% | 77.0s | $0.0000 |
| **7** | **llama-3.3-70b-instruct** | 15 | 1.24 | 24.0% | 2.40 / 6 | 1.3% | 0.0% | 25.4s | $0.0007 |

## 2. Heuristic Composite Leaderboard (0-100 Standardized)

| Rank | System | Evaluated Runs | **Composite Score (0-100)** | Causal Depth | Test Falsifiability | Taxonomy Diversity | Specificity | Cascading Ratio |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **Claude Opus 4.6 (Thinking)** | 15 | **70.8** | 47.8 | 71.8 | 74.1 | 93.2 | 8.0% |
| **2** | **Claude Sonnet 4.6 (Thinking)** | 15 | **70.2** | 47.9 | 67.0 | 75.1 | 95.4 | 12.0% |
| **3** | **Gemini 3.8 Flash (High)** | 15 | **62.0** | 39.9 | 59.8 | 57.1 | 87.2 | 32.0% |
| **4** | **GPT-OSS 120B** | 15 | **55.1** | 31.0 | 54.1 | 51.9 | 76.2 | 13.3% |
| **5** | **PRISM** | 15 | **54.6** | 55.4 | 54.3 | 35.1 | 92.2 | 68.0% |
| **6** | **PRISM-no_help** | 15 | **52.8** | 53.5 | 53.5 | 33.0 | 84.7 | 58.7% |
| **7** | **llama-3.3-70b-instruct** | 15 | **47.3** | 25.6 | 39.2 | 37.7 | 75.8 | 24.0% |
