"""Deterministic Heuristic Judge for Product Risk Discovery Benchmarks.

Evaluates saved risk discovery runs across 5 algorithmic dimensions:
1. Causal Mechanism Depth: Causal transition markers, step count, compounding cascade depth.
2. Validation Test Falsifiability: Empirical action verbs, quantitative units/metrics, falsification criteria.
3. Taxonomy Diversity: Shannon entropy and dimension coverage across the 6 PRISM risk dimensions.
4. Specificity & Entity Grounding: Grounding in brief components/features, penalty for generic platitudes.
5. Structural Separation: Triad distinction (Trigger != Mechanism != Consequence).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# Causal transition markers
CAUSAL_MARKERS = [
    r"->",
    r"-->",
    r"\bleads?\s+to\b",
    r"\bleading\s+to\b",
    r"\bcaus(?:ing|es|ed)\b",
    r"\bresult(?:ing|s|ed)\s+in\b",
    r"\bwhich\s+(?:triggers?|causes?|results?\s+in)\b",
    r"\bthereby\b",
    r"\bconsequently\b",
    r"\bsubsequently\b",
    r"\bin\s+turn\b",
    r"\bfails?\s+to\b",
    r"\bstalls?\b",
    r"\bprevents?\b",
    r"\bcascades?\b",
    r"\btrigger(?:ing|s|ed)\b",
    r"\bcollapses?\b",
    r"\bdeplet(?:ing|es|ed)\b",
]
CAUSAL_REGEX = re.compile("|".join(CAUSAL_MARKERS), re.IGNORECASE)

# Empirical testing verbs
EMPIRICAL_VERBS = [
    r"\bmeasure\b",
    r"\bsimulate\b",
    r"\bstress\s+test\b",
    r"\binject\b",
    r"\blog\b",
    r"\bbenchmark\b",
    r"\bdisconnect\b",
    r"\bthermal\s+cycle\b",
    r"\bdischarge\b",
    r"\bmonitor\b",
    r"\brecord\b",
    r"\bverify\b",
    r"\bcompare\b",
    r"\bsubject\s+to\b",
    r"\binduce\b",
    r"\baudit\b",
    r"\btest\b",
    r"\bplace\b",
    r"\bexpose\b",
    r"\bcalibrate\b",
    r"\bcalculate\b",
    r"\bdetect\b",
]
VERB_REGEX = re.compile("|".join(EMPIRICAL_VERBS), re.IGNORECASE)

# Quantitative units and physical metrics
METRIC_PATTERNS = [
    r"\b\d+\s*(?:h|hr|hours?|days?|weeks?|months?|cycles?|steps?)\b",
    r"\b\d+\s*(?:°c|°f|celsius|fahrenheit|degrees?)\b",
    r"\b\d+\s*(?:psi|bar|kpa|torr)\b",
    r"\b\d+\s*(?:v|volts?|mv|mah|ah|amps?|ma|watts?|w)\b",
    r"\b\d+\s*(?:ms|sec|seconds?|minutes?|min)\b",
    r"\b\d+\s*(?:%|percent)\b",
    r"\b\d+\s*(?:db|dbm)\b",
    r"\b\d+\s*(?:kb|mb|gb|kbps|mbps)\b",
    r"\bpacket\s+loss\b",
    r"\blatency\b",
    r"\bthreshold\b",
    r"\btorque\b",
    r"\bvoltage\b",
    r"\bcurrent\b",
    r"\bresistance\b",
    r"\brate\b",
]
METRIC_REGEX = re.compile("|".join(METRIC_PATTERNS), re.IGNORECASE)

# Generic fluff / platitude patterns
FLUFF_PATTERNS = [
    r"\busers?\s+(?:might|may|could)\s+(?:be\s+unhappy|dislike|lose\s+interest)\b",
    r"\bthe\s+system\s+(?:might|may|could)\s+fail\b",
    r"\bunexpected\s+errors?\s+may\s+occur\b",
    r"\bcould\s+be\s+buggy\b",
    r"\bensure\s+(?:good\s+)?quality\b",
    r"\bask\s+users?\b",
    r"\bsurvey\s+customers?\b",
    r"\bbe\s+careful\b",
]
FLUFF_REGEX = re.compile("|".join(FLUFF_PATTERNS), re.IGNORECASE)

# 6 PRISM Risk Taxonomy Dimensions
TAXONOMY_KEYWORDS = {
    "HARDWARE_PHYSICAL": re.compile(
        r"\b(?:battery|thermal|sensor|hardware|voltage|freeze|freezing|water|wear|humidity|motor|physical|mechanical|heat|seal|corrosion|leak|valve|torque|sub-zero|gear|wire|moisture)\b",
        re.IGNORECASE,
    ),
    "SOFTWARE_NETWORK": re.compile(
        r"\b(?:network|api|timeout|sync|latency|cloud|firmware|disconnect|packet|bluetooth|wi-fi|wifi|server|database|app|os|push\s+notification|gateway|rf\s+signal|do\s+not\s+disturb|suppression)\b",
        re.IGNORECASE,
    ),
    "USER_BEHAVIORAL": re.compile(
        r"\b(?:fatigue|ignore|dismiss|confuse|habit|override|forget|abandon|friction|annoy|nuisance|reluctance|behavior|user\s+error|alert\s+fatigue|overlook|misunderstand|neglect)\b",
        re.IGNORECASE,
    ),
    "OPERATIONS_LOGISTICS": re.compile(
        r"\b(?:installation|plumber|support|replacement|delivery|technician|maintenance|shipping|inventory|servicing|dispatch|field|contractor|lockbox|carrier|courier|pickup)\b",
        re.IGNORECASE,
    ),
    "ECONOMIC_MARKET": re.compile(
        r"\b(?:cost|churn|subscription|refund|liability|unwilling|competitor|price|revenue|economic|billing|fee|dispute|chargeback|expensive)\b",
        re.IGNORECASE,
    ),
    "REGULATORY_SAFETY": re.compile(
        r"\b(?:compliance|fda|fcc|hazard|pii|privacy|certif|safety|legal|injury|osha|gdpr|code\s+violation|recall|spoilage|food\s+safety|toxicity|danger|electric\s+shock)\b",
        re.IGNORECASE,
    ),
}


def score_causal_depth(mechanism: str) -> dict[str, Any]:
    text = mechanism.strip()
    words = text.split()
    word_count = len(words)
    if word_count == 0:
        return {"score": 0.0, "steps": 0, "cascading": False}

    matches = CAUSAL_REGEX.findall(text)
    match_count = len(matches)
    # Estimate causal steps: 1 base event + number of distinct transitions (capped at 4)
    step_count = min(4, 1 + match_count)
    cascading = step_count >= 2

    # Score component: steps (up to 4 -> 0.70) + word length density (up to 30 words -> 0.30)
    step_score = min(1.0, (step_count - 1) / 3.0) if step_count > 1 else 0.25
    length_score = min(1.0, word_count / 30.0)
    score = (0.70 * step_score + 0.30 * length_score) * 100.0

    return {
        "score": round(score, 2),
        "steps": step_count,
        "cascading": cascading,
        "causal_matches": match_count,
        "word_count": word_count,
    }


def score_validation_test(test_str: str) -> dict[str, Any]:
    text = test_str.strip()
    words = text.split()
    word_count = len(words)
    if word_count == 0:
        return {"score": 0.0, "has_verb": False, "has_metric": False}

    verbs_found = len(VERB_REGEX.findall(text))
    metrics_found = len(METRIC_REGEX.findall(text))
    fluff_found = len(FLUFF_REGEX.findall(text))

    has_verb = verbs_found > 0
    has_metric = metrics_found > 0

    base_score = 0.0
    if has_verb:
        base_score += 0.45
    if has_metric:
        base_score += 0.45
    if word_count >= 12:
        base_score += 0.10

    if fluff_found > 0:
        base_score = max(0.0, base_score - 0.40)

    score = min(1.0, base_score) * 100.0

    return {
        "score": round(score, 2),
        "has_verb": has_verb,
        "has_metric": has_metric,
        "verbs_count": verbs_found,
        "metrics_count": metrics_found,
        "fluff_count": fluff_found,
    }


def score_taxonomy_diversity(risks: list[dict[str, Any]]) -> dict[str, Any]:
    category_counts = {cat: 0 for cat in TAXONOMY_KEYWORDS}

    for r in risks:
        full_text = f"{r.get('title', '')} {r.get('trigger', '')} {r.get('mechanism', '')} {r.get('user_or_operator_consequence', '')}"
        matched_any = False
        for cat, regex in TAXONOMY_KEYWORDS.items():
            if regex.search(full_text):
                category_counts[cat] += 1
                matched_any = True
        if not matched_any:
            category_counts["HARDWARE_PHYSICAL"] += 1

    total = sum(category_counts.values())
    covered = sum(1 for c in category_counts.values() if c > 0)
    coverage_ratio = covered / 6.0

    if total <= 1:
        shannon_entropy = 0.0
        normalized_entropy = 0.0
    else:
        entropy = 0.0
        for c in category_counts.values():
            if c > 0:
                p = c / float(total)
                entropy -= p * math.log(p)
        shannon_entropy = entropy
        normalized_entropy = entropy / math.log(6.0)

    # Diversity score combines normalized entropy (60%) and coverage ratio (40%)
    score = (0.60 * normalized_entropy + 0.40 * coverage_ratio) * 100.0

    return {
        "score": round(score, 2),
        "covered_categories": covered,
        "coverage_ratio": round(coverage_ratio, 4),
        "shannon_entropy": round(shannon_entropy, 4),
        "normalized_entropy": round(normalized_entropy, 4),
        "category_counts": category_counts,
    }


def score_specificity_and_grounding(risk: dict[str, Any], product_brief: dict[str, Any]) -> dict[str, Any]:
    title = risk.get("title", "")
    mech = risk.get("mechanism", "")
    risk_text = f"{title} {mech}".lower()

    # Extract brief keywords
    brief_tokens = set()
    for field in ("name", "description", "one_liner", "operational_context"):
        val = product_brief.get(field)
        if isinstance(val, str):
            for word in re.findall(r"[a-z0-9]{4,}", val.lower()):
                brief_tokens.add(word)

    features = product_brief.get("features", [])
    if isinstance(features, list):
        for f in features:
            if isinstance(f, dict):
                for w in re.findall(r"[a-z0-9]{4,}", str(f.get("name", "")).lower()):
                    brief_tokens.add(w)
                for dep in f.get("critical_dependencies", []):
                    for w in re.findall(r"[a-z0-9]{4,}", str(dep).lower()):
                        brief_tokens.add(w)

    matches = sum(1 for tok in brief_tokens if tok in risk_text)
    overlap_ratio = min(1.0, matches / 3.0)  # matching 3+ brief tokens gives full overlap score

    fluff = 1.0 if FLUFF_REGEX.search(risk_text) else 0.0
    score = max(0.0, (0.80 * overlap_ratio + 0.20 * (1.0 - fluff))) * 100.0

    return {
        "score": round(score, 2),
        "brief_token_matches": matches,
        "is_fluff": fluff > 0,
    }


def score_triad_separation(risk: dict[str, Any]) -> dict[str, Any]:
    trigger = set(re.findall(r"[a-z0-9]{3,}", risk.get("trigger", "").lower()))
    mech = set(re.findall(r"[a-z0-9]{3,}", risk.get("mechanism", "").lower()))
    conseq = set(re.findall(r"[a-z0-9]{3,}", risk.get("user_or_operator_consequence", "").lower()))

    def jaccard(s1: set, s2: set) -> float:
        if not s1 or not s2:
            return 0.0
        return len(s1 & s2) / float(len(s1 | s2))

    j_tm = jaccard(trigger, mech)
    j_mc = jaccard(mech, conseq)
    avg_jaccard = (j_tm + j_mc) / 2.0

    # Low Jaccard = distinct separation = good
    sep_score = max(0.0, 1.0 - (avg_jaccard / 0.60)) * 100.0

    return {
        "score": round(sep_score, 2),
        "avg_overlap": round(avg_jaccard, 4),
    }


def evaluate_single_run(record: dict[str, Any], product_brief: dict[str, Any]) -> dict[str, Any]:
    parsed = record.get("parsed_json") or {}
    risks = parsed.get("risks", [])

    if not risks or len(risks) != 5:
        return {
            "product_id": record.get("product_id"),
            "model_key": record.get("model_key"),
            "valid": False,
            "composite_score": 0.0,
            "causal_depth_score": 0.0,
            "test_falsifiability_score": 0.0,
            "taxonomy_diversity_score": 0.0,
            "specificity_score": 0.0,
            "structural_separation_score": 0.0,
            "avg_steps": 0.0,
            "cascading_ratio": 0.0,
        }

    causal_results = [score_causal_depth(r.get("mechanism", "")) for r in risks]
    test_results = [score_validation_test(r.get("validation_test", "")) for r in risks]
    spec_results = [score_specificity_and_grounding(r, product_brief) for r in risks]
    triad_results = [score_triad_separation(r) for r in risks]
    tax_result = score_taxonomy_diversity(risks)

    avg_causal = sum(c["score"] for c in causal_results) / 5.0
    avg_steps = sum(c["steps"] for c in causal_results) / 5.0
    cascading_ratio = sum(1 for c in causal_results if c["cascading"]) / 5.0

    avg_test = sum(t["score"] for t in test_results) / 5.0
    avg_spec = sum(s["score"] for s in spec_results) / 5.0
    avg_triad = sum(tr["score"] for tr in triad_results) / 5.0
    tax_score = tax_result["score"]

    quant_metric_rate = sum(1 for t in test_results if t["has_metric"]) / 5.0
    fluff_rate = sum(1 for s in spec_results if s["is_fluff"]) / 5.0
    elapsed_seconds = float(record.get("elapsed_seconds") or 0.0)
    cost_usd = float(record.get("cost_usd") or 0.0)

    # Composite Heuristic Index (weights: Causal 30%, Test 25%, Specificity 20%, Taxonomy 15%, Structure 10%)
    composite = (
        0.30 * avg_causal
        + 0.25 * avg_test
        + 0.20 * avg_spec
        + 0.15 * tax_score
        + 0.10 * avg_triad
    )

    return {
        "product_id": record.get("product_id"),
        "model_key": record.get("model_key"),
        "valid": True,
        "composite_score": round(composite, 2),
        "causal_depth_score": round(avg_causal, 2),
        "test_falsifiability_score": round(avg_test, 2),
        "taxonomy_diversity_score": round(tax_score, 2),
        "specificity_score": round(avg_spec, 2),
        "structural_separation_score": round(avg_triad, 2),
        "avg_steps": round(avg_steps, 2),
        "cascading_ratio": round(cascading_ratio, 4),
        "quant_metric_rate": round(quant_metric_rate, 4),
        "fluff_rate": round(fluff_rate, 4),
        "covered_categories": tax_result["covered_categories"],
        "elapsed_seconds": round(elapsed_seconds, 2),
        "cost_usd": round(cost_usd, 6),
        "entropy": tax_result["normalized_entropy"],
        "coverage_ratio": tax_result["coverage_ratio"],
    }


def run_heuristic_evaluation(
    results_dir: Path,
    briefs_path: Path,
    target_product_ids: list[str] | None = None,
    output_prefix: str = "heuristic_judge_scores",
) -> dict[str, Any]:
    with open(briefs_path, encoding="utf-8") as fp:
        briefs_data = json.load(fp)
    briefs_by_id = {b["id"]: b for b in briefs_data.get("benchmark_products", [])}

    scored_records = []
    for f in sorted(results_dir.glob("*__*__run*.json")):
        if f.name.startswith("."):
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if data.get("status") != "success":
                continue
            pid = data.get("product_id")
            if target_product_ids is not None and pid not in target_product_ids:
                continue
            brief = briefs_by_id.get(pid, {})
            score_dict = evaluate_single_run(data, brief)
            scored_records.append(score_dict)
        except Exception as e:
            print(f"Error evaluating {f}: {e}")

    # Group and aggregate by model_key
    model_keys = ["prism", "prism-no-help", "llama-3.3-70b-instruct", "gemini", "gpt-oss", "sonnet", "opus"]
    from benchmarks.run_benchmark_50 import MODEL_SPECS

    model_aggregates = {}
    for m in model_keys:
        m_scores = [s for s in scored_records if s["model_key"] == m]
        if not m_scores:
            continue
        n = len(m_scores)
        comp = sum(s["composite_score"] for s in m_scores) / float(n)
        caus = sum(s["causal_depth_score"] for s in m_scores) / float(n)
        test = sum(s["test_falsifiability_score"] for s in m_scores) / float(n)
        tax = sum(s["taxonomy_diversity_score"] for s in m_scores) / float(n)
        spec = sum(s["specificity_score"] for s in m_scores) / float(n)
        triad = sum(s["structural_separation_score"] for s in m_scores) / float(n)
        steps = sum(s["avg_steps"] for s in m_scores) / float(n)
        casc = sum(s["cascading_ratio"] for s in m_scores) / float(n)
        ent = sum(s["entropy"] for s in m_scores) / float(n)
        q_metric = sum(s.get("quant_metric_rate", 0.0) for s in m_scores) / float(n)
        fluff = sum(s.get("fluff_rate", 0.0) for s in m_scores) / float(n)
        cov_cats = sum(s.get("covered_categories", 0.0) for s in m_scores) / float(n)
        elapsed = sum(s.get("elapsed_seconds", 0.0) for s in m_scores) / float(n)
        total_time = sum(s.get("elapsed_seconds", 0.0) for s in m_scores)
        cost = sum(s.get("cost_usd", 0.0) for s in m_scores) / float(n)

        model_aggregates[m] = {
            "display_name": MODEL_SPECS[m]["display_name"],
            "exact_model": MODEL_SPECS[m]["exact_model"],
            "evaluated_runs": n,
            "composite_score": round(comp, 2),
            "causal_depth_score": round(caus, 2),
            "test_falsifiability_score": round(test, 2),
            "taxonomy_diversity_score": round(tax, 2),
            "specificity_score": round(spec, 2),
            "structural_separation_score": round(triad, 2),
            "average_causal_steps": round(steps, 2),
            "cascading_ratio": round(casc, 4),
            "normalized_entropy": round(ent, 4),
            "quant_metric_rate": round(q_metric, 4),
            "fluff_rate": round(fluff, 4),
            "covered_categories": round(cov_cats, 2),
            "avg_elapsed_seconds": round(elapsed, 2),
            "total_time_seconds": round(total_time, 2),
            "avg_cost_usd": round(cost, 6),
        }

    out_json = results_dir / f"{output_prefix}.json"
    with open(out_json, "w", encoding="utf-8") as fp:
        json.dump(
            {
                "total_scored_runs": len(scored_records),
                "model_aggregates": model_aggregates,
                "scored_records": scored_records,
            },
            fp,
            indent=2,
        )

    out_md = results_dir / f"{output_prefix}.md"
    md_lines = [
        f"# Deterministic Evaluation Summary ({len(scored_records)} runs)",
        "",
        "## 1. Actual Real-World Numbers (Physical Metrics)",
        "",
        "| Rank | System | Evaluated Runs | Mean Causal Steps | Cascading Ratio (% multi-step) | Categories Covered (/6) | Quant Metric Tests (%) | Fluff Cliché Rate (%) | Avg Latency (s) | Avg Cost ($) |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    ranked = sorted(model_aggregates.items(), key=lambda kv: kv[1]["composite_score"], reverse=True)
    for rank, (m, a) in enumerate(ranked, 1):
        md_lines.append(
            f"| **{rank}** | **{a['display_name']}** | {a['evaluated_runs']} | "
            f"{a['average_causal_steps']:.2f} | {a['cascading_ratio']*100:.1f}% | "
            f"{a['covered_categories']:.2f} / 6 | {a['quant_metric_rate']*100:.1f}% | "
            f"{a['fluff_rate']*100:.1f}% | {a['avg_elapsed_seconds']:.1f}s | "
            f"${a['avg_cost_usd']:.4f} |"
        )
    md_lines.append("")

    md_lines.extend([
        "## 2. Heuristic Composite Leaderboard (0-100 Standardized)",
        "",
        "| Rank | System | Evaluated Runs | **Composite Score (0-100)** | Causal Depth | Test Falsifiability | Taxonomy Diversity | Specificity | Cascading Ratio |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])

    for rank, (m, a) in enumerate(ranked, 1):
        md_lines.append(
            f"| **{rank}** | **{a['display_name']}** | {a['evaluated_runs']} | "
            f"**{a['composite_score']:.1f}** | {a['causal_depth_score']:.1f} | "
            f"{a['test_falsifiability_score']:.1f} | {a['taxonomy_diversity_score']:.1f} | "
            f"{a['specificity_score']:.1f} | {a['cascading_ratio']*100:.1f}% |"
        )
    md_lines.append("")

    with open(out_md, "w", encoding="utf-8") as fp:
        fp.write("\n".join(md_lines))

    print(f"\nHeuristic Judge complete on {len(scored_records)} runs!")
    print(f"Summary JSON: {out_json}")
    print(f"Summary MD:   {out_md}\n")
    for rank, (m, a) in enumerate(ranked, 1):
        print(f"  #{rank}: {a['display_name']:<32} Composite: {a['composite_score']:<5} (Causal: {a['causal_depth_score']}, Test: {a['test_falsifiability_score']}, Tax: {a['taxonomy_diversity_score']})")

    return model_aggregates


def main() -> None:
    parser = argparse.ArgumentParser(description="Deterministic Heuristic Judge for Product Risk Benchmarks")
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=_REPO_ROOT / "benchmarks" / "results" / "benchmark_50_blind" / "full",
    )
    parser.add_argument(
        "--briefs",
        type=Path,
        default=_REPO_ROOT / "resources" / "datasets" / "benchmark_inputs_50.json",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=None,
        help="Number of products from the start of the dataset to evaluate",
    )
    parser.add_argument(
        "--until",
        type=str,
        default=None,
        help="Evaluate up to and including this product ID",
    )
    args = parser.parse_args()

    with open(args.briefs, encoding="utf-8") as fp:
        all_briefs = json.load(fp).get("benchmark_products", [])

    target_ids = None
    prefix = "heuristic_judge_scores"
    if args.until:
        target_ids = []
        for b in all_briefs:
            target_ids.append(b["id"])
            if b["id"] == args.until:
                break
        prefix = f"heuristic_judge_scores_{len(target_ids)}_products"
    elif args.count:
        target_ids = [b["id"] for b in all_briefs[: args.count]]
        prefix = f"heuristic_judge_scores_{args.count}_products"

    run_heuristic_evaluation(args.results_dir, args.briefs, target_product_ids=target_ids, output_prefix=prefix)


if __name__ == "__main__":
    main()
