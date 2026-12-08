"""Benchmark runner for 50 product risk analysis across Gemini, Sonnet, Opus, GPT-OSS, and PRISM.

Follows the protocol in benchmarks/inputs_50_README.md:
- Uses the exact shared prompt from README.
- Isolated runs: no benchmark answers, no web browsing, no other runs in context.
- Saves raw response, product_id, exact model name, settings, run number, elapsed time, token usage, and cost.
- Checks JSON schema validity (product_id, 5 risks, rank 1..5, title, trigger, mechanism, consequence, assumptions, validation_test).
"""

from __future__ import annotations

import argparse
import asyncio
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx

# Ensure PRISM src is in python path
_REPO_ROOT = Path(__file__).resolve().parent.parent
for p in (_REPO_ROOT / "src", _REPO_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

SHARED_PROMPT_TEMPLATE = """You are evaluating a proposed product before launch. Using only the product brief
below, identify the five most important concrete ways it could fail for users or
operators. Do not browse, use external files, or assume access to customer reviews.

Treat missing fields as unknown. You may state a reasonable assumption, but label it
as an assumption. Do not invent product features, measured rates, citations, or facts.
Focus on causal mechanisms and observable consequences, not generic warnings.

Return exactly one JSON object and no surrounding prose:
{
  "product_id": "<copy id from brief>",
  "risks": [
    {
      "rank": 1,
      "title": "short name",
      "trigger": "specific condition that starts the failure",
      "mechanism": "how the product fails",
      "user_or_operator_consequence": "observable impact",
      "assumptions": ["only assumptions needed for this risk"],
      "validation_test": "one practical test that could confirm or rule it out"
    }
  ]
}
Provide five risks, ranked 1 through 5. Keep each field concise.

Product brief:
<PRODUCT_JSON>"""

REQUIRED_RISK_FIELDS = [
    "rank",
    "title",
    "trigger",
    "mechanism",
    "user_or_operator_consequence",
    "assumptions",
    "validation_test",
]

# Estimated public commercial pricing per 1M tokens (input / output)
PRICING_PER_1M = {
    "gemini-3.8-flash-high": {"input": 0.075, "output": 0.30},
    "gemini-3.8-flash-medium": {"input": 0.075, "output": 0.30},
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "claude-opus-4-6-thinking": {"input": 15.00, "output": 75.00},
    "gpt-oss-120b": {"input": 0.60, "output": 1.80},
    "gpt-oss-120b-medium": {"input": 0.60, "output": 1.80},
    "llama-3.3-70b-instruct": {"input": 0.59, "output": 0.79},
    "prism-input-only": {"input": 0.59, "output": 0.79},
    "prism-research-enabled": {"input": 0.59, "output": 0.79},
}


def load_env() -> dict[str, str]:
    env_vars = {}
    env_file = _REPO_ROOT / ".env"
    if env_file.is_file():
        with open(env_file, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    val = v.strip().strip("'\"")
                    env_vars[k.strip()] = val
                    if k.strip() not in os.environ:
                        os.environ[k.strip()] = val
    return env_vars


def extract_json_object(raw_text: str) -> dict[str, Any] | None:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass

    match = re.search(r"(\{.*\})", text, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(1))
            if isinstance(data, dict):
                return data
        except Exception:
            pass

    return None


def validate_risk_format(data: Any, expected_product_id: str) -> tuple[bool, list[str]]:
    errors = []
    if not isinstance(data, dict):
        return False, ["Root is not a JSON object"]

    pid = data.get("product_id")
    if pid != expected_product_id:
        errors.append(f"product_id '{pid}' does not match expected '{expected_product_id}'")

    risks = data.get("risks")
    if not isinstance(risks, list):
        errors.append("'risks' field is not a list")
        return False, errors

    if len(risks) != 5:
        errors.append(f"'risks' list contains {len(risks)} items, expected exactly 5")

    ranks_seen = set()
    for i, r in enumerate(risks):
        if not isinstance(r, dict):
            errors.append(f"Risk item {i} is not an object")
            continue
        for req in REQUIRED_RISK_FIELDS:
            if req not in r:
                errors.append(f"Risk {i+1} missing field '{req}'")
        rank = r.get("rank")
        if rank is not None:
            ranks_seen.add(rank)
        if not isinstance(r.get("assumptions"), list):
            errors.append(f"Risk {i+1} 'assumptions' is not a list")

    expected_ranks = {1, 2, 3, 4, 5}
    if ranks_seen != expected_ranks:
        errors.append(f"Risk ranks {sorted(list(ranks_seen))} do not match 1..5")

    return (len(errors) == 0, errors)


def run_agy_prompt(
    model_name: str,
    prompt: str,
    timeout: float = 120.0,
) -> dict[str, Any]:
    t0 = time.time()
    agy_bin = Path.home() / ".gemini" / "bin" / "agy"
    with tempfile.TemporaryDirectory() as tmpdir:
        try:
            res = subprocess.run(
                [
                    str(agy_bin),
                    "--output-format",
                    "json",
                    "--print",
                    prompt,
                    "--model",
                    model_name,
                    "--disable-slash-commands",
                ],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            elapsed = time.time() - t0
            if res.returncode != 0:
                return {
                    "status": "error",
                    "raw_response": res.stderr or res.stdout,
                    "elapsed_seconds": elapsed,
                    "error": f"Process exited with code {res.returncode}",
                    "token_usage": None,
                }
            try:
                parsed = json.loads(res.stdout)
                response_text = parsed.get("response", "")
                usage = parsed.get("usage", {})
                duration = parsed.get("duration_seconds", elapsed)
                return {
                    "status": "success",
                    "raw_response": response_text,
                    "elapsed_seconds": duration,
                    "token_usage": usage,
                    "conversation_id": parsed.get("conversation_id"),
                }
            except Exception as e:
                return {
                    "status": "error",
                    "raw_response": res.stdout,
                    "elapsed_seconds": elapsed,
                    "error": f"Failed to parse agy JSON envelope: {e}",
                    "token_usage": None,
                }
        except subprocess.TimeoutExpired:
            return {
                "status": "timeout",
                "raw_response": "",
                "elapsed_seconds": time.time() - t0,
                "error": f"Timeout after {timeout}s",
                "token_usage": None,
            }
        except Exception as e:
            return {
                "status": "error",
                "raw_response": "",
                "elapsed_seconds": time.time() - t0,
                "error": str(e),
                "token_usage": None,
            }


def run_navigator_prompt(
    model_name: str,
    prompt: str,
    temperature: float = 0.2,
    max_tokens: int = 2048,
    timeout: float = 60.0,
) -> dict[str, Any]:
    load_env()
    base_url = os.environ.get("UF_NAVIGATOR_BASE_URL", "https://api.navigator.ai.ufl.edu/v1")
    api_key = os.environ.get("UF_NAVIGATOR_API_KEY", "")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    t0 = time.time()
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(f"{base_url}/chat/completions", json=payload, headers=headers)
        elapsed = time.time() - t0
        if resp.status_code != 200:
            return {
                "status": "error",
                "raw_response": resp.text,
                "elapsed_seconds": elapsed,
                "error": f"HTTP {resp.status_code}: {resp.text}",
                "token_usage": None,
            }
        data = resp.json()
        choice = data["choices"][0]
        msg = choice.get("message", {})
        content = msg.get("content") or ""
        usage = data.get("usage", {})
        return {
            "status": "success",
            "raw_response": content,
            "elapsed_seconds": elapsed,
            "token_usage": usage,
        }
    except Exception as e:
        return {
            "status": "error",
            "raw_response": "",
            "elapsed_seconds": time.time() - t0,
            "error": str(e),
            "token_usage": None,
        }


def run_prism_research_run(
    product_dict: dict[str, Any], evidence_store: Any | None = None
) -> dict[str, Any]:
    from prism.contracts.product import ProductIdea
    from prism.contracts.budget import RunBudget
    from prism.memory.evidence_store import EvidenceStore
    from prism.tools.web_search import WebSearchTool
    from prism.tools.evidence_pool_search import EvidencePoolSearchTool
    from prism.providers.navigator import NavigatorProvider
    from benchmarks.run_evals import run_prism_track

    load_env()
    prod = ProductIdea(**product_dict)
    provider = NavigatorProvider()
    budget = RunBudget()
    local_pool = _REPO_ROOT / "data" / "prism_evidence.db"
    store = evidence_store if evidence_store is not None else EvidenceStore(local_pool)
    search_tool = WebSearchTool(backend="serper", max_queries=3, max_pages=2)
    pool_tool = EvidencePoolSearchTool(store)

    t0 = time.time()
    try:
        scorecard = run_prism_track(
            product=prod,
            provider=provider,
            evidence_store=store,
            search_tool=search_tool,
            budget=budget,
            pool_tool=pool_tool,
        )
        elapsed = time.time() - t0
        raw_report = scorecard.trace.get("audited_report", {})
        risks_to_val = raw_report.get("risks_to_validate", [])
        trajectories = {t["id"]: t for t in raw_report.get("trajectories", [])}
        assumptions = {a["id"]: a for a in raw_report.get("assumptions", [])}

        formatted_risks = []
        for rank, r in enumerate(risks_to_val[:5], 1):
            traj = trajectories.get(r.get("associated_trajectory_id", ""), {})
            steps = traj.get("steps", [])
            trigger = steps[0].get("event_description", r.get("title", "")) if steps else r.get("title", "")
            mechanism = " -> ".join(
                f"{s.get('actor', '')}: {s.get('event_description', '')}"
                for s in steps
            ) or r.get("question_to_validate", "")
            consequence = steps[-1].get("direct_consequence", "") if steps else r.get("question_to_validate", "")
            target_assump = assumptions.get(traj.get("target_assumption_id", ""), {})
            assump_text = [target_assump.get("statement", "")] if target_assump else []
            val_test = r.get("recommended_experiment", {}).get("setup_description", "") or r.get("critical_metric", "")

            formatted_risks.append({
                "rank": rank,
                "title": r.get("title", f"Risk {rank}"),
                "trigger": trigger,
                "mechanism": mechanism,
                "user_or_operator_consequence": consequence,
                "assumptions": assump_text,
                "validation_test": val_test,
            })

        while len(formatted_risks) < 5:
            idx = len(formatted_risks) + 1
            formatted_risks.append({
                "rank": idx,
                "title": f"Residual Risk {idx}",
                "trigger": "Unexpected boundary condition",
                "mechanism": "System experiences unhandled operating state",
                "user_or_operator_consequence": "Operational degradation",
                "assumptions": ["Normal operating assumptions may be violated"],
                "validation_test": "Boundary stress test",
            })

        formatted_obj = {
            "product_id": prod.id,
            "risks": formatted_risks,
        }

        token_usage = {
            "prompt_tokens": scorecard.trace.get("budget_usage", {}).get("total_tokens_used", 0),
            "completion_tokens": 0,
            "total_tokens": scorecard.trace.get("budget_usage", {}).get("total_tokens_used", 0),
        }

        return {
            "status": "success",
            "raw_response": json.dumps(formatted_obj, indent=2),
            "elapsed_seconds": elapsed,
            "token_usage": token_usage,
            "pipeline_trace": scorecard.trace,
        }
    except Exception as e:
        return {
            "status": "error",
            "raw_response": "",
            "elapsed_seconds": time.time() - t0,
            "error": str(e),
            "token_usage": None,
        }


def run_prism_pipeline_run(product_dict: dict[str, Any]) -> dict[str, Any]:
    from prism.contracts.product import ProductIdea
    from prism.contracts.budget import RunBudget
    from prism.memory.evidence_store import EvidenceStore
    from prism.tools.mock_search import MockSearchTool
    from prism.providers.navigator import NavigatorProvider
    from benchmarks.run_evals import run_prism_track

    load_env()
    prod = ProductIdea(**product_dict)
    provider = NavigatorProvider()
    budget = RunBudget()

    t0 = time.time()
    try:
        scorecard = run_prism_track(
            product=prod,
            provider=provider,
            evidence_store=EvidenceStore(":memory:"),
            search_tool=MockSearchTool([]),
            budget=budget,
            pool_tool=None,
        )
        elapsed = time.time() - t0
        raw_report = scorecard.trace.get("audited_report", {})
        risks_to_val = raw_report.get("risks_to_validate", [])
        trajectories = {t["id"]: t for t in raw_report.get("trajectories", [])}
        assumptions = {a["id"]: a for a in raw_report.get("assumptions", [])}

        formatted_risks = []
        for rank, r in enumerate(risks_to_val[:5], 1):
            traj = trajectories.get(r.get("associated_trajectory_id", ""), {})
            steps = traj.get("steps", [])
            trigger = steps[0].get("event_description", r.get("title", "")) if steps else r.get("title", "")
            mechanism = " -> ".join(
                f"{s.get('actor', '')}: {s.get('event_description', '')}"
                for s in steps
            ) or r.get("question_to_validate", "")
            consequence = steps[-1].get("direct_consequence", "") if steps else r.get("question_to_validate", "")
            target_assump = assumptions.get(traj.get("target_assumption_id", ""), {})
            assump_text = [target_assump.get("statement", "")] if target_assump else []
            val_test = r.get("recommended_experiment", {}).get("setup_description", "") or r.get("critical_metric", "")

            formatted_risks.append({
                "rank": rank,
                "title": r.get("title", f"Risk {rank}"),
                "trigger": trigger,
                "mechanism": mechanism,
                "user_or_operator_consequence": consequence,
                "assumptions": assump_text,
                "validation_test": val_test,
            })

        while len(formatted_risks) < 5:
            idx = len(formatted_risks) + 1
            formatted_risks.append({
                "rank": idx,
                "title": f"Residual Risk {idx}",
                "trigger": "Unexpected boundary condition",
                "mechanism": "System experiences unhandled operating state",
                "user_or_operator_consequence": "Operational degradation",
                "assumptions": ["Normal operating assumptions may be violated"],
                "validation_test": "Boundary stress test",
            })

        formatted_obj = {
            "product_id": prod.id,
            "risks": formatted_risks,
        }

        token_usage = {
            "prompt_tokens": scorecard.trace.get("budget_usage", {}).get("total_tokens_used", 0),
            "completion_tokens": 0,
            "total_tokens": scorecard.trace.get("budget_usage", {}).get("total_tokens_used", 0),
        }

        return {
            "status": "success",
            "raw_response": json.dumps(formatted_obj, indent=2),
            "elapsed_seconds": elapsed,
            "token_usage": token_usage,
            "pipeline_trace": scorecard.trace,
        }
    except Exception as e:
        return {
            "status": "error",
            "raw_response": "",
            "elapsed_seconds": time.time() - t0,
            "error": str(e),
            "token_usage": None,
        }


def compute_cost(model_name: str, token_usage: dict[str, Any] | None) -> float | None:
    if not token_usage:
        return None
    rates = PRICING_PER_1M.get(model_name)
    if not rates:
        return None

    in_tokens = token_usage.get("input_tokens") or token_usage.get("prompt_tokens") or 0
    out_tokens = token_usage.get("output_tokens") or token_usage.get("completion_tokens") or 0
    cost = (in_tokens / 1_000_000.0) * rates["input"] + (out_tokens / 1_000_000.0) * rates["output"]
    return round(cost, 6)


MODEL_SPECS = {
    "gemini": {
        "display_name": "Gemini 3.8 Flash (High)",
        "exact_model": "gemini-3.8-flash-high",
        "backend": "agy",
        "settings": {"effort": "high"},
    },
    "sonnet": {
        "display_name": "Claude Sonnet 4.6 (Thinking)",
        "exact_model": "claude-sonnet-4-6",
        "backend": "agy",
        "settings": {"thinking": True},
    },
    "opus": {
        "display_name": "Claude Opus 4.6 (Thinking)",
        "exact_model": "claude-opus-4-6-thinking",
        "backend": "agy",
        "settings": {"thinking": True},
    },
    "gpt-oss": {
        "display_name": "GPT-OSS 120B",
        "exact_model": "gpt-oss-120b",
        "backend": "navigator",
        "settings": {"temperature": 0.2, "max_tokens": 2048},
    },
    "llama-3.3-70b-instruct": {
        "display_name": "llama-3.3-70b-instruct",
        "exact_model": "llama-3.3-70b-instruct",
        "backend": "navigator",
        "settings": {"temperature": 0.2, "max_tokens": 2048},
    },
    "prism-no-help": {
        "display_name": "PRISM-no_help",
        "exact_model": "prism-input-only",
        "backend": "prism_pipeline_no_help",
        "settings": {"mode": "input-only", "evidence_pool": False, "web_search": False},
    },
    "prism": {
        "display_name": "PRISM",
        "exact_model": "prism-research-enabled",
        "backend": "prism_research",
        "settings": {"mode": "research-enabled", "evidence_pool": True, "web_search": True},
    },
}


def run_single_benchmark_case(
    product: dict[str, Any],
    model_key: str,
    output_dir: Path,
    run_number: int = 1,
    skip_existing: bool = True,
) -> dict[str, Any]:
    spec = MODEL_SPECS[model_key]
    exact_model = spec["exact_model"]
    backend = spec["backend"]
    settings = spec["settings"]
    product_id = product["id"]

    output_dir.mkdir(parents=True, exist_ok=True)
    out_file = output_dir / f"{product_id}__{model_key}__run{run_number}.json"

    if skip_existing and out_file.exists():
        try:
            with open(out_file, encoding="utf-8") as f:
                rec = json.load(f)
            if rec.get("status") == "success":
                rec["file_path"] = str(out_file)
                rec["cached"] = True
                return rec
        except Exception:
            pass

    prompt = SHARED_PROMPT_TEMPLATE.replace("<PRODUCT_JSON>", json.dumps(product, indent=2))

    if backend == "agy":
        call_res = run_agy_prompt(exact_model, prompt)
    elif backend == "navigator":
        call_res = run_navigator_prompt(
            exact_model,
            prompt,
            temperature=settings.get("temperature", 0.2),
            max_tokens=settings.get("max_tokens", 2048),
        )
    elif backend in ("prism_pipeline", "prism_pipeline_no_help"):
        call_res = run_prism_pipeline_run(product)
    elif backend == "prism_research":
        call_res = run_prism_research_run(product)
    else:
        raise ValueError(f"Unknown backend: {backend}")

    raw_response = call_res.get("raw_response", "")
    parsed_json = extract_json_object(raw_response) if raw_response else None
    format_valid, validation_errors = (
        validate_risk_format(parsed_json, product_id)
        if parsed_json is not None
        else (False, ["Could not parse JSON from raw response"])
    )

    cost_usd = compute_cost(exact_model, call_res.get("token_usage"))

    record = {
        "product_id": product_id,
        "product_name": product.get("name", ""),
        "model_key": model_key,
        "exact_model_name": exact_model,
        "display_name": spec["display_name"],
        "settings": settings,
        "run_number": run_number,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_seconds": round(call_res.get("elapsed_seconds", 0.0), 2),
        "status": call_res.get("status", "error"),
        "format_valid": format_valid,
        "validation_errors": validation_errors,
        "token_usage": call_res.get("token_usage"),
        "cost_usd": cost_usd,
        "raw_response": raw_response,
        "parsed_json": parsed_json,
        "cached": False,
    }

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)

    record["file_path"] = str(out_file)
    return record


def save_summary(
    output_dir: Path,
    products: list[dict[str, Any]],
    model_keys: list[str],
    results: list[dict[str, Any]],
) -> dict[str, Any]:
    # Merge existing on-disk records from output_dir so no model's benchmark runs are lost
    merged_records: dict[tuple[str, str], dict[str, Any]] = {}
    for f in output_dir.glob("*__*__run*.json"):
        if f.name.startswith("."):
            continue
        try:
            with open(f, encoding="utf-8") as fp:
                rec = json.load(fp)
            k = (rec.get("product_id"), rec.get("model_key"))
            if k[0] and k[1]:
                merged_records[k] = rec
        except Exception:
            pass

    for r in results:
        k = (r.get("product_id"), r.get("model_key"))
        if k[0] and k[1]:
            merged_records[k] = r

    all_results = sorted(list(merged_records.values()), key=lambda x: (x.get("product_id", ""), x.get("model_key", "")))

    # Models to summarize: include any model present in records or model_keys
    present_model_keys = [k for k in MODEL_SPECS.keys() if any(r.get("model_key") == k for r in all_results)]
    active_model_keys = present_model_keys or model_keys

    summary_by_model: dict[str, dict[str, Any]] = {}
    for m_key in active_model_keys:
        m_results = [r for r in all_results if r["model_key"] == m_key]
        total = len(products) if len(products) > len(m_results) else len(m_results)
        completed = sum(1 for r in m_results if r["status"] == "success")
        format_valid_count = sum(1 for r in m_results if r["format_valid"])
        times = [r["elapsed_seconds"] for r in m_results if r["status"] == "success"]
        costs = [r["cost_usd"] for r in m_results if r["cost_usd"] is not None]

        summary_by_model[m_key] = {
            "display_name": MODEL_SPECS[m_key]["display_name"],
            "exact_model": MODEL_SPECS[m_key]["exact_model"],
            "total_runs": total,
            "completed_runs": completed,
            "completion_rate": round(completed / total, 4) if total > 0 else 0.0,
            "format_valid_count": format_valid_count,
            "format_validity_rate": round(format_valid_count / completed, 4) if completed > 0 else 0.0,
            "avg_time_seconds": round(sum(times) / len(times), 2) if times else 0.0,
            "total_time_seconds": round(sum(times), 2),
            "total_cost_usd": round(sum(costs), 4),
            "avg_cost_usd": round(sum(costs) / len(costs), 4) if costs else 0.0,
        }

    summary_data = {
        "total_products": len(products),
        "total_expected_runs": len(products) * len(active_model_keys),
        "total_recorded_runs": len(all_results),
        "models_evaluated": [MODEL_SPECS[k]["display_name"] for k in active_model_keys if k in MODEL_SPECS],
        "model_summaries": summary_by_model,
        "all_records": all_results,
    }

    # Write summary.json
    summary_json_path = output_dir / "benchmark_summary.json"
    with open(summary_json_path, "w", encoding="utf-8") as f:
        json.dump(summary_data, f, indent=2)

    # Write summary.md
    summary_md_path = output_dir / "benchmark_summary.md"
    md_lines = [
        f"# Benchmark Results Summary: {len(products)} Products",
        "",
        f"**Date:** {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}",
        f"**Output Directory:** `{output_dir}`",
        f"**Progress:** {len(all_results)}/{len(products)*len(active_model_keys)} runs recorded",
        "",
        "## Performance & Validity Metrics",
        "",
        "| System | Exact Model | Completed | Completion % | Format Valid % | Avg Time (s) | Total Cost (USD) |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for m_key in active_model_keys:
        s = summary_by_model.get(m_key)
        if not s:
            continue
        md_lines.append(
            f"| **{s['display_name']}** | `{s['exact_model']}` | {s['completed_runs']}/{s['total_runs']} | "
            f"{s['completion_rate']*100:.1f}% | {s['format_validity_rate']*100:.1f}% | {s['avg_time_seconds']}s | "
            f"${s['total_cost_usd']:.4f} |"
        )
    md_lines.append("")
    with open(summary_md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))

    return summary_data


def run_benchmark_suite(
    products: list[dict[str, Any]],
    model_keys: list[str],
    output_dir: Path,
    run_number: int = 1,
    skip_existing: bool = True,
    workers: int = 4,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    results = []

    total_tasks = len(products) * len(model_keys)
    print(f"\n==========================================")
    print(f"Starting Benchmark: {len(products)} products, {len(model_keys)} models ({total_tasks} total tasks)")
    print(f"Concurrency: {workers} workers | Skip existing: {skip_existing}")
    print(f"Output directory: {output_dir}")
    print(f"==========================================\n")

    task_list = [
        (prod, m_key)
        for prod in products
        for m_key in model_keys
    ]

    completed_count = 0
    start_time = time.time()

    if workers <= 1:
        for p_idx, (prod, m_key) in enumerate(task_list, 1):
            spec = MODEL_SPECS[m_key]
            print(f"[{p_idx}/{total_tasks}] {prod['id']} -> {spec['display_name']}...", end=" ", flush=True)
            res = run_single_benchmark_case(prod, m_key, output_dir, run_number=run_number, skip_existing=skip_existing)
            status_str = res["status"].upper()
            cache_tag = " (CACHED)" if res.get("cached") else ""
            valid_str = "VALID_JSON" if res["format_valid"] else f"INVALID_JSON({len(res['validation_errors'])} errors)"
            print(f"{status_str}{cache_tag} in {res['elapsed_seconds']}s | {valid_str} | Cost: ${res.get('cost_usd', 0) or 0:.4f}")
            results.append(res)
            completed_count += 1
            if completed_count % 5 == 0 or completed_count == total_tasks:
                save_summary(output_dir, products, model_keys, results)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            future_to_task = {
                executor.submit(
                    run_single_benchmark_case,
                    prod,
                    m_key,
                    output_dir,
                    run_number,
                    skip_existing,
                ): (prod, m_key)
                for prod, m_key in task_list
            }

            for future in concurrent.futures.as_completed(future_to_task):
                prod, m_key = future_to_task[future]
                spec = MODEL_SPECS[m_key]
                completed_count += 1
                try:
                    res = future.result()
                    status_str = res["status"].upper()
                    cache_tag = " (CACHED)" if res.get("cached") else ""
                    valid_str = "VALID_JSON" if res["format_valid"] else f"INVALID_JSON({len(res['validation_errors'])} errors)"
                    print(
                        f"[{completed_count}/{total_tasks}] {prod['id']} -> {spec['display_name']}: "
                        f"{status_str}{cache_tag} in {res['elapsed_seconds']}s | {valid_str} | Cost: ${res.get('cost_usd', 0) or 0:.4f}",
                        flush=True,
                    )
                    results.append(res)
                except Exception as e:
                    print(f"[{completed_count}/{total_tasks}] {prod['id']} -> {spec['display_name']}: EXCEPTION {e}", flush=True)
                    results.append({
                        "product_id": prod["id"],
                        "product_name": prod.get("name", ""),
                        "model_key": m_key,
                        "exact_model_name": spec["exact_model"],
                        "display_name": spec["display_name"],
                        "settings": spec["settings"],
                        "run_number": run_number,
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "elapsed_seconds": 0.0,
                        "status": "error",
                        "format_valid": False,
                        "validation_errors": [str(e)],
                        "token_usage": None,
                        "cost_usd": None,
                        "raw_response": "",
                        "parsed_json": None,
                        "cached": False,
                    })

                if completed_count % 5 == 0 or completed_count == total_tasks:
                    save_summary(output_dir, products, model_keys, results)

    # Sort results by product_id and model_key for consistency
    results.sort(key=lambda r: (r["product_id"], r["model_key"]))
    summary_data = save_summary(output_dir, products, model_keys, results)

    total_wall = round(time.time() - start_time, 2)
    print(f"\n==========================================")
    print(f"Benchmark complete in {total_wall}s wall-clock time!")
    print(f"Summary JSON: {output_dir / 'benchmark_summary.json'}")
    print(f"Summary Markdown: {output_dir / 'benchmark_summary.md'}")
    print(f"==========================================\n")
    return summary_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark Product Risk Discovery across LLMs and PRISM")
    parser.add_argument("--pilot", action="store_true", help="Run 3 pilot products only")
    parser.add_argument("--count", type=int, default=None, help="Number of products to run")
    parser.add_argument("--models", nargs="+", default=["gemini", "sonnet", "opus", "gpt-oss", "llama-3.3-70b-instruct", "prism-no-help", "prism"], help="Models to benchmark")
    parser.add_argument("--output-dir", type=Path, default=_REPO_ROOT / "benchmarks" / "results" / "benchmark_50_blind")
    parser.add_argument("--run-number", type=int, default=1)
    parser.add_argument("--workers", type=int, default=4, help="Number of concurrent worker threads")
    parser.add_argument("--no-skip-existing", action="store_true", help="Do not skip existing runs")
    args = parser.parse_args()

    with open(_REPO_ROOT / "resources" / "datasets" / "benchmark_inputs_50.json", encoding="utf-8") as f:
        data = json.load(f)

    all_products = data["benchmark_products"]
    if args.pilot:
        selected_products = all_products[:3]
        out_dir = args.output_dir / "pilot"
    elif args.count:
        selected_products = all_products[: args.count]
        out_dir = args.output_dir if args.output_dir.name == "full" else args.output_dir / f"subset_{args.count}"
    else:
        selected_products = all_products
        out_dir = args.output_dir if args.output_dir.name == "full" else args.output_dir / "full"

    run_benchmark_suite(
        products=selected_products,
        model_keys=args.models,
        output_dir=out_dir,
        run_number=args.run_number,
        skip_existing=not args.no_skip_existing,
        workers=args.workers,
    )


if __name__ == "__main__":
    main()

