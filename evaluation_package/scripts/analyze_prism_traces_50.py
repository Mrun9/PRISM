"""Audit PRISM's native trajectories across the preserved and rerun traces.

This is a trace study, not a five-risk export or a paired cohort comparison.
P01-P15 are new run-2 research executions; P16-P50 are preserved run-1 traces.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
FULL = ROOT / "benchmarks/results/benchmark_50_blind/full"
OUT = ROOT / "evaluation_package/data/prism_native_trace_50.json"
INPUTS = ROOT / "resources/datasets/benchmark_inputs_50.json"
MANIFEST = FULL / "consolidated/validation_report.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_trace(pid: str, rerun: bool) -> tuple[Path, dict[str, Any]]:
    parent = FULL / ("traces/prism/rerun2" if rerun else "traces/prism")
    paths = sorted(parent.glob(f"{pid}__attempt*.json"))
    valid = []
    for path in paths:
        trace = json.loads(path.read_text(encoding="utf-8"))
        if trace.get("validation_status") == "valid":
            valid.append((path, trace))
    if len(valid) != 1:
        raise ValueError(f"Expected one valid trace for {pid}; found {len(valid)}")
    return valid[0]


def main() -> None:
    products = json.loads(INPUTS.read_text(encoding="utf-8"))["benchmark_products"]
    if len(products) != 50:
        raise ValueError("Expected 50 product briefs")
    originals = json.loads(MANIFEST.read_text(encoding="utf-8"))["original_file_sha256"]
    for product in products[:15]:
        path = FULL / f"{product['id']}__prism__run1.json"
        if sha(path) != originals[str(path.relative_to(ROOT))]:
            raise ValueError(f"Original result changed: {product['id']}")

    per_product = {}
    statuses: Counter[str] = Counter()
    verdicts: Counter[str] = Counter()
    trajectories = steps = cited_steps = multi = zero_web = 0
    pages = pool_leads = selected = rejected = fetch_errors = 0
    grounding = []
    for index, product in enumerate(products):
        pid = product["id"]
        rerun = index < 15
        path, trace = load_trace(pid, rerun)
        pt = trace["pipeline_trace"]
        report = pt["audited_report"]
        trajs = report["failure_trajectories"]
        if report.get("product_id") != pid or not trajs:
            raise ValueError(f"Invalid report: {pid}")
        steps_here = sum(len(t["steps"]) for t in trajs)
        multi_here = sum(len(t["steps"]) >= 2 for t in trajs)
        cited_here = sum(bool(s.get("supporting_passage_ids")) for t in trajs for s in t["steps"])
        web_here = len(pt.get("web_sources", []))
        pool_here = len(pt.get("pool_sources", []))
        statuses[pt.get("status", "unknown")] += 1
        verdicts.update(v.get("verdict", "unknown") for v in pt.get("claim_verifications", []))
        trajectories += len(trajs)
        steps += steps_here
        cited_steps += cited_here
        multi += multi_here
        pages += web_here
        pool_leads += pool_here
        zero_web += web_here == 0
        selected += len(pt.get("selected_passages", []))
        rejected += len(pt.get("rejected_passages", []))
        fetch_errors += len(pt.get("web_search_errors", []))
        grounding.append(float(report.get("grounding_rate", 0)))
        per_product[pid] = {
            "run_number": 2 if rerun else 1,
            "trace_path": str(path.relative_to(ROOT)),
            "trace_sha256": sha(path),
            "pipeline_status": pt.get("status"),
            "trajectories": len(trajs),
            "multi_step_trajectories": multi_here,
            "steps": steps_here,
            "steps_with_passage_ids": cited_here,
            "web_pages": web_here,
            "pool_leads": pool_here,
            "grounding_rate": report.get("grounding_rate"),
        }

    summary = {
        "scope": "PRISM native audited trajectories; no five-risk export",
        "run_provenance": {"P01-P15": "research rerun 2", "P16-P50": "research run 1"},
        "n_products": len(products),
        "n_original_files_verified": 15,
        "n_trajectories": trajectories,
        "n_multi_step_trajectories": multi,
        "multi_step_trajectory_rate": round(multi / trajectories, 4),
        "n_steps": steps,
        "n_steps_with_passage_ids": cited_steps,
        "step_citation_rate": round(cited_steps / steps, 4),
        "pipeline_statuses": dict(statuses),
        "web_pages": pages,
        "zero_web_products": zero_web,
        "pool_leads": pool_leads,
        "selected_passages": selected,
        "rejected_passages": rejected,
        "fetch_errors": fetch_errors,
        "claim_verdicts": dict(verdicts),
        "mean_audited_grounding_rate": round(mean(grounding), 4),
        "per_product": per_product,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "per_product"}, indent=2))


if __name__ == "__main__":
    main()
