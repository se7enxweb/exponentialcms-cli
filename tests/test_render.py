from __future__ import annotations

import io

from exponentialcms_cli.output import Out, columns, table, visible_len
from exponentialcms_cli.render import html_to_text


def plain() -> Out:
    return Out(io.StringIO(), "never")


def test_paragraphs_wrap():
    text = html_to_text("<p>" + "word " * 40 + "</p><p>Second</p>", plain(), 30)
    assert all(len(line) <= 30 for line in text.splitlines())
    assert "\n\nSecond" in text


def test_lists_nested():
    text = html_to_text("<ol><li>One<ul><li>Inner</li></ul></li><li>Two</li></ol>", plain(), 60)
    assert "1. One" in text and "• Inner" in text and "2. Two" in text


def test_links_and_styles():
    out = Out(io.StringIO(), "always")
    colored = html_to_text('<p><strong>B</strong> <a href="http://x">L</a></p>', out, 60)
    assert "\x1b[1m" in colored
    assert "L <http://x>" in html_to_text('<a href="http://x">L</a>', plain(), 60)


def test_table_and_pre():
    text = html_to_text("<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>22</td></tr></table>", plain(), 60)
    assert text.splitlines()[0].startswith("┌") and "│ A │ B  │" in text
    assert "  x = 1" in html_to_text("<pre>  x = 1</pre>", plain(), 60)


def test_skip_scripts_and_entities():
    assert html_to_text("<script>bad()</script><p>a &amp; b</p>", plain(), 60) == "a & b"


def test_visible_len_and_table():
    assert visible_len("\x1b[1mab\x1b[0m") == 2
    assert visible_len("日本") == 4
    assert table([["a", "bb"], ["ccc", "d"]]) == "a    bb\nccc  d\n"
    assert columns(["a", "b", "c"], 6) == "a  c\nb\n"
