"""Build self-contained report archive /Volumes/Projects/PRISM/PRISM_final_report_package.zip.

Bundles all verified evaluation_package artifacts, the original 300 six-cohort
responses (excluding Claude Opus), 35 intact P16-P50 traces, benchmark inputs,
consolidated six-system scores, Study 2 & Study 3 artifacts, core source &
benchmark scripts, and a root SHA-256 verification manifest (skipping AppleDouble
``._*`` metadata, ``__pycache__``, ``.env``, and large external SQLite DBs).

Run from repository root:
    .venv/bin/python evaluation_package/scripts/package_zip.py
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_ZIP = ROOT / "PRISM_final_report_package.zip"
ARCHIVE_PREFIX = "PRISM_final_report_package"

FINAL_COHORTS = (
    "prism",
    "prism-no-help",
    "llama-3.3-70b-instruct",
    "gemini",
    "gpt-oss",
    "sonnet",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def should_skip(path: Path) -> bool:
    name = path.name
    if name.startswith("._") or name in {".DS_Store", ".env"}:
        return True
    if any(part in {"__pycache__", ".venv", ".pytest_cache", ".mypy_cache", ".ruff_cache"} for part in path.parts):
        return True
    return False


def collect_files() -> list[tuple[Path, str]]:
    items: dict[str, Path] = {}

    def add_file(src: Path, rel_override: str | None = None) -> None:
        if not src.is_file() or should_skip(src):
            return
        rel = rel_override or src.relative_to(ROOT).as_posix()
        items[rel] = src

    def add_tree(directory: Path, pattern: str = "*") -> None:
        if not directory.is_dir():
            return
        for p in sorted(directory.rglob(pattern)):
            if p.is_file() and not should_skip(p):
                add_file(p)

    # 1. Evaluation package (docs, scripts, verified summary JSON, CSV/MD/TeX tables, SVG/PNG/PDF figures, references)
    add_tree(ROOT / "evaluation_package")

    # 2. Original benchmark inputs & protocol docs
    add_file(ROOT / "resources/datasets/benchmark_inputs_50.json")
    add_file(ROOT / "resources/datasets/benchmark_cases.json")
    add_file(ROOT / "benchmarks/README.md")
    add_file(ROOT / "benchmarks/inputs_50_README.md")

    # 3. Original 300 six-cohort responses (50 products x 6 cohorts; Claude Opus excluded)
    raw = json.loads((ROOT / "resources/datasets/benchmark_inputs_50.json").read_text(encoding="utf-8"))
    product_ids = [p["id"] for p in raw["benchmark_products"]]
    full_dir = ROOT / "benchmarks/results/benchmark_50_blind/full"
    for pid in product_ids:
        for cohort in FINAL_COHORTS:
            src = full_dir / f"{pid}__{cohort}__run1.json"
            if not src.is_file():
                raise FileNotFoundError(f"Missing required cohort response: {src}")
            add_file(src)

    # 4. Intact P16-P50 execution traces (35 traces) & consolidated Opus-free scores/manifests
    add_tree(full_dir / "traces/prism", "*.json")
    for p in sorted((full_dir / "consolidated").iterdir()):
        if p.is_file() and not should_skip(p) and p.suffix != ".zip":
            add_file(p)
    add_file(full_dir / "sonnet_50_products.json")
    for p in sorted((ROOT / "benchmarks/sonnet_manual_sources").glob("batch_*.json")):
        add_file(p)

    # 5. Study 2 & Study 3 scorecards and workspace artifacts
    for name in (
        "benchmark_scorecard_20261116_004541_021885.json",
        "benchmark_scorecard_20261116_032010_121450.json",
        "benchmark_scorecard_20261116_033730_474354.json",
        "benchmark_scorecard_20261117_014700_745961.json",
        "post_fix_test_summary.md",
    ):
        add_file(ROOT / "benchmarks/results" / name)
    add_file(ROOT / "benchmarks/results/review_2026_11_15/report.md")
    add_file(ROOT / "benchmarks/results/review_2026_11_15/results.json")
    for p in sorted((ROOT / "data/workspace").glob("run_*.json")):
        add_file(p)

    # 6. Benchmark evaluation scripts & core src/prism package (for standalone reproducibility)
    for py in sorted((ROOT / "benchmarks").glob("*.py")):
        add_file(py)
    add_tree(ROOT / "src/prism", "*.py")
    add_file(ROOT / "pyproject.toml")

    return [(src, rel) for rel, src in sorted(items.items())]


def main() -> None:
    files = collect_files()
    manifest_lines: list[str] = []

    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for src, rel in files:
            data = src.read_bytes()
            zf.writestr(f"{ARCHIVE_PREFIX}/{rel}", data)
            manifest_lines.append(f"{sha256_bytes(data)}  {rel}")

        index_md = "\n".join(
            [
                "# PRISM Final Report Self-Contained Evaluation Package",
                "",
                "All artifacts required to audit and reproduce the CGN 6905 final evaluation:",
                "",
                "- `evaluation_package/`: Verified methodology, NIST AI RMF 1.0 audit, qualitative case studies, 4-page evidence synthesis, `references.bib`, `data/verified_evaluation_summary.json`, CSV/MD/LaTeX tables (`tables/`), SVG/PNG/PDF figures (`figures/`), and analysis/figure/packaging scripts (`scripts/`).",
                "- `benchmarks/results/benchmark_50_blind/full/`: Original 300 six-cohort blind response JSONs (`50` products × `6` systems; Claude Opus excluded), `35` intact `P16–P50` traces (`traces/prism/`), consolidated metrics/reports (`consolidated/`), and `sonnet_50_products.json`.",
                "- `resources/datasets/`: Original `benchmark_inputs_50.json` and `benchmark_cases.json` inputs.",
                "- `benchmarks/` & `src/prism/`: Evaluation/consolidation scripts (`run_benchmark_50.py`, `heuristic_judge.py`, `run_evals.py`, `metrics.py`, etc.) and PRISM runtime modules for standalone script execution (`evaluation_package/scripts/build_evaluation_package.py` falls back cleanly to `evaluation_package/data/evidence_pool_summary.json` without requiring the 67 MB SQLite review database).",
                "- `MANIFEST.sha256`: SHA-256 digests of all bundled files inside this archive (`shasum -a 256 -c MANIFEST.sha256` from inside `PRISM_final_report_package/`).",
                "",
            ]
        )
        zf.writestr(f"{ARCHIVE_PREFIX}/PACKAGE_INDEX.md", index_md.encode("utf-8"))
        zf.writestr(f"{ARCHIVE_PREFIX}/MANIFEST.sha256", ("\n".join(manifest_lines) + "\n").encode("utf-8"))

    print(f"Created {OUT_ZIP} ({OUT_ZIP.stat().st_size:,} bytes) with {len(files)} verified files (+ PACKAGE_INDEX.md + MANIFEST.sha256).")


if __name__ == "__main__":
    main()
