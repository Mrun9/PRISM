"""Quantitative Metrics Suite for PRISM Benchmarking and Evaluation (TASK-6.2).

Computes:
1. Evidence Grounding Rate (%): Proportion of scenarios with audited, source-verified citations.
2. Taxonomy Diversity: Shannon entropy and dimension coverage across the 6 PRISM AssumptionCategory dimensions.
3. Compounding Failure Depth: Distribution and cascading ratio of multi-step failure trajectories (N >= 2).
4. Unverified / Flagged Scenario Rate: Audit proxy; not semantic hallucination prevalence.
5. Comparative Scorecard: Structured comparison between Baseline LLM and PRISM with formatted tables.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import Any

from pydantic import Field

from prism.contracts.assumption import Assumption, AssumptionCategory
from prism.contracts.base import PrismContract
from prism.contracts.report import StressTestReport
from prism.contracts.scenario import FailureTrajectory
from prism.memory.evidence_store import EvidenceStore
from prism.simulator.critic import ReflexionCritic, TreeCritique

ALL_CATEGORIES: tuple[AssumptionCategory, ...] = tuple(AssumptionCategory)
NUM_CATEGORIES: int = len(ALL_CATEGORIES)
MAX_ENTROPY: float = math.log(NUM_CATEGORIES)  # ln(6) ~= 1.791759


class TaxonomyDiversityResult(PrismContract):
    """Distribution and entropy metrics across the 6 PRISM risk dimensions."""

    category_counts: dict[str, int] = Field(
        default_factory=dict,
        description="Count of assumptions identified per AssumptionCategory",
    )
    covered_categories: int = Field(
        ge=0,
        le=NUM_CATEGORIES,
        description="Number of distinct categories with >= 1 assumption",
    )
    total_assumptions: int = Field(
        ge=0,
        description="Total number of evaluated assumptions",
    )
    coverage_ratio: float = Field(
        ge=0.0,
        le=1.0,
        description="Fraction of the 6 dimensions covered (covered_categories / 6.0)",
    )
    shannon_entropy: float = Field(
        ge=0.0,
        description="Shannon entropy H = -sum(p_i * ln(p_i)) across categories",
    )
    normalized_entropy: float = Field(
        ge=0.0,
        le=1.0,
        description="Normalized Shannon entropy (H / ln(6)), bounded in [0.0, 1.0]",
    )


class CompoundingDepthResult(PrismContract):
    """Causal step depth and compounding failure statistics."""

    total_trajectories: int = Field(
        ge=0,
        description="Total number of failure trajectories evaluated",
    )
    average_depth: float = Field(
        ge=0.0,
        description="Mean number of steps per failure trajectory",
    )
    max_depth: int = Field(
        ge=0,
        description="Maximum step depth observed in any trajectory",
    )
    min_depth: int = Field(
        ge=0,
        description="Minimum step depth observed in any trajectory",
    )
    cascading_ratio: float = Field(
        ge=0.0,
        le=1.0,
        description="Proportion of trajectories with multi-step causal cascades (steps >= 2)",
    )


class SystemEvaluationScorecard(PrismContract):
    """Comprehensive performance scores for a single evaluation system (PRISM or Baseline)."""

    system_name: str = Field(min_length=1)
    grounding_rate: float = Field(ge=0.0, le=1.0)
    taxonomy_entropy: float = Field(ge=0.0, le=1.0)
    category_coverage_ratio: float = Field(ge=0.0, le=1.0)
    covered_categories_count: int = Field(ge=0, le=NUM_CATEGORIES)
    average_compounding_depth: float = Field(ge=0.0)
    max_compounding_depth: int = Field(ge=0)
    cascading_failure_ratio: float = Field(ge=0.0, le=1.0)
    hallucination_rate: float = Field(ge=0.0, le=1.0)
    real_failure_recall: float | None = Field(default=None, ge=0.0, le=1.0)
    total_assumptions_or_risks: int = Field(ge=0)
    total_trajectories_or_scenarios: int = Field(ge=0)
    category_counts: dict[str, int] = Field(default_factory=dict)
    evaluation_mode: str = "live"
    trace: dict[str, Any] = Field(default_factory=dict)


class ComparativeScorecard(PrismContract):
    """Head-to-head scorecard contrasting PRISM against the Baseline LLM."""

    product_id: str = Field(min_length=1)
    product_name: str = Field(min_length=1)
    prism_scores: SystemEvaluationScorecard
    baseline_scores: SystemEvaluationScorecard

    @property
    def grounding_rate_delta(self) -> float:
        """Delta in evidence grounding rate (PRISM - Baseline)."""
        return self.prism_scores.grounding_rate - self.baseline_scores.grounding_rate

    @property
    def taxonomy_entropy_delta(self) -> float:
        """Delta in taxonomy normalized entropy (PRISM - Baseline)."""
        return self.prism_scores.taxonomy_entropy - self.baseline_scores.taxonomy_entropy

    @property
    def category_coverage_delta(self) -> float:
        """Delta in dimension coverage ratio (PRISM - Baseline)."""
        return (
            self.prism_scores.category_coverage_ratio - self.baseline_scores.category_coverage_ratio
        )

    @property
    def compounding_depth_delta(self) -> float:
        """Delta in mean failure step depth (PRISM - Baseline)."""
        return (
            self.prism_scores.average_compounding_depth
            - self.baseline_scores.average_compounding_depth
        )

    @property
    def cascading_ratio_delta(self) -> float:
        """Delta in multi-step cascade ratio (PRISM - Baseline)."""
        return (
            self.prism_scores.cascading_failure_ratio - self.baseline_scores.cascading_failure_ratio
        )

    @property
    def hallucination_reduction(self) -> float:
        """Reduction in unverified or flagged scenarios (Baseline - PRISM)."""
        return self.baseline_scores.hallucination_rate - self.prism_scores.hallucination_rate

    @property
    def real_failure_recall_delta(self) -> float | None:
        prism = self.prism_scores.real_failure_recall
        baseline = self.baseline_scores.real_failure_recall
        return prism - baseline if prism is not None and baseline is not None else None

    def to_dict(self) -> dict[str, Any]:
        """Convert scorecard to JSON-serializable dictionary."""
        return {
            "product_id": self.product_id,
            "product_name": self.product_name,
            "prism": self.prism_scores.model_dump(),
            "baseline": self.baseline_scores.model_dump(),
            "deltas": {
                "grounding_rate_delta": round(self.grounding_rate_delta, 4),
                "taxonomy_entropy_delta": round(self.taxonomy_entropy_delta, 4),
                "category_coverage_delta": round(self.category_coverage_delta, 4),
                "compounding_depth_delta": round(self.compounding_depth_delta, 4),
                "cascading_ratio_delta": round(self.cascading_ratio_delta, 4),
                "hallucination_reduction": round(self.hallucination_reduction, 4),
                "real_failure_recall_delta": self.real_failure_recall_delta,
            },
        }

    def format_markdown_table(self) -> str:
        """Render a formatted GitHub-flavored Markdown scorecard table."""
        prism = self.prism_scores
        base = self.baseline_scores

        def fmt_pct(val: float) -> str:
            return f"{val * 100:.1f}%"

        def fmt_delta_pct(val: float, positive_is_good: bool = True) -> str:
            sign = "+" if val > 0 else ""
            txt = f"{sign}{val * 100:.1f}%"
            if (val > 0 and positive_is_good) or (val < 0 and not positive_is_good):
                return f"**{txt}**"
            return txt

        def fmt_delta_num(val: float) -> str:
            sign = "+" if val > 0 else ""
            txt = f"{sign}{val:.2f}"
            return f"**{txt}**" if val > 0 else txt

        lines = [
            f"### PRISM vs Baseline Benchmark Scorecard: {self.product_name}",
            "",
            "| Evaluation Metric | Baseline LLM (Zero-Shot) | PRISM Multi-Stage | Delta (PRISM vs Baseline) |",
            "| :--- | :---: | :---: | :---: |",
            f"| **Evidence Grounding Rate** | {fmt_pct(base.grounding_rate)} | {fmt_pct(prism.grounding_rate)} | {fmt_delta_pct(self.grounding_rate_delta)} |",
            f"| **Taxonomy Diversity (Entropy)** | {base.taxonomy_entropy:.2f} | {prism.taxonomy_entropy:.2f} | {fmt_delta_num(self.taxonomy_entropy_delta)} |",
            f"| **Dimension Coverage** | {base.covered_categories_count}/{NUM_CATEGORIES} ({fmt_pct(base.category_coverage_ratio)}) | {prism.covered_categories_count}/{NUM_CATEGORIES} ({fmt_pct(prism.category_coverage_ratio)}) | {fmt_delta_pct(self.category_coverage_delta)} |",
            f"| **Compounding Failure Depth** | {base.average_compounding_depth:.2f} steps | {prism.average_compounding_depth:.2f} steps | {fmt_delta_num(self.compounding_depth_delta)} steps |",
            f"| **Cascading Failure Ratio (>=2 steps)** | {fmt_pct(base.cascading_failure_ratio)} | {fmt_pct(prism.cascading_failure_ratio)} | {fmt_delta_pct(self.cascading_ratio_delta)} |",
            f"| **Unverified / Flagged Scenario Rate** | {fmt_pct(base.hallucination_rate)} | {fmt_pct(prism.hallucination_rate)} | {fmt_delta_pct(-self.hallucination_reduction, positive_is_good=False)} |",
        ]
        if self.real_failure_recall_delta is not None:
            lines.append(
                f"| **Real Failure Recall** | {fmt_pct(base.real_failure_recall or 0.0)} | "
                f"{fmt_pct(prism.real_failure_recall or 0.0)} | "
                f"{fmt_delta_pct(self.real_failure_recall_delta)} |"
            )
        lines.append("")
        return "\n".join(lines)

    def format_cli_table(self) -> str:
        """Render a terminal-friendly plain ASCII/Unicode table."""
        prism = self.prism_scores
        base = self.baseline_scores

        col_w = [38, 20, 20, 20]
        header = (
            f"{'Metric':<{col_w[0]}} | "
            f"{'Baseline Zero-Shot':<{col_w[1]}} | "
            f"{'PRISM Multi-Stage':<{col_w[2]}} | "
            f"{'Delta / Gain':<{col_w[3]}}"
        )
        sep = "-" * len(header)

        rows = [
            (
                "Evidence Grounding Rate",
                f"{base.grounding_rate * 100:.1f}%",
                f"{prism.grounding_rate * 100:.1f}%",
                f"+{self.grounding_rate_delta * 100:.1f}%"
                if self.grounding_rate_delta >= 0
                else f"{self.grounding_rate_delta * 100:.1f}%",
            ),
            (
                "Taxonomy Diversity (Entropy)",
                f"{base.taxonomy_entropy:.2f}",
                f"{prism.taxonomy_entropy:.2f}",
                f"+{self.taxonomy_entropy_delta:.2f}"
                if self.taxonomy_entropy_delta >= 0
                else f"{self.taxonomy_entropy_delta:.2f}",
            ),
            (
                f"Dimension Coverage (of {NUM_CATEGORIES})",
                f"{base.covered_categories_count}/{NUM_CATEGORIES} ({base.category_coverage_ratio * 100:.0f}%)",
                f"{prism.covered_categories_count}/{NUM_CATEGORIES} ({prism.category_coverage_ratio * 100:.0f}%)",
                f"+{self.category_coverage_delta * 100:.1f}%"
                if self.category_coverage_delta >= 0
                else f"{self.category_coverage_delta * 100:.1f}%",
            ),
            (
                "Compounding Depth (Avg Steps)",
                f"{base.average_compounding_depth:.2f}",
                f"{prism.average_compounding_depth:.2f}",
                f"+{self.compounding_depth_delta:.2f} steps"
                if self.compounding_depth_delta >= 0
                else f"{self.compounding_depth_delta:.2f} steps",
            ),
            (
                "Cascading Failure Ratio (>=2 steps)",
                f"{base.cascading_failure_ratio * 100:.1f}%",
                f"{prism.cascading_failure_ratio * 100:.1f}%",
                f"+{self.cascading_ratio_delta * 100:.1f}%"
                if self.cascading_ratio_delta >= 0
                else f"{self.cascading_ratio_delta * 100:.1f}%",
            ),
            (
                "Unverified / Flagged Scenario Rate",
                f"{base.hallucination_rate * 100:.1f}%",
                f"{prism.hallucination_rate * 100:.1f}%",
                f"-{self.hallucination_reduction * 100:.1f}% (Better)"
                if self.hallucination_reduction >= 0
                else f"+{-self.hallucination_reduction * 100:.1f}%",
            ),
        ]
        if self.real_failure_recall_delta is not None:
            rows.append(
                (
                    "Real Failure Recall",
                    f"{(base.real_failure_recall or 0.0) * 100:.1f}%",
                    f"{(prism.real_failure_recall or 0.0) * 100:.1f}%",
                    f"{self.real_failure_recall_delta * 100:+.1f}%",
                )
            )

        lines = [
            f"=== Benchmark Scorecard: {self.product_name} ({self.product_id}) ===",
            header,
            sep,
        ]
        for r in rows:
            lines.append(
                f"{r[0]:<{col_w[0]}} | {r[1]:<{col_w[1]}} | {r[2]:<{col_w[2]}} | {r[3]:<{col_w[3]}}"
            )
        lines.append(sep)
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Metric Calculation Utilities
# ---------------------------------------------------------------------------


_RECALL_WORD_RE = re.compile(r"[a-z0-9]+")
_CRITERION_PREFIX_RE = re.compile(
    r"^(?:must|should)\s+(?:identify|model|mention|describe|include)\s+", re.IGNORECASE
)


def _recall_tokens(text: str) -> tuple[str, ...]:
    """Normalize small inflection differences without matching arbitrary substrings."""
    words = _RECALL_WORD_RE.findall(text.casefold())
    normalized: list[str] = []
    for word in words:
        if word.endswith("ies") and len(word) > 4:
            word = word[:-3] + "y"
        elif word.endswith("ing") and len(word) > 5:
            word = word[:-3]
        elif word.endswith("ed") and len(word) > 4:
            word = word[:-2]
        elif word.endswith("s") and not word.endswith("ss") and len(word) > 3:
            word = word[:-1]
        normalized.append(word)
    return tuple(normalized)


def _scenario_text(scenario: Any) -> str:
    if hasattr(scenario, "model_dump"):
        scenario = scenario.model_dump()
    if not isinstance(scenario, dict):
        return ""
    fields = [
        "description",
        "statement",
        "title",
        "event",
        "consequence",
        "impact",
        "event_description",
        "direct_consequence",
        "emotional_or_friction_impact",
    ]
    parts = [scenario[key] for key in fields if isinstance(scenario.get(key), str)]
    steps = scenario.get("steps", ())
    if isinstance(steps, (list, tuple)):
        parts.extend(_scenario_text(step) for step in steps)
    return " ".join(parts)


def _matches_criterion(scenario_tokens: tuple[str, ...], criterion: str) -> bool:
    text = _CRITERION_PREFIX_RE.sub("", criterion.strip())
    alternatives = re.split(r"\s*,\s*|\s+or\s+", text, flags=re.IGNORECASE)
    scenario_set = set(scenario_tokens)
    for alternative in alternatives:
        phrase = _recall_tokens(alternative)
        if not phrase:
            continue
        if any(
            scenario_tokens[index : index + len(phrase)] == phrase
            for index in range(len(scenario_tokens) - len(phrase) + 1)
        ):
            return True
        if len(phrase) >= 2 and set(phrase).issubset(scenario_set):
            positions = [i for i, tok in enumerate(scenario_tokens) if tok in phrase]
            if positions and (max(positions) - min(positions) <= len(phrase) + 6):
                return True
    return False


def compute_ground_truth_recall(
    scenarios: list[dict] | tuple[Any, ...],
    ground_truth_failures: list[dict] | tuple[Any, ...],
) -> dict[str, Any]:
    """Score failures whose every verification criterion matches one scenario.

    Each criterion may contain comma or ``or`` separated alternatives. Matching is
    deterministic phrase matching on normalized scenario descriptions and steps.
    """
    scenario_tokens = [_recall_tokens(_scenario_text(scenario)) for scenario in scenarios]
    matched: list[str] = []
    missed: list[str] = []
    for index, failure in enumerate(ground_truth_failures):
        if hasattr(failure, "model_dump"):
            failure = failure.model_dump()
        if not isinstance(failure, dict):
            raise TypeError("ground_truth_failures must contain dictionaries")
        failure_id = str(failure.get("failure_id") or f"failure_{index + 1}")
        criteria = failure.get("verification_criteria")
        if isinstance(criteria, str):
            criteria = [criteria]
        if not isinstance(criteria, (list, tuple)):
            criteria = []
        valid_criteria = [
            criterion for criterion in criteria if isinstance(criterion, str) and criterion.strip()
        ]
        if valid_criteria and any(
            all(_matches_criterion(tokens, criterion) for criterion in valid_criteria)
            for tokens in scenario_tokens
        ):
            matched.append(failure_id)
        else:
            missed.append(failure_id)
    total = len(ground_truth_failures)
    return {
        "recall_rate": len(matched) / total if total else 0.0,
        "matched_count": len(matched),
        "total_count": total,
        "matched_failure_ids": matched,
        "missed_failure_ids": missed,
    }


def compute_evidence_grounding_rate(
    trajectories: Sequence[FailureTrajectory] | StressTestReport,
    evidence_store: EvidenceStore | None = None,
    critique: TreeCritique | None = None,
    verified_evidence_ids: set[str] | None = None,
) -> float:
    """Fraction passing a fresh citation audit and an explicit source-verification gate.

    Without verified source IDs, no empirical grounding can be claimed.
    """
    if isinstance(trajectories, StressTestReport):
        trajectories = trajectories.failure_trajectories

    if not trajectories or evidence_store is None or not verified_evidence_ids:
        return 0.0
    audits = {item.trajectory_id: item for item in critique.trajectories} if critique else {}
    critic = ReflexionCritic(evidence_store)
    grounded_count = 0
    for traj in trajectories:
        cited = set(traj.supporting_evidence_ids)
        supplied_audit = audits.get(traj.id)
        if (
            cited
            and cited <= verified_evidence_ids
            and all(
                (item := evidence_store.get_item(eid)) is not None
                and item.source_reference.startswith("https://")
                for eid in cited
            )
            and (supplied_audit is None or supplied_audit.grounded)
            and critic.audit(traj).grounded
        ):
            grounded_count += 1

    return min(1.0, max(0.0, grounded_count / len(trajectories)))


def compute_taxonomy_diversity(
    assumptions: Sequence[Assumption | AssumptionCategory | str],
) -> TaxonomyDiversityResult:
    """Compute category frequencies, dimension coverage, and Shannon entropy across the 6 dimensions."""
    counts: dict[str, int] = {cat.value: 0 for cat in ALL_CATEGORIES}

    for item in assumptions:
        cat_key: str | None = None
        if isinstance(item, Assumption):
            cat_key = item.category.value
        elif isinstance(item, AssumptionCategory):
            cat_key = item.value
        elif isinstance(item, str):
            # Attempt to match string to category
            clean = item.strip().upper()
            for cat_enum in ALL_CATEGORIES:
                if cat_enum.value == clean:
                    cat_key = cat_enum.value
                    break
            if cat_key is None and clean in counts:
                cat_key = clean

        if cat_key and cat_key in counts:
            counts[cat_key] += 1

    total = sum(counts.values())
    covered = sum(1 for cnt in counts.values() if cnt > 0)
    coverage_ratio = min(1.0, max(0.0, covered / float(NUM_CATEGORIES)))

    if total <= 1:
        shannon_entropy = 0.0
        normalized_entropy = 0.0
    else:
        entropy = 0.0
        for count_val in counts.values():
            if count_val > 0:
                p = count_val / float(total)
                entropy -= p * math.log(p)
        shannon_entropy = max(0.0, entropy)
        normalized_entropy = min(1.0, max(0.0, shannon_entropy / MAX_ENTROPY))

    return TaxonomyDiversityResult(
        category_counts=counts,
        covered_categories=covered,
        total_assumptions=total,
        coverage_ratio=coverage_ratio,
        shannon_entropy=round(shannon_entropy, 4),
        normalized_entropy=round(normalized_entropy, 4),
    )


def compute_compounding_depth(
    trajectories: Sequence[FailureTrajectory | int],
) -> CompoundingDepthResult:
    """Compute step-depth distribution and multi-step cascade ratio across failure trajectories."""
    if not trajectories:
        return CompoundingDepthResult(
            total_trajectories=0,
            average_depth=0.0,
            max_depth=0,
            min_depth=0,
            cascading_ratio=0.0,
        )

    depths: list[int] = []
    for item in trajectories:
        if isinstance(item, FailureTrajectory):
            depths.append(len(item.steps))
        elif isinstance(item, int):
            depths.append(max(0, item))

    if not depths:
        return CompoundingDepthResult(
            total_trajectories=0,
            average_depth=0.0,
            max_depth=0,
            min_depth=0,
            cascading_ratio=0.0,
        )

    total = len(depths)
    avg_d = sum(depths) / float(total)
    max_d = max(depths)
    min_d = min(depths)
    cascading_count = sum(1 for d in depths if d >= 2)
    cascading_ratio = min(1.0, max(0.0, cascading_count / float(total)))

    return CompoundingDepthResult(
        total_trajectories=total,
        average_depth=round(avg_d, 2),
        max_depth=max_d,
        min_depth=min_d,
        cascading_ratio=round(cascading_ratio, 4),
    )


def compute_hallucination_rate(
    total_claims: int,
    ungrounded_or_flagged_claims: int,
) -> float:
    """Compute an unverified/flagged scenario fraction, not a semantic hallucination rate."""
    if total_claims <= 0:
        return 0.0
    rate = ungrounded_or_flagged_claims / float(total_claims)
    return min(1.0, max(0.0, round(rate, 4)))


def create_system_scorecard(
    system_name: str,
    grounding_rate: float,
    diversity: TaxonomyDiversityResult,
    depth: CompoundingDepthResult,
    hallucination_rate: float,
    total_assumptions_or_risks: int | None = None,
    total_trajectories: int | None = None,
    evaluation_mode: str = "live",
    trace: dict[str, Any] | None = None,
    real_failure_recall: float | None = None,
) -> SystemEvaluationScorecard:
    """Assemble a SystemEvaluationScorecard from component metric results."""
    return SystemEvaluationScorecard(
        system_name=system_name,
        grounding_rate=min(1.0, max(0.0, round(grounding_rate, 4))),
        taxonomy_entropy=diversity.normalized_entropy,
        category_coverage_ratio=diversity.coverage_ratio,
        covered_categories_count=diversity.covered_categories,
        average_compounding_depth=depth.average_depth,
        max_compounding_depth=depth.max_depth,
        cascading_failure_ratio=depth.cascading_ratio,
        hallucination_rate=min(1.0, max(0.0, round(hallucination_rate, 4))),
        real_failure_recall=real_failure_recall,
        total_assumptions_or_risks=total_assumptions_or_risks
        if total_assumptions_or_risks is not None
        else diversity.total_assumptions,
        total_trajectories_or_scenarios=total_trajectories
        if total_trajectories is not None
        else depth.total_trajectories,
        category_counts=diversity.category_counts,
        evaluation_mode=evaluation_mode,
        trace=trace or {},
    )


def compare_systems(
    product_id: str,
    product_name: str,
    prism_scores: SystemEvaluationScorecard,
    baseline_scores: SystemEvaluationScorecard,
) -> ComparativeScorecard:
    """Build a ComparativeScorecard contrasting PRISM against the Baseline LLM."""
    return ComparativeScorecard(
        product_id=product_id,
        product_name=product_name,
        prism_scores=prism_scores,
        baseline_scores=baseline_scores,
    )


def aggregate_comparative_scorecards(
    scorecards: Sequence[ComparativeScorecard],
    product_id: str = "benchmark_aggregate",
    product_name: str = "All Benchmark Products (Aggregate)",
) -> ComparativeScorecard:
    """Aggregate multiple product scorecards into an overall benchmark scorecard."""
    if not scorecards:
        empty_prism = SystemEvaluationScorecard(
            system_name="PRISM Multi-Stage",
            grounding_rate=0.0,
            taxonomy_entropy=0.0,
            category_coverage_ratio=0.0,
            covered_categories_count=0,
            average_compounding_depth=0.0,
            max_compounding_depth=0,
            cascading_failure_ratio=0.0,
            hallucination_rate=0.0,
            total_assumptions_or_risks=0,
            total_trajectories_or_scenarios=0,
        )
        empty_base = SystemEvaluationScorecard(
            system_name="Baseline LLM (Zero-Shot)",
            grounding_rate=0.0,
            taxonomy_entropy=0.0,
            category_coverage_ratio=0.0,
            covered_categories_count=0,
            average_compounding_depth=0.0,
            max_compounding_depth=0,
            cascading_failure_ratio=0.0,
            hallucination_rate=0.0,
            total_assumptions_or_risks=0,
            total_trajectories_or_scenarios=0,
        )
        return ComparativeScorecard(
            product_id=product_id,
            product_name=product_name,
            prism_scores=empty_prism,
            baseline_scores=empty_base,
        )

    def pooled(attr: str, track: str) -> float:
        scores = [getattr(s, track) for s in scorecards]
        total = sum(s.total_trajectories_or_scenarios for s in scores)
        if total == 0:
            return 0.0
        return sum(getattr(s, attr) * s.total_trajectories_or_scenarios for s in scores) / total

    def pooled_diversity(track: str) -> TaxonomyDiversityResult:
        categories = [
            category
            for card in scorecards
            for category, count in getattr(card, track).category_counts.items()
            for _ in range(count)
        ]
        return compute_taxonomy_diversity(categories)

    def pooled_recall(track: str) -> float | None:
        results = [getattr(card, track).trace.get("ground_truth_recall") for card in scorecards]
        valid = [result for result in results if isinstance(result, dict)]
        if not valid:
            return None
        total = sum(int(result["total_count"]) for result in valid)
        return sum(int(result["matched_count"]) for result in valid) / total if total else 0.0

    prism_diversity = pooled_diversity("prism_scores")
    base_diversity = pooled_diversity("baseline_scores")

    agg_prism = SystemEvaluationScorecard(
        system_name="PRISM Multi-Stage",
        grounding_rate=round(pooled("grounding_rate", "prism_scores"), 4),
        taxonomy_entropy=prism_diversity.normalized_entropy,
        category_coverage_ratio=prism_diversity.coverage_ratio,
        covered_categories_count=prism_diversity.covered_categories,
        average_compounding_depth=round(pooled("average_compounding_depth", "prism_scores"), 2),
        max_compounding_depth=max(s.prism_scores.max_compounding_depth for s in scorecards),
        cascading_failure_ratio=round(pooled("cascading_failure_ratio", "prism_scores"), 4),
        hallucination_rate=round(pooled("hallucination_rate", "prism_scores"), 4),
        real_failure_recall=pooled_recall("prism_scores"),
        total_assumptions_or_risks=sum(
            s.prism_scores.total_assumptions_or_risks for s in scorecards
        ),
        total_trajectories_or_scenarios=sum(
            s.prism_scores.total_trajectories_or_scenarios for s in scorecards
        ),
        category_counts=prism_diversity.category_counts,
        evaluation_mode=scorecards[0].prism_scores.evaluation_mode,
    )

    agg_base = SystemEvaluationScorecard(
        system_name="Baseline LLM (Zero-Shot)",
        grounding_rate=round(pooled("grounding_rate", "baseline_scores"), 4),
        taxonomy_entropy=base_diversity.normalized_entropy,
        category_coverage_ratio=base_diversity.coverage_ratio,
        covered_categories_count=base_diversity.covered_categories,
        average_compounding_depth=round(pooled("average_compounding_depth", "baseline_scores"), 2),
        max_compounding_depth=max(s.baseline_scores.max_compounding_depth for s in scorecards),
        cascading_failure_ratio=round(pooled("cascading_failure_ratio", "baseline_scores"), 4),
        hallucination_rate=round(pooled("hallucination_rate", "baseline_scores"), 4),
        real_failure_recall=pooled_recall("baseline_scores"),
        total_assumptions_or_risks=sum(
            s.baseline_scores.total_assumptions_or_risks for s in scorecards
        ),
        total_trajectories_or_scenarios=sum(
            s.baseline_scores.total_trajectories_or_scenarios for s in scorecards
        ),
        category_counts=base_diversity.category_counts,
        evaluation_mode=scorecards[0].baseline_scores.evaluation_mode,
    )

    return ComparativeScorecard(
        product_id=product_id,
        product_name=product_name,
        prism_scores=agg_prism,
        baseline_scores=agg_base,
    )
