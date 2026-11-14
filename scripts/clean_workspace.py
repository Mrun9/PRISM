"""Purge macOS AppleDouble (._*) files and stale build artifacts."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def clean_apple_double_files(root: Path = ROOT) -> int:
    """Recursively remove AppleDouble ._* files."""
    removed = 0
    for dirpath, dirnames, filenames in os.walk(root):
        for name in [*filenames, *dirnames]:
            if name.startswith("._"):
                target = Path(dirpath) / name
                try:
                    if target.is_dir() and not target.is_symlink():
                        target.rmdir()
                    else:
                        target.unlink()
                    removed += 1
                except OSError:
                    pass
    return removed


def main() -> int:
    removed = clean_apple_double_files()
    print(f"Purged {removed} AppleDouble artifact(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
