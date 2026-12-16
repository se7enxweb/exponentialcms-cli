"""The completion engine: one function answers every shell, and the interactive shell.

``exp __complete --shell zsh --cword 2 -- ls -l /rec`` writes the candidates for the word at index 2 of
``ls -l /rec``. Content names come from the site, cached for ``EXP_COMPLETION_TTL`` seconds (120) per location,
so a second Tab is instant and a slow site never blocks the shell for long.

Output formats (one candidate per line):

* ``plain``: ``value<TAB>description``
* ``zsh``: ``tag<TAB>value<TAB>description<TAB>nospace`` (``_exp`` groups by tag)
* ``fish``: ``value<TAB>description``
* ``bash``: the value, shell-escaped, with a trailing space unless it ends a path segment
  (``complete -o nospace`` is used on every bash version, so bash 3.2 needs no ``compopt``)

A line ``:files`` (alone) asks the shell to complete file names instead.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from exponentialcms_cli import classes_cache
from exponentialcms_cli.config import cache_dir
from exponentialcms_cli.context import Ctx
from exponentialcms_cli.errors import CLIError
from exponentialcms_cli.spec import COMMANDS, GLOBAL_OPTS, Arg, Command, Opt, find_command

FILES = ":files"


@dataclass
class Candidate:
    value: str
    description: str = ""
    tag: str = "values"
    nospace: bool = False
    bare: Optional[str] = None  # a content name without its directory (zsh adds it after `compset -P '*/'`)


# -- the walk over the words ------------------------------------------------------------------------------------


def _ensure_commands() -> None:
    if not COMMANDS:
        from exponentialcms_cli import commands_meta, commands_read, commands_write  # noqa: F401


def _opt_for(word: str, opts: Sequence[Opt]) -> Optional[Opt]:
    name = word.split("=", 1)[0]
    for opt in opts:
        if name in opt.flags:
            return opt
    return None


def complete_words(ctx: Ctx, words: List[str], cword: int, extra: Optional[Dict[str, str]] = None) -> List[Candidate]:
    """Candidates for ``words[cword]`` (``cword == len(words)``: a new, empty word)."""
    _ensure_commands()
    words = list(words)
    while len(words) <= cword:
        words.append("")
    current = words[cword]
    cmd: Optional[Command] = None
    opts: List[Opt] = list(GLOBAL_OPTS)
    positionals: List[str] = []
    expect: Optional[Opt] = None
    after_dashes = False
    for word in words[:cword]:
        if expect is not None:
            if expect.long in ("--profile",) or "-P" in expect.flags:
                ctx.profile_name = word
                ctx.reset()
            expect = None
            continue
        if word == "--" and not after_dashes:
            after_dashes = True
            continue
        if word.startswith("-") and len(word) > 1 and not after_dashes:
            opt = _opt_for(word, opts)
            if opt and opt.takes_value and "=" not in word:
                expect = opt
            continue
        if cmd is None:
            found = find_command(word)
            if found is None:
                return []  # an alias or an unknown command: nothing to offer
            cmd = found
            opts = list(GLOBAL_OPTS) + cmd.opts
            continue
        if cmd.sub and not positionals and cmd.find(word):
            sub = cmd.find(word)
            assert sub is not None
            cmd = sub
            opts = list(GLOBAL_OPTS) + cmd.opts
            continue
        positionals.append(word)
    try:
        if expect is not None:
            return values_for(ctx, expect.complete, expect.choices, current, cmd, positionals)
        if current.startswith("-") and not after_dashes:
            if "=" in current and current.startswith("--"):
                name, _, value = current.partition("=")
                opt = _opt_for(name, opts)
                if opt and opt.takes_value:
                    offered = values_for(ctx, opt.complete, opt.choices, value, cmd, positionals)
                    return [Candidate(f"{name}={c.value}", c.description, c.tag, c.nospace) for c in offered]
                return []
            return option_candidates(opts, current)
        if cmd is None:
            return command_candidates(ctx, current, extra)
        if cmd.sub and not positionals:
            return [Candidate(s.name, s.help, "commands") for s in cmd.sub if s.name.startswith(current)]
        arg = _arg_at(cmd.args, len(positionals))
        if arg is None:
            return []
        return values_for(ctx, arg.complete, arg.choices, current, cmd, positionals)
    except CLIError:
        return []  # no site, not signed in, offline: complete nothing rather than print an error into the line


def _arg_at(args: Sequence[Arg], index: int) -> Optional[Arg]:
    for i, arg in enumerate(args):
        if arg.nargs in ("*", "+"):
            return arg
        if i == index:
            return arg
    return None


def command_candidates(ctx: Ctx, current: str, extra: Optional[Dict[str, str]]) -> List[Candidate]:
    out = [Candidate(c.name, c.help, "commands") for c in COMMANDS if not c.hidden and c.name.startswith(current)]
    for name, value in sorted(ctx.config.aliases.items()):
        if name.startswith(current):
            out.append(Candidate(name, f"alias: {value}", "aliases"))
    for name, text in sorted((extra or {}).items()):
        if name.startswith(current) and not any(c.value == name for c in out):
            out.append(Candidate(name, text, "builtins"))
    return out


def option_candidates(opts: Sequence[Opt], current: str) -> List[Candidate]:
    out = []
    for opt in opts:
        for flag in opt.flags:
            if flag.startswith(current) and (current.startswith("--") == flag.startswith("--") or current == "-"):
                out.append(Candidate(flag, opt.help, "options", nospace=False))
    return out


# -- values -----------------------------------------------------------------------------------------------------


def values_for(ctx: Ctx, kind: Optional[str], choices: Sequence[str], current: str, cmd: Optional[Command],
               positionals: List[str]) -> List[Candidate]:  # fmt: skip
    if choices:
        return [Candidate(c, "", "values") for c in choices if c.startswith(current)]
    if kind in ("path", "container"):
        return path_candidates(ctx, current)
    if kind == "class":
        return class_candidates(ctx, current)
    if kind == "field":
        return field_candidates(ctx, current, cmd, positionals)
    if kind == "profile":
        return [
            Candidate(n, p.url, "profiles") for n, p in sorted(ctx.config.profiles.items()) if n.startswith(current)
        ]
    if kind == "bookmark":
        marks = ctx.config.bookmarks.get(_profile_name(ctx) or "", {})
        return [Candidate(n, p, "named") for n, p in sorted(marks.items()) if n.startswith(current)]
    if kind == "alias":
        return [Candidate(n, v, "aliases") for n, v in sorted(ctx.config.aliases.items()) if n.startswith(current)]
    if kind == "topic":
        from exponentialcms_cli.commands_meta import TOPICS

        out = [Candidate(t, "topic", "topics") for t in TOPICS if t.startswith(current)]
        return out + [
            Candidate(c.name, c.help, "commands") for c in COMMANDS if not c.hidden and c.name.startswith(current)
        ]
    if kind == "language":
        return language_candidates(ctx, current)
    if kind == "file":
        return [Candidate(FILES)]
    return []


def _profile_name(ctx: Ctx) -> Optional[str]:
    try:
        return ctx.profile.name
    except CLIError:
        return None


def _cached(name: str, ttl: float) -> Optional[Any]:
    try:
        with open(cache_dir() / name, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if time.time() - float(data.get("time", 0)) > ttl:
        return None
    return data.get("value")


def _store(name: str, value: Any) -> None:
    path = cache_dir() / name
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = f"{path}.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({"time": time.time(), "value": value}, handle)
        os.replace(tmp, path)
    except OSError:
        pass


def _dir_id(ctx: Ctx, directory: str) -> int:
    """The location id of the directory part of a word, cached with the current location in the key."""
    from exponentialcms_cli.nav import CACHE_TTL, item_id

    profile = ctx.profile.name
    cwd = ctx.state.cwd or {}
    key = f"paths/{profile}.json"
    table: Dict[str, int] = _cached(key, CACHE_TTL) or {}
    lookup = directory if directory.startswith(("/", "@", "~")) else f"{cwd.get('id', 'root')}:{directory}"
    if lookup in table:
        return int(table[lookup])
    found = item_id(ctx.nav.resolve(directory or "."))
    table[lookup] = found
    _store(key, table)
    return found


def path_candidates(ctx: Ctx, current: str) -> List[Candidate]:
    from exponentialcms_cli.globbing import has_magic
    from exponentialcms_cli.nav import read_completion_cache

    if has_magic(current):
        return []
    if current.startswith("~") and "/" not in current:
        marks = ctx.config.bookmarks.get(ctx.profile.name, {})
        out = [Candidate("~/", "the root", "named", True)] if "~/".startswith(current) else []
        return out + [Candidate(f"~{n}/", p, "named", True) for n, p in sorted(marks.items())
                      if f"~{n}".startswith(current)]  # fmt: skip
    directory, _, prefix = current.rpartition("/")
    head = directory + "/" if (directory or current.startswith("/")) else ""
    if current.startswith("/") and directory == "":
        directory = "/"
    location_id = _dir_id(ctx, directory)
    rows = read_completion_cache(ctx.profile.name, location_id)
    if rows is None:
        ctx.nav.children(ctx.site.location(location_id))  # fills the cache
        rows = read_completion_cache(ctx.profile.name, location_id) or []
    out = []
    low = prefix.lower()
    for row in rows:
        name = str(row.get("slug") or "")
        if not name.lower().startswith(low) or (name.startswith(".") and not prefix.startswith(".")):
            continue
        cls = str(row.get("class") or "")
        known = classes_cache.container(ctx.profile.name, cls)
        container = known if known is not None else bool(
            re.search(r"folder|category|frontpage|front_page|group|section|landing|gallery|blog$", cls))  # fmt: skip
        tail = name + ("/" if container else "")
        out.append(Candidate(head + tail, f"{row.get('name')} ({cls})", "content", container, tail))
    if not prefix and not directory and not current:
        out.append(Candidate("../", "the parent", "content", True, "../"))
    return out


def class_candidates(ctx: Ctx, current: str) -> List[Candidate]:
    rows = classes_cache.load(ctx.profile.name)
    if rows is None:
        try:
            classes_cache.store(ctx.profile.name, ctx.site.classes())
        except CLIError:
            seen = _seen_classes(ctx)
            return [Candidate(c, "seen in the tree", "classes") for c in sorted(seen) if c.startswith(current)]
        rows = classes_cache.load(ctx.profile.name) or {}
    return [Candidate(k, str(v.get("name") or ""), "classes") for k, v in sorted(rows.items()) if k.startswith(current)]


def _seen_classes(ctx: Ctx) -> List[str]:
    """Without the class list (anonymous), the classes of the names in the completion cache."""
    root = cache_dir() / "children" / ctx.profile.name
    seen = set()
    try:
        for entry in os.listdir(root):
            with open(root / entry, encoding="utf-8") as handle:
                for row in json.load(handle).get("items") or []:
                    if row.get("class"):
                        seen.add(str(row["class"]))
    except (OSError, ValueError):
        pass
    return sorted(seen)


def field_candidates(ctx: Ctx, current: str, cmd: Optional[Command], positionals: List[str]) -> List[Candidate]:
    """Fields of the class named on the line, else of the content named on the line, else of every known class."""
    name, sep, _ = current.partition("=")
    if sep:
        return []
    rows = classes_cache.load(ctx.profile.name) or {}
    wanted: Dict[str, str] = {}
    class_arg = next((p for p in positionals if p in rows), None)
    if class_arg:
        for f in rows[class_arg].get("fields") or []:
            wanted[str(f.get("identifier"))] = f"{f.get('name')} ({f.get('datatype')})"
    elif positionals and cmd is not None and cmd.args and cmd.args[0].complete in ("path", "container"):
        try:
            item = ctx.nav.resolve(positionals[0])
            cls = rows.get(str(item.get("classIdentifier")))
            if cls:
                for f in cls.get("fields") or []:
                    wanted[str(f.get("identifier"))] = f"{f.get('name')} ({f.get('datatype')})"
            else:
                for key in item.get("fields") or {}:
                    wanted[key] = str(item.get("classIdentifier"))
        except CLIError:
            pass
    else:
        for ident, cls in rows.items():
            for f in cls.get("fields") or []:
                wanted.setdefault(str(f.get("identifier")), f"{f.get('name')} ({ident})")
    suffix = "=" if cmd is not None and cmd.writes else ""
    return [Candidate(k + suffix, v, "fields", bool(suffix)) for k, v in sorted(wanted.items()) if k.startswith(name)]


def language_candidates(ctx: Ctx, current: str) -> List[Candidate]:
    key = f"languages/{ctx.profile.name}.json"
    langs = _cached(key, 86400)
    if langs is None:
        try:
            data = ctx.site.graphql("{ translations { code name } }")
            langs = [[t.get("code"), t.get("name")] for t in data.get("translations") or []]
        except CLIError:
            langs = []
        _store(key, langs)
    return [Candidate(str(c), str(n), "languages") for c, n in langs if str(c).startswith(current)]


# -- output -----------------------------------------------------------------------------------------------------


def _bash_escape(value: str) -> str:
    return re.sub(r"([\s\\'\"`$&|;<>()!*?\[\]{}#])", r"\\\1", value)


def format_candidates(candidates: List[Candidate], shell: str, strip: str = "") -> str:
    lines = []
    for c in candidates:
        if c.value == FILES:
            lines.append(FILES)
            continue
        desc = re.sub(r"\s+", " ", c.description).strip()
        if shell == "zsh":
            value = c.bare if c.bare is not None else c.value
            lines.append(f"{c.tag}\t{value}\t{desc}\t{1 if c.nospace else 0}")
        elif shell == "bash":
            value = c.value[len(strip) :] if strip and c.value.startswith(strip) else c.value
            lines.append(_bash_escape(value) + ("" if c.nospace else " "))
        else:
            lines.append(f"{c.value}\t{desc}" if desc else c.value)
    return "".join(line + "\n" for line in lines)


def split_line(line: str) -> Tuple[List[str], str]:
    """Words of a partial command line (an open quote is closed); the last word is the one being completed."""
    lexer = shlex.shlex(line, posix=True, punctuation_chars=False)
    lexer.whitespace_split = True
    lexer.commenters = ""
    words: List[str] = []
    try:
        for token in lexer:
            words.append(token)
    except ValueError:  # an open quote: take what was read and the rest as the last word
        rest = lexer.token
        words.append(rest)
    if line and line[-1].isspace() and not (words and line.endswith("\\ ")):
        words.append("")
    if not words:
        words = [""]
    return words, words[-1]


def bash_strip(current: str, wordbreaks: str) -> str:
    """The part of the current word bash does not see as the word (it splits at COMP_WORDBREAKS: `=`, `:`)."""
    cut = max((current.rfind(ch) for ch in wordbreaks if ch not in " \t\n\"'"), default=-1)
    return current[: cut + 1] if cut >= 0 else ""
