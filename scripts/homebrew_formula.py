#!/usr/bin/env python3
"""Write the Homebrew formula for a release: the sdist attached to the GitHub release, and every dependency as a
resource from its PyPI sdist (resolved for macOS on Python 3.13).

    python scripts/homebrew_formula.py dist/exponentialcms_cli-0.1.0.tar.gz \\
        dist/exponentialcms_cli-0.1.0-py3-none-any.whl > exponentialcms-cli.rb
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

REPO = "se7enxweb/exponentialcms-cli"


def resolved(wheel: Path) -> list:
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "r.json"
        subprocess.run([sys.executable, "-m", "pip", "install", "--dry-run", "--quiet", "--ignore-installed",
                        "--only-binary=:all:", "--platform", "macosx_11_0_arm64", "--python-version", "3.13",
                        "--implementation", "cp", "--target", tmp + "/t", "--report", str(report), str(wheel)],
                       check=True)  # fmt: skip
        data = json.loads(report.read_text())
    out = []
    for entry in data["install"]:
        meta = entry["metadata"]
        if meta["name"].lower().replace("_", "-") != "exponentialcms-cli":
            out.append((meta["name"], meta["version"]))
    return sorted(out, key=lambda x: x[0].lower())


def sdist(name: str, version: str) -> tuple:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60) as resp:
        data = json.load(resp)
    for f in data["urls"]:
        if f["packagetype"] == "sdist":
            return f["url"], f["digests"]["sha256"]
    raise SystemExit(f"{name} {version} has no sdist on PyPI")


def main() -> int:
    tarball, wheel = Path(sys.argv[1]), Path(sys.argv[2])
    version = tarball.name.split("-")[-1].removesuffix(".tar.gz")
    sha = hashlib.sha256(tarball.read_bytes()).hexdigest()
    lines = [
        "class ExponentialcmsCli < Formula",
        "  include Language::Python::Virtualenv",
        "",
        '  desc "Content tree of an Exponential site as a shell, with completion for bash, zsh and fish"',
        f'  homepage "https://github.com/{REPO}"',
        f'  url "https://github.com/{REPO}/releases/download/v{version}/{tarball.name}"',
        f'  sha256 "{sha}"',
        '  license any_of: ["MIT", "LGPL-2.1-or-later", "GPL-2.0-or-later"]',
        "",
        '  depends_on "rust" => :build # pydantic-core is built from source',
        '  depends_on "python@3.13"',
        "",
    ]
    for name, ver in resolved(wheel):
        url, digest = sdist(name, ver)
        lines += [f'  resource "{name}" do', f'    url "{url}"', f'    sha256 "{digest}"', "  end", ""]
    lines += [
        "  def install",
        "    virtualenv_install_with_resources",
        '    generate_completions_from_executable(bin/"exp", "completion")',
        '    man1.install "man/exp.1"',
        "  end",
        "",
        "  test do",
        '    assert_match version.to_s, shell_output("#{bin}/exp --version")',
        '    assert_match "_exp", shell_output("#{bin}/exp completion zsh")',
        "  end",
        "end",
    ]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
