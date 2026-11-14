"""Packaging configuration and guard against macOS AppleDouble files."""

from __future__ import annotations

import os
import zipfile
from typing import Any

from setuptools import setup

os.environ["COPYFILE_DISABLE"] = "1"

# Packaging guard: prevent macOS AppleDouble (._*) files from corrupting wheels on exFAT mounts
try:
    import setuptools.build_meta as bm

    _orig_fwe = bm._file_with_extension

    def _safe_fwe(directory: str, extension: str) -> str:
        for f in os.listdir(directory):
            if f.startswith("._"):
                try:
                    os.remove(os.path.join(directory, f))
                except OSError:
                    pass
        matching = [
            f for f in os.listdir(directory) if f.endswith(extension) and not f.startswith("._")
        ]
        if len(matching) == 1:
            return matching[0]
        return _orig_fwe(directory, extension)

    bm._file_with_extension = _safe_fwe
except (ImportError, AttributeError):
    pass

try:
    from setuptools.command.bdist_wheel import WheelFile as _WheelFile
    from setuptools.command.bdist_wheel import bdist_wheel as _bdist_wheel

    class SafeWheelFile(_WheelFile):
        def write(
            self, filename: str, arcname: str | None = None, compress_type: Any = None
        ) -> None:
            base = os.path.basename(arcname or filename)
            if base.startswith("._") or (
                arcname and (arcname.startswith("._") or "/._" in arcname)
            ):
                return
            super().write(filename, arcname=arcname, compress_type=compress_type)

        def write_files(self, base_dir: str) -> None:
            for root, dirnames, filenames in os.walk(base_dir, topdown=True):
                dirnames[:] = [d for d in dirnames if not d.startswith("._")]
                for f in filenames:
                    if f.startswith("._"):
                        try:
                            os.remove(os.path.join(root, f))
                        except OSError:
                            pass
            super().write_files(base_dir)

    try:
        import wheel.wheelfile

        wheel.wheelfile.WheelFile = SafeWheelFile
    except (ImportError, AttributeError):
        pass

    try:
        import setuptools.command.bdist_wheel as bdw_mod

        bdw_mod.WheelFile = SafeWheelFile
    except (ImportError, AttributeError):
        pass

    class bdist_wheel(_bdist_wheel):
        def run(self) -> None:
            super().run()
            impl_tag, abi_tag, plat_tag = self.get_tag()
            archive_basename = f"{self.wheel_dist_name}-{impl_tag}-{abi_tag}-{plat_tag}"
            wheel_path = os.path.join(self.dist_dir, archive_basename + ".whl")
            if os.path.exists(wheel_path):
                companion = os.path.join(self.dist_dir, "._" + archive_basename + ".whl")
                if os.path.exists(companion):
                    try:
                        os.remove(companion)
                    except OSError:
                        pass
                tmp_whl = wheel_path + ".clean.tmp"
                with (
                    zipfile.ZipFile(wheel_path, "r") as zin,
                    zipfile.ZipFile(tmp_whl, "w", compression=zipfile.ZIP_DEFLATED) as zout,
                ):
                    for item in zin.infolist():
                        base = os.path.basename(item.filename)
                        if (
                            base.startswith("._")
                            or item.filename.startswith("._")
                            or "/._" in item.filename
                        ):
                            continue
                        zout.writestr(item, zin.read(item.filename))
                os.replace(tmp_whl, wheel_path)
                if os.path.exists(companion):
                    try:
                        os.remove(companion)
                    except OSError:
                        pass

    setup(cmdclass={"bdist_wheel": bdist_wheel})
except (ImportError, AttributeError):
    setup()
