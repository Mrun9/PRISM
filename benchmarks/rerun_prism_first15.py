"""Capture independent research traces for benchmark products 01-15.

The original run-1 files are read only. New records and traces live in a separate
rerun directory so the historical six-cohort comparison stays reproducible.
"""

from __future__ import annotations

import json
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from benchmarks.complete_prism_research import (
    BASE,
    CONSOLIDATED,
    DATASET,
    MANIFEST,
    atomic_json,
    atomic_text,
    sha,
    snapshot_store,
    utc,
)
from benchmarks.run_benchmark_50 import (
    MODEL_SPECS,
    extract_json_object,
    load_env,
    run_prism_research_run,
    validate_risk_format,
)

OUT = BASE / "reruns/prism"
TRACES = BASE / "traces/prism/rerun2"
PROGRESS = CONSOLIDATED / "prism_research_rerun15_progress.json"
LOG = CONSOLIDATED / "prism_research_rerun15.log"


def log(message: str) -> None:
    line = f"{utc()} {message}\n"
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(line)
        stream.flush()
        os.fsync(stream.fileno())
    print(line, end="", flush=True)


def main() -> int:
    load_env()
    OUT.mkdir(parents=True, exist_ok=True)
    TRACES.mkdir(parents=True, exist_ok=True)
    products = json.loads(DATASET.read_text(encoding="utf-8"))["benchmark_products"][:15]
    originals = json.loads(MANIFEST.read_text(encoding="utf-8"))["original_file_sha256"]
    original_hashes = {}
    for product in products:
        path = BASE / f"{product['id']}__prism__run1.json"
        relative = str(path.relative_to(ROOT))
        actual = sha(path)
        if originals.get(relative) != actual:
            raise RuntimeError(f"Original result differs from manifest: {relative}")
        original_hashes[relative] = actual
    prior = json.loads(PROGRESS.read_text()) if PROGRESS.exists() else {}
    retries = prior.get("retry_counts", {})
    failures: set[str] = set()
    model = os.getenv("UF_NAVIGATOR_DEFAULT_MODEL", "meta-llama/Llama-3.3-70B-Instruct")
    config = {
        "pipeline": "benchmarks.run_benchmark_50.run_prism_research_run",
        "model": model,
        "model_endpoint": os.getenv("UF_NAVIGATOR_BASE_URL"),
        "web_backend": "serper",
        "web_max_queries": 3,
        "web_max_pages": 2,
        "evidence_pool": str((ROOT / "data/prism_evidence.db").relative_to(ROOT)),
        "isolation": "fresh in-memory snapshot per product",
        "run_budget": "RunBudget defaults",
    }
    spec = MODEL_SPECS["prism"]

    def scan(current: str | None = None) -> dict[str, dict]:
        valid = {}
        for product in products:
            pid = product["id"]
            result_path = OUT / f"{pid}__prism__run2.json"
            trace_paths = sorted(TRACES.glob(f"{pid}__attempt*.json"))
            if not result_path.is_file() or not trace_paths:
                continue
            try:
                rec = json.loads(result_path.read_text())
                traces = [json.loads(path.read_text()) for path in trace_paths]
                matches = [tr for tr in traces if tr.get("validation_status") == "valid"]
                if len(matches) != 1:
                    continue
                tr = matches[0]
                parsed = rec.get("parsed_json")
                okay, errors = validate_risk_format(parsed, pid)
                paths = tr.get("pipeline_trace", {}).get("audited_report", {}).get(
                    "failure_trajectories", []
                )
                if (
                    rec.get("status") == "success"
                    and okay and not errors
                    and rec.get("product_name") == product["name"]
                    and extract_json_object(rec.get("raw_response", "")) == parsed
                    and isinstance(paths, list) and paths
                    and tr.get("validation_status") == "valid"
                ):
                    valid[pid] = rec
            except (OSError, ValueError, TypeError, KeyError):
                continue
        atomic_json(PROGRESS, {
            "total_expected": 15,
            "completed_ids": list(valid),
            "missing_ids": [p["id"] for p in products if p["id"] not in valid],
            "failed_ids": sorted(failures),
            "current_product": current,
            "retry_counts": retries,
            "configuration": config,
            "result_files": {pid: str((OUT / f"{pid}__prism__run2.json").relative_to(ROOT)) for pid in valid},
            "updated_at": utc(),
        })
        return valid

    start = time.monotonic()
    valid = scan()
    log(f"RESUME completed={len(valid)}/15")
    for product in products:
        pid = product["id"]
        if pid in valid:
            continue
        target = OUT / f"{pid}__prism__run2.json"
        if target.exists():
            failures.add(pid)
            log(f"INVALID_EXISTING {pid}; preserving file")
            scan()
            continue
        for attempt in range(1, 4):
            scan(pid)
            began = utc()
            log(f"START {pid} attempt={attempt}")
            try:
                with snapshot_store() as store:
                    call = run_prism_research_run(product, evidence_store=store)
                raw = call.get("raw_response", "")
                parsed = extract_json_object(raw)
                format_valid, errors = validate_risk_format(parsed, pid)
                trace = call.get("pipeline_trace") or {}
                paths = trace.get("audited_report", {}).get("failure_trajectories", [])
                research_used = bool(trace.get("web_search_queries") or trace.get("pool_queries"))
                error = None
                if call.get("status") != "success" or not format_valid or not paths or not research_used:
                    error = call.get("error") or f"format={errors}; paths={len(paths)}; research_used={research_used}"
                usage = trace.get("budget_usage") or {}
                prompt = usage.get("prompt_tokens")
                completion = usage.get("completion_tokens")
                token_usage = {
                    "prompt_tokens": prompt,
                    "completion_tokens": completion,
                    "total_tokens": prompt + completion if isinstance(prompt, int) and isinstance(completion, int) else None,
                    "estimated": bool(usage.get("fallback_estimates_used")),
                }
                rec = {
                    "product_id": pid, "product_name": product["name"],
                    "model_key": "prism", "exact_model_name": spec["exact_model"],
                    "display_name": spec["display_name"], "settings": spec["settings"],
                    "run_number": 2, "timestamp": utc(),
                    "elapsed_seconds": round(call.get("elapsed_seconds", 0), 2),
                    "status": call.get("status"), "format_valid": format_valid,
                    "validation_errors": errors, "token_usage": token_usage,
                    "cost_usd": None, "raw_response": raw, "parsed_json": parsed,
                    "cached": False,
                }
                trace_rec = {
                    "product_id": pid, "product_name": product["name"],
                    "started_at": began, "completed_at": utc(),
                    "model": model, "backend_configuration": config,
                    "duration_seconds": call.get("elapsed_seconds"),
                    "web_search_queries": trace.get("web_search_queries"),
                    "pool_queries": trace.get("pool_queries"),
                    "web_source_urls": [s.get("url") for s in trace.get("web_sources", [])],
                    "web_source_count": len(trace.get("web_sources", [])),
                    "token_usage": token_usage, "api_cost_usd": None,
                    "raw_model_response": None,
                    "raw_benchmark_response": raw,
                    "validation_status": "valid" if error is None else "failed",
                    "validation_errors": errors, "error": error,
                    "retry_attempt": attempt, "pipeline_trace": trace,
                }
                atomic_json(TRACES / f"{pid}__attempt{attempt}.json", trace_rec)
                if error is None:
                    atomic_json(target, rec)
                    valid = scan()
                    log(f"SUCCESS {pid} status={trace.get('status')} trajectories={len(paths)} web={len(trace.get('web_search_queries', []))} pool={len(trace.get('pool_queries', []))} completed={len(valid)}/15")
                    break
            except Exception:  # noqa: BLE001 - preserve failure details and continue
                error = traceback.format_exc()
                atomic_text(TRACES / f"{pid}__attempt{attempt}.error.txt", error)
            retries[pid] = retries.get(pid, 0) + 1
            log(f"FAILED {pid} attempt={attempt} error={error}")
            scan(pid)
            if attempt < 3:
                time.sleep(min(30 * attempt, 60))
        else:
            failures.add(pid)
            scan()
    valid = scan()
    for relative, expected in original_hashes.items():
        if sha(ROOT / relative) != expected:
            raise RuntimeError(f"Original result changed: {relative}")
    log(f"DONE completed={len(valid)}/15 duration={time.monotonic()-start:.1f}s")
    return 0 if len(valid) == 15 else 1


if __name__ == "__main__":
    raise SystemExit(main())
