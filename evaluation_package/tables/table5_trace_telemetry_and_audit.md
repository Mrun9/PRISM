# Table 5: Intact Execution Trace Telemetry & Bug-Corrected Reconstruction (P16–P50, N=35)

| Metric / Stage | Observed Value | Provenance / Audit Interpretation |
| :--- | :---: | :--- |
| Intact Trace Completion | 35/35 (100%) | 7 `complete`, 28 `partial` (gracefully recovered from retrieval blocks) |
| Assumptions / Trajectories | 152 (4.34/prod) / 189 (5.4/prod) | Native `AssumptionCategory` coverage: **4.14/6** ($H_{norm}=0.8764$) |
| True Multi-Step Cascade (All Trajs, n=189) | **94.2%** (mean 1.99 steps) | Step dist: {'1': 11, '2': 169, '3': 9} |
| Reconstructed 5-Slot Export (n=175, 9 pad) | **91.4%** (true) / **92.0%** (regex) | Fixes `trajectories`->`failure_trajectories`; Triad Sep rises **5.6 -> 56.61/100** |
| Dual Retrieval Yield | 136 pool leads + 58 web pages | 11/35 zero web pages; 37 fetch errors (`23 ValueError`, `14 HTTPStatusError`) |
| PassageSelector Filtering | 210 selected / 369 rejected (36.3% pass) | {'Analogous': 154, 'Direct': 53, 'Background': 3} |
| Step-Level Citation Rate | 79/376 (21.0%) | `supporting_passage_ids` attached to FailureStep nodes |
| Batched Claim Verification | 386 targets: {'Unknown': 356, 'Supported': 30} | Verbatim `supporting_quote` enforcement rejects unquoted LLM claims |
| Audited Grounding Rate | 2.0% (4/35 nonzero) | Kept low by 0/21,720 verified catalog & `NEUTRAL` web directionality policy |
| PersonaSimulator Early Truncation | 51/178 (28.6%) | Sensitivity saturation at `friction_tolerance <= 0.1` truncates rollout on Step 1 |
| RunBudget Consumption (Est.) | 8.37 calls; 13516 in + 12557 resv. out | Hard cap 30 calls / 60k tokens; completion reserved at 1,500 tok/call |
