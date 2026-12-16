"""Rich text (the HTML a field carries) for the terminal: headings, bold, italics, links, lists, tables, code.

Only the standard library's ``html.parser``: no browser, no network. Links are OSC 8 hyperlinks on a color
terminal and ``text <url>`` elsewhere, so they survive a pipe.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

from exponentialcms_cli.output import Out, pad, visible_len

BLOCKS = {
    "p", "div", "section", "article", "header", "footer", "aside", "figure", "figcaption",
    "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "blockquote", "pre", "table", "tr", "hr", "dl", "dt", "dd",
}  # fmt: skip
SKIP = {"script", "style", "template", "noscript"}
INLINE_STYLE = {"strong": "bold", "b": "bold", "em": "italic", "i": "italic", "u": "underline", "code": "cyan"}

Run = Tuple[str, Tuple[str, ...], Optional[str]]  # text, styles, link


class _Renderer(HTMLParser):
    def __init__(self, out: Out, width: int) -> None:
        super().__init__(convert_charrefs=True)
        self.out = out
        self.width = max(20, width)
        self.lines: List[str] = []
        self.runs: List[Run] = []
        self.styles: List[str] = []
        self.links: List[Optional[str]] = []
        self.prefix: List[str] = []  # indentation per open list or quote
        self.lists: List[List[int]] = []  # [counter] per list, -1 for bullets
        self.first_prefix: Optional[str] = None  # the bullet of the item whose first line comes next
        self.skip = 0
        self.pre = 0
        self.heading: Optional[str] = None
        self.table: Optional[List[List[List[Run]]]] = None
        self.cell: Optional[List[Run]] = None
        self.header_rows = 0

    # -- the parser's callbacks ---------------------------------------------------------------------------------

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        a = dict(attrs)
        if tag in SKIP:
            self.skip += 1
            return
        if tag == "table":
            self.flush()
            self.table = []
            self.header_rows = 0
            return
        if self.table is not None:
            if tag == "tr":
                self.table.append([])
            elif tag in ("td", "th"):
                self.cell = []
                if not self.table:
                    self.table.append([])
                self.table[-1].append(self.cell)
                if tag == "th" and len(self.table) == 1:
                    self.header_rows = 1
                if tag == "th":
                    self.styles.append("bold")
            elif tag in INLINE_STYLE:
                self.styles.append(INLINE_STYLE[tag])
            elif tag == "a":
                self.links.append(a.get("href"))
            return
        if tag in BLOCKS:
            self.flush()
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.blank()
            self.heading = tag
            self.styles.append("bold")
            if tag in ("h1", "h2"):
                self.styles.append("magenta")
        elif tag in ("ul", "ol"):
            self.lists.append([1 if tag == "ol" else -1])
            self.prefix.append("")
        elif tag == "li":
            counter = self.lists[-1] if self.lists else [-1]
            bullet = "• " if counter[0] < 0 else f"{counter[0]}. "
            if counter[0] >= 0:
                counter[0] += 1
            if self.prefix:
                self.prefix[-1] = " " * len(bullet)
            self.first_prefix = bullet
        elif tag == "blockquote":
            self.prefix.append("│ ")
        elif tag == "pre":
            self.pre += 1
        elif tag == "br":
            self.runs.append(("\n", (), None))
        elif tag == "hr":
            self.lines.append(self.out.style("─" * min(self.width, 60), "dim"))
        elif tag == "img":
            alt = a.get("alt") or "image"
            self.runs.append((f"[{alt}]", ("dim",), a.get("src")))
        elif tag in INLINE_STYLE:
            self.styles.append(INLINE_STYLE[tag])
        elif tag == "a":
            self.links.append(a.get("href"))
        elif tag == "p":
            self.blank()

    def handle_startendtag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in ("br", "hr", "img"):
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if self.table is not None:
            if tag in ("td", "th"):
                self.cell = None
                if tag == "th" and "bold" in self.styles:
                    self.styles.remove("bold")
            elif tag == "table":
                self.render_table()
                self.table = None
            elif tag in INLINE_STYLE and self.styles:
                self.styles.pop()
            elif tag == "a" and self.links:
                self.links.pop()
            return
        if tag in INLINE_STYLE and self.styles:
            self.styles.pop()
        elif tag == "a" and self.links:
            self.links.pop()
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.flush()
            self.styles = [s for s in self.styles if s not in ("bold", "magenta")]
            self.heading = None
        elif tag in ("ul", "ol"):
            self.flush()
            if self.lists:
                self.lists.pop()
            if self.prefix:
                self.prefix.pop()
            if not self.lists:
                self.blank()
        elif tag == "blockquote":
            self.flush()
            if self.prefix:
                self.prefix.pop()
        elif tag == "pre":
            self.flush()
            self.pre = max(0, self.pre - 1)
        elif tag in BLOCKS:
            self.flush()

    def handle_data(self, data: str) -> None:
        if self.skip:
            return
        if not self.pre:
            data = re.sub(r"\s+", " ", data)
        if not data:
            return
        styles = tuple(self.styles) + (("dim",) if self.pre else ())
        link = next((x for x in reversed(self.links) if x), None)
        if self.cell is not None:
            self.cell.append((data, styles, link))
        elif self.table is None:
            self.runs.append((data, styles, link))

    # -- layout -------------------------------------------------------------------------------------------------

    def blank(self) -> None:
        if self.lines and self.lines[-1] != "":
            self.lines.append("")

    def flush(self) -> None:
        if not self.runs:
            return
        runs, self.runs = self.runs, []
        indent = "".join(self.prefix[:-1]) + (self.prefix[-1] if self.prefix else "")
        first = indent
        if self.first_prefix is not None:
            first = "".join(self.prefix[:-1]) + self.first_prefix
            self.first_prefix = None
        if self.pre:
            text = "".join(r[0] for r in runs)
            for i, raw in enumerate(text.strip("\n").split("\n")):
                self.lines.append((first if i == 0 else indent) + self.out.style(raw, "dim"))
            return
        for i, line in enumerate(wrap(self.out, runs, self.width - visible_len(indent))):
            if not line.strip() and i == 0:
                continue
            self.lines.append((first if i == 0 else indent) + line)
        if self.heading in ("h1", "h2"):
            pass

    def render_table(self) -> None:
        rows = [r for r in (self.table or []) if r]
        if not rows:
            return
        cols = max(len(r) for r in rows)
        texts = [[self.cell_text(r[c]) if c < len(r) else "" for c in range(cols)] for r in rows]
        widths = [max(visible_len(t[c]) for t in texts) for c in range(cols)]
        room = self.width - (3 * cols + 1)
        while sum(widths) > room and max(widths) > 8:
            widths[widths.index(max(widths))] -= 1
        line = self.out.style
        top = line("┌" + "┬".join("─" * (w + 2) for w in widths) + "┐", "dim")
        mid = line("├" + "┼".join("─" * (w + 2) for w in widths) + "┤", "dim")
        bottom = line("└" + "┴".join("─" * (w + 2) for w in widths) + "┘", "dim")
        bar = line("│", "dim")
        self.blank()
        self.lines.append(top)
        for i, row in enumerate(rows):
            wrapped = [
                wrap(self.out, row[c] if c < len(row) else [], widths[c]) or [""] for c in range(cols)
            ]
            height = max(len(w) for w in wrapped)
            for h in range(height):
                cells = [pad(wrapped[c][h] if h < len(wrapped[c]) else "", widths[c]) for c in range(cols)]
                self.lines.append(bar + " " + f" {bar} ".join(cells) + " " + bar)
            if i == self.header_rows - 1 and len(rows) > 1:
                self.lines.append(mid)
        self.lines.append(bottom)
        self.blank()

    def cell_text(self, runs: List[Run]) -> str:
        return "".join(r[0] for r in runs).strip()

    def result(self) -> str:
        self.flush()
        while self.lines and self.lines[-1] == "":
            self.lines.pop()
        while self.lines and self.lines[0] == "":
            self.lines.pop(0)
        return "\n".join(line.rstrip() for line in self.lines)


def wrap(out: Out, runs: List[Run], width: int) -> List[str]:
    """Word-wrap styled runs to ``width`` visible columns."""
    width = max(10, width)
    lines: List[str] = []
    current: List[str] = []
    length = 0
    pending_space = False
    links_shown: Dict[str, bool] = {}

    def emit() -> None:
        nonlocal current, length
        lines.append("".join(current).rstrip())
        current, length = [], 0

    for text, styles, link in runs:
        tail = ""
        if link and not (out.color and out.tty) and link not in links_shown and not text.startswith("["):
            tail = f" <{link}>"
            links_shown[link] = True
        for piece in re.split(r"(\n| )", text + tail):
            if piece == "\n":
                emit()
                pending_space = False
                continue
            if piece == " ":
                pending_space = bool(current)
                continue
            if not piece:
                continue
            word_len = visible_len(piece)
            if length and length + (1 if pending_space else 0) + word_len > width:
                emit()
                pending_space = False
            if pending_space:
                current.append(" ")
                length += 1
                pending_space = False
            styled = out.style(piece, *(styles + (("underline", "blue") if link else ())))
            if link and out.color and out.tty:
                styled = out.link(styled, link)
            current.append(styled)
            length += word_len
    if current:
        emit()
    return lines


def html_to_text(html: str, out: Out, width: Optional[int] = None) -> str:
    renderer = _Renderer(out, width or out.width)
    renderer.feed(html)
    renderer.close()
    return renderer.result()


def field_text(value: Any, out: Out, width: int) -> str:
    """One field's value for `exp cat`: rich text rendered, files and images as their address, the rest compact."""
    if value is None:
        return out.style("(empty)", "dim")
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        if isinstance(value.get("html"), str):
            return html_to_text(value["html"], out, width)
        if isinstance(value.get("url"), str):
            label = value.get("alt") or value.get("fileName") or value.get("text") or ""
            size = f" {value['width']}x{value['height']}" if value.get("width") else ""
            url = value["url"]
            return (f"{label} " if label else "") + out.link(out.style(url, "underline", "blue"), url) + size
        parts = [f"{k}: {field_text(v, out, width)}" for k, v in value.items() if v not in (None, [], {}, "")]
        return "; ".join(parts) if parts else out.style("(empty)", "dim")
    if isinstance(value, list):
        if not value:
            return out.style("(none)", "dim")
        if all(isinstance(v, (str, int, float)) for v in value):
            return ", ".join(str(v) for v in value)
        return "\n".join("• " + field_text(v, out, width - 2).replace("\n", "\n  ") for v in value)
    return str(value)
