"""Clean wheel builder that eliminates AppleDouble files on non-HFS/APFS volumes."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from clean_workspace import clean_apple_double_files


def build_clean_wheel() -> Path:
    """Build a sanitized wheel free from macOS AppleDouble entries."""
    os.environ["COPYFILE_DISABLE"] = "1"
    clean_apple_double_files(ROOT)

    dist_dir = ROOT / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)

    result = subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--outdir", str(dist_dir)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        sys.stderr.write(result.stderr)
        sys.exit(result.returncode)

    wheels = sorted(dist_dir.glob("*.whl"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not wheels:
        raise RuntimeError("No wheel produced in dist/")
    latest_wheel = wheels[0]

    # Verify no AppleDouble entries inside wheel archive
    with zipfile.ZipFile(latest_wheel, "r") as z:
        bad_entries = [name for name in z.namelist() if "._" in name]
        if bad_entries:
            raise RuntimeError(f"Found {len(bad_entries)} AppleDouble entries in {latest_wheel}")

    # Remove temporary build and egg-info directories
    shutil.rmtree(ROOT / "build", ignore_errors=True)
    for egg_info in (ROOT / "src").glob("*.egg-info"):
        shutil.rmtree(egg_info, ignore_errors=True)
    clean_apple_double_files(ROOT)

    print(f"Successfully built clean wheel: {latest_wheel.name}")
    return latest_wheel


if __name__ == "__main__":
    build_clean_wheel()
