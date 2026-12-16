from __future__ import annotations

import io
import sys

import pytest

from conftest import lines, run


def shell(script: str) -> tuple:
    return run("shell", "--script", "-", stdin=script)


def test_script_mode_echoes_prompt_and_runs(site):
    code, out, _ = shell("cd /recipes\nls\n")
    assert code == 0
    assert "mock:/ > cd /recipes" in out and "mock:/recipes > ls" in out
    assert "power-up-smoothie" in out


def test_chains_and_status(site):
    _, out, err = shell("cat /nope || echo fallback\ncat /nope && echo never\necho $?\n")
    printed = [line for line in lines(out) if not line.startswith("mock:")]
    assert printed == ["fallback", "3"]


@pytest.mark.skipif(sys.platform == "win32", reason="pipes into a POSIX shell")
def test_pipe_into_os_shell(site, capfd):
    from exponentialcms_cli.context import Ctx
    from exponentialcms_cli.repl.shell import Shell

    sh = Shell(Ctx())
    assert sh.run_line("ls / | sort | head -n 2") == 0
    out = capfd.readouterr().out
    assert out.splitlines() == ["about", "blog"]  # plain names into a pipe


def test_redirect(site, tmp_path):
    target = tmp_path / "out.txt"
    shell(f"ls /recipes > '{target}'\nls /blog >> '{target}'\n")
    assert sorted(target.read_text().split()) == ["hello-world", "overnight-oatmeal", "power-up-smoothie"]


def test_aliases_variables_braces_globs(site):
    run("alias", "ll=ls -1")
    _, out, _ = shell("set D=/media\nll $D\nls -d /{recipes,blog}\ncd /med*\npwd\necho {1..3}\n")
    assert "images" in out
    assert "/recipes\n/blog" in out
    assert "/media\n" in out.split("pwd\n", 1)[1]
    assert "1 2 3" in out


def test_glob_without_match_is_an_error(site):
    _, _, err = shell("cd /zz*\n")
    assert "no matches found: /zz*" in err


def test_history_expansion_in_shell(site):
    _, out, _ = shell("ls /blog\n!!\n")
    assert out.count("hello-world") == 2


def test_dash_c(site):
    code, out, _ = run("shell", "-c", "cd /blog && pwd")
    assert code == 0 and out.strip() == "/blog"


def test_completer_fuzzy(site):
    from exponentialcms_cli.context import Ctx
    from exponentialcms_cli.repl.shell import Shell, candidates_for, fuzzy_score, highlight

    sh = Shell(Ctx())
    cands, current = candidates_for(sh, "cat /rcp")
    assert current == "/rcp" and cands[0].value == "/recipes/"
    cands, _ = candidates_for(sh, "ls /recipes/oat")
    assert cands[0].value == "/recipes/overnight-oatmeal"
    cands, _ = candidates_for(sh, "his")
    assert cands[0].value == "history"
    assert fuzzy_score("ab", "xaxb") is not None and fuzzy_score("ba", "ab") is None
    styles = [s for s, _t in highlight(sh, "ls -l /x | sort")]
    assert styles[0] == "class:cmd" and "class:option" in styles and "class:shellpart" in styles
    assert highlight(sh, "nope")[0][0] == "class:unknown"


def test_prompt_formats(site):
    from exponentialcms_cli.context import Ctx
    from exponentialcms_cli.repl.shell import Shell

    run("hash", "-d", "img=/media/images")
    run("cd", "/media/images")
    sh = Shell(Ctx())
    sh.ctx.config.prompt = "%s %~ %p %u%# "
    assert sh.prompt_text() == "mock ~img /media/images anonymous> "
    _ = io
