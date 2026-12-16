from __future__ import annotations

import csv
import io
import json

from conftest import lines, run


def test_ls_root(site):
    code, out, _ = run("ls")
    assert code == 0
    assert lines(out) == ["recipes", "blog", "media", "about"]


def test_ls_long_and_hidden(site):
    code, out, _ = run("ls", "-l", "/blog")
    assert code == 0
    assert "hello-world" in out and "secret" not in out
    code, out, _ = run("ls", "-a", "/blog")
    assert "secret" in out


def test_ls_sort_and_limit(site):
    _, out, _ = run("ls", "--sort", "name", "/recipes")
    assert lines(out) == ["overnight-oatmeal", "power-up-smoothie"]
    _, out, _ = run("ls", "--sort", "name", "-r", "--limit", "1", "/recipes")
    assert lines(out) == ["power-up-smoothie"]


def test_ls_pages_through_everything(site):
    _, state = site
    state.page_size = 1
    _, out, _ = run("ls", "/")
    assert len(lines(out)) == 4


def test_ls_json_and_ndjson(site):
    _, out, _ = run("ls", "--json", "/recipes")
    data = json.loads(out)
    assert [d["name"] for d in data] == ["Power-up Smoothie", "Overnight Oatmeal"] or len(data) == 2
    _, out, _ = run("ls", "--ndjson", "/recipes")
    assert all(json.loads(x)["classIdentifier"] == "ng_recipe" for x in lines(out))


def test_ls_glob(site):
    code, out, _ = run("ls", "/recipes/*smoothie*")
    assert code == 0 and lines(out) == ["/recipes/power-up-smoothie"]
    _, out, _ = run("ls", "/**/*.jpg")  # the recipe has a JPEG image field too
    assert sorted(lines(out)) == ["/media/images/sunset", "/recipes/power-up-smoothie"]
    _, out, _ = run("ls", "/media/**/*.png")
    assert lines(out) == ["/media/images/logo"]
    code, _, err = run("ls", "/nothing*")
    assert code == 3 and "no matches" in err


def test_ls_recursive(site):
    _, out, _ = run("ls", "-R", "/media")
    assert "/media/images:" in out and "sunset" in out


def test_first_cd_minus_goes_back_to_the_root(site):
    run("cd", "/recipes")
    assert run("cd", "-")[1].strip() == "/"


def test_cd_pwd_and_relative(site):
    assert run("cd", "/recipes")[0] == 0
    assert run("pwd")[1].strip() == "/recipes"
    assert "power-up-smoothie" in run("ls")[1]
    assert run("cd", "..")[0] == 0
    assert run("pwd")[1].strip() == "/"
    assert run("cd", "-")[1].strip() == "/recipes"
    assert run("pwd", "--id")[1].strip() == "@10"
    run("cd", "@31")
    assert run("pwd")[1].strip() == "/media/images"
    code, _, err = run("cd", "/nope")
    assert code == 3 and "no such location" in err


def test_cd_by_url_and_title(site):
    url, _ = site
    run("cd", url + "/blog")
    assert run("pwd")[1].strip() == "/blog"
    run("cd", "/")
    run("cd", "About us")
    assert run("pwd")[1].strip() == "/about"


def test_stack_and_named_locations(site):
    run("pushd", "/recipes")
    run("pushd", "/blog")
    _, out, _ = run("dirs")
    assert out.split() == ["/blog", "/recipes", "/"]
    run("popd")
    assert run("pwd")[1].strip() == "/recipes"
    assert run("hash", "-d", "img=/media/images")[0] == 0
    assert run("hash", "-d")[1].strip() == "img=/media/images"
    run("cd", "~img")
    assert run("pwd")[1].strip() == "/media/images"
    _, out, _ = run("ls", "~img/..")
    assert "images" in out


def test_cat_renders_rich_text(site):
    code, out, _ = run("cat", "/recipes/power-up-smoothie")
    assert code == 0
    assert "• Spinach" in out
    assert "the source <https://example.com/x>" in out
    assert "┌" in out and "Spinach" in out and "85" in out
    assert "\x1b[" not in out  # no colors into a pipe


def test_cat_fields_raw_and_json(site):
    _, out, _ = run("cat", "--raw", "-f", "body", "/recipes/power-up-smoothie")
    assert out.startswith("<h3>Ingredients</h3>")
    _, out, _ = run("cat", "--json", "/recipes/power-up-smoothie")
    assert json.loads(out)["fields"]["servings"] == 2
    code, _, err = run("cat", "-f", "nope", "/about")
    assert code == 3 and "no field nope" in err


def test_show_header(site):
    _, out, _ = run("show", "/about")
    assert "About us" in out and "@40" in out and "article" in out


def test_colors(site, monkeypatch):
    _, out, _ = run("--color", "always", "ls", "/")
    assert "\x1b[" in out
    monkeypatch.setenv("FORCE_COLOR", "1")
    assert "\x1b[" in run("ls", "/")[1]
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.delenv("FORCE_COLOR")
    assert "\x1b[" not in run("ls", "/")[1]


def test_tree(site):
    _, out, _ = run("tree", "-L", "3", "/")
    assert "├── recipes\n" in out and "└── sunset" in out and "4 containers, 6 items" in out
    _, out, _ = run("tree", "--json", "-L", "1", "/")
    assert [c["path"] for c in json.loads(out)["children"]] == ["/recipes", "/blog", "/media", "/about"]


def test_find(site):
    _, out, _ = run("find", "/", "-c", "ng_recipe")
    assert lines(out) == ["/recipes/overnight-oatmeal", "/recipes/power-up-smoothie"] or set(lines(out)) == {
        "/recipes/overnight-oatmeal",
        "/recipes/power-up-smoothie",
    }
    _, out, _ = run("find", "/", "--name", "*sun*")
    assert lines(out) == ["/media/images/sunset"]
    _, out, _ = run("find", "/", "--newer", "2026-11-01")
    assert lines(out) == ["/recipes/power-up-smoothie"]
    _, out, _ = run("find", "/", "--field", "author~^jane")
    assert lines(out) == ["/blog/hello-world"]
    _, out, _ = run("find", "/", "--field", "body~blend")
    assert lines(out) == ["/recipes/power-up-smoothie"]
    _, out, _ = run("find", "/", "-a", "-c", "article", "--ndjson")
    assert {json.loads(x)["name"] for x in lines(out)} == {"Hello World", "Secret", "About us"}
    _, out, _ = run("find", "/", "--maxdepth", "1")
    assert len(lines(out)) == 4
    code, _, err = run("find", "/", "--newer", "yesterday-ish")
    assert code == 2


def test_grep(site):
    code, out, _ = run("grep", "smoothie")
    assert code == 0 and "/recipes/power-up-smoothie" in out
    code, out, _ = run("grep", "-l", "hi", "/blog")
    assert code == 0 and lines(out) == ["/blog/hello-world"]
    code, out, _ = run("grep", "zzzz")
    assert code == 1 and out == ""


def test_resolve(site):
    _, out, _ = run("resolve", "/recipes/power-up-smoothie", "--json")
    data = json.loads(out)
    assert data["location"] == 11 and data["path"] == "/recipes/power-up-smoothie"
    _, out, _ = run("resolve", "@32")
    assert out.startswith("@32\t/media/images/sunset\t")


def test_open_print(site):
    _, out, _ = run("open", "--print", "/about")
    assert out.strip() == "http://site.test/about"


def test_classes_need_sign_in(site):
    code, _, err = run("classes")
    assert code == 4 and "sign in" in err


def test_classes(signed_in):
    _, out, _ = run("classes")
    assert "ng_recipe" in out and "container" in out
    _, out, _ = run("classes", "ng_recipe")
    assert "servings" in out and "ezinteger" in out


def test_export(site, tmp_path):
    target = tmp_path / "r.csv"
    assert run("export", "-R", "-c", "ng_recipe", "-F", "csv", "-o", str(target), "/recipes")[0] == 0
    rows = list(csv.DictReader(io.StringIO(target.read_text(encoding="utf-8"))))
    assert {r["name"] for r in rows} == {"Power-up Smoothie", "Overnight Oatmeal"}
    assert "Spinach" in next(r for r in rows if r["name"] == "Power-up Smoothie")["body"]
    _, out, _ = run("export", "-F", "md", "/recipes/power-up-smoothie")
    assert "# Power-up Smoothie" in out and "- Spinach" in out and "[the source](https://example.com/x)" in out
    _, out, _ = run("export", "-R", "-F", "ndjson", "/media")
    assert len(lines(out)) == 4


def test_info_version_capabilities(site):
    _, out, _ = run("info")
    assert "6.0.15mock" in out and "anonymous" in out
    _, out, _ = run("version", "--json")
    assert json.loads(out)["exp"] == "0.1.0"
    _, out, _ = run("capabilities", "--json")
    data = json.loads(out)
    assert data["graphql"] is True and data["write"]["create"] == "graphql"


def test_exit_codes(site, monkeypatch):
    assert run("nosuchcommand")[0] == 2
    assert run("cat", "/nope")[0] == 3
    monkeypatch.setenv("EXP_TOKEN", "wrong")
    assert run("ls", "/")[0] == 4
