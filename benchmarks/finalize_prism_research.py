"""Finalize telemetry and verify the completed PRISM research cohort."""

from __future__ import annotations

import json
import os

from complete_prism_research import (
    BASE,
    DATASET,
    FINAL,
    JSONL,
    MANIFEST,
    PROGRESS,
    ROOT,
    SUMMARY,
    TRACES,
    UPDATED_MANIFEST,
    atomic_json,
    atomic_text,
    sha,
    utc,
    validate_record,
)
from run_benchmark_50 import load_env


def main() -> None:
    load_env()
    products = json.loads(DATASET.read_text())["benchmark_products"]
    original = json.loads(MANIFEST.read_text())["original_file_sha256"]
    for product in products[:15]:
        path = BASE / f"{product['id']}__prism__run1.json"
        relative = str(path.relative_to(ROOT))
        if sha(path) != original[relative]:
            raise RuntimeError(f"Original result changed: {relative}")

    model = os.getenv("UF_NAVIGATOR_DEFAULT_MODEL", "meta-llama/Llama-3.3-70B-Instruct")
    endpoint = os.getenv("UF_NAVIGATOR_BASE_URL", "https://api.navigator.rc.ufl.edu/v1")
    progress = json.loads(PROGRESS.read_text())
    config = progress["configuration"]
    config["model"] = model
    config["model_endpoint"] = endpoint
    web_queries = pool_queries = web_sources = zero_web_sources = 0
    trace_statuses: dict[str, int] = {}
    all_records = []
    for product in products:
        pid = product["id"]
        path = BASE / f"{pid}__prism__run1.json"
        record = validate_record(path, product)
        if record is None:
            raise RuntimeError(f"Invalid or missing result: {pid}")
        if product in products[15:]:
            candidates = sorted(TRACES.glob(f"{pid}__attempt*.json"))
            candidates = [
                p
                for p in candidates
                if json.loads(p.read_text()).get("validation_status") == "valid"
            ]
            if len(candidates) != 1:
                raise RuntimeError(f"Expected one valid trace for {pid}")
            trace_path = candidates[0]
            trace = json.loads(trace_path.read_text())
            budget = trace.get("pipeline_trace", {}).get("budget_usage", {})
            prompt = budget.get("prompt_tokens")
            completion = budget.get("completion_tokens")
            usage = {
                "prompt_tokens": prompt,
                "completion_tokens": completion,
                "total_tokens": prompt + completion
                if isinstance(prompt, int) and isinstance(completion, int)
                else None,
                "estimated": bool(budget.get("fallback_estimates_used")),
            }
            trace["model"] = model
            trace["backend_configuration"] = config
            trace["token_usage"] = usage
            atomic_json(trace_path, trace)
            record["token_usage"] = usage
            atomic_json(path, record)
            web_queries += len(trace.get("research_tool_calls", {}).get("web_search") or [])
            pool_queries += len(trace.get("research_tool_calls", {}).get("evidence_pool") or [])
            web_sources += trace.get("evidence_retrieval_counts", {}).get("web_sources", 0)
            zero_web_sources += (
                trace.get("evidence_retrieval_counts", {}).get("web_sources", 0) == 0
            )
            status = trace.get("pipeline_trace", {}).get("status", "unknown")
            trace_statuses[status] = trace_statuses.get(status, 0) + 1
        all_records.append(record)

    if len(all_records) != 50 or any(len(r["parsed_json"]["risks"]) != 5 for r in all_records):
        raise RuntimeError("Final cohort does not contain 50 five-risk results")
    progress.update(
        completed_product_ids=[p["id"] for p in products],
        missing_product_ids=[],
        failed_product_ids=[],
        current_product=None,
        configuration=config,
        updated_at=utc(),
    )
    atomic_json(PROGRESS, progress)
    atomic_text(JSONL, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in all_records))
    atomic_json(FINAL, all_records)
    hashes = {
        str((BASE / f"{p['id']}__prism__run1.json").relative_to(ROOT)): sha(
            BASE / f"{p['id']}__prism__run1.json"
        )
        for p in products
    }
    atomic_json(
        UPDATED_MANIFEST,
        {
            "created_at": utc(),
            "sha256_manifest": hashes,
            "original_manifest": str(MANIFEST.relative_to(ROOT)),
        },
    )
    old_summary = SUMMARY.read_text()
    old_summary = old_summary.replace(
        "Counts cover new successful attempt-1 traces only.",
        "Counts cover all 35 new successful traces.",
    )
    import re

    old_summary = re.sub(
        r"Web queries: \d+; pool queries: \d+; fetched web sources: \d+\.",
        f"Web queries: {web_queries}; pool queries: {pool_queries}; fetched web sources: {web_sources}.",
        old_summary,
    )
    old_summary = old_summary.replace(
        "Split token usage, API cost, and individual agent raw responses are unavailable.",
        "Prompt and completion token counts are backend estimates; actual API cost and individual agent raw responses are unavailable.",
    )
    if "Pipeline trace status:" not in old_summary:
        old_summary += (
            f"\nPipeline trace status: {trace_statuses.get('complete', 0)} complete, "
            f"{trace_statuses.get('partial', 0)} partial among the 35 new runs. "
            "Partial runs recovered from recorded retrieval errors and still produced "
            "schema-valid five-risk reports under the original runner's success rule. "
            f"{zero_web_sources} new runs fetched zero web pages.\n"
        )
    atomic_text(SUMMARY, old_summary)
    print(
        f"Verified 50/50 results; 35 new traces; web={web_queries}, pool={pool_queries}, fetched={web_sources}"
    )


if __name__ == "__main__":
    main()
