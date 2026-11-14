"""Pure Markdown, JSON, and readable terminal renderers for stress-test reports."""

from __future__ import annotations

import html
import re
import textwrap
import unicodedata
from collections.abc import Callable

from prism.contracts.report import StressTestReport


def _plain(value: str) -> str:
    # Untrusted excerpts must not send terminal control sequences or forge new lines.
    return " ".join(
        "".join(
            char if not unicodedata.category(char).startswith("C") else " " for char in value
        ).split()
    )


def _markdown(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+.!|>~-])", r"\\\1", html.escape(_plain(value), quote=False))


def to_json(report: StressTestReport) -> str:
    """Lossless contract serialization, including source excerpts and timestamps."""
    return report.model_dump_json(indent=2) + "\n"


def _sections(
    report: StressTestReport, escape: Callable[[str], str]
) -> list[tuple[str, list[str]]]:
    sections: list[tuple[str, list[str]]] = []
    sections.append(
        (
            "Executive Summary",
            [escape(line) for line in report.executive_summary.splitlines() if line],
        )
    )
    sections.append(
        (
            "Assumptions Evaluated",
            [
                f"{escape(item.id)} [{item.category.value}; {item.criticality.value}; {item.status.value}]: "
                f"{escape(item.statement)}"
                for item in report.assumptions_evaluated
            ],
        )
    )
    trajectories = []
    for item in report.failure_trajectories:
        trajectories.append(
            f"{escape(item.id)}: {escape(item.title)} — hypothesis; assumption "
            f"{escape(item.trigger_assumption_id)}; terminal outcome {item.terminal_outcome.value}. "
            f"Supplied severity score {item.severity:g}; supplied plausibility score "
            f"{item.plausibility_score:g} (not a calibrated probability). "
            f"Cited evidence IDs: {', '.join(escape(key) for key in item.supporting_evidence_ids) or 'none'}."
        )
        for step in item.steps:
            trajectories.append(
                f"Step {step.step_number}: {escape(step.actor)} — {escape(step.event_description)}; "
                f"consequence: {escape(step.direct_consequence)}; friction: "
                f"{escape(step.emotional_or_friction_impact)}"
            )
    sections.append(("Scenario Hypotheses", trajectories))
    sections.append(
        (
            "Risks to Validate",
            [
                f"{escape(item.id)}: {escape(item.title)}; trajectory {escape(item.associated_trajectory_id)}. "
                f"Question: {escape(item.question_to_validate)} Metric: {escape(item.critical_metric)}"
                for item in report.risks_to_validate
            ],
        )
    )
    experiments = []
    for risk in report.risks_to_validate:
        experiment = risk.recommended_experiment
        if experiment is None:
            experiments.append(f"{escape(risk.id)}: No experiment supplied.")
            continue
        experiments.extend(
            [
                (
                    f"{escape(experiment.id)}: {escape(experiment.title)}; risk {escape(risk.id)}; "
                    f"assumption {escape(experiment.target_assumption_id)}; {experiment.experiment_type.value}."
                ),
                f"Proposed duration: {experiment.duration_days} days. {escape(experiment.cost_estimate)}.",
                f"Setup: {escape(experiment.setup_description)}",
                f"Decision rule: {escape(experiment.success_threshold)}",
            ]
        )
    sections.append(("What to Test Next", experiments))
    sections.append(
        (
            "Evidence and Provenance",
            [
                f"{escape(item.id)} [{item.source_type.value}; {item.direction.value}]: "
                f"{escape(item.title_or_context)}. Source: {escape(item.source_reference)}. "
                f"Excerpt: {escape(item.content)}. Relevance: {item.relevance_score:g}; "
                f"fingerprint: {escape(item.source_fingerprint)}; captured: {item.harvested_at.isoformat()}."
                for item in report.evidence_gathered
            ],
        )
    )
    return sections


def to_markdown(report: StressTestReport) -> str:
    """Render text as escaped data, preserving gaps, citations, and proposed tests."""
    lines = [
        f"# PRISM Stress-Test Report: {_markdown(report.product_name)}",
        "",
        f"Product: {_markdown(report.product_id)}",
        "",
        f"Generated: {report.generated_at.isoformat()}",
        "",
        f"Trajectory citation grounding rate: {report.grounding_rate:.1%}",
        "",
    ]
    for title, paragraphs in _sections(report, _markdown):
        lines.extend([f"## {title}", ""])
        for paragraph in paragraphs or ["None supplied."]:
            lines.extend([paragraph, ""])
    return "\n".join(lines)


def to_cli(report: StressTestReport) -> str:
    """Render a readable, dependency-free terminal report with no ANSI controls."""
    lines = [
        f"PRISM | {_plain(report.product_name)}",
        f"Product: {_plain(report.product_id)}",
        f"Generated: {report.generated_at.isoformat()}",
        f"Trajectory citation grounding: {report.grounding_rate:.1%}",
        "",
    ]
    for title, paragraphs in _sections(report, _plain):
        lines.extend([title.upper(), "-" * len(title)])
        for paragraph in paragraphs or ["None supplied."]:
            lines.extend([textwrap.fill(paragraph, width=96), ""])
    return "\n".join(lines)
