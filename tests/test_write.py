from __future__ import annotations

import json

from conftest import run


def test_writes_need_sign_in(site):
    code, _, err = run("create", "/blog", "article", "-f", "title=x")
    assert code == 4 and "Sign in" in err


def test_create(signed_in):
    _, state = signed_in
    code, out, _ = run("create", "/blog", "article", "-f", "title=Hello", "-f", "body=<p>x</p>", "--html", "body",
                       "--draft")
    assert code == 0 and "DRAFT" in out
    m = state.mutations[-1]
    assert m["name"] == "createContent"
    assert m["variables"]["parent"] == 20 and m["variables"]["publish"] is False
    assert m["variables"]["fields"] == [{"identifier": "title", "value": "Hello"},
                                        {"identifier": "body", "value": "<p>x</p>", "format": "HTML"}]


def test_create_field_from_file_and_errors(signed_in, tmp_path):
    _, state = signed_in
    body = tmp_path / "b.html"
    body.write_text("<p>file</p>")
    assert run("create", "/blog", "article", "-f", f"body=@{body}", "-f", "title=T")[0] == 0
    assert state.mutations[-1]["variables"]["fields"][0]["value"] == "<p>file</p>"
    assert run("create", "/blog", "article", "-f", "title")[0] == 2
    assert run("create", "/blog", "article", "-f", "a=1", "-f", "a=2")[0] == 2


def test_edit_publish_discard(signed_in):
    _, state = signed_in
    code, out, _ = run("edit", "/about", "-f", "title=About", "--json")
    assert code == 0 and json.loads(out)["status"] == "PUBLISHED"
    assert state.mutations[-1]["variables"]["id"] == 400
    assert run("publish", "/about", "--version", "3")[0] == 0
    assert state.mutations[-1]["name"] == "publishDraft"
    code, _, err = run("publish", "/about", "--version", "3", "--expected", "5")
    assert code == 7
    assert run("discard", "/about", "--version", "3")[0] == 0


def test_edit_in_editor(signed_in, tmp_path, monkeypatch):
    _, state = signed_in
    script = tmp_path / "ed.py"
    script.write_text("import sys\np=sys.argv[1]\ns=open(p).read().replace('title: About us','title: About')\n"
                      "open(p,'w').write(s)\n")
    import sys

    monkeypatch.setenv("EDITOR", f'"{sys.executable}" "{script}"')
    code, out, _ = run("edit", "/about")
    assert code == 0
    assert state.mutations[-1]["variables"]["fields"] == [{"identifier": "title", "value": "About"}]
    monkeypatch.setenv("EDITOR", f'"{sys.executable}" -c "pass"')
    _, out, _ = run("edit", "/about")
    assert "nothing changed" in out


def test_editor_document_round_trip():
    from exponentialcms_cli.commands_write import from_document, to_document

    item = {"name": "N", "classIdentifier": "a", "fields": {"title": "T", "body": {"html": "<p>a</p>\n<p>b</p>"},
                                                           "n": 3, "img": {"url": "x"}}}
    doc = to_document(item, "/x", "publish")
    parsed = from_document(doc)
    assert parsed["title"] == ("T", None) and parsed["body"] == ("<p>a</p>\n<p>b</p>", "HTML")
    assert parsed["n"] == ("3", None) and "img" not in parsed


def test_upload(signed_in, tmp_path):
    _, state = signed_in
    photo = tmp_path / "photo.jpg"
    photo.write_bytes(b"\xff\xd8jpegdata")
    code, out, _ = run("upload", str(photo), "/media/images", "--alt", "A photo")
    assert code == 0 and "PUBLISHED" in out
    assert state.uploads[-1]["filename"] == "photo.jpg" and state.uploads[-1]["size"] == 10
    assert state.mutations[-1]["variables"]["name"] == "photo"


def test_mv_rm_hide_reveal(signed_in):
    _, state = signed_in
    assert run("mv", "/about", "/blog")[0] == 0
    assert state.mutations[-1]["variables"] == {"node": 40, "to": 20}
    code, _, err = run("rm", "/about")
    assert code == 2 and "--yes" in err
    assert run("rm", "--yes", "/about")[0] == 0
    assert state.mutations[-1]["variables"] == {"id": 40, "trash": True}
    assert run("hide", "/about", "/blog")[0] == 0
    assert run("reveal", "/about")[0] == 0


def test_cp_is_unsupported(signed_in):
    code, _, err = run("cp", "/about", "/blog")
    assert code == 6 and "not supported" in err


def test_no_graphql_means_unsupported(signed_in):
    _, state = signed_in
    state.graphql = False
    code, _, err = run("create", "/blog", "article", "-f", "title=x")
    assert code == 6 and "not supported" in err
