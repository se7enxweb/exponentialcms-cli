from __future__ import annotations

import pytest

from exponentialcms_cli.repl.parse import ParseError, expand_braces, expand_history, lex, parse, split_items


def test_history():
    h = ["ls -l /recipes", "cat /about"]
    assert expand_history("!!", h) == "cat /about"
    assert expand_history("ls !$", h) == "ls /about"
    assert expand_history("echo !^", h) == "echo /about"
    assert expand_history("!ls", h) == "ls -l /recipes"
    assert expand_history("!1 | head", h) == "ls -l /recipes | head"
    assert expand_history("!-1", h) == "cat /about"
    assert expand_history("echo '!!'", h) == "echo '!!'"
    assert expand_history("! git status", h) == "! git status"
    with pytest.raises(ParseError):
        expand_history("!zzz", h)


def test_chains():
    assert split_items("a; b && c || d") == [("", "a"), (";", " b "), ("&&", " c "), ("||", " d")]
    assert split_items("echo 'a;b'") == [("", "echo 'a;b'")]


def test_lex_quotes_vars_pipes_redirects():
    words, pipe, redirect = lex("""cat "$X/y" '$X' a\\ b ${X}z | sort -r""", {"X": "/r"})
    assert [w.text for w in words] == ["cat", "/r/y", "$X", "a b", "/rz"]
    assert pipe == "sort -r" and redirect is None
    words, pipe, redirect = lex("ls -l > out.txt", {})
    assert redirect == (">", "out.txt") and pipe is None
    words, _, _ = lex("ls /a/* '/b/*' {x,y}", {})
    assert [w.globbable for w in words] == [False, True, False, False]
    assert words[3].braceable
    with pytest.raises(ParseError):
        lex("ls 'open", {})
    with pytest.raises(ParseError):
        lex("ls |", {})


def test_parse_shell_escape():
    items = parse("! git status; ls", {})
    assert items[0].raw_shell == "git status" and items[1].words[0].text == "ls"


def test_braces():
    assert expand_braces("/{a,b}/x") == ["/a/x", "/b/x"]
    assert expand_braces("p{1..3}") == ["p1", "p2", "p3"]
    assert expand_braces("{a..c}") == ["a", "b", "c"]
    assert expand_braces("{x,{y,z}}") == ["x", "y", "z"]
    assert expand_braces("{01..03}") == ["01", "02", "03"]
    assert expand_braces("{lonely}") == ["{lonely}"]
