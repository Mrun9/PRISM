"""Aggregate audited scenarios without converting hypotheses into predictions."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime
from typing import TypeVar

from pydantic import AwareDatetime, Field

from prism.contracts.assumption import Assumption
from prism.contracts.base import PrismContract
from prism.contracts.evidence import EvidenceItem
from prism.contracts.report import CitationAuditResult, RiskToValidate, StressTestReport
from prism.contracts.scenario import ScenarioTree
from prism.memory.evidence_store import EvidenceStore
from prism.simulator.critic import ReflexionCritic, TreeCritique
from prism.synthesizer.experiments import _stable_id, critical_metric, generate_experiment

T = TypeVar("T")


def _index(items: Iterable[T], key: Callable[[T], str], label: str) -> dict[str, T]:
    indexed: dict[str, T] = {}
    for item in items:
        item_id = key(item)
        if item_id in indexed and indexed[item_id] != item:
            raise ValueError(f"Conflicting {label} ID: {item_id}")
        indexed[item_id] = item
    return indexed


class SynthesisInput(PrismContract):
    """Serializable boundary for the synthesis CLI; use an audit of this exact tree.

    TreeCritique has no trajectory content digest or semantic-verifier provenance.
    Callers must re-audit after editing scenario text. Synthesis rechecks citation
    snapshots but cannot certify semantic support from this audit contract.
    """

    product_name: str = Field(min_length=1)
    tree: ScenarioTree
    critique: TreeCritique
    assumptions: tuple[Assumption, ...] = ()
    evidence: tuple[EvidenceItem, ...] = ()
    generated_at: AwareDatetime | None = None


def build_report(
    tree: ScenarioTree,
    critique: TreeCritique,
    assumptions: Iterable[Assumption],
    evidence: Iterable[EvidenceItem],
    *,
    product_name: str,
    generated_at: datetime | None = None,
) -> StressTestReport:
    """Build a deterministic report (apart from the default generation timestamp).

    Retain all supplied hypotheses and evidence, including contradictions and uncited
    evidence. Count each unique trajectory once. Grounding rate is citation-audit
    coverage, not a probability or a semantic-verification score. Reject ambiguous
    identities and mismatched audit snapshots rather than silently joining them.
    """
    if tree.root_product_id != critique.product_id:
        raise ValueError("Tree and critique product IDs must match")
    trajectories = _index(tree.trajectories, lambda item: item.id, "trajectory")
    audits = _index(critique.trajectories, lambda item: item.trajectory_id, "critique")
    assumption_by_id = _index(assumptions, lambda item: item.id, "assumption")
    evidence_by_id = _index(evidence, lambda item: item.id, "evidence")
    if set(audits) != set(trajectories):
        raise ValueError("Critique must cover exactly the supplied trajectory IDs")
    if any(item.product_id != tree.root_product_id for item in assumption_by_id.values()):
        raise ValueError("All assumptions must belong to the tree product")

    notes: list[str] = []
    risks: list[RiskToValidate] = []
    citation_audits: list[CitationAuditResult] = []
    grounded_count = 0
    with EvidenceStore() as store:
        store.add_items(tuple(evidence_by_id.values()))
        critic = ReflexionCritic(store)
        for trajectory in trajectories.values():
            assumption = assumption_by_id.get(trajectory.trigger_assumption_id)
            if assumption is None:
                raise ValueError(f"Missing trigger assumption: {trajectory.trigger_assumption_id}")
            if not trajectory.steps or any(
                step.step_number != number for number, step in enumerate(trajectory.steps, start=1)
            ):
                raise ValueError(f"Invalid trajectory steps: {trajectory.id}")
            audit = audits[trajectory.id]
            cited = set(trajectory.supporting_evidence_ids)
            resolved, unresolved = (
                set(audit.resolved_evidence_ids),
                set(audit.unresolved_evidence_ids),
            )
            snapshot = _index(
                audit.assessment.evidence_items, lambda item: item.id, "audit evidence"
            )
            if (
                audit.assessment.subject_id != trajectory.id
                or any(f.trajectory_id != trajectory.id for f in audit.findings)
                or resolved & unresolved
                or resolved | unresolved != cited
                or set(snapshot) != resolved
                or any(evidence_by_id.get(key) != item for key, item in snapshot.items())
            ):
                raise ValueError(f"Critique/evidence snapshot mismatch: {trajectory.id}; re-audit")
            current = critic.audit(trajectory)
            # A newly supplied item cannot retroactively repair an unresolved audit.
            supported = audit.grounded and current.grounded
            grounded_count += int(supported)
            citation_audits.append(
                CitationAuditResult(trajectory_id=trajectory.id, citation_supported=supported)
            )
            details = tuple(
                dict.fromkeys(
                    f"{finding.code.value}: {finding.detail}"
                    for finding in (*audit.findings, *current.findings)
                )
            )
            status = "citation-supported hypothesis" if supported else "unverified hypothesis"
            notes.append(
                f"{trajectory.id}: {status}; audit level {audit.assessment.grounding_level.value}. "
                + ("; ".join(details) if details else audit.assessment.critique_notes)
            )
            metric = critical_metric(trajectory)
            risks.append(
                RiskToValidate(
                    id=_stable_id("risk", trajectory.id),
                    title=f"Validate: {trajectory.title}",
                    question_to_validate=(
                        f'Under the supplied scenario "{trajectory.title}", how many of 10 '
                        f'completed controlled trials exhibit "{trajectory.steps[-1].direct_consequence}" '
                        f'when testing the assumption "{assumption.statement}"?'
                    ),
                    associated_trajectory_id=trajectory.id,
                    critical_metric=metric,
                    recommended_experiment=generate_experiment(assumption, trajectory),
                )
            )
    total = len(trajectories)
    summary = (
        f"{len(assumption_by_id)} assumptions supplied; {total} unique scenario hypotheses from "
        f"{tree.total_branches_explored} explored branches. {grounded_count}/{total} trajectories "
        "pass citation audits against the supplied evidence. Grounding rate measures trajectory "
        "citation support, not market failure probability or semantic claim verification. "
        "Semantic support is not certified by this report. Scenarios remain hypotheses; "
        "experiment budgets, durations, sample sizes, and thresholds are proposals. "
        "Uncited evidence is retained as context and does not improve grounding."
    )
    if not total:
        summary += (
            " No failure trajectories supplied; this does not establish product safety or success."
        )
    if notes:
        summary += "\n\nAudit details:\n" + "\n".join(notes)
    return StressTestReport(
        product_id=tree.root_product_id,
        product_name=product_name,
        executive_summary=summary,
        assumptions_evaluated=tuple(assumption_by_id.values()),
        evidence_gathered=tuple(evidence_by_id.values()),
        failure_trajectories=tuple(trajectories.values()),
        risks_to_validate=tuple(risks),
        citation_audits=tuple(citation_audits),
        grounding_rate=grounded_count / total if total else 0.0,
        **({"generated_at": generated_at} if generated_at is not None else {}),
    )
