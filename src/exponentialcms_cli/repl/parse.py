"""The interactive shell's language: history expansion, chains, pipes, quoting, variables, braces.

    line     := item (( ';' | '&&' | '||' ) item)*
    item     := exp-words [ ('>' | '>>') file ] [ '|' os-shell-text ]
              | '!' ' ' os-shell-text                     (the whole item goes to the OS shell)

* history: ``!!`` the last line, ``!$`` its last word, ``!^`` its first argument, ``!*`` all its arguments,
  ``!n`` / ``!-n`` line n / n lines back, ``!text`` the last line starting with text (not in single quotes)
* words: 'single' and "double" quotes, backslash escapes; ``$NAME`` and ``${NAME}`` expand (not in single quotes);
  ``$?`` is the last exit status
* braces: ``{a,b,c}`` and ``{1..5}`` / ``{a..e}`` expand in unquoted words, nested braces too
* what follows the first ``|`` runs in the OS shell (``sh -c``; ``cmd.exe`` on Windows) with exp's output as input
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple


class ParseError(Exception):
    pass


@dataclass
class Word:
    text: str
    globbable: bool = False  # a glob character appeared outside quotes
    braceable: bool = False  # a brace appeared outside quotes


@dataclass
class Item:
    op: str  # the operator before it: "" (first), ";", "&&", "||"
    words: List[Word] = field(default_factory=list)
    redirect: Optional[Tuple[str, str]] = None  # (">" or ">>", file)
    pipe: Optional[str] = None  # the OS shell text after the first |
    raw_shell: Optional[str] = None  # `! command`: the item runs in the OS shell entirely


# -- history ----------------------------------------------------------------------------------------------------


def expand_history(line: str, history: Sequence[str]) -> str:
    """bash/zsh history expansion; raises ParseError for an event that is not there."""
    if "!" not in line:
        return line
    out: List[str] = []
    i = 0
    quote: Optional[str] = None
    last = history[-1] if history else None

    def need_last() -> str:
        if last is None:
            raise ParseError("!: no previous command")
        return last

    while i < len(line):
        ch = line[i]
        if ch == "\\" and i + 1 < len(line):
            out.append(line[i : i + 2])
            i += 2
            continue
        if quote == "'":
            if ch == "'":
                quote = None
            out.append(ch)
            i += 1
            continue
        if ch in ("'", '"'):
            quote = None if quote == ch else (ch if quote is None else quote)
            out.append(ch)
            i += 1
            continue
        if ch != "!" or i + 1 >= len(line) or line[i + 1] in " \t=(" or (i == 0 and line[1:2] == " "):
            out.append(ch)
            i += 1
            continue
        nxt = line[i + 1]
        if nxt == "!":
            out.append(need_last())
            i += 2
        elif nxt in "$^*":
            words = _split_simple(need_last())
            if nxt == "$":
                out.append(words[-1] if words else "")
            elif nxt == "^":
                out.append(words[1] if len(words) > 1 else "")
            else:
                out.append(" ".join(words[1:]))
            i += 2
        else:
            m = re.match(r"-?\d+", line[i + 1 :])
            if m:
                n = int(m.group(0))
                index = n - 1 if n > 0 else len(history) + n
                if not 0 <= index < len(history):
                    raise ParseError(f"!{m.group(0)}: event not found")
                out.append(history[index])
                i += 1 + len(m.group(0))
            else:
                m = re.match(r"[^\s;&|<>()'\"]+", line[i + 1 :])
                prefix = m.group(0) if m else ""
                found = next((h for h in reversed(history) if h.startswith(prefix)), None)
                if not prefix or found is None:
                    raise ParseError(f"!{prefix}: event not found")
                out.append(found)
                i += 1 + len(prefix)
    return "".join(out)


def _split_simple(line: str) -> List[str]:
    try:
        return [w.text for w in lex(line, {})[0]]
    except ParseError:
        return line.split()


# -- items ------------------------------------------------------------------------------------------------------


def split_items(line: str) -> List[Tuple[str, str]]:
    """(operator before, text) for each part of a chain, split at top-level ; && ||."""
    parts: List[Tuple[str, str]] = []
    op = ""
    start = 0
    i = 0
    quote: Optional[str] = None
    while i < len(line):
        ch = line[i]
        if ch == "\\" and quote != "'":
            i += 2
            continue
        if quote:
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        two = line[i : i + 2]
        if two in ("&&", "||") or ch == ";":
            parts.append((op, line[start:i]))
            op = two if two in ("&&", "||") else ";"
            i += len(op)
            start = i
            continue
        i += 1
    if quote:
        raise ParseError(f"unclosed quote {quote}")
    parts.append((op, line[start:]))
    return [(o, t) for o, t in parts if t.strip() or o == ""]


def parse(line: str, variables: Dict[str, str]) -> List[Item]:
    items: List[Item] = []
    for op, text in split_items(line):
        if not text.strip():
            if op:
                raise ParseError(f"nothing after {op}")
            continue
        stripped = text.lstrip()
        if stripped.startswith("! ") or stripped == "!":
            items.append(Item(op, raw_shell=stripped[1:].strip()))
            continue
        words, pipe, redirect = lex(text, variables)
        items.append(Item(op, words, redirect, pipe))
    return items


def lex(text: str, variables: Dict[str, str]) -> Tuple[List[Word], Optional[str], Optional[Tuple[str, str]]]:
    """Words of one item, the OS shell text after a top-level |, and a > or >> redirection."""
    words: List[Word] = []
    cur: List[str] = []
    in_word = False
    globbable = braceable = False
    redirect_op: Optional[str] = None
    redirect: Optional[Tuple[str, str]] = None
    i = 0
    quote: Optional[str] = None

    def finish() -> None:
        nonlocal cur, in_word, globbable, braceable, redirect_op, redirect
        if not in_word:
            return
        word = Word("".join(cur), globbable, braceable)
        if redirect_op:
            redirect = (redirect_op, word.text)
            redirect_op = None
        else:
            words.append(word)
        cur, in_word, globbable, braceable = [], False, False, False

    while i < len(text):
        ch = text[i]
        if quote == "'":
            if ch == "'":
                quote = None
            else:
                cur.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if quote == '"' and nxt not in '"\\$`':
                cur.append(ch)
            cur.append(nxt)
            in_word = True
            i += 2
            continue
        if quote == '"':
            if ch == '"':
                quote = None
                i += 1
                continue
            if ch == "$":
                value, i = _variable(text, i, variables)
                cur.append(value)
                continue
            cur.append(ch)
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            in_word = True
            i += 1
            continue
        if ch in " \t\n":
            finish()
            i += 1
            continue
        if ch == "|":
            finish()
            if redirect_op:
                raise ParseError(f"no file after {redirect_op}")
            return words, text[i + 1 :].strip() or _raise("nothing after |"), redirect
        if ch == ">":
            finish()
            if redirect_op or redirect:
                raise ParseError("one redirection per command")
            redirect_op = ">>" if text[i : i + 2] == ">>" else ">"
            i += len(redirect_op)
            continue
        if ch == "$":
            value, i = _variable(text, i, variables)
            cur.append(value)
            in_word = True
            continue
        if ch in "*?[":
            globbable = True
        if ch == "{":
            braceable = True
        cur.append(ch)
        in_word = True
        i += 1
    if quote:
        raise ParseError(f"unclosed quote {quote}")
    finish()
    if redirect_op:
        raise ParseError(f"no file after {redirect_op}")
    return words, None, redirect


def _raise(message: str) -> str:
    raise ParseError(message)


def _variable(text: str, i: int, variables: Dict[str, str]) -> Tuple[str, int]:
    m = re.match(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*)|(\?))", text[i:])
    if not m:
        return "$", i + 1
    name = m.group(1) or m.group(2) or m.group(3)
    return variables.get(name, ""), i + len(m.group(0))


# -- braces -----------------------------------------------------------------------------------------------------


def expand_braces(text: str) -> List[str]:
    """``a{b,c}d`` -> abd acd; ``{1..3}`` -> 1 2 3; ``{a..c}``; nested; a lone brace stays."""
    depth = 0
    start = -1
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0:
                inner = text[start + 1 : i]
                options = _brace_options(inner)
                if options is None:
                    rest = expand_braces(text[i + 1 :])
                    return [text[: i + 1] + r for r in rest]
                head, tail = text[:start], text[i + 1 :]
                out: List[str] = []
                for option in options:
                    out.extend(expand_braces(head + option + tail))
                return out
    return [text]


def _brace_options(inner: str) -> Optional[List[str]]:
    m = re.fullmatch(r"(-?\d+)\.\.(-?\d+)", inner)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        step = 1 if b >= a else -1
        width = max(len(m.group(1)), len(m.group(2))) if m.group(1).startswith("0") or m.group(2).startswith("0") else 0
        return [str(n).zfill(width) for n in range(a, b + step, step)]
    m = re.fullmatch(r"([A-Za-z])\.\.([A-Za-z])", inner)
    if m:
        a, b = ord(m.group(1)), ord(m.group(2))
        step = 1 if b >= a else -1
        return [chr(n) for n in range(a, b + step, step)]
    parts: List[str] = []
    depth = 0
    cur: List[str] = []
    for ch in inner:
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        cur.append(ch)
    parts.append("".join(cur))
    return parts if len(parts) > 1 else None


def expand_words(
    words: List[Word], glob: Callable[[str], List[str]], glob_positions: Callable[[int], bool]
) -> List[str]:
    """Brace expansion, then content globs for the words ``glob_positions`` says are paths."""
    out: List[str] = []
    for index, word in enumerate(words):
        texts = expand_braces(word.text) if word.braceable else [word.text]
        for text in texts:
            if word.globbable and index > 0 and glob_positions(index) and re.search(r"[*?\[]", text):
                matches = glob(text)
                if not matches:
                    raise ParseError(f"no matches found: {text}")
                out.extend(matches)
            else:
                out.append(text)
    return out
