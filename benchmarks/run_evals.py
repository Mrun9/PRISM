"""Product-agnostic Sprint 6 evaluation runner.

Mock mode is a deterministic pipeline smoke test, not an empirical model comparison.
Live mode records the structured outputs scored by the same audit rules for both tracks.
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

_REPO_ROOT = Path(__file__).resolve().parent.parent
for _path in (_REPO_ROOT / "src", _REPO_ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from benchmarks.metrics import (
    ComparativeScorecard,
    SystemEvaluationScorecard,
    aggregate_comparative_scorecards,
    compare_systems,
    compute_compounding_depth,
    compute_evidence_grounding_rate,
    compute_hallucination_rate,
    compute_taxonomy_diversity,
    create_system_scorecard,
)
from prism.assumption_engine.extractor import AssumptionExtractor
from prism.contracts.assumption import (
    Assumption,
    AssumptionCategory,
    AssumptionPriority,
)
from prism.contracts.evidence import (
    EvidenceDirection,
    EvidenceItem,
    EvidenceSourceType,
)
from prism.contracts.product import MAX_TARGET_PERSONAS, Persona, ProductIdea
from prism.contracts.report import StressTestReport
from prism.contracts.scenario import (
    FailureStep,
    FailureTrajectory,
    ScenarioTree,
    TerminalOutcome,
)
from prism.explorer.tree import LATSSearch, ScenarioState
from prism.explorer.value import TrajectoryEvaluator
from prism.harness.eval_runner import BenchmarkHarness
from prism.investigator.engine import ReActInvestigator
from prism.memory.evidence_store import EvidenceStore
from prism.providers import BaseLLMProvider, MockLLMProvider, NavigatorProvider
from prism.simulator.critic import ReflexionCritic, TreeCritique
from prism.synthesizer import build_report
from prism.tools.mock_search import MockSearchTool

logger = logging.getLogger("prism.benchmarks")


class RiskStepDraft(BaseModel):
    actor: str = Field(min_length=1)
    event: str = Field(min_length=1)
    consequence: str = Field(min_length=1)
    impact: str = Field(min_length=1)


class RiskDraft(BaseModel):
    statement: str = Field(min_length=1)
    category: AssumptionCategory
    steps: list[RiskStepDraft] = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    terminal_outcome: TerminalOutcome = TerminalOutcome.PRODUCT_BACKFIRE


class RiskBatch(BaseModel):
    risks: list[RiskDraft] = Field(default_factory=list)


def _dataset_path(dataset_path: Path | None) -> Path:
    return dataset_path or _REPO_ROOT / "resources" / "datasets" / "analog_evidence.json"


def _read_evidence_dataset(dataset_path: Path | None = None) -> list[dict[str, Any]]:
    path = _dataset_path(dataset_path)
    if not path.exists():
        if dataset_path is not None:
            raise FileNotFoundError(path)
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("items", []), list):
        raise TypeError(f"Invalid evidence dataset: {path}")
    if any(
        not isinstance(item, dict) or not item.get("id") or not item.get("text")
        for item in data["items"]
    ):
        raise ValueError(f"Evidence items require id and text: {path}")
    return data["items"]


def load_verified_evidence_ids(dataset_path: Path | None = None) -> set[str]:
    """Only explicitly reviewed, item-level HTTPS source links qualify as empirical sources."""
    return {
        str(item["id"])
        for item in _read_evidence_dataset(dataset_path)
        if item.get("source_verified") is True
        and isinstance(item.get("source_url"), str)
        and item["source_url"].startswith("https://")
        and item.get("id")
    }


def load_curated_analog_evidence(dataset_path: Path | None = None) -> list[EvidenceItem]:
    """Load synthetic analog examples and any manually source-verified records."""
    items: list[EvidenceItem] = []
    for entry in _read_evidence_dataset(dataset_path):
        source_raw = str(entry.get("source", "")).lower()
        if "review" in source_raw or "app store" in source_raw:
            source_type = EvidenceSourceType.APP_REVIEWS
        elif "complaint" in source_raw:
            source_type = EvidenceSourceType.COMPLAINT_DATASET
        elif "forum" in source_raw or "reddit" in source_raw:
            source_type = EvidenceSourceType.FORUM_COMMUNITY
        elif "paper" in source_raw or "chi" in source_raw:
            source_type = EvidenceSourceType.RESEARCH_PAPER
        else:
            source_type = EvidenceSourceType.WEB_SEARCH
        items.append(
            EvidenceItem(
                id=str(entry["id"]),
                source_type=source_type,
                source_reference=entry.get("source_url") or f"synthetic://benchmark/{entry['id']}",
                title_or_context=f"{entry.get('analog_product', 'Analog')} - {entry.get('category', 'friction')}",
                content=entry["text"],
                relevance_score=0.92,
                direction=EvidenceDirection.SUPPORTS_VULNERABILITY,
            )
        )
    return items


def create_benchmark_evidence_store(evidence_items: list[EvidenceItem]) -> EvidenceStore:
    store = EvidenceStore(":memory:")
    store.add_items(evidence_items)
    return store


def _product_context(product: ProductIdea) -> str:
    return json.dumps(product.model_dump(mode="json"), ensure_ascii=False)


def _evidence_context(evidence_items: Sequence[EvidenceItem]) -> str:
    return json.dumps(
        [
            {"id": item.id, "content": item.content, "source": item.source_reference}
            for item in evidence_items
        ],
        ensure_ascii=False,
    )


def _mock_risks(product: ProductIdea) -> RiskBatch:
    """Exercise arbitrary product statements without pretending a model discovered them."""
    statements: list[tuple[str, AssumptionCategory, str]] = []
    default_actor = product.target_personas[0].name if product.target_personas else "Product user"
    for feature in product.features:
        if feature.critical_dependencies:
            for dependency in feature.critical_dependencies:
                statements.append(
                    (
                        f"{feature.name} depends on {dependency}",
                        AssumptionCategory.OPERATIONS_AND_SCALABILITY,
                        default_actor,
                    )
                )
        else:
            statements.append(
                (feature.description, AssumptionCategory.FUNCTIONALITY_EDGE_CASES, default_actor)
            )
    for persona in product.target_personas[:MAX_TARGET_PERSONAS]:
        for tendency in persona.behavioral_tendencies:
            statements.append(
                (f"{persona.name}: {tendency}", AssumptionCategory.USER_BEHAVIOR, persona.name)
            )
    if product.operational_context:
        statements.append(
            (
                product.operational_context,
                AssumptionCategory.OPERATIONS_AND_SCALABILITY,
                default_actor,
            )
        )
    if not statements:
        statements.append(
            (product.description, AssumptionCategory.FUNCTIONALITY_EDGE_CASES, default_actor)
        )
    return RiskBatch(
        risks=[
            RiskDraft(
                statement=statement,
                category=category,
                steps=[
                    RiskStepDraft(
                        actor=actor,
                        event=f"The assumption may fail: {statement}",
                        consequence=f"The promised outcome of {product.name} may be disrupted.",
                        impact="Hypothesis requiring a product-specific test.",
                    )
                ],
            )
            for statement, category, actor in statements
        ]
    )


def _assumptions_from_risks(product: ProductIdea, risks: RiskBatch, track: str) -> list[Assumption]:
    return [
        Assumption(
            id=f"{product.id}_{track}_assumption_{index}",
            product_id=product.id,
            category=risk.category,
            statement=risk.statement,
            criticality=AssumptionPriority.HIGH,
        )
        for index, risk in enumerate(risks.risks, 1)
    ]


def _make_report(
    product: ProductIdea,
    assumptions: Sequence[Assumption],
    risk_pairs: Sequence[tuple[Assumption, RiskDraft]],
    evidence_store: EvidenceStore,
    track: str,
) -> tuple[StressTestReport, TreeCritique]:
    trajectories: list[FailureTrajectory] = []
    evaluator = TrajectoryEvaluator(evidence_store=evidence_store)
    for index, (assumption, risk) in enumerate(risk_pairs, 1):
        steps = tuple(
            FailureStep(
                step_number=number,
                actor=step.actor,
                event_description=step.event,
                direct_consequence=step.consequence,
                emotional_or_friction_impact=step.impact,
            )
            for number, step in enumerate(risk.steps, 1)
        )
        cited_ids = tuple(dict.fromkeys(risk.evidence_ids))
        if track == "prism":
            if product.target_personas:
                first_actor = steps[0].actor if steps else ""
                matched_persona = next(
                    (
                        p
                        for p in product.target_personas
                        if p.name.lower() in first_actor.lower()
                        or first_actor.lower() in p.name.lower()
                    ),
                    None,
                )
                persona = (
                    matched_persona
                    or product.target_personas[(index - 1) % len(product.target_personas)]
                )
            else:
                persona = Persona(
                    id=f"{product.id}_generic_user",
                    name="Product user",
                    role_or_context=product.description,
                )
            initial = ScenarioState(
                assumption=assumption, persona=persona, supporting_evidence_ids=cited_ids
            )

            def generate(
                state: ScenarioState,
                draft_steps: tuple[FailureStep, ...] = steps,
                outcome: TerminalOutcome = risk.terminal_outcome,
            ) -> list[ScenarioState]:
                depth = len(state.steps)
                if depth >= len(draft_steps):
                    return []
                return [
                    state.model_copy(
                        update={
                            "steps": state.steps + (draft_steps[depth],),
                            "terminal_outcome": outcome if depth + 1 == len(draft_steps) else None,
                        }
                    )
                ]

            search = LATSSearch(
                generate=generate,
                evaluate=evaluator.as_lats_evaluator(),
                max_iterations=1,
                max_depth=len(steps),
                rng=random.Random(0),
            )
            endpoint = search.search(initial).state
            if endpoint.terminal_outcome is None:
                raise ValueError(f"Scenario search did not finish risk: {risk.statement}")
            trajectory = evaluator.to_failure_trajectory(endpoint, title=risk.statement[:120])
            trajectory = FailureTrajectory.model_validate(
                {**trajectory.model_dump(), "id": f"{product.id}_{track}_trajectory_{index}"}
            )
        else:
            trajectory = FailureTrajectory(
                id=f"{product.id}_{track}_trajectory_{index}",
                trigger_assumption_id=assumption.id,
                title=risk.statement[:120],
                steps=steps,
                terminal_outcome=risk.terminal_outcome,
                severity=0.5,
                plausibility_score=0.5,
                supporting_evidence_ids=cited_ids,
            )
        trajectories.append(trajectory)
    tree = ScenarioTree(
        root_product_id=product.id,
        trajectories=tuple(trajectories),
        total_branches_explored=len(trajectories),
    )
    critique = ReflexionCritic(evidence_store).audit_tree(tree)
    all_cited_ids = {
        eid for trajectory in trajectories for eid in trajectory.supporting_evidence_ids
    }
    evidence = [item for eid in all_cited_ids if (item := evidence_store.get_item(eid)) is not None]
    report = build_report(
        tree=tree,
        critique=critique,
        assumptions=assumptions,
        evidence=evidence,
        product_name=product.name,
    )
    return report, critique


def _score_track(
    system_name: str,
    mode: str,
    assumptions: Sequence[Assumption],
    report: StressTestReport,
    critique: TreeCritique,
    store: EvidenceStore,
    verified_ids: set[str],
    risks: Sequence[RiskDraft],
) -> SystemEvaluationScorecard:
    empirical_rate = compute_evidence_grounding_rate(
        report.failure_trajectories,
        evidence_store=store,
        critique=critique,
        verified_evidence_ids=verified_ids,
    )
    total = len(report.failure_trajectories)
    unverified = total - sum(
        1
        for trajectory in report.failure_trajectories
        if trajectory.supporting_evidence_ids
        and set(trajectory.supporting_evidence_ids) <= verified_ids
        and all(
            (item := store.get_item(eid)) is not None
            and item.source_reference.startswith("https://")
            for eid in trajectory.supporting_evidence_ids
        )
        and next(
            (
                audit.grounded
                for audit in critique.trajectories
                if audit.trajectory_id == trajectory.id
            ),
            False,
        )
        and ReflexionCritic(store).audit(trajectory).grounded
    )
    return create_system_scorecard(
        system_name=system_name,
        grounding_rate=empirical_rate,
        diversity=compute_taxonomy_diversity(assumptions),
        depth=compute_compounding_depth(report.failure_trajectories),
        hallucination_rate=compute_hallucination_rate(total, unverified),
        total_assumptions_or_risks=len(assumptions),
        total_trajectories=total,
        evaluation_mode=mode,
        trace={
            "assumptions": [item.model_dump(mode="json") for item in assumptions],
            "risk_drafts": [item.model_dump(mode="json") for item in risks],
            "trajectories": [item.model_dump(mode="json") for item in report.failure_trajectories],
            "audit_findings": [item.model_dump(mode="json") for item in critique.trajectories],
            "verified_evidence_ids": sorted(verified_ids),
        },
    )


def run_prism_track(
    product: ProductIdea,
    provider: BaseLLMProvider,
    evidence_store: EvidenceStore,
    search_tool: MockSearchTool,
    verified_evidence_ids: set[str] | None = None,
) -> SystemEvaluationScorecard:
    verified_ids = verified_evidence_ids or set()
    if isinstance(provider, MockLLMProvider):
        batch = _mock_risks(product)
        assumptions = _assumptions_from_risks(product, batch, "prism")
        risk_pairs = list(zip(assumptions, batch.risks, strict=True))
        mode = "fixture_smoke"
    else:
        assumptions = AssumptionExtractor(provider=provider, min_assumptions=4).extract(product)
        verified_pool = [
            item
            for item in search_tool.evidence_pool
            if item.id in verified_ids and item.source_reference.startswith("https://")
        ]
        investigator = (
            ReActInvestigator(
                provider=provider,
                tools={search_tool.id: MockSearchTool(verified_pool)},
                evidence_store=evidence_store,
                max_iterations=3,
            )
            if verified_pool
            else None
        )
        risk_pairs = []
        for assumption in assumptions:
            harvested = (
                investigator.investigate(assumption, product).harvested_evidence
                if investigator is not None
                else ()
            )
            prompt = (
                "Develop concrete failure scenarios for this assumption. Return risks with actual "
                "causal steps; do not pad to a fixed depth. Cite only relevant evidence IDs from "
                "the supplied items. If none are supplied, leave evidence_ids empty. "
                "An empty risk list is valid if no credible risk is found.\n"
                f"Product: {_product_context(product)}\n"
                f"Assumption: {assumption.statement}\n"
                f"Evidence: {_evidence_context(harvested)}"
            )
            batch = provider.generate_structured(prompt=prompt, response_model=RiskBatch)
            risk_pairs.extend((assumption, risk) for risk in batch.risks)
        mode = "live"
    report, critique = _make_report(product, assumptions, risk_pairs, evidence_store, "prism")
    return _score_track(
        "PRISM Multi-Stage",
        mode,
        assumptions,
        report,
        critique,
        evidence_store,
        verified_ids,
        [risk for _, risk in risk_pairs],
    )


def run_baseline_track(
    product: ProductIdea,
    provider: BaseLLMProvider,
    evidence_store: EvidenceStore | None = None,
    evidence_items: Sequence[EvidenceItem] = (),
    verified_evidence_ids: set[str] | None = None,
) -> SystemEvaluationScorecard:
    store = evidence_store or EvidenceStore(":memory:")
    if isinstance(provider, MockLLMProvider):
        batch = _mock_risks(product)
        mode = "fixture_smoke"
    else:
        verified_ids = verified_evidence_ids or set()
        visible_evidence = [
            item
            for item in evidence_items
            if item.id in verified_ids and item.source_reference.startswith("https://")
        ]
        prompt = (
            "You are a product risk analyst. Identify credible pre-launch risk statements for "
            "this product. For each risk provide its category, the actual causal steps, and only "
            "evidence IDs relevant to that risk. Do not pad the number of risks or steps. "
            "If no evidence is supplied, leave evidence_ids empty. An empty risk list is valid.\n"
            f"Product: {_product_context(product)}\n"
            f"Available evidence: {_evidence_context(visible_evidence)}"
        )
        batch = provider.generate_structured(prompt=prompt, response_model=RiskBatch)
        mode = "live"
    assumptions = _assumptions_from_risks(product, batch, "baseline")
    pairs = list(zip(assumptions, batch.risks, strict=True))
    report, critique = _make_report(product, assumptions, pairs, store, "baseline")
    return _score_track(
        "Baseline LLM (Zero-Shot)",
        mode,
        assumptions,
        report,
        critique,
        store,
        verified_evidence_ids or set(),
        batch.risks,
    )


def run_benchmark_product(
    product: ProductIdea,
    provider: BaseLLMProvider,
    evidence_store: EvidenceStore,
    search_tool: MockSearchTool,
    verified_evidence_ids: set[str] | None = None,
) -> ComparativeScorecard:
    verified_ids = verified_evidence_ids or set()
    prism = run_prism_track(product, provider, evidence_store, search_tool, verified_ids)
    baseline = run_baseline_track(
        product, provider, evidence_store, search_tool.evidence_pool, verified_ids
    )
    return compare_systems(product.id, product.name, prism, baseline)


def run_benchmarks(
    products_path: Path | None = None,
    provider_type: str = "mock",
    output_dir: Path | None = None,
    output_format: str = "table",
    evidence_path: Path | None = None,
) -> tuple[list[ComparativeScorecard], ComparativeScorecard]:
    products = BenchmarkHarness(products_path).load_benchmark_products()
    if not products:
        raise ValueError(f"No benchmark products found at {products_path}")
    if provider_type == "mock":
        provider: BaseLLMProvider = MockLLMProvider()
    elif provider_type == "navigator":
        provider = NavigatorProvider()
    else:
        raise ValueError(f"Unknown provider: {provider_type}")
    if output_format not in {"table", "markdown", "json"}:
        raise ValueError(f"Unknown output format: {output_format}")
    evidence_items = load_curated_analog_evidence(evidence_path)
    verified_ids = load_verified_evidence_ids(evidence_path)
    search_tool = MockSearchTool(seeded_items=evidence_items)
    store = create_benchmark_evidence_store(evidence_items)
    scorecards = [
        run_benchmark_product(product, provider, store, search_tool, verified_ids)
        for product in products
    ]
    aggregate = aggregate_comparative_scorecards(scorecards)
    if output_dir is not None:
        destination = Path(output_dir)
        destination.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
        payload = _payload(scorecards, aggregate, provider_type)
        (destination / f"benchmark_scorecard_{stamp}.json").write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )
        markdown = [
            "# PRISM vs Baseline LLM: Benchmark Scorecard",
            "",
            f"Mode: {payload['evaluation_mode']}",
            "",
            "Grounding requires an explicitly verified source and a passing citation audit.",
            "Unverified rate is an audit proxy, not a measured hallucination rate.",
            "",
            aggregate.format_markdown_table(),
            *(card.format_markdown_table() for card in scorecards),
        ]
        (destination / f"benchmark_scorecard_{stamp}.md").write_text(
            "\n".join(markdown), encoding="utf-8"
        )
    return scorecards, aggregate


def _payload(
    scorecards: Sequence[ComparativeScorecard],
    aggregate: ComparativeScorecard,
    provider_type: str,
) -> dict[str, Any]:
    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "provider": provider_type,
        "evaluation_mode": "fixture_smoke" if provider_type == "mock" else "live",
        "metric_definitions": {
            "grounding_rate": "Share of scenarios with audited citations to explicitly verified sources.",
            "hallucination_rate": "Legacy key: share of unverified or flagged scenarios; not semantic hallucination prevalence.",
            "taxonomy_entropy": "Normalized entropy of assigned assumption categories.",
            "compounding_depth": "Number of generated causal steps; no fixed-depth assumption.",
        },
        "products_evaluated": [card.to_dict() for card in scorecards],
        "aggregate": aggregate.to_dict(),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PRISM Sprint 6 evaluation runner")
    parser.add_argument("--provider", choices=["mock", "navigator"], default="mock")
    parser.add_argument("--live", action="store_true", help="Use NaviGator provider")
    parser.add_argument("--products-path", type=Path)
    parser.add_argument("--evidence-path", type=Path)
    parser.add_argument("--output-dir", type=Path, default=_REPO_ROOT / "benchmarks" / "results")
    parser.add_argument("--format", choices=["table", "markdown", "json"], default="table")
    args = parser.parse_args(argv)
    provider_type = "navigator" if args.live else args.provider
    try:
        scorecards, aggregate = run_benchmarks(
            products_path=args.products_path,
            provider_type=provider_type,
            output_dir=args.output_dir,
            output_format=args.format,
            evidence_path=args.evidence_path,
        )
        if args.format == "json":
            print(json.dumps(_payload(scorecards, aggregate, provider_type), indent=2))
        elif args.format == "markdown":
            print(f"# PRISM benchmark ({provider_type})\n")
            print(aggregate.format_markdown_table())
            for card in scorecards:
                print(card.format_markdown_table())
        else:
            print(f"PRISM benchmark: {provider_type} mode")
            if provider_type == "mock":
                print("Fixture smoke test; scores are not empirical model comparisons.\n")
            for card in scorecards:
                print(card.format_cli_table(), end="\n\n")
            print(aggregate.format_cli_table())
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        print(f"Error during benchmark execution: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
