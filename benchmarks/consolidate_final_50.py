"""Publish the saved 50-product evaluation without running models or benchmarks.

Inputs are the checked-in offline evaluation summary, six-cohort record manifest,
and optional native PRISM trace audit. This script only validates local files and
writes the final consolidated JSON and Markdown report.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FULL = ROOT / "benchmarks/results/benchmark_50_blind/full"
OUT = FULL / "consolidated"
SUMMARY = ROOT / "evaluation_package/data/verified_evaluation_summary.json"
NATIVE = ROOT / "evaluation_package/data/prism_native_trace_50.json"
COHORTS = ("gemini", "sonnet", "gpt-oss", "llama-3.3-70b-instruct", "prism-no-help", "prism")


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    inputs = read(ROOT / "resources/datasets/benchmark_inputs_50.json")["benchmark_products"]
    ids = [p["id"] for p in inputs]
    if len(ids) != 50 or len(set(ids)) != 50:
        raise ValueError("Expected 50 distinct benchmark products")

    records = read(OUT / "six_cohort_comparison_inputs.json")
    if records["product_count"] != 50 or records["record_count"] != 300 or records["issues"]:
        raise ValueError("Six-cohort input is incomplete")
    if set(records["cohorts"]) != set(COHORTS) or "opus" in records["cohorts"]:
        raise ValueError("Unexpected cohort roster")
    seen = {(r["product_id"], r["model_key"]) for r in records["records"]}
    if seen != {(pid, cohort) for pid in ids for cohort in COHORTS}:
        raise ValueError("Missing or duplicate product-system records")

    summary = read(SUMMARY)
    integrity = summary["integrity"]
    if integrity["six_cohort_record_count"] != 300 or integrity["six_cohort_product_count"] != 50:
        raise ValueError("Evaluation summary does not cover the final cohort")
    if integrity["prism_50_manifest_passed"] != 50 or integrity["prism_50_manifest_failed"]:
        raise ValueError("PRISM result manifest failed")
    if set(summary["n50_raw"]) != set(COHORTS):
        raise ValueError("Evaluation summary has unexpected cohorts")
    for cohort in COHORTS:
        row = summary["n50_raw"][cohort]
        if row["n_products"] != 50 or row["total_risks"] != 250:
            raise ValueError(f"Incomplete evaluation row: {cohort}")

    native = read(NATIVE)
    if native["n_products"] != 50 or len(native["per_product"]) != 50:
        raise ValueError("Native trace audit is incomplete")
    for index, pid in enumerate(ids):
        item = native["per_product"][pid]
        if item["run_number"] != (2 if index < 15 else 1):
            raise ValueError(f"Unexpected native trace run: {pid}")
        if sha(ROOT / item["trace_path"]) != item["trace_sha256"]:
            raise ValueError(f"Native trace hash mismatch: {pid}")

    payload = {
        "title": "Final PRISM 50-product six-cohort evaluation",
        "product_count": 50,
        "cohort_count": 6,
        "evaluation_count": 300,
        "risk_slots": 1500,
        "excluded_cohorts": ["opus"],
        "cohort_order": list(COHORTS),
        "source_paths": {
            "summary": str(SUMMARY.relative_to(ROOT)),
            "generation_records": str((OUT / "six_cohort_comparison_inputs.json").relative_to(ROOT)),
            "native_trace_audit": str(NATIVE.relative_to(ROOT)),
        },
        "source_sha256": {"summary": sha(SUMMARY), "native_trace_audit": sha(NATIVE)},
        "integrity": integrity,
        "model_registry": {key: summary["model_registry"][key] for key in COHORTS},
        "n50_exported_five_slot": {key: summary["n50_raw"][key] for key in COHORTS},
        "n50_non_padded": {key: summary["n50_non_padded"][key] for key in COHORTS},
        "n14_strict_matched_sensitivity": summary["n14_strict_matched"],
        "p01_15_exported": summary["p01_15"],
        "p16_50_exported": summary["p16_50_exported"],
        "paired_tests_n50": summary["paired_tests_n50"],
        "paired_tests_p16_50_true_trace": summary["paired_tests_p16_50_true_trace"],
        "padding_reduction_audit": summary["padding_reduction_audit"],
        "detail_level_breakdown": summary["detail_level_breakdown"],
        "domain_breakdown": summary["domain_breakdown"],
        "civil_infrastructure_subset_n16": summary["civil_infra_subset_n16"],
        "secondary_evaluations": summary["secondary_evaluations"],
        "prism_native_trace_50_mixed_run_study": {key: value for key, value in native.items() if key != "per_product"},
        "prism_run1_trace_reconstruction_n35": summary["p16_50_true_trace_reconstructed"],
        "limitations": [
            "Five-slot text metrics are deterministic regex/keyword heuristics, not expert judgments of causal correctness.",
            "All 50 PRISM exports have a trajectory key lookup bug; the exported cascade and triad metrics are damaged. Native trace metrics use different response units and must not be merged with exported five-slot comparisons.",
            "Original PRISM products 01-15 have no saved run-1 pipeline traces. The native 50-product study substitutes independent run-2 traces for those products.",
            "Sonnet products 16-50 were manually batched, with latency, cost, and thinking settings unavailable. Product 09 has a response ID mismatch; product 30 has an extra field.",
            "PRISM and PRISM-No-Help cost is unavailable. Other costs are estimates, not verified charges.",
            "The blind 50-product set has no answer key; no blind external LLM or human domain-expert judging was performed.",
            "Only one run-1 generation sample per product and cohort was collected; no repeated-sampling variance is available.",
        ],
    }
    (OUT / "final_50_evaluation_metrics.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    labels = {
        "gemini": "Gemini 3.8 Flash (High)", "sonnet": "Claude Sonnet 4.6",
        "gpt-oss": "GPT-OSS 120B", "llama-3.3-70b-instruct": "Llama 3.3 70B",
        "prism-no-help": "PRISM-No-Help", "prism": "Research-enabled PRISM",
    }
    lines = [
        "# Final PRISM evaluation: 50 products × 6 cohorts",
        "",
        "This is the completed **300-record, 1,500-risk-slot** comparison. Opus is excluded. "
        "The older `comparison_report.md` and `comparison_metrics.json` describe an incomplete "
        "265-record stage and are superseded by these `final_50_*` files.",
        "",
        "## Exported five-slot results (N=50 per cohort)",
        "",
        "| Cohort | Schema required/strict | Padding | Cascade | Mean/mode steps | Brief terms/risk | Falsifiability /100 | Cats /6 | Triad sep /100 | Mean runtime s (N) | Est. cost/product (N) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key in COHORTS:
        r = summary["n50_raw"][key]
        cost = f"${r['mean_cost_usd']:.6f} ({r['cost_n']})" if r["cost_n"] else "unavailable"
        lines.append(
            f"| {labels[key]} | {r['req_schema_valid']}/50; {r['strict_schema_valid']}/50 | "
            f"{r['padding_risks']}/250 | {r['cascading_ratio']:.1%} | "
            f"{r['mean_causal_steps']:.2f}/{r['mode_causal_steps']} | {r['mean_brief_terms']:.2f} | "
            f"{r['mean_falsifiability']:.1f} | {r['mean_categories_of_6']:.2f} | "
            f"{r['mean_triad_separation']:.1f} | {r['mean_latency_s']:.1f} ({r['latency_n']}) | {cost} |"
        )
    lines += [
        "", "The machine-readable JSON includes every evaluated field: causal-step distributions, "
        "mechanism length, verb-and-metric ratio, entropy, unmatched taxonomy rate, median "
        "latency, token usage, non-padded sensitivity, detail/domain subsets, and paired tests.",
        "", "## Evidence and runtime", "",
        f"The separate native PRISM trace study uses **{native['n_trajectories']} trajectories across 50 products** "
        f"({native['n_multi_step_trajectories']} multi-step; {native['multi_step_trajectory_rate']:.1%}). "
        f"It has {native['n_steps_with_passage_ids']}/{native['n_steps']} cited steps "
        f"({native['step_citation_rate']:.1%}), {native['web_pages']} fetched web pages, "
        f"{native['pool_leads']} pool leads, {native['selected_passages']} selected and "
        f"{native['rejected_passages']} rejected passages, {native['fetch_errors']} fetch errors, "
        f"and {native['zero_web_products']} products with no fetched web page. "
        f"Claim verdicts: {native['claim_verdicts']}; mean audited grounding rate "
        f"{native['mean_audited_grounding_rate']:.1%}. Pipeline status: {native['pipeline_statuses']}.",
        "",
        "**Trace provenance:** P01–P15 are independent PRISM run-2 research traces; "
        "P16–P50 are saved run-1 traces. The 50-product six-cohort table above uses "
        "the original run-1 exported results. These response units and run samples differ.",
        "",
        "## Scoring and limitations", "",
        "Required/strict schema and padding are deterministic checks. Cascade steps are regex "
        "counts capped at four; brief specificity is lexical overlap; falsifiability uses "
        "verb, metric, and length patterns; categories use six keyword groups; triad "
        "separation uses text overlap. Paired comparisons use Wilcoxon signed-rank, "
        "5,000-resample paired bootstrap confidence intervals, and Holm/BH corrections "
        "as recorded in the linked machine-readable summary.",
        "",
    ]
    lines += [f"- {item}" for item in payload["limitations"]]
    lines += [
        "", "## Source and reproduction", "",
        "`evaluation_package/data/verified_evaluation_summary.json` is the offline scoring output "
        "from `evaluation_package/scripts/build_evaluation_package.py`. "
        "`evaluation_package/data/prism_native_trace_50.json` is the separate trace audit "
        "from `evaluation_package/scripts/analyze_prism_traces_50.py`. "
        "This consolidation script validates 300 local records and all 50 native trace hashes "
        "without invoking a model, web search, or benchmark.", "",
    ]
    (OUT / "final_50_evaluation_report.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
