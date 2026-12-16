#!/usr/bin/env python3
"""Build a single-file zipapp of exp for the platform this runs on, for CPython 3.9 to 3.13.

    python scripts/build_zipapp.py dist/exponentialcms_cli-0.1.0-py3-none-any.whl dist/ linux-x86_64

Each Python version's dependencies are resolved on their own (wheels exist for different versions), on the
platform the build runs on, so platform-specific dependencies (the keyring backends) are the right ones. A top-level
package that is the same for every version is stored once in ``site/common``; the others are stored per version in
``site/3.X``. A zipapp cannot import compiled modules (pydantic-core) from inside the archive, so on first start it
unpacks itself once into the user's cache directory, keyed by a hash of its contents, and runs from there.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

PYTHONS = ["3.9", "3.10", "3.11", "3.12", "3.13"]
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
    version = os.path.join(target, "site", "%d.%d" % sys.version_info[:2])
    if not os.path.isdir(version):
        sys.exit("this exp file is for Python 3.9 to 3.13, not %d.%d" % sys.version_info[:2])
    sys.path[0:0] = [version, os.path.join(target, "site", "common")]
    from exponentialcms_cli.cli import main as run
    sys.exit(run())


main()
'''


def build(wheel: Path, out_dir: Path, name: str) -> Path:
    with tempfile.TemporaryDirectory() as tmp:
        parts = {}
        for py in PYTHONS:
            part = Path(tmp) / py
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--only-binary=:all:",
                            "--implementation", "cp", "--python-version", py, "--target", str(part), str(wheel)],
                           check=True)  # fmt: skip
            shutil.rmtree(part / "bin", ignore_errors=True)
            for junk in part.rglob("__pycache__"):
                shutil.rmtree(junk, ignore_errors=True)
            parts[py] = part

        def fingerprint(path: Path) -> str:
            digest = hashlib.sha256()
            items = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
            for item in items:
                digest.update(str(item.relative_to(path.parent)).encode())
                digest.update(item.read_bytes())
            return digest.hexdigest()

        site = Path(tmp) / "site"
        names = sorted({entry.name for part in parts.values() for entry in part.iterdir()})
        for entry in names:
            prints = {py: fingerprint(part / entry) for py, part in parts.items() if (part / entry).exists()}
            same = len(prints) == len(PYTHONS) and len(set(prints.values())) == 1
            for py in [PYTHONS[0]] if same else list(prints):
                src = parts[py] / entry
                dst = site / ("common" if same else py) / entry
                dst.parent.mkdir(parents=True, exist_ok=True)
                if src.is_dir():
                    shutil.copytree(src, dst)
                else:
                    shutil.copy2(src, dst)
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
                z.write(path, "site/" + path.relative_to(site).as_posix())
    content = target.read_bytes()
    target.write_bytes(b"#!/usr/bin/env python3\n" + content)
    target.chmod(0o755)
    print(f"{target}: {len(content) // 1024} KiB")
    return target


def main() -> int:
    wheel, out_dir, name = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    out_dir.mkdir(parents=True, exist_ok=True)
    build(wheel, out_dir, name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
