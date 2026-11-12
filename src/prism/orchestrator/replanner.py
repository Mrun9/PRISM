"""Bounded, evidence-led investigation replanning (TASK-4.2)."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from pydantic import Field

from prism.contracts.base import PrismContract
from prism.contracts.evidence import EvidenceItem
from prism.contracts.scenario import ScenarioTree
from prism.simulator.critic import CritiqueCode, ReflexionCritic, TreeCritique


class SearchDirective(PrismContract):
    trajectory_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    reasons: tuple[CritiqueCode, ...]


class ReplanningResult(PrismContract):
    before: TreeCritique
    after: TreeCritique
    directives: tuple[SearchDirective, ...]
    new_evidence_ids: tuple[str, ...]


EvidenceSearch = Callable[[SearchDirective], Sequence[EvidenceItem]]


class ReplanningController:
    """Search for critique gaps once, persist findings, then re-audit.

    New evidence is not attached to a trajectory automatically: citation selection
    requires a separate review, so an unresolved claim remains visible in `after`.
    """

    def __init__(
        self, critic: ReflexionCritic, evidence_search: EvidenceSearch, *, max_queries: int = 5
    ):
        if not isinstance(critic, ReflexionCritic):
            raise TypeError("critic must be a ReflexionCritic")
        if not callable(evidence_search):
            raise TypeError("evidence_search must be callable")
        if type(max_queries) is not int or max_queries < 1:
            raise ValueError("max_queries must be a positive integer")
        self.critic = critic
        self.evidence_search = evidence_search
        self.max_queries = max_queries

    def plan(
        self, tree: ScenarioTree, critique: TreeCritique | None = None
    ) -> tuple[SearchDirective, ...]:
        if not isinstance(tree, ScenarioTree):
            raise TypeError("tree must be a ScenarioTree")
        if critique is not None and not isinstance(critique, TreeCritique):
            raise TypeError("critique must be a TreeCritique or None")
        report = critique if critique is not None else self.critic.audit_tree(tree)
        if report.product_id != tree.root_product_id:
            raise ValueError("critique product does not match tree")
        by_id = {item.id: item for item in tree.trajectories}
        seen_ids: set[str] = set()
        directives: list[SearchDirective] = []
        for audit in report.trajectories:
            if audit.trajectory_id not in by_id:
                raise ValueError("critique contains a trajectory not in tree")
            if audit.trajectory_id in seen_ids:
                continue
            reasons = tuple(dict.fromkeys(f.code for f in audit.findings))
            if not reasons:
                continue
            seen_ids.add(audit.trajectory_id)
            trajectory = by_id[audit.trajectory_id]
            focus = trajectory.steps[-1].event_description if trajectory.steps else trajectory.title
            outcome_terms = trajectory.terminal_outcome.value.replace("_", " ").lower()
            query = f"{focus} {outcome_terms} evidence reports"
            directives.append(
                SearchDirective(trajectory_id=trajectory.id, query=query, reasons=reasons)
            )
            if len(directives) >= self.max_queries:
                break
        return tuple(directives)

    def run(self, tree: ScenarioTree) -> ReplanningResult:
        before = self.critic.audit_tree(tree)
        directives = self.plan(tree, before)
        found: dict[str, EvidenceItem] = {}
        for directive in directives:
            for item in self.evidence_search(directive):
                if not isinstance(item, EvidenceItem):
                    raise TypeError("evidence_search must return EvidenceItem instances")
                found[item.id] = item
        if found:
            self.critic.evidence_store.add_items(tuple(found.values()))
        return ReplanningResult(
            before=before,
            after=self.critic.audit_tree(tree),
            directives=directives,
            new_evidence_ids=tuple(found),
        )
