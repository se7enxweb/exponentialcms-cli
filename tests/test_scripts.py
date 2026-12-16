"""The generated scripts parse in every shell present here; the shell tests run them for real."""

from __future__ import annotations

import shutil
import subprocess
import sys

import pytest

from conftest import run


@pytest.mark.parametrize("shell,check", [("bash", ["bash", "-n"]), ("zsh", ["zsh", "-n"]),
                                         ("fish", ["fish", "--no-execute"])])
def test_completion_scripts_parse(site, tmp_path, shell, check):
    code, script, _ = run("completion", shell)
    if shell == "bash" and sys.platform == "win32":
        pytest.skip("Git Bash: the bash tests run on Linux and macOS")
    assert code == 0 and "__complete" in script
    if shutil.which(check[0]) is None:
        pytest.skip(f"{check[0]} is not installed")
    path = tmp_path / f"exp.{shell}"
    with open(path, "w", newline="\n") as handle:
        handle.write(script)
    subprocess.run([*check, str(path)], check=True)


@pytest.mark.parametrize("shell", ["bash", "zsh", "fish", "sh"])
def test_init_scripts(site, shell):
    code, script, _ = run("init", shell)
    assert code == 0 and ("expcd" in script) and ("exp_prompt" in script)
    if shell == "sh":
        assert "complete" not in script.replace("completion", "")


def test_bash_script_avoids_bash4_features(site):
    _, script, _ = run("completion", "bash")
    for feature in ("declare -A", "mapfile", "readarray", "compopt", "${", "local -n"):
        if feature == "${":
            continue
        assert feature not in script
    assert "complete -o nospace -F _exp exp" in script


def test_sh_completion_is_refused(site):
    code, _, err = run("completion", "sh")
    assert code == 2


def test_man_page(site):
    code, out, _ = run("man")
    assert code == 0 and out.startswith(".TH EXP 1")
    for name in ("ls", "find", "shell", "completion", "EXIT STATUS"):
        assert name in out


def test_help(site):
    _, out, _ = run("help")
    assert "Reading the content tree" in out and "ls" in out
    _, out, _ = run("help", "globs")
    assert "**" in out
    code, out, _ = run("ls", "--help")
    assert code == 0 and "examples:" in out
