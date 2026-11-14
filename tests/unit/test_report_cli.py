"""Export content, command errors, and fresh-process import coverage."""

import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from prism.cli import main
from prism.contracts import StressTestReport
from prism.synthesizer import build_report, to_cli, to_json, to_markdown
from tests.synthesis_fixtures import synthesis_bundle

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def report():
    bundle = synthesis_bundle()
    return build_report(
        bundle.tree,
        bundle.critique,
        bundle.assumptions,
        bundle.evidence,
        product_name=bundle.product_name,
        generated_at=bundle.generated_at,
    )


@pytest.mark.parametrize("renderer", [to_markdown, to_cli])
def test_readable_exports_include_risks_tests_gaps_and_provenance(report, renderer):
    rendered = renderer(report)
    assert "risks to validate" in rendered.lower()
    assert "what to test next" in rendered.lower()
    assert "MISSING_CITATION" in rendered.replace("\\", "")
    assert "unverified hypothesis" in rendered
    assert "Campus Laundry" in rendered
    assert "50.0%" in rendered
    assert "synthetic" in rendered
    assert "occupied washer" in rendered
    assert "not a calibrated probability" in " ".join(rendered.split())
    assert "not evidence" in rendered
    assert "fingerprint" in rendered


def test_markdown_escapes_embedded_html_and_headings(report):
    report = report.model_copy(
        update={"product_name": "<script>alert(1)</script>\n# Forged [link](x)"}
    )
    rendered = to_markdown(report)
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered
    assert "\\# Forged \\[link\\]" in rendered
    assert "\n# Forged" not in rendered


def test_markdown_preserves_apostrophes_and_literal_entities(report):
    changed = report.model_copy(update={"product_name": "Student's &copy; <test>"})
    rendered = to_markdown(changed)
    assert "Student's &amp;copy; &lt;test&gt;" in rendered
    assert "&\\#x27;" not in rendered


def test_terminal_removes_controls_without_altering_json(report):
    report = report.model_copy(update={"product_name": "Name\x1b[2J\u202e\rSpoof"})
    rendered = to_cli(report)
    assert "\x1b" not in rendered
    assert "\r" not in rendered
    assert "\u202e" not in rendered
    assert StressTestReport.model_validate_json(to_json(report)) == report


def test_optional_experiment_and_empty_sections_are_explicit(report):
    risk = report.risks_to_validate[0].model_copy(update={"recommended_experiment": None})
    report = report.model_copy(update={"risks_to_validate": (risk,), "evidence_gathered": ()})
    assert "No experiment supplied" in to_markdown(report)
    assert "None supplied" in to_cli(report)


@pytest.fixture
def bundle_path(tmp_path):
    path = tmp_path / "pipeline.json"
    path.write_text(synthesis_bundle().model_dump_json(), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "suffix,marker", [(".md", "# PRISM"), (".json", '"product_id"'), (".txt", "PRISM |")]
)
def test_cli_synthesize_infers_format_and_exports(bundle_path, tmp_path, capsys, suffix, marker):
    destination = tmp_path / f"report{suffix}"
    assert main(["synthesize", str(bundle_path), "--output", str(destination)]) == 0
    assert marker in destination.read_text(encoding="utf-8")
    assert capsys.readouterr().out == ""
    if suffix == ".json":
        assert StressTestReport.model_validate_json(destination.read_text()).grounding_rate == 0.5


def test_cli_stdout_is_only_requested_json(bundle_path, capsys):
    assert main(["synthesize", str(bundle_path), "--format", "json"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out)["grounding_rate"] == 0.5


def test_cli_default_terminal_output(bundle_path, capsys):
    assert main(["synthesize", str(bundle_path)]) == 0
    assert "RISKS TO VALIDATE" in capsys.readouterr().out


def test_cli_export_preserves_report(report, tmp_path, capsys):
    source = tmp_path / "report.json"
    source.write_text(to_json(report), encoding="utf-8")
    assert main(["export", str(source), "--format", "markdown"]) == 0
    assert capsys.readouterr().out == to_markdown(report)
    destination = tmp_path / "custom.extension"
    assert main(["export", str(source), "--format", "cli", "--export", str(destination)]) == 0
    assert destination.read_text() == to_cli(report)


@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "malformed",
        "schema",
        "encoding",
        "relationships",
        "extension",
        "output_parent",
        "same_path",
        "symlink_path",
        "hardlink_path",
        "directory_output",
    ],
)
def test_cli_errors_are_nonzero_without_partial_output(bundle_path, tmp_path, capsys, case):
    source = bundle_path
    destination = tmp_path / "out.json"
    if case == "missing":
        source = tmp_path / "absent.json"
    elif case == "malformed":
        source.write_text("{not JSON")
    elif case == "schema":
        source.write_text('{"unexpected": true}')
    elif case == "encoding":
        source.write_bytes(b"\xff")
    elif case == "relationships":
        bundle = synthesis_bundle()
        bundle = bundle.model_copy(update={"assumptions": ()})
        source.write_text(bundle.model_dump_json())
    elif case == "extension":
        destination = tmp_path / "out.unknown"
    elif case == "output_parent":
        destination = tmp_path / "missing-parent" / "out.json"
    elif case == "same_path":
        destination = source
    elif case == "symlink_path":
        destination = tmp_path / "symlink.json"
        try:
            destination.symlink_to(source)
        except OSError:
            pytest.skip("Symlinks not supported")
    elif case == "hardlink_path":
        destination = tmp_path / "hardlink.json"
        try:
            os.link(source, destination)
        except OSError:
            pytest.skip("Hard links not supported")
    elif case == "directory_output":
        destination = tmp_path / "existing_dir"
        destination.mkdir()
    original = source.read_bytes() if source.exists() else None
    assert main(["synthesize", str(source), "-o", str(destination)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("prism:")
    if destination != source and case not in ("symlink_path", "hardlink_path", "directory_output"):
        assert not destination.exists()
    if original is not None:
        assert source.read_bytes() == original


def test_cli_atomic_write_failure_preserves_destination_and_input(
    bundle_path, tmp_path, monkeypatch
):
    destination = tmp_path / "existing_report.json"
    old_content = '{"existing": "report content"}'
    destination.write_text(old_content, encoding="utf-8")
    input_bytes = bundle_path.read_bytes()

    def fail_replace(src, dst):
        raise OSError("Simulated atomic replacement disk failure")

    monkeypatch.setattr(os, "replace", fail_replace)

    ret = main(["synthesize", str(bundle_path), "-o", str(destination)])
    assert ret == 2
    assert bundle_path.read_bytes() == input_bytes
    assert destination.read_text(encoding="utf-8") == old_content
    temp_files = [f for f in tmp_path.iterdir() if f.name.startswith(".")]
    assert temp_files == []


@pytest.mark.parametrize(
    "inconsistent_mutation",
    [
        {"grounding_rate": 1.0, "failure_trajectories": ()},
        {"grounding_rate": 0.88},
        {"grounding_rate": 1.0},
        {"risks_to_validate": ()},
        {
            "risks_to_validate": (
                {
                    "id": "r-ghost",
                    "title": "Ghost",
                    "question_to_validate": "Q?",
                    "associated_trajectory_id": "nonexistent-traj",
                    "critical_metric": "Metric",
                },
            )
        },
    ],
)
def test_cli_export_rejects_inconsistent_report(report, tmp_path, capsys, inconsistent_mutation):
    report_dict = json.loads(to_json(report))
    report_dict.update(inconsistent_mutation)
    bad_path = tmp_path / "bad_report.json"
    bad_path.write_text(json.dumps(report_dict), encoding="utf-8")
    dest_path = tmp_path / "exported.md"

    ret = main(["export", str(bad_path), "-o", str(dest_path)])
    assert ret == 2
    captured = capsys.readouterr()
    assert "prism:" in captured.err
    assert not dest_path.exists()


@pytest.mark.parametrize(
    "imports",
    [
        "import prism.synthesizer, prism.cli",
        "import prism.cli, prism.simulator, prism.explorer, prism.synthesizer",
        "import prism.explorer, prism.synthesizer, prism.cli",
    ],
)
def test_standalone_imports_in_fresh_process(imports, tmp_path):
    result = subprocess.run(
        [sys.executable, "-c", imports],
        check=False,
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == result.stderr == ""


def test_module_command_and_project_script(bundle_path):
    result = subprocess.run(
        [sys.executable, "-m", "prism.cli", "synthesize", str(bundle_path), "--format", "json"],
        check=False,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["product_id"] == "laundry"
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert config["project"]["scripts"]["prism"] == "prism.cli:main"
