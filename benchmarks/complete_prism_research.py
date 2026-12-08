"""Resume the research-enabled PRISM cohort with durable, isolated runs."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from benchmarks.run_benchmark_50 import (
    MODEL_SPECS,
    extract_json_object,
    load_env,
    run_prism_research_run,
    validate_risk_format,
)
from prism.memory.evidence_store import EvidenceStore

BASE = ROOT / "benchmarks/results/benchmark_50_blind/full"
CONSOLIDATED = BASE / "consolidated"
TRACES = BASE / "traces/prism"
DATASET = ROOT / "resources/datasets/benchmark_inputs_50.json"
SOURCE_DB = ROOT / "data/prism_evidence.db"
MANIFEST = CONSOLIDATED / "validation_report.json"
PROGRESS = CONSOLIDATED / "prism_research_progress.json"
JSONL = CONSOLIDATED / "prism_research_results.jsonl"
LOG = CONSOLIDATED / "prism_research_execution.log"
FINAL = CONSOLIDATED / "prism_research_50.json"
UPDATED_MANIFEST = CONSOLIDATED / "prism_research_updated_sha256.json"
SUMMARY = CONSOLIDATED / "prism_research_coverage.md"


def utc() -> str:
    return datetime.now(UTC).isoformat()


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with temp.open("w", encoding="utf-8") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def atomic_json(path: Path, obj: Any) -> None:
    atomic_text(path, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def log(message: str) -> None:
    line = f"{utc()} {message}\n"
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(line)
        stream.flush()
        os.fsync(stream.fileno())
    print(line, end="", flush=True)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_record(path: Path, product: dict[str, Any]) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        parsed = record.get("parsed_json")
        valid, errors = validate_risk_format(parsed, product["id"])
        if (
            record.get("status") == "success"
            and record.get("format_valid") is True
            and not errors
            and valid
            and record.get("product_name") == product["name"]
            and record.get("model_key") == "prism"
            and record.get("settings") == MODEL_SPECS["prism"]["settings"]
            and extract_json_object(record.get("raw_response", "")) == parsed
        ):
            return record
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def snapshot_store() -> EvidenceStore:
    """Use the same pool data and retrieval tool without changing the source DB."""
    store = EvidenceStore(":memory:")
    with sqlite3.connect(SOURCE_DB.resolve().as_uri() + "?mode=ro", uri=True) as source:
        source.backup(store._conn)
    return store


def main() -> int:
    load_env()
    CONSOLIDATED.mkdir(parents=True, exist_ok=True)
    TRACES.mkdir(parents=True, exist_ok=True)
    products = json.loads(DATASET.read_text(encoding="utf-8"))["benchmark_products"]
    if len(products) != 50 or len({p["id"] for p in products}) != 50:
        raise ValueError("Expected 50 unique benchmark inputs")
    original_hashes = {p["id"]: sha(BASE / f"{p['id']}__prism__run1.json") for p in products[:15]}
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    hash_map = manifest.get("original_file_sha256", {})
    if not any(isinstance(v, dict) for v in manifest.values()) or not hash_map:
        raise ValueError("Original SHA-256 manifest not found")
    for p in products[:15]:
        relative = f"benchmarks/results/benchmark_50_blind/full/{p['id']}__prism__run1.json"
        if hash_map.get(relative) != original_hashes[p["id"]]:
            raise ValueError(f"Original manifest mismatch: {p['id']}")

    previous = json.loads(PROGRESS.read_text()) if PROGRESS.exists() else {}
    retries = previous.get("retry_counts", {})
    failures: set[str] = set()
    start = time.monotonic()
    started_at = utc()
    spec = MODEL_SPECS["prism"]
    config = {
        "backend": spec["backend"],
        "model": os.getenv("UF_NAVIGATOR_DEFAULT_MODEL", "meta-llama/Llama-3.3-70B-Instruct"),
        "model_endpoint": os.getenv("UF_NAVIGATOR_BASE_URL", "https://api.navigator.rc.ufl.edu/v1"),
        "settings": spec["settings"],
        "web_backend": "serper",
        "web_max_queries": 3,
        "web_max_pages": 2,
        "budget": "RunBudget defaults",
        "evidence_pool": str(SOURCE_DB.relative_to(ROOT)),
        "isolation": "fresh in-memory snapshot of original evidence pool per product",
    }

    def state(current: str | None = None) -> dict[str, dict[str, Any]]:
        valid = {}
        for p in products:
            path = BASE / f"{p['id']}__prism__run1.json"
            rec = validate_record(path, p)
            if rec is not None:
                valid[p["id"]] = rec
        missing = [p["id"] for p in products if p["id"] not in valid]
        progress = {
            "total_expected_products": 50,
            "completed_product_ids": list(valid),
            "missing_product_ids": missing,
            "failed_product_ids": sorted(failures),
            "current_product": current,
            "retry_counts": retries,
            "last_successful_execution": previous.get("last_successful_execution"),
            "configuration": config,
            "result_file_locations": {
                pid: str((BASE / f"{pid}__prism__run1.json").relative_to(ROOT)) for pid in valid
            },
            "started_at": previous.get("started_at", started_at),
            "updated_at": utc(),
        }
        atomic_json(PROGRESS, progress)
        atomic_text(
            JSONL,
            "".join(
                json.dumps(valid[p["id"]], ensure_ascii=False) + "\n"
                for p in products
                if p["id"] in valid
            ),
        )
        return valid

    valid = state()
    log(f"RESUME completed={len(valid)} missing={50 - len(valid)}")
    for product in products:
        pid = product["id"]
        if pid in valid:
            continue
        target = BASE / f"{pid}__prism__run1.json"
        if target.exists():
            failures.add(pid)
            log(f"INVALID_EXISTING {pid}; preserving file and skipping to avoid overwrite")
            state()
            continue
        for attempt in range(1, 4):
            state(pid)
            begun = utc()
            log(f"START {pid} attempt={attempt}")
            call: dict[str, Any] = {}
            error: str | None = None
            try:
                with snapshot_store() as store:
                    call = run_prism_research_run(product, evidence_store=store)
                parsed = extract_json_object(call.get("raw_response", ""))
                format_valid, validation_errors = validate_risk_format(parsed, pid)
                trace = call.get("pipeline_trace") or {}
                research_used = bool(trace.get("web_search_queries") or trace.get("pool_queries"))
                if call.get("status") != "success" or not format_valid or not research_used:
                    error = (
                        call.get("error")
                        or f"validation={validation_errors}; research_used={research_used}"
                    )
                usage = trace.get("budget_usage") or {}
                token_usage = {
                    "prompt_tokens": None,
                    "completion_tokens": None,
                    "total_tokens": usage.get("total_tokens_used"),
                }
                record = {
                    "product_id": pid,
                    "product_name": product["name"],
                    "model_key": "prism",
                    "exact_model_name": spec["exact_model"],
                    "display_name": spec["display_name"],
                    "settings": spec["settings"],
                    "run_number": 1,
                    "timestamp": utc(),
                    "elapsed_seconds": round(call.get("elapsed_seconds", 0), 2),
                    "status": call.get("status"),
                    "format_valid": format_valid,
                    "validation_errors": validation_errors,
                    "token_usage": token_usage,
                    "cost_usd": None,
                    "raw_response": call.get("raw_response", ""),
                    "parsed_json": parsed,
                    "cached": False,
                }
                trace_record = {
                    "product_id": pid,
                    "product_name": product["name"],
                    "started_at": begun,
                    "completed_at": utc(),
                    "model": config["model"],
                    "backend_configuration": config,
                    "duration_seconds": call.get("elapsed_seconds"),
                    "agent_execution_sequence": None,
                    "research_tool_calls": {
                        "web_search": trace.get("web_search_queries"),
                        "evidence_pool": trace.get("pool_queries"),
                    },
                    "search_queries": trace.get("web_search_queries"),
                    "retrieved_source_urls": [s.get("url") for s in trace.get("web_sources", [])],
                    "evidence_retrieval_counts": {
                        "web_sources": len(trace.get("web_sources", [])),
                        "pool_sources": len(trace.get("pool_sources", [])),
                    },
                    "token_usage": token_usage,
                    "api_cost_usd": None,
                    "raw_model_response": None,
                    "raw_benchmark_response": call.get("raw_response"),
                    "validation_status": "valid" if error is None else "failed",
                    "validation_errors": validation_errors,
                    "error": error,
                    "retry_attempt": attempt,
                    "pipeline_trace": trace,
                }
                atomic_json(TRACES / f"{pid}__attempt{attempt}.json", trace_record)
                if error is None:
                    atomic_json(target, record)
                    valid = state()
                    previous["last_successful_execution"] = utc()
                    valid = state()
                    log(
                        f"SUCCESS {pid} elapsed={record['elapsed_seconds']}s web={len(trace.get('web_search_queries', []))} pool={len(trace.get('pool_queries', []))} sources={len(trace.get('web_sources', []))} completed={len(valid)}/50"
                    )
                    break
            except Exception:  # noqa: BLE001 - preserve the attempt and continue the cohort
                error = traceback.format_exc()
                atomic_text(TRACES / f"{pid}__attempt{attempt}.error.txt", error)
            retries[pid] = retries.get(pid, 0) + 1
            log(f"FAILED {pid} attempt={attempt} error={error}")
            state(pid)
            if attempt < 3:
                time.sleep(min(30 * attempt, 60))
        else:
            failures.add(pid)
            state()
    valid = state()
    for p in products[:15]:
        if sha(BASE / f"{p['id']}__prism__run1.json") != original_hashes[p["id"]]:
            raise RuntimeError(f"Original result changed: {p['id']}")
    hashes = {
        str((BASE / f"{p['id']}__prism__run1.json").relative_to(ROOT)): sha(
            BASE / f"{p['id']}__prism__run1.json"
        )
        for p in products
        if p["id"] in valid
    }
    atomic_json(
        UPDATED_MANIFEST,
        {
            "created_at": utc(),
            "sha256_manifest": hashes,
            "original_manifest": str(MANIFEST.relative_to(ROOT)),
        },
    )
    if len(valid) == 50:
        atomic_json(FINAL, [valid[p["id"]] for p in products])
    duration = time.monotonic() - start
    web = pool = sources = 0
    for p in products[15:]:
        path = TRACES / f"{p['id']}__attempt1.json"
        if path.exists() and p["id"] in valid:
            tr = json.loads(path.read_text())
            calls = tr["research_tool_calls"]
            web += len(calls.get("web_search") or [])
            pool += len(calls.get("evidence_pool") or [])
            sources += tr["evidence_retrieval_counts"]["web_sources"]
    atomic_text(
        SUMMARY,
        f"# Research-enabled PRISM coverage\n\nSuccessful products: {len(valid)}/50. Newly completed: {len(valid) - 15}. Failed or missing: {', '.join(p['id'] for p in products if p['id'] not in valid) or 'none'}.\n\nExecution duration this invocation: {duration:.1f} seconds. Web queries: {web}; pool queries: {pool}; fetched web sources: {sources}. Counts cover new successful attempt-1 traces only.\n\nMethodology: same `run_prism_research_run` pipeline, model, web backend and budget defaults as the original 15; each new product uses a fresh in-memory snapshot of the source evidence database to prevent cross-product leakage and preserve the original database. Split token usage, API cost, and individual agent raw responses are unavailable.\n\nFinal comparison cohorts: research-enabled PRISM, PRISM-No-Help, Gemini, GPT-OSS 120B, Llama 3.3 70B Instruct, Claude Sonnet 4.6. Historical Opus files retained, excluded from new comparisons.\n",
    )
    log(f"DONE successful={len(valid)}/50 new={len(valid) - 15} duration={duration:.1f}s")
    return 0 if len(valid) == 50 else 1


if __name__ == "__main__":
    raise SystemExit(main())
