"""Offline synthesis and report export: ``python -m prism.cli --help``."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from prism.contracts.report import StressTestReport
from prism.synthesizer import (
    SynthesisInput,
    build_report,
    to_cli,
    to_json,
    to_markdown,
)


def _is_same_file(p1: Path, p2: Path) -> bool:
    """Check if two paths refer to the same filesystem entity (identical, symlink, or hard link)."""
    try:
        if p1.resolve() == p2.resolve():
            return True
    except OSError:
        pass
    try:
        if p1.exists() and p2.exists() and p1.samefile(p2):
            return True
    except OSError:
        pass
    return False


def _atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    """Write text to destination path atomically using a temporary file in its parent directory."""
    dest_dir = path.parent
    if not dest_dir.is_dir():
        raise FileNotFoundError(f"Parent directory does not exist: '{dest_dir}'")
    prefix = f".{path.name}.tmp-"
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            dir=dest_dir,
            prefix=prefix,
            delete=False,
            encoding=encoding,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(content)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        if tmp_path is not None:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
        raise


def main(argv: Sequence[str] | None = None) -> int:
    """Synthesize saved pipeline results or export an existing report; no network calls."""
    parser = argparse.ArgumentParser(prog="prism", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, help_text in (
        ("synthesize", "Build a report from a SynthesisInput JSON bundle"),
        ("export", "Render a StressTestReport JSON file"),
    ):
        subparser = commands.add_parser(command, help=help_text)
        subparser.add_argument("input", type=Path, help="UTF-8 JSON input path")
        subparser.add_argument("--format", choices=("markdown", "json", "cli"))
        subparser.add_argument("--output", "--export", "-o", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.output is not None:
            if args.output.is_dir():
                raise ValueError(f"Output path is an existing directory: '{args.output}'")
            if _is_same_file(args.input, args.output):
                raise ValueError("Input and output paths must differ")
        raw = args.input.read_text(encoding="utf-8")
        if args.command == "synthesize":
            bundle = SynthesisInput.model_validate_json(raw)
            report = build_report(
                bundle.tree,
                bundle.critique,
                bundle.assumptions,
                bundle.evidence,
                product_name=bundle.product_name,
                generated_at=bundle.generated_at,
            )
        else:
            report = StressTestReport.model_validate_json(raw)
        output_format = args.format
        if output_format is None:
            output_format = (
                {".json": "json", ".md": "markdown", ".txt": "cli"}.get(args.output.suffix.lower())
                if args.output is not None
                else "cli"
            )
            if output_format is None:
                raise ValueError("Unknown output extension; specify --format")
        rendered = {"markdown": to_markdown, "json": to_json, "cli": to_cli}[output_format](report)
        if args.output is None:
            sys.stdout.write(rendered)
        else:
            _atomic_write_text(args.output, rendered, encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"prism: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
