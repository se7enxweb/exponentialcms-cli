#!/usr/bin/env python3
"""Build single-file zipapps of exp: one per platform, each for CPython 3.9 to 3.13.

    python scripts/build_zipapp.py dist/exponentialcms_cli-0.1.0-py3-none-any.whl dist/

A zipapp cannot import compiled modules from inside the archive (pydantic-core, the client's validation library,
is one), so on first start it unpacks itself once into the user's cache directory, keyed by a hash of its
contents, and runs from there. The compiled modules of every supported Python version sit side by side (their
file names carry the version), so one file serves 3.9 to 3.13 on its platform.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

PYTHONS = ["3.9", "3.10", "3.11", "3.12", "3.13"]
PLATFORMS = {
    "linux-x86_64": ["manylinux_2_17_x86_64", "manylinux2014_x86_64"],
    "linux-aarch64": ["manylinux_2_17_aarch64", "manylinux2014_aarch64"],
    "macos-arm64": ["macosx_11_0_arm64", "macosx_10_12_universal2"],
    "macos-x86_64": ["macosx_10_12_x86_64", "macosx_10_12_universal2"],
    "windows-amd64": ["win_amd64"],
}

BOOT = '''\
"""exp as a single file: unpacks itself once into the cache directory, then runs from there."""
import os, sys, zipfile


def _cache():
    if sys.platform == "win32":
        root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\\\AppData\\\\Local")
    elif sys.platform == "darwin":
        root = os.path.expanduser("~/Library/Caches")
    else:
        root = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(root, "exponentialcms", "zipapp")


def main():
    if sys.version_info < (3, 9):
        sys.exit("exp needs Python 3.9 or later")
    archive = os.path.dirname(os.path.abspath(__file__))
    with zipfile.ZipFile(archive) as z:
        build = z.read("BUILD_ID").decode().strip()
        target = os.path.join(_cache(), build)
        if not os.path.exists(os.path.join(target, ".complete")):
            tmp = target + ".%d" % os.getpid()
            members = [m for m in z.namelist() if m.startswith("site/")]
            z.extractall(tmp, members)
            open(os.path.join(tmp, ".complete"), "w").close()
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                os.replace(tmp, target)
            except OSError:  # another start won the race
                import shutil
                shutil.rmtree(tmp, ignore_errors=True)
    sys.path.insert(0, os.path.join(target, "site"))
    from exponentialcms_cli.cli import main as run
    sys.exit(run())


main()
'''


def pins(wheel: Path, platform_tags: list) -> list:
    """The exact versions to install, resolved once for the lowest Python so every version gets the same set."""
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.json"
        cmd = [sys.executable, "-m", "pip", "install", "--dry-run", "--quiet", "--ignore-installed",
               "--only-binary=:all:", "--implementation", "cp", "--python-version", PYTHONS[0],
               "--target", tmp + "/t", "--report", str(report), str(wheel)]
        for tag in platform_tags:
            cmd += ["--platform", tag]
        subprocess.run(cmd, check=True)
        data = json.loads(report.read_text())
    out = []
    for entry in data["install"]:
        meta = entry["metadata"]
        if meta["name"].lower().replace("_", "-") != "exponentialcms-cli":
            out.append(f"{meta['name']}=={meta['version']}")
    return out


def build(wheel: Path, out_dir: Path, name: str, platform_tags: list) -> Path:
    versions = pins(wheel, platform_tags)
    with tempfile.TemporaryDirectory() as tmp:
        site = Path(tmp) / "site"
        for py in PYTHONS:
            # one target per version, merged: the compiled modules of each version have names of their own
            part = Path(tmp) / f"py{py}"
            cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--no-deps", "--only-binary=:all:",
                   "--implementation", "cp", "--python-version", py, "--target", str(part),
                   str(wheel), *versions]
            for tag in platform_tags:
                cmd += ["--platform", tag]
            subprocess.run(cmd, check=True)
            shutil.copytree(part, site, dirs_exist_ok=True)
        for junk in site.rglob("__pycache__"):
            shutil.rmtree(junk, ignore_errors=True)
        digest = hashlib.sha256()
        files = sorted(p for p in site.rglob("*") if p.is_file())
        for path in files:
            digest.update(str(path.relative_to(site)).encode())
            digest.update(path.read_bytes())
        target = out_dir / f"exp-{name}.pyz"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("__main__.py", BOOT)
            z.writestr("BUILD_ID", digest.hexdigest()[:16] + "\n")
            for path in files:
                z.write(path, "site/" + str(path.relative_to(site)).replace(os.sep, "/"))
    content = target.read_bytes()
    target.write_bytes(b"#!/usr/bin/env python3\n" + content)
    target.chmod(0o755)
    print(f"{target}: {len(content) // 1024} KiB, {', '.join(versions)}")
    return target


def main() -> int:
    wheel, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    only = sys.argv[3:] or list(PLATFORMS)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in only:
        build(wheel, out_dir, name, PLATFORMS[name])
    return 0


if __name__ == "__main__":
    sys.exit(main())
