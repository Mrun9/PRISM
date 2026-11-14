"""Evidence-aware synthesis and low-cost validation experiment proposals."""

from prism.synthesizer.experiments import critical_metric, generate_experiment
from prism.synthesizer.exporters import to_cli, to_json, to_markdown
from prism.synthesizer.report_builder import SynthesisInput, build_report

__all__ = [
    "SynthesisInput",
    "build_report",
    "critical_metric",
    "generate_experiment",
    "to_cli",
    "to_json",
    "to_markdown",
]
