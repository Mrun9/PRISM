"""Contract boundaries, evidence honesty, and experiment proposal regressions."""

from datetime import datetime

import pytest
from pydantic import ValidationError

from prism.contracts import (
    AssumptionCategory,
    EvidenceDirection,
    GroundingLevel,
    ScenarioTree,
    StressTestReport,
    TerminalOutcome,
)
from prism.contracts.report import ExperimentType
from prism.memory.evidence_store import EvidenceStore
from prism.simulator import ReflexionCritic, TreeCritique
from prism.synthesizer import build_report, critical_metric, generate_experiment
from tests.synthesis_fixtures import STAMP, synthesis_bundle


@pytest.fixture
def bundle():
    return synthesis_bundle()


def build(bundle, **overrides):
    args = {
        "tree": bundle.tree,
        "critique": bundle.critique,
        "assumptions": bundle.assumptions,
        "evidence": bundle.evidence,
        "product_name": bundle.product_name,
        "generated_at": bundle.generated_at,
    }
    args.update(overrides)
    return build_report(**args)


def audit(tree, evidence, verifier=None):
    with EvidenceStore() as store:
        store.add_items(evidence)
        return ReflexionCritic(store, claim_verifier=verifier).audit_tree(tree)


def test_mixed_report_preserves_inputs_and_distinguishes_claims(bundle):
    before = bundle.model_dump_json()
    report = build(bundle)
    assert report.grounding_rate == 0.5
    assert report.failure_trajectories == bundle.tree.trajectories
    assert report.assumptions_evaluated == bundle.assumptions
    assert report.evidence_gathered == bundle.evidence
    assert report.generated_at == STAMP
    assert len(report.risks_to_validate) == 2
    assert "t-status: citation-supported hypothesis" in report.executive_summary
    assert "t-uncited: unverified hypothesis" in report.executive_summary
    assert "MISSING_CITATION" in report.executive_summary
    assert "Semantic support is not certified" in report.executive_summary
    assert "not market failure probability" in report.executive_summary
    for risk, trajectory in zip(report.risks_to_validate, bundle.tree.trajectories, strict=True):
        assert risk.associated_trajectory_id == trajectory.id
        assert trajectory.steps[0].direct_consequence in risk.question_to_validate
        assert "10" in risk.question_to_validate
        assert risk.recommended_experiment.target_assumption_id == trajectory.trigger_assumption_id
    assert bundle.model_dump_json() == before
    assert report == build(bundle)
    with pytest.raises(ValidationError):
        report.grounding_rate = 1


def test_empty_tree_is_not_a_success_claim(bundle):
    report = build(
        bundle,
        tree=ScenarioTree(root_product_id="laundry"),
        critique=TreeCritique(product_id="laundry", trajectories=()),
        assumptions=(),
        evidence=(),
    )
    assert report.grounding_rate == 0
    assert report.risks_to_validate == report.failure_trajectories == ()
    assert "does not establish product safety or success" in report.executive_summary


def test_identical_duplicates_collapse_without_inflating_denominator(bundle):
    tree = bundle.tree.model_copy(update={"trajectories": bundle.tree.trajectories * 2})
    critique = bundle.critique.model_copy(update={"trajectories": bundle.critique.trajectories * 2})
    report = build(
        bundle,
        tree=tree,
        critique=critique,
        assumptions=bundle.assumptions * 2,
        evidence=bundle.evidence * 2,
    )
    assert report == build(bundle)


@pytest.mark.parametrize("kind", ["trajectory", "critique", "assumption", "evidence"])
def test_conflicting_duplicate_ids_rejected(bundle, kind):
    if kind == "trajectory":
        changed = bundle.tree.trajectories[0].model_copy(update={"title": "Different claim"})
        overrides = {
            "tree": bundle.tree.model_copy(
                update={"trajectories": (*bundle.tree.trajectories, changed)}
            )
        }
    elif kind == "critique":
        changed = bundle.critique.trajectories[0].model_copy(
            update={"unresolved_evidence_ids": ("other",)}
        )
        overrides = {
            "critique": bundle.critique.model_copy(
                update={"trajectories": (*bundle.critique.trajectories, changed)}
            )
        }
    elif kind == "assumption":
        changed = bundle.assumptions[0].model_copy(update={"statement": "Different assumption"})
        overrides = {"assumptions": (*bundle.assumptions, changed)}
    else:
        changed = bundle.evidence[0].model_copy(update={"content": "Different excerpt"})
        overrides = {"evidence": (*bundle.evidence, changed)}
    with pytest.raises(ValueError, match="Conflicting"):
        build(bundle, **overrides)


@pytest.mark.parametrize(
    "case", ["product", "missing_audit", "extra_audit", "missing_assumption", "foreign_assumption"]
)
def test_inconsistent_relationships_rejected(bundle, case):
    if case == "product":
        overrides = {"critique": bundle.critique.model_copy(update={"product_id": "foreign"})}
    elif case == "missing_audit":
        overrides = {"critique": bundle.critique.model_copy(update={"trajectories": ()})}
    elif case == "extra_audit":
        extra = bundle.critique.trajectories[0].model_copy(update={"trajectory_id": "other"})
        overrides = {
            "critique": bundle.critique.model_copy(
                update={"trajectories": (*bundle.critique.trajectories, extra)}
            )
        }
    elif case == "missing_assumption":
        overrides = {"assumptions": ()}
    else:
        overrides = {
            "assumptions": (bundle.assumptions[0].model_copy(update={"product_id": "foreign"}),)
        }
    with pytest.raises(ValueError):
        build(bundle, **overrides)


@pytest.mark.parametrize(
    "case",
    [
        "missing_evidence",
        "changed_evidence",
        "subject",
        "resolved",
        "overlap",
        "snapshot",
        "finding",
    ],
)
def test_stale_or_inconsistent_audit_snapshots_rejected(bundle, case):
    reviewed = bundle.critique.trajectories[0]
    if case == "missing_evidence":
        overrides = {"evidence": ()}
    elif case == "changed_evidence":
        overrides = {
            "evidence": (bundle.evidence[0].model_copy(update={"content": "Changed source text"}),)
        }
    else:
        if case == "subject":
            reviewed = reviewed.model_copy(
                update={
                    "assessment": reviewed.assessment.model_copy(update={"subject_id": "wrong"})
                }
            )
        elif case == "resolved":
            reviewed = reviewed.model_copy(update={"resolved_evidence_ids": ("wrong",)})
        elif case == "overlap":
            reviewed = reviewed.model_copy(
                update={"unresolved_evidence_ids": reviewed.resolved_evidence_ids}
            )
        elif case == "snapshot":
            reviewed = reviewed.model_copy(
                update={"assessment": reviewed.assessment.model_copy(update={"evidence_items": ()})}
            )
        else:
            reviewed = reviewed.model_copy(
                update={"findings": bundle.critique.trajectories[1].findings}
            )
        overrides = {
            "critique": bundle.critique.model_copy(
                update={"trajectories": (reviewed, bundle.critique.trajectories[1])}
            )
        }
    with pytest.raises(ValueError, match="snapshot mismatch"):
        build(bundle, **overrides)


@pytest.mark.parametrize(
    "direction,score,code",
    [
        (EvidenceDirection.CONTRADICTORY, 0.9, "CONTRADICTORY_EVIDENCE"),
        (EvidenceDirection.SUPPORTS_FEASIBILITY, 0.9, "CONTRADICTORY_EVIDENCE"),
        (EvidenceDirection.NEUTRAL, 0.9, "WEAK_EVIDENCE"),
        (EvidenceDirection.SUPPORTS_VULNERABILITY, 0.2, "WEAK_EVIDENCE"),
    ],
)
def test_adverse_or_weak_evidence_never_becomes_grounded(bundle, direction, score, code):
    evidence = (
        bundle.evidence[0].model_copy(update={"direction": direction, "relevance_score": score}),
    )
    report = build(bundle, evidence=evidence, critique=audit(bundle.tree, evidence))
    assert report.grounding_rate == 0
    assert code in report.executive_summary
    assert report.evidence_gathered == evidence
    assert len(report.risks_to_validate) == 2


def test_semantically_rejected_claim_remains_unverified(bundle):
    critique = audit(bundle.tree, bundle.evidence, lambda claim, items: False)
    report = build(bundle, critique=critique)
    assert report.grounding_rate == 0
    assert "UNSUPPORTED_CLAIM" in report.executive_summary


def test_newly_resolved_evidence_requires_reaudit(bundle):
    critique = audit(bundle.tree, ())
    report = build(bundle, critique=critique)
    assert report.grounding_rate == 0
    assert "UNRESOLVED_CITATION" in report.executive_summary
    assert build(bundle).grounding_rate == 0.5


def test_uncited_evidence_is_context_only(bundle):
    uncited = bundle.evidence[0].model_copy(
        update={"id": "new", "source_reference": "synthetic://other"}
    )
    report = build(bundle, evidence=(*bundle.evidence, uncited))
    assert report.grounding_rate == 0.5
    assert report.evidence_gathered[-1] == uncited
    assert report.failure_trajectories == bundle.tree.trajectories


def test_citation_recheck_does_not_trust_forged_positive_audit(bundle):
    weak = bundle.evidence[0].model_copy(update={"relevance_score": 0.1})
    critique = audit(bundle.tree, (weak,))
    reviewed = critique.trajectories[0]
    reviewed = reviewed.model_copy(
        update={
            "findings": (),
            "assessment": reviewed.assessment.model_copy(
                update={"grounding_level": GroundingLevel.STRONG_EVIDENCE}
            ),
        }
    )
    critique = critique.model_copy(update={"trajectories": (reviewed, critique.trajectories[1])})
    report = build(bundle, evidence=(weak,), critique=critique)
    assert report.grounding_rate == 0
    assert "WEAK_EVIDENCE" in report.executive_summary


@pytest.mark.parametrize("steps", [(), "nonconsecutive"])
def test_invalid_trajectory_steps_rejected(bundle, steps):
    trajectory = bundle.tree.trajectories[0]
    if steps == "nonconsecutive":
        steps = (trajectory.steps[0].model_copy(update={"step_number": 2}),)
    trajectory = trajectory.model_copy(update={"steps": steps})
    tree = bundle.tree.model_copy(update={"trajectories": (trajectory,)})
    with pytest.raises(ValueError, match="Invalid trajectory steps"):
        build(bundle, tree=tree, critique=audit(tree, bundle.evidence))


def test_default_timestamp_is_aware_and_naive_timestamp_rejected(bundle):
    assert build(bundle, generated_at=None).generated_at.utcoffset() is not None
    with pytest.raises(ValidationError):
        build(bundle, generated_at=datetime(2026, 11, 12))


@pytest.mark.parametrize(
    "category,method,days",
    [
        (AssumptionCategory.USER_BEHAVIOR, ExperimentType.WIZARD_OF_OZ, 2),
        (AssumptionCategory.TRUST_AND_PERCEPTION, ExperimentType.WIZARD_OF_OZ, 2),
        (AssumptionCategory.USABILITY_AND_ACCESSIBILITY, ExperimentType.WIZARD_OF_OZ, 2),
        (AssumptionCategory.OPERATIONS_AND_SCALABILITY, ExperimentType.SHADOW_RUN, 7),
        (AssumptionCategory.FUNCTIONALITY_EDGE_CASES, ExperimentType.PILOT_PROTOTYPE, 3),
        (AssumptionCategory.PRICING_AND_COMPETITION, ExperimentType.SMOKE_TEST, 2),
    ],
)
def test_experiments_are_concrete_bounded_proposals(bundle, category, method, days):
    assumption = bundle.assumptions[0].model_copy(update={"category": category})
    trajectory = bundle.tree.trajectories[0]
    experiment = generate_experiment(assumption, trajectory)
    assert experiment.experiment_type == method
    assert experiment.duration_days == days
    assert experiment.target_assumption_id == assumption.id
    assert "Proposed budget" in experiment.cost_estimate
    assert "not evidence-derived" in experiment.success_threshold
    assert "0 of 10" in experiment.success_threshold
    assert "inconclusive" in experiment.setup_description
    assert assumption.statement in experiment.setup_description
    assert trajectory.steps[0].event_description in experiment.setup_description
    assert critical_metric(trajectory) in experiment.success_threshold
    assert experiment == generate_experiment(assumption, trajectory)


def test_safety_scenario_uses_tabletop_only(bundle):
    trajectory = bundle.tree.trajectories[0].model_copy(
        update={"terminal_outcome": TerminalOutcome.SAFETY_OR_COMPLIANCE_INCIDENT}
    )
    experiment = generate_experiment(bundle.assumptions[0], trajectory)
    assert "tabletop" in experiment.setup_description
    assert "do not expose participants" in experiment.setup_description
    assert experiment.experiment_type == ExperimentType.SHADOW_RUN


def test_experiment_ids_distinguish_paths_with_same_assumption(bundle):
    report = build(bundle)
    assert len({r.id for r in report.risks_to_validate}) == 2
    assert len({r.recommended_experiment.id for r in report.risks_to_validate}) == 2


def test_experiment_rejects_wrong_assumption_and_empty_path(bundle):
    with pytest.raises(ValueError, match="supplied assumption"):
        generate_experiment(
            bundle.assumptions[0].model_copy(update={"id": "other"}), bundle.tree.trajectories[0]
        )
    with pytest.raises(ValueError, match="at least one"):
        generate_experiment(
            bundle.assumptions[0], bundle.tree.trajectories[0].model_copy(update={"steps": ()})
        )


def test_multistep_experiment_measures_terminal_consequence(bundle):
    first = bundle.tree.trajectories[0]
    final_step = first.steps[0].model_copy(
        update={"step_number": 2, "direct_consequence": "Student abandons the app"}
    )
    trajectory = first.model_copy(update={"steps": (*first.steps, final_step)})
    experiment = generate_experiment(bundle.assumptions[0], trajectory)
    assert "Student abandons the app" in critical_metric(trajectory)
    assert "Student abandons the app" in experiment.success_threshold
    assert "which earlier steps occurred" in experiment.setup_description


def test_json_round_trip_retains_all_source_contracts(bundle):
    from prism.synthesizer import to_json

    report = build(bundle)
    assert StressTestReport.model_validate_json(to_json(report)) == report


def test_report_validation_rejects_duplicate_ids(bundle):
    report = build(bundle)
    dump = report.model_dump()

    # Duplicate assumption ID
    bad_dump = dict(dump)
    bad_dump["assumptions_evaluated"] = list(report.assumptions_evaluated) * 2
    with pytest.raises(ValidationError, match="Duplicate assumption ID"):
        StressTestReport.model_validate(bad_dump)

    # Duplicate evidence ID
    bad_dump = dict(dump)
    bad_dump["evidence_gathered"] = list(report.evidence_gathered) * 2
    with pytest.raises(ValidationError, match="Duplicate evidence ID"):
        StressTestReport.model_validate(bad_dump)

    # Duplicate trajectory ID
    bad_dump = dict(dump)
    bad_dump["failure_trajectories"] = list(report.failure_trajectories) * 2
    with pytest.raises(ValidationError, match="Duplicate trajectory ID"):
        StressTestReport.model_validate(bad_dump)

    # Duplicate risk ID
    bad_dump = dict(dump)
    bad_dump["risks_to_validate"] = list(report.risks_to_validate) * 2
    with pytest.raises(ValidationError, match="Duplicate risk ID"):
        StressTestReport.model_validate(bad_dump)


def test_report_validation_rejects_duplicate_experiment_ids(bundle):
    report = build(bundle)
    dump = report.model_dump()
    risk1, risk2 = list(report.risks_to_validate)
    dup_risk2 = risk2.model_copy(update={"recommended_experiment": risk1.recommended_experiment})
    bad_dump = dict(dump)
    bad_dump["risks_to_validate"] = [risk1.model_dump(), dup_risk2.model_dump()]
    with pytest.raises(ValidationError, match="Duplicate experiment ID"):
        StressTestReport.model_validate(bad_dump)


def test_report_validation_requires_one_risk_and_experiment_per_trajectory(bundle):
    report = build(bundle)
    dump = report.model_dump()

    missing = dict(dump)
    missing["risks_to_validate"] = list(report.risks_to_validate[:1])
    with pytest.raises(ValidationError, match="Every failure trajectory requires exactly one risk"):
        StressTestReport.model_validate(missing)

    duplicate = dict(dump)
    second = report.risks_to_validate[1].model_copy(
        update={"associated_trajectory_id": report.failure_trajectories[0].id}
    )
    duplicate["risks_to_validate"] = [report.risks_to_validate[0], second]
    with pytest.raises(ValidationError, match="Multiple risks reference trajectory"):
        StressTestReport.model_validate(duplicate)

    no_experiment = dict(dump)
    no_experiment["risks_to_validate"] = [
        report.risks_to_validate[0].model_copy(update={"recommended_experiment": None}),
        report.risks_to_validate[1],
    ]
    with pytest.raises(ValidationError, match="has no recommended experiment"):
        StressTestReport.model_validate(no_experiment)


def test_report_validation_requires_one_citation_audit_per_trajectory(bundle):
    report = build(bundle)
    dump = report.model_dump()
    missing = dict(dump)
    missing["citation_audits"] = list(report.citation_audits[:1])
    with pytest.raises(ValidationError, match="Citation audits must cover exactly"):
        StressTestReport.model_validate(missing)

    duplicate = dict(dump)
    duplicate["citation_audits"] = [*report.citation_audits, report.citation_audits[0]]
    with pytest.raises(ValidationError, match="Duplicate citation audit"):
        StressTestReport.model_validate(duplicate)


def test_report_validation_rejects_nonexistent_references(bundle):
    report = build(bundle)
    dump = report.model_dump()

    # Risk referencing nonexistent trajectory
    bad_dump = dict(dump)
    risk = report.risks_to_validate[0].model_copy(update={"associated_trajectory_id": "missing-t"})
    bad_dump["risks_to_validate"] = [risk.model_dump()]
    with pytest.raises(ValidationError, match="nonexistent trajectory"):
        StressTestReport.model_validate(bad_dump)

    # Experiment referencing nonexistent assumption
    bad_dump = dict(dump)
    exp = report.risks_to_validate[0].recommended_experiment.model_copy(
        update={"target_assumption_id": "missing-a"}
    )
    risk = report.risks_to_validate[0].model_copy(update={"recommended_experiment": exp})
    bad_dump["risks_to_validate"] = [risk.model_dump()]
    with pytest.raises(ValidationError, match="nonexistent assumption"):
        StressTestReport.model_validate(bad_dump)


def test_report_validation_rejects_experiment_trajectory_mismatch(bundle):
    report = build(bundle)
    dump = report.model_dump()
    # Experiment points to a valid assumption "a-status", but trajectory triggers a different assumption
    other_asm = bundle.assumptions[0].model_copy(update={"id": "a-other"})
    bad_dump = dict(dump)
    bad_dump["assumptions_evaluated"] = [bundle.assumptions[0].model_dump(), other_asm.model_dump()]
    exp = report.risks_to_validate[0].recommended_experiment.model_copy(
        update={"target_assumption_id": "a-other"}
    )
    risk = report.risks_to_validate[0].model_copy(update={"recommended_experiment": exp})
    bad_dump["risks_to_validate"] = [risk.model_dump()]
    with pytest.raises(ValidationError, match="does not match associated trajectory"):
        StressTestReport.model_validate(bad_dump)


def test_report_validation_rejects_product_and_trigger_mismatch(bundle):
    report = build(bundle)
    dump = report.model_dump()

    # Assumption product mismatch
    bad_asm = bundle.assumptions[0].model_copy(update={"product_id": "other-product"})
    bad_dump = dict(dump)
    bad_dump["assumptions_evaluated"] = [bad_asm.model_dump()]
    with pytest.raises(ValidationError, match="does not match report product"):
        StressTestReport.model_validate(bad_dump)

    # Trajectory trigger assumption not in evaluated assumptions
    bad_dump = dict(dump)
    bad_dump["assumptions_evaluated"] = []
    with pytest.raises(ValidationError, match="not found in evaluated assumptions"):
        StressTestReport.model_validate(bad_dump)


def test_report_validation_enforces_grounding_rate_consistency(bundle):
    report = build(bundle)
    dump = report.model_dump()

    # Zero trajectories with nonzero grounding rate
    bad_dump = dict(dump)
    bad_dump["failure_trajectories"] = []
    bad_dump["risks_to_validate"] = []
    bad_dump["citation_audits"] = []
    bad_dump["grounding_rate"] = 1.0
    with pytest.raises(ValidationError, match="does not match citation audits"):
        StressTestReport.model_validate(bad_dump)

    # The rate must agree with the persisted per-trajectory decisions.
    bad_dump = dict(dump)
    bad_dump["grounding_rate"] = 0.88
    with pytest.raises(ValidationError, match="does not match citation audits"):
        StressTestReport.model_validate(bad_dump)

    bad_dump = dict(dump)
    bad_dump["grounding_rate"] = 1.0
    with pytest.raises(ValidationError, match="does not match citation audits"):
        StressTestReport.model_validate(bad_dump)

    assert StressTestReport.model_validate(dump).grounding_rate == 0.5
