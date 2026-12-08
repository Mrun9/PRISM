# Local research-enabled PRISM run audit — 2026-12-08

No new benchmark runs were executed for this audit. No additional research-enabled PRISM results were recovered or copied.

## Completed research-enabled PRISM products

The 15 successful, format-valid run-1 records are `b50_01_freezer_alarm`, `b50_02_shower_timer`, `b50_03_parcel_cubby`, `b50_04_leak_valve`, `b50_05_air_monitor`, `b50_06_curb_ev`, `b50_07_bike_dock`, `b50_08_school_shuttle`, `b50_09_tire_camera`, `b50_10_access_route`, `b50_11_pill_reminder`, `b50_12_wound_photo`, `b50_13_hearing_fit`, `b50_14_remote_rehab`, and `b50_15_sleep_patch`. Their exact locations are `benchmarks/results/benchmark_50_blind/full/<product_id>__prism__run1.json`. A separate pilot directory contains duplicate coverage for products 01–03.

## Missing research-enabled PRISM products

Products 16–50 remain missing:

`b50_16_tutor_cards`, `b50_17_lab_checkout`, `b50_18_parent_translation`, `b50_19_exam_proctor`, `b50_20_intern_match`, `b50_21_roundup_save`, `b50_22_invoice_chase`, `b50_23_rent_split`, `b50_24_prepaid_family`, `b50_25_fraud_guard`, `b50_26_shift_swap`, `b50_27_meeting_actions`, `b50_28_access_request`, `b50_29_qa_triage`, `b50_30_field_inspect`, `b50_31_tool_rental`, `b50_32_food_rescue`, `b50_33_repair_booking`, `b50_34_used_electronics`, `b50_35_childcare_exchange`, `b50_36_soil_probe`, `b50_37_crop_camera`, `b50_38_cold_room`, `b50_39_irrigation_plan`, `b50_40_livestock_collar`, `b50_41_solar_share`, `b50_42_battery_backup`, `b50_43_flood_text`, `b50_44_heat_pump`, `b50_45_waste_sort`, `b50_46_permit_portal`, `b50_47_library_pickup`, `b50_48_transit_wallet`, `b50_49_shelter_capacity`, `b50_50_water_quality`.

## Locations and classification

- `benchmarks/results/benchmark_50_blind/full/`: 15 research-enabled PRISM run files, 50 PRISM-No-Help run files, and other model outputs. The 35 later PRISM-No-Help files have `settings.mode=input-only`, `evidence_pool=false`, and `web_search=false`; they are not research-enabled results.
- `benchmarks/results/benchmark_50_blind/pilot/`: research-enabled PRISM records for products 01–03 only.
- `benchmarks/results/benchmark_50_blind/full/benchmark_summary.json` and `benchmark_combined_results.json`: 15 research-enabled PRISM entries each; no additional PRISM response for products 16–50.
- `benchmarks/results/benchmark_50_blind/full/consolidated/prism_benchmark_consolidated.zip`: no additional PRISM run files.
- `benchmarks/results/benchmark_checkpoint.json`, `benchmark_scorecard_*.json`, and `data/workspace/run_*.json`: older or independent product IDs, not the benchmark 50 product IDs.
- `data/prism_evidence.db`: analog evidence tables and full-text index; no run/session result table.

The running app's Benchmarks page displayed 13 older evaluation artifacts; Saved Projects displayed five analyses with IDs outside the benchmark dataset. Other local branches, Git history and unreachable blobs, agent session files, the alternate `/Volumes/Projects/Prism project` directory, and other output-directory searches did not yield a research-enabled response for products 16–50.

## Validity and comparability

All 15 full research-enabled records are `status=success`, match the dataset product ID and name, contain five schema-valid risks, and have JSON raw responses matching their parsed responses. Their stored settings identify research-enabled mode with evidence pool and web search enabled; the runner's `prism_research` backend constructs `EvidencePoolSearchTool` and `WebSearchTool`. The 50 PRISM-No-Help records use the separate input-only backend. The runner does **not** persist its `pipeline_trace` into per-run records, so actual query counts and retrieved evidence for those original 15 cannot be independently verified from the run files. All 248 files covered by the existing validation-report SHA-256 manifest remain unchanged.

No recovered products 16–50 can be judged valid or comparable with the original research-enabled cohort because no research-enabled responses for those products were found. Existing Sonnet responses for products 16–50 follow a separate manual batch protocol and cannot stand in for PRISM.
