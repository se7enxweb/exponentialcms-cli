"""Terminal output: colors (``NO_COLOR``, ``FORCE_COLOR``, pipes), a pager, tables and JSON.

Colors are on when standard output is a terminal, ``NO_COLOR`` is not set (https://no-color.org) and ``TERM`` is
not ``dumb``; ``--color=always|never`` and ``FORCE_COLOR`` decide instead. JSON is written compact when it goes to
a pipe (one document, or one per line with ``--ndjson``) and indented on a terminal.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import unicodedata
from typing import IO, Any, Iterable, List, Optional, Sequence

CODES = {
    "reset": "0",
    "bold": "1",
    "dim": "2",
    "italic": "3",
    "underline": "4",
    "red": "31",
    "green": "32",
    "yellow": "33",
    "blue": "34",
    "magenta": "35",
    "cyan": "36",
    "gray": "90",
    "bright_blue": "94",
}


class Out:
    """Where a command writes. The shell swaps ``stream`` for a buffer when a command feeds a pipe."""

    def __init__(self, stream: Optional[IO[str]] = None, color: str = "auto", pager: Optional[str] = None) -> None:
        self.stream: IO[str] = stream or sys.stdout
        self.color_mode = color
        self.pager_command = pager
        self.use_pager = True

    @property
    def tty(self) -> bool:
        try:
            return bool(self.stream.isatty())
        except (AttributeError, ValueError):
            return False

    @property
    def color(self) -> bool:
        if self.color_mode == "always":
            return True
        if self.color_mode == "never":
            return False
        if os.environ.get("NO_COLOR"):
            return False
        if os.environ.get("FORCE_COLOR"):
            return True
        return self.tty and os.environ.get("TERM") != "dumb"

    @property
    def width(self) -> int:
        if not self.tty:
            return int(os.environ.get("COLUMNS", "100") or 100)
        return shutil.get_terminal_size((100, 24)).columns

    def style(self, text: str, *styles: str) -> str:
        if not self.color or not styles or not text:
            return text
        codes = ";".join(CODES[s] for s in styles if s in CODES)
        return f"\x1b[{codes}m{text}\x1b[0m"

    def link(self, text: str, url: str) -> str:
        """An OSC 8 hyperlink on a color terminal; plain text otherwise."""
        if self.color and self.tty and url:
            return f"\x1b]8;;{url}\x1b\\{text}\x1b]8;;\x1b\\"
        return text

    def write(self, text: str = "") -> None:
        self.stream.write(text)

    def line(self, text: str = "") -> None:
        self.stream.write(text + "\n")

    def json(self, data: Any) -> None:
        if self.tty:
            self.line(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            self.line(json.dumps(data, ensure_ascii=False, separators=(",", ":")))

    def ndjson(self, rows: Iterable[Any]) -> None:
        for row in rows:
            self.line(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            self.stream.flush()

    def page(self, text: str) -> None:
        """Show text through the pager when it is longer than the terminal and we are on one."""
        if not (self.use_pager and self.tty and self.stream is sys.stdout):
            self.write(text)
            return
        lines = text.count("\n")
        rows = shutil.get_terminal_size((100, 24)).lines
        command = self.pager_command or os.environ.get("EXP_PAGER") or os.environ.get("PAGER") or "less"
        if lines < rows - 1 or command in ("", "cat"):
            self.write(text)
            return
        env = dict(os.environ)
        env.setdefault("LESS", "FRX")
        try:
            proc = subprocess.Popen(command, shell=True, stdin=subprocess.PIPE, env=env)
            assert proc.stdin is not None
            proc.stdin.write(text.encode("utf-8", "replace"))
            proc.stdin.close()
            proc.wait()
        except (OSError, BrokenPipeError):
            self.write(text)


def visible_len(text: str) -> int:
    """The width of text on the terminal: escape sequences count 0, wide (CJK) characters 2."""
    width = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\x1b":
            if text.startswith("\x1b]8;;", i):
                end = text.find("\x1b\\", i + 4)
                i = end + 2 if end >= 0 else len(text)
                continue
            end = i + 1
            while end < len(text) and not text[end].isalpha():
                end += 1
            i = end + 1
            continue
        if unicodedata.combining(ch):
            pass
        elif unicodedata.east_asian_width(ch) in ("W", "F"):
            width += 2
        else:
            width += 1
        i += 1
    return width


def pad(text: str, width: int, right: bool = False) -> str:
    gap = max(0, width - visible_len(text))
    return (" " * gap + text) if right else (text + " " * gap)


def table(rows: Sequence[Sequence[str]], header: Optional[Sequence[str]] = None, right: Sequence[int] = ()) -> str:
    """Columns separated by two spaces; the last column is never padded."""
    all_rows: List[Sequence[str]] = [list(header)] if header else []
    all_rows += [list(r) for r in rows]
    if not all_rows:
        return ""
    cols = max(len(r) for r in all_rows)
    widths = [max((visible_len(r[c]) for r in all_rows if c < len(r)), default=0) for c in range(cols)]
    buf = io.StringIO()
    for row in all_rows:
        cells = []
        for c, cell in enumerate(row):
            last = c == len(row) - 1
            cells.append(cell if last and c not in right else pad(cell, widths[c], c in right))
        buf.write("  ".join(cells).rstrip() + "\n")
    return buf.getvalue()


def columns(names: Sequence[str], width: int) -> str:
    """``ls`` without ``-l``: names in columns, filled top to bottom."""
    if not names:
        return ""
    longest = max(visible_len(n) for n in names) + 2
    per_row = max(1, width // longest)
    nrows = (len(names) + per_row - 1) // per_row
    lines = []
    for r in range(nrows):
        cells = [names[c * nrows + r] for c in range(per_row) if c * nrows + r < len(names)]
        lines.append("".join(pad(x, longest) for x in cells[:-1]) + cells[-1])
    return "\n".join(lines) + "\n"
