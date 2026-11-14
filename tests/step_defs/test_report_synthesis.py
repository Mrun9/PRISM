"""BDD coverage of honest reporting and actionable pre-launch tests."""

from pytest_bdd import given, scenarios, then, when

from prism.contracts import StressTestReport
from prism.synthesizer import build_report, to_cli, to_json, to_markdown
from tests.synthesis_fixtures import synthesis_bundle

scenarios("../features/report_synthesis.feature")


@given(
    "an audited laundry tree with a cited status failure and an uncited hypothesis",
    target_fixture="report_context",
)
def given_audited_tree():
    return {"bundle": synthesis_bundle()}


@when("the team synthesizes and exports the stress-test report")
def when_synthesized(report_context):
    bundle = report_context["bundle"]
    report = build_report(
        bundle.tree,
        bundle.critique,
        bundle.assumptions,
        bundle.evidence,
        product_name=bundle.product_name,
        generated_at=bundle.generated_at,
    )
    report_context.update(
        report=report, markdown=to_markdown(report), cli=to_cli(report), json=to_json(report)
    )


@then("the report retains both scenarios and discloses the uncited evidence gap")
def then_transparent(report_context):
    report = report_context["report"]
    assert report.failure_trajectories == report_context["bundle"].tree.trajectories
    assert report.grounding_rate == 0.5
    assert "MISSING_CITATION" in report.executive_summary
    assert "unverified hypothesis" in report.executive_summary
    assert "not market failure probability" in report.executive_summary


@then("each risk has a measurable question and a low-cost proposed pilot")
def then_pilots(report_context):
    for risk in report_context["report"].risks_to_validate:
        assert "how many of 10" in risk.question_to_validate
        assert "occupied washer" in risk.question_to_validate
        experiment = risk.recommended_experiment
        assert experiment is not None
        assert experiment.duration_days <= 7
        assert "<= $100" in experiment.cost_estimate
        assert "not evidence-derived" in experiment.success_threshold
        assert "manually deliver" in experiment.setup_description
        assert experiment.target_assumption_id == "a-status"


@then("the Markdown and CLI reports show risks and what to test next")
def then_exports(report_context):
    for key in ("markdown", "cli"):
        assert "risks to validate" in report_context[key].lower()
        assert "what to test next" in report_context[key].lower()


@then("the JSON report preserves the original evidence and scenario references")
def then_roundtrip(report_context):
    report = StressTestReport.model_validate_json(report_context["json"])
    assert report == report_context["report"]
    assert report.evidence_gathered == report_context["bundle"].evidence
    assert report.failure_trajectories[0].supporting_evidence_ids == ("e-status",)
    assert report.failure_trajectories[1].supporting_evidence_ids == ()
