from __future__ import annotations

from conftest import lines, run


def values(*words: str, shell: str = "plain") -> list:
    _, out, _ = run("__complete", "--shell", shell, "--", *words)
    return [line.split("\t")[0] for line in lines(out)] if shell != "zsh" else [row.split("\t") for row in lines(out)]


def test_commands_and_options(site):
    assert "ls" in values("l") and "login" not in values("l")
    assert values("ls", "--so") == ["--sort"]
    assert values("ls", "--sort", "na") == ["name"]
    assert values("ls", "--sort=mo") == ["--sort=modified"]
    assert values("site", "") == ["add", "use", "list", "remove"]
    assert "mock" in values("site", "use", "")
    assert values("completion", "f") == ["fish"]


def test_content_paths(site):
    assert values("cat", "/rec") == ["/recipes/"]
    assert values("cat", "/recipes/po") == ["/recipes/power-up-smoothie"]
    assert "media/" in values("ls", "")
    run("cd", "/media")
    assert values("ls", "im") == ["images/"]
    assert values("ls", "images/s") == ["images/sunset"]
    assert values("ls", "@31/l") == ["@31/logo"]
    assert values("ls", "/**") == []


def test_zsh_format_has_tags_and_bare_names(site):
    rows = values("cat", "/recipes/po", shell="zsh")
    assert rows == [["content", "power-up-smoothie", "Power-up Smoothie (ng_recipe)", "0"]]
    rows = values("cat", "/re", shell="zsh")
    assert rows[0][0:2] == ["content", "recipes/"] and rows[0][3] == "1"


def test_bash_line_mode(site):
    _, out, _ = run("__complete", "--shell", "bash", "--line", "exp ls --sort=na")
    assert out == "name \n"
    _, out, _ = run("__complete", "--shell", "bash", "--line", "exp cat /recipes/po")
    assert out == "/recipes/power-up-smoothie \n"
    _, out, _ = run("__complete", "--shell", "bash", "--line", "exp ")
    assert "ls " in out.splitlines()


def test_files_directive(site):
    assert values("upload", "") == [":files"]


def test_bookmarks_and_classes(signed_in):
    run("hash", "-d", "img=/media/images")
    assert values("cd", "~i") == ["~img/"]
    run("classes")
    assert values("create", "/blog", "ng_") == ["ng_category", "ng_recipe"]
    assert values("create", "/blog", "article", "-f", "ti") == ["title="]
    assert values("cat", "/about", "-f", "au") == ["author"]


def test_completion_never_prints_errors(site, monkeypatch):
    monkeypatch.setenv("EXP_TOKEN", "bad")
    code, out, err = run("__complete", "--", "cat", "/rec")
    assert code == 0 and out == "" and err == ""
