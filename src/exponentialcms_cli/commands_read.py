"""Reading and moving around: ls, cd, pwd, cat, show, tree, find, grep, resolve, open, classes, export,
pushd, popd, dirs, hash."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import webbrowser
from datetime import datetime, timedelta, timezone
from fnmatch import fnmatchcase
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from exponentialcms_cli import classes_cache
from exponentialcms_cli.config import JSON
from exponentialcms_cli.context import Ctx
from exponentialcms_cli.errors import USAGE, CLIError, NotFound
from exponentialcms_cli.globbing import expand, has_magic
from exponentialcms_cli.nav import alias, is_hidden, item_id, loc, slug
from exponentialcms_cli.output import Out, columns, table
from exponentialcms_cli.render import field_text, html_to_text
from exponentialcms_cli.spec import JSON_OPTS, Arg, Command, Opt, register

SORTS = {
    "site": None,
    "name": "NAME",
    "published": "PUBLISHED",
    "modified": "MODIFIED",
    "priority": "PRIORITY",
    "class": "CLASS_IDENTIFIER",
    "id": "NODE_ID",
    "path": "PATH",
    "section": "SECTION",
    "depth": "DEPTH",
}


# -- helpers ----------------------------------------------------------------------------------------------------


def fmt_date(value: Any, with_time: bool = True) -> str:
    if not isinstance(value, str) or len(value) < 10:
        return "-"
    return value[:16].replace("T", " ") if with_time else value[:10]


def parse_when(text: str) -> datetime:
    """``2026-01-31``, an ISO 8601 time, or an age: ``7d``, ``12h``, ``30m``, ``2w`` (ago)."""
    m = re.fullmatch(r"(\d+)([mhdw])", text.strip())
    if m:
        n = int(m.group(1))
        delta = {"m": timedelta(minutes=n), "h": timedelta(hours=n), "d": timedelta(days=n), "w": timedelta(weeks=n)}
        return datetime.now(timezone.utc) - delta[m.group(2)]
    try:
        when = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        raise CLIError(f"cannot read the date {text!r} (2026-01-31, an ISO time, or 7d/12h/2w)", USAGE) from None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def item_time(item: JSON, key: str) -> Optional[datetime]:
    value = item.get(key)
    if not isinstance(value, str):
        return None
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def is_container(ctx: Ctx, item: JSON) -> bool:
    known = classes_cache.container(ctx.profile.name, str(item.get("classIdentifier") or ""))
    if known is not None:
        return known
    ident = str(item.get("classIdentifier") or "")
    return bool(re.search(r"folder|category|frontpage|front_page|group|section|landing|blog$|gallery|forum$", ident))


def name_of(ctx: Ctx, item: JSON) -> str:
    """The slug as `ls` shows it: blue and with a slash for containers, dim for hidden locations."""
    out = ctx.out
    text = slug(item)
    if is_container(ctx, item):
        text = out.style(text, "bold", "bright_blue") + ("/" if out.tty and not out.color else "")
    if is_hidden(item):
        text = out.style(text, "dim")
    return text


def emit_items(ctx: Ctx, ns: argparse.Namespace, items: List[JSON]) -> bool:
    """Write items as JSON or NDJSON when asked; answer whether it did."""
    if getattr(ns, "ndjson", False):
        ctx.out.ndjson(items)
        return True
    if getattr(ns, "json", False):
        ctx.out.json(items)
        return True
    return False


def targets(ctx: Ctx, paths: List[str]) -> List[Tuple[str, JSON, bool]]:
    """(path as written, item, came from a glob) for every argument; a glob that matches nothing is an error."""
    out: List[Tuple[str, JSON, bool]] = []
    for path in paths or ["."]:
        if has_magic(path):
            found = expand(ctx.nav, path)
            if not found:
                raise NotFound(f"no matches for {path}")
            out.extend((w, i, True) for w, i in found)
        else:
            out.append((path, ctx.nav.resolve(path), False))
    return out


def long_rows(ctx: Ctx, items: List[JSON]) -> str:
    out = ctx.out
    rows = []
    for item in items:
        flags = ("h" if loc(item).get("hidden") else "-") + ("i" if loc(item).get("invisible") else "-")
        rows.append(
            [
                out.style(flags, "dim"),
                out.style(str(item.get("classIdentifier") or "?"), "cyan"),
                str(item_id(item)),
                out.style(fmt_date(item.get("modified")), "dim"),
                name_of(ctx, item),
                str(item.get("name") or ""),
            ]
        )
    return table(rows, right=(2,))


def walk(ctx: Ctx, start: JSON, maxdepth: int, classes: Optional[List[str]] = None) -> Iterator[Tuple[int, JSON]]:
    """(depth below start, item) for the subtree, through the children list with depth (at most 10 per request)."""
    base = int(loc(start).get("depth") or 0)
    queue = [start]
    while queue:
        top = queue.pop(0)
        top_depth = int(loc(top).get("depth") or 0) - base
        chunk = min(10, maxdepth - top_depth)
        if chunk < 1:
            continue
        for item in ctx.site.children(item_id(top), depth=chunk, sort="PATH", order="ASC"):
            rel = int(loc(item).get("depth") or 0) - base
            if classes and item.get("classIdentifier") not in classes:
                if rel - top_depth == chunk and rel < maxdepth:
                    queue.append(item)
                continue
            yield rel, item
            if rel - top_depth == chunk and rel < maxdepth:
                queue.append(item)


# -- ls ---------------------------------------------------------------------------------------------------------


def cmd_ls(ctx: Ctx, ns: argparse.Namespace) -> int:
    sort = SORTS.get(ns.sort or "site")
    if ns.t:
        sort = "MODIFIED"
    order = None
    if sort:
        order = "DESC" if (ns.reverse ^ (ns.t or ns.sort in ("published", "modified"))) else "ASC"
    found = targets(ctx, ns.paths)
    globbed = [t for t in found if t[2]]
    plain = [t for t in found if not t[2]]
    all_json: List[JSON] = []
    chunks: List[str] = []

    def listing(item: JSON) -> List[JSON]:
        items = list(
            ctx.site.children(item_id(item), sort=sort, order=order, classes=ns.classes or None, limit=ns.limit)
        )
        if not ns.all:
            items = [i for i in items if not is_hidden(i)]
        return items

    def render(items: List[JSON]) -> str:
        if ns.long:
            return long_rows(ctx, items)
        names = [name_of(ctx, i) for i in items]
        if ns.one or not ctx.out.tty:
            return "".join(n + "\n" for n in names)
        return columns(names, ctx.out.width)

    if globbed or ns.directory:
        items = [i for _w, i, _g in (globbed + (plain if ns.directory else []))]
        if ns.json or ns.ndjson:
            all_json.extend(items)
        elif ns.long:
            chunks.append(long_rows(ctx, items))
        else:
            chunks.append("".join(w + "\n" for w, _i, _g in (globbed + (plain if ns.directory else []))))
        if ns.directory:
            plain = []
    many = len(plain) > 1 or ns.recursive or bool(globbed)
    for written, item, _g in plain:
        todo: List[Tuple[str, JSON]] = [(written if written != "." else ctx.nav.path_of(item), item)]
        while todo:
            label, current = todo.pop(0)
            items = listing(current)
            if ns.json or ns.ndjson:
                all_json.extend(items)
            else:
                head = (ctx.out.style(label + ":", "bold") + "\n") if many else ""
                chunks.append(head + render(items))
            if ns.recursive:
                subs = [(label.rstrip("/") + "/" + slug(i), i) for i in items if is_container(ctx, i)]
                todo = subs + todo
    if emit_items(ctx, ns, all_json):
        return 0
    ctx.out.page(("\n" if many else "").join(chunks))
    return 0


register(
    Command(
        "ls",
        "list the content below a location",
        "content",
        args=[Arg("paths", "locations or globs (default: the current location)", "path", "*")],
        opts=[
            Opt(("-l", "--long"), "long format: flags, class, id, modified, name, title"),
            Opt(("-a", "--all"), "also hidden and invisible locations"),
            Opt(("-R", "--recursive"), "list containers below too"),
            Opt(("-d", "--directory"), "list the locations themselves, not what is below"),
            Opt(("-1",), "one name per line", dest="one"),
            Opt(("-t",), "newest modified first"),
            Opt(("-r", "--reverse"), "reverse the order"),
            Opt(("--sort",), "sort by", "KEY", "choice", choices=tuple(SORTS)),
            Opt(
                ("-c", "--class"),
                "only this class (repeat for more)",
                "CLASS",
                "class",
                dest="classes",
                action="append",
            ),
            Opt(("--limit",), "at most this many per location", "N", type=int),
            *JSON_OPTS,
        ],
        examples=[
            ("exp ls -l /recipes", "the recipes, long format"),
            ("exp ls -t --limit 5 /blog", "the five newest posts"),
            ("exp ls '/media/**/*.jpg'", "every JPEG image below /media (quote globs in your own shell)"),
            ("exp ls --json /recipes | jq -r '.[].name'", "names through jq"),
        ],
        func=cmd_ls,
    )
)


# -- cd, pwd, pushd, popd, dirs ---------------------------------------------------------------------------------


def _chdir(ctx: Ctx, item: JSON) -> None:
    previous = None
    if ctx.state.cwd is None:  # the first cd starts at the root, which `cd -` goes back to
        previous = {"id": ctx.nav.root_id(), "path": "/"}
    ctx.state.set_cwd({"id": item_id(item), "path": ctx.nav.path_of(item)}, previous)
    ctx.state.save()


def cmd_cd(ctx: Ctx, ns: argparse.Namespace) -> int:
    target = ns.path or "~"
    item = ctx.nav.resolve(target)
    _chdir(ctx, item)
    if target == "-" or ns.verbose:
        ctx.out.line(ctx.nav.path_of(item))
    return 0


def cmd_pwd(ctx: Ctx, ns: argparse.Namespace) -> int:
    if ns.physical:
        item = ctx.nav.cwd()
        ctx.out.line(f"@{item_id(item)}")
    else:
        ctx.out.line(ctx.nav.cwd_path())
    return 0


def cmd_pushd(ctx: Ctx, ns: argparse.Namespace) -> int:
    stack = ctx.state.stack
    here = {"id": item_id(ctx.nav.cwd()), "path": ctx.nav.cwd_path()}
    if ns.path is None:
        if not stack:
            raise CLIError("pushd: the directory stack is empty")
        target = stack.pop(0)
        stack.insert(0, here)
        item = ctx.site.location(int(target["id"]))
    else:
        item = ctx.nav.resolve(ns.path)
        stack.insert(0, here)
    ctx.state.set_stack(stack)
    _chdir(ctx, item)
    return cmd_dirs(ctx, ns)


def cmd_popd(ctx: Ctx, ns: argparse.Namespace) -> int:
    stack = ctx.state.stack
    if not stack:
        raise CLIError("popd: the directory stack is empty")
    target = stack.pop(0)
    ctx.state.set_stack(stack)
    _chdir(ctx, ctx.site.location(int(target["id"])))
    return cmd_dirs(ctx, ns)


def cmd_dirs(ctx: Ctx, ns: argparse.Namespace) -> int:
    paths = [ctx.nav.cwd_path()] + [str(s.get("path")) for s in ctx.state.stack]
    if getattr(ns, "verbose", False):
        for i, p in enumerate(paths):
            ctx.out.line(f"{i}\t{p}")
    else:
        ctx.out.line(" ".join(paths))
    return 0


register(
    Command(
        "cd",
        "change the current location (kept per profile)",
        "navigate",
        args=[Arg("path", "where to go: a path, @id, ~, ~name, - (default: ~, the root)", "container", "?")],
        opts=[Opt(("-v", "--verbose"), "print the new location")],
        examples=[
            ("exp cd /recipes", ""),
            ("exp cd ..", "up one level"),
            ("exp cd -", "back to the previous location"),
            ("exp cd @170", "the location with id 170"),
        ],
        func=cmd_cd,
    )
)
register(
    Command(
        "pwd",
        "print the current location",
        "navigate",
        opts=[Opt(("-i", "--id"), "print it as @<location id>", dest="physical")],
        func=cmd_pwd,
    )
)
register(
    Command(
        "pushd",
        "go to a location and remember the current one on the stack",
        "navigate",
        args=[Arg("path", "where to go (none: swap with the top of the stack)", "container", "?")],
        func=cmd_pushd,
    )
)
register(Command("popd", "go back to the location on top of the stack", "navigate", func=cmd_popd))
register(
    Command(
        "dirs",
        "show the location stack",
        "navigate",
        opts=[Opt(("-v", "--verbose"), "one per line, numbered")],
        func=cmd_dirs,
    )
)


# -- hash -d (named locations) ----------------------------------------------------------------------------------


def cmd_hash(ctx: Ctx, ns: argparse.Namespace) -> int:
    marks = ctx.config.bookmarks.setdefault(ctx.profile.name, {})
    if ns.remove:
        for name in ns.remove:
            if marks.pop(name, None) is None:
                raise NotFound(f"no named location ~{name}")
        ctx.config.save()
        return 0
    if not ns.assignments:
        for name, path in sorted(marks.items()):
            ctx.out.line(f"{name}={path}")
        return 0
    for assignment in ns.assignments:
        name, sep, path = assignment.partition("=")
        if not sep:
            if name not in marks:
                raise NotFound(f"no named location ~{name}")
            ctx.out.line(f"{name}={marks[name]}")
            continue
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise CLIError(f"invalid name {name!r}", USAGE)
        item = ctx.nav.resolve(path or ".")
        marks[name] = ctx.nav.path_of(item)
    ctx.config.save()
    return 0


register(
    Command(
        "hash",
        "named locations, as zsh's `hash -d`: ~name in any path",
        "navigate",
        args=[Arg("assignments", "name=path to set, name to show (none: list them)", "bookmark", "*")],
        opts=[
            Opt(("-d",), "named locations (the only kind; accepted for zsh habits)", dest="named"),
            Opt(("-r", "--remove"), "forget a name", "NAME", "bookmark", action="append"),
        ],
        examples=[
            ("exp hash -d rec=/recipes", "then: exp ls ~rec, exp cd ~rec/power-up-smoothie"),
            ("exp hash -d", "list the names"),
        ],
        func=cmd_hash,
    )
)


# -- cat, show --------------------------------------------------------------------------------------------------


def render_fields(ctx: Ctx, item: JSON, wanted: List[str], raw: bool) -> str:
    out = ctx.out
    fields: Dict[str, Any] = item.get("fields") or {}
    keys = wanted or list(fields)
    missing = [k for k in keys if k not in fields]
    if missing:
        raise NotFound(f"{item.get('classIdentifier')} has no field {', '.join(missing)}",
                       f"fields: {', '.join(fields)}")  # fmt: skip
    lines = []
    if raw and len(keys) == 1:
        value = fields[keys[0]]
        if isinstance(value, dict) and isinstance(value.get("html"), str):
            return str(value["html"]) + "\n"
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False) + "\n"
        return ("" if value is None else str(value)) + "\n"
    width = out.width
    for key in keys:
        value = fields[key]
        if raw:
            text = (
                value["html"] if isinstance(value, dict) and "html" in value else json.dumps(value, ensure_ascii=False)
            )
        else:
            text = field_text(value, out, width - 2)
        label = out.style(key, "bold", "cyan")
        if "\n" in text or (isinstance(value, dict) and "html" in value):
            lines.append(f"{label}:\n" + "\n".join("  " + x if x else "" for x in text.split("\n")))
        else:
            lines.append(f"{label}: {text}")
    return "\n".join(lines) + "\n"


def header(ctx: Ctx, item: JSON) -> str:
    out = ctx.out
    location = loc(item)
    rows = [
        ("class", f"{item.get('className')} ({item.get('classIdentifier')})"),
        ("path", ctx.nav.path_of(item)),
        ("location", f"@{item_id(item)} (parent @{location.get('parentId')}, depth {location.get('depth')})"),
        ("content", f"{item.get('id')} remote {item.get('remoteId')}"),
        ("url", out.link(str(item.get("url") or "-"), str(item.get("url") or ""))),
        ("published", fmt_date(item.get("published"))),
        ("modified", fmt_date(item.get("modified"))),
        ("language", f"{item.get('language')} of {', '.join(item.get('languages') or [])}"),
    ]
    if location.get("hidden") or location.get("invisible"):
        rows.append(("visibility", "hidden" if location.get("hidden") else "invisible (a parent is hidden)"))
    title = out.style(str(item.get("name") or ""), "bold")
    body = "".join(f"{out.style(k.rjust(10), 'dim')}  {v}\n" for k, v in rows)
    return f"{title}\n{body}"


def cmd_cat(ctx: Ctx, ns: argparse.Namespace, show: bool = False) -> int:
    found = targets(ctx, ns.paths)
    if ns.json or ns.ndjson:
        items = [i for _w, i, _g in found]
        if ns.fields:
            items = [{k: (i.get("fields") or {}).get(k) for k in ns.fields} for i in items]
        if ns.ndjson:
            ctx.out.ndjson(items)
        else:
            ctx.out.json(items[0] if len(items) == 1 and not found[0][2] else items)
        return 0
    chunks = []
    for _w, item, _g in found:
        text = render_fields(ctx, item, ns.fields, ns.raw)
        if show or len(found) > 1:
            text = (header(ctx, item) if show else ctx.out.style(f"==> {ctx.nav.path_of(item)} <==", "bold") + "\n") + (
                "\n" + text if show else text
            )
        chunks.append(text)
    ctx.out.page("\n".join(chunks))
    return 0


_CAT_OPTS = [
    Opt(("-f", "--field"), "only this field (repeat for more); with --raw and one field: the bare value", "FIELD",
        "field", dest="fields", action="append"),
    Opt(("--raw",), "values as the site sends them: rich text as HTML, the rest as JSON"),
    *JSON_OPTS,
]  # fmt: skip

register(
    Command(
        "cat",
        "print the fields of content, rich text rendered for the terminal",
        "content",
        args=[Arg("paths", "locations or globs (default: the current location)", "path", "*")],
        opts=list(_CAT_OPTS),
        examples=[
            ("exp cat /recipes/power-up-smoothie", ""),
            ("exp cat -f title -f body /about", "two fields"),
            ("exp cat --raw -f body /about > body.html", "the HTML of one field"),
        ],
        func=cmd_cat,
    )
)
register(
    Command(
        "show",
        "like cat, with the metadata first: class, ids, path, address, dates, languages",
        "content",
        args=[Arg("paths", "locations or globs (default: the current location)", "path", "*")],
        opts=list(_CAT_OPTS),
        func=lambda ctx, ns: cmd_cat(ctx, ns, show=True),
    )
)


# -- tree -------------------------------------------------------------------------------------------------------


def cmd_tree(ctx: Ctx, ns: argparse.Namespace) -> int:
    start = ctx.nav.resolve(ns.path)
    out = ctx.out
    if ns.json:

        def build(item: JSON, depth: int) -> JSON:
            node = {"id": item_id(item), "path": ctx.nav.path_of(item), "name": item.get("name"),
                    "class": item.get("classIdentifier")}  # fmt: skip
            if depth < ns.level:
                kids = [k for k in ctx.nav.children(item) if ns.all or not is_hidden(k)]
                if ns.classes:
                    kids = [k for k in kids if k.get("classIdentifier") in ns.classes or is_container(ctx, k)]
                node["children"] = [build(k, depth + 1) for k in kids]
            return node

        out.json(build(start, 0))
        return 0
    lines = [out.style(ctx.nav.path_of(start), "bold", "bright_blue")]
    counts = [0, 0]

    def draw(item: JSON, prefix: str, depth: int) -> None:
        kids = [k for k in ctx.nav.children(item) if ns.all or not is_hidden(k)]
        if ns.classes:
            kids = [k for k in kids if k.get("classIdentifier") in ns.classes or is_container(ctx, k)]
        for i, kid in enumerate(kids):
            last = i == len(kids) - 1
            label = name_of(ctx, kid)
            if ns.names:
                label += "  " + out.style(str(kid.get("name") or ""), "dim")
            if ns.ids:
                label += "  " + out.style(f"@{item_id(kid)}", "gray")
            lines.append(prefix + ("└── " if last else "├── ") + label)
            counts[0 if is_container(ctx, kid) else 1] += 1
            if depth + 1 < ns.level and is_container(ctx, kid):
                draw(kid, prefix + ("    " if last else "│   "), depth + 1)

    draw(start, "", 0)
    lines.append("")
    lines.append(f"{counts[0]} containers, {counts[1]} items")
    out.page("\n".join(lines) + "\n")
    return 0


register(
    Command(
        "tree",
        "draw the tree below a location",
        "content",
        args=[Arg("path", "where to start (default: the current location)", "container", "?")],
        opts=[
            Opt(("-L", "--level"), "how deep (default 2)", "N", type=int, default=2),
            Opt(("-a", "--all"), "also hidden locations"),
            Opt(("-n", "--names"), "show each title"),
            Opt(("-i", "--ids"), "show each @id"),
            Opt(
                ("-c", "--class"),
                "only this class (containers are kept to reach it)",
                "CLASS",
                "class",
                dest="classes",
                action="append",
            ),
            Opt(("--json",), "the tree as nested JSON"),
        ],
        examples=[("exp tree -L 3 /recipes", ""), ("exp tree --json -L 2 / | jq .", "")],
        func=cmd_tree,
    )
)


# -- find -------------------------------------------------------------------------------------------------------


def field_filter(spec: str) -> Callable[[JSON], bool]:
    """``title=Exact``, ``title~regex``, ``title!=x``, ``title?`` (not empty)."""
    m = re.fullmatch(r"([A-Za-z0-9_]+)(!=|=|~|\?)(.*)", spec, re.S)
    if not m:
        raise CLIError(f"cannot read --field {spec!r} (name=value, name!=value, name~regex, name?)", USAGE)
    key, op, value = m.groups()
    pattern = re.compile(value, re.I) if op == "~" else None

    def text(item: JSON) -> Optional[str]:
        raw = (item.get("fields") or {}).get(key)
        if raw is None:
            return None
        if isinstance(raw, dict) and isinstance(raw.get("html"), str):
            return html_to_text(raw["html"], Out(io.StringIO(), "never"), 10_000)
        if isinstance(raw, (dict, list)):
            return json.dumps(raw, ensure_ascii=False)
        return str(raw)

    def check(item: JSON) -> bool:
        found = text(item)
        if op == "?":
            return bool(found and found.strip() and found not in ("[]", "{}"))
        if found is None:
            return op == "!="
        if op == "=":
            return found == value
        if op == "!=":
            return found != value
        assert pattern is not None
        return bool(pattern.search(found))

    return check


def cmd_find(ctx: Ctx, ns: argparse.Namespace) -> int:
    start = ctx.nav.resolve(ns.path)
    checks: List[Callable[[JSON], bool]] = [field_filter(f) for f in ns.field_filters]
    if ns.name:
        pats = ns.name
        checks.append(lambda i: any(fnmatchcase(slug(i).lower(), p.lower()) for p in pats))
    if ns.title:
        tpats = ns.title
        checks.append(lambda i: any(fnmatchcase(str(i.get("name") or "").lower(), p.lower()) for p in tpats))
    for flag, key, after in (
        ("published_after", "published", True),
        ("published_before", "published", False),
        ("modified_after", "modified", True),
        ("modified_before", "modified", False),
    ):
        text = getattr(ns, flag)
        if text:
            when = parse_when(text)

            def check(i: JSON, key: str = key, when: datetime = when, after: bool = after) -> bool:
                t = item_time(i, key)
                return t is not None and (t >= when if after else t < when)

            checks.append(check)
    if not ns.all:
        checks.append(lambda i: not is_hidden(i))
    results: List[JSON] = []
    streaming = ns.ndjson or not (ns.json or ns.long)
    count = 0
    for rel, item in walk(ctx, start, ns.maxdepth, ns.classes or None):
        if rel < ns.mindepth or not all(c(item) for c in checks):
            continue
        if ns.ndjson:
            ctx.out.ndjson([item])
        elif streaming:
            ctx.out.write(ctx.nav.path_of(item) + ("\0" if ns.print0 else "\n"))
        else:
            results.append(item)
        count += 1
        if ns.limit and count >= ns.limit:
            break
    if ns.json:
        ctx.out.json(results)
    elif ns.long:
        ctx.out.page(long_rows(ctx, results))
    return 0


register(
    Command(
        "find",
        "search the tree below a location by class, name, date and field values",
        "content",
        args=[Arg("path", "where to start (default: the current location)", "container", "?")],
        opts=[
            Opt(
                ("-c", "--class"), "of this class (repeat for more)", "CLASS", "class", dest="classes", action="append"
            ),
            Opt(("--name",), "the slug matches this glob (repeat: any)", "GLOB", action="append"),
            Opt(("--title",), "the title matches this glob, case ignored", "GLOB", action="append"),
            Opt(
                ("--field",),
                "a field test: name=value, name!=value, name~regex, name? (repeat: all)",
                "TEST",
                "field",
                dest="field_filters",
                action="append",
            ),
            Opt(("--published-after",), "published at or after (2026-01-31, 7d, 12h)", "WHEN"),
            Opt(("--published-before",), "published before", "WHEN"),
            Opt(("--modified-after", "--newer"), "modified at or after", "WHEN"),
            Opt(("--modified-before",), "modified before", "WHEN"),
            Opt(("--maxdepth",), "at most this deep (default 10)", "N", type=int, default=10),
            Opt(("--mindepth",), "at least this deep (default 1)", "N", type=int, default=1),
            Opt(("--limit",), "stop after this many", "N", type=int),
            Opt(("-a", "--all"), "also hidden locations"),
            Opt(("-l", "--long"), "long format"),
            Opt(("-0", "--print0"), "end each path with NUL (for xargs -0)"),
            *JSON_OPTS,
        ],
        examples=[
            ("exp find /recipes -c ng_recipe --newer 30d", "recipes changed in the last 30 days"),
            ("exp find / --name '*smoothie*'", ""),
            ("exp find /blog --field 'author~^Jane' -l", ""),
            ("exp find / -c image --ndjson | jq -r .url", ""),
        ],
        func=cmd_find,
    )
)


# -- grep -------------------------------------------------------------------------------------------------------


def cmd_grep(ctx: Ctx, ns: argparse.Namespace) -> int:
    parent = item_id(ctx.nav.resolve(ns.path)) if ns.path else None
    items = list(ctx.site.search(ns.text, classes=ns.classes or None, parent=parent, limit=ns.limit))
    if emit_items(ctx, ns, items):
        return 0 if items else 1
    out = ctx.out
    if ns.files_only:
        for item in items:
            out.line(ctx.nav.path_of(item))
    else:
        words = [w for w in re.split(r"\s+", ns.text) if w]
        rx = re.compile("|".join(re.escape(w) for w in words), re.I) if words else None
        for item in items:
            name = str(item.get("name") or "")
            if rx and out.color:
                name = rx.sub(lambda m: out.style(m.group(0), "bold", "red"), name)
            out.line(f"{out.style(ctx.nav.path_of(item), 'magenta')}{out.style(':', 'dim')} {name}  "
                     + out.style(str(item.get("classIdentifier")), "dim"))  # fmt: skip
    return 0 if items else 1


register(
    Command(
        "grep",
        "full-text search with the site's search engine (exit 1 when nothing is found)",
        "content",
        args=[
            Arg("text", "the words to search for"),
            Arg("path", "only below this location", "container", "?"),
        ],
        opts=[
            Opt(
                ("-c", "--class"),
                "only this class (repeat for more)",
                "CLASS",
                "class",
                dest="classes",
                action="append",
            ),
            Opt(("-l", "--files-with-matches"), "only the paths", dest="files_only"),
            Opt(("--limit",), "at most this many (default 50)", "N", type=int, default=50),
            *JSON_OPTS,
        ],
        examples=[("exp grep smoothie", ""), ("exp grep -l 'protein' /recipes | xargs -n1 exp cat -f title", "")],
        func=cmd_grep,
    )
)


# -- resolve, open ----------------------------------------------------------------------------------------------


def cmd_resolve(ctx: Ctx, ns: argparse.Namespace) -> int:
    rows = []
    for target in ns.targets:
        item = ctx.nav.resolve(target)
        row = {
            "input": target,
            "location": item_id(item),
            "content": item.get("id"),
            "path": ctx.nav.path_of(item),
            "urlAlias": alias(item),
            "url": item.get("url"),
            "class": item.get("classIdentifier"),
            "name": item.get("name"),
        }
        rows.append(row)
    if ns.json:
        ctx.out.json(rows[0] if len(rows) == 1 else rows)
        return 0
    if ns.ndjson:
        ctx.out.ndjson(rows)
        return 0
    for row in rows:
        ctx.out.line(f"@{row['location']}\t{row['path']}\t{row['url']}\t{row['class']}\t{row['name']}")
    return 0


register(
    Command(
        "resolve",
        "turn a URL alias, an address or @id into a location, and back",
        "content",
        args=[Arg("targets", "URL alias path, https:// address of the site, @id, ~name", "path", "+")],
        opts=list(JSON_OPTS),
        examples=[
            ("exp resolve /recipes/power-up-smoothie", "@170 /recipes/power-up-smoothie https://... ng_recipe ..."),
            ("exp resolve @170 --json | jq -r .url", ""),
            ("exp resolve https://demo.exponential.earth/recipes", ""),
        ],
        func=cmd_resolve,
    )
)


def cmd_open(ctx: Ctx, ns: argparse.Namespace) -> int:
    item = ctx.nav.resolve(ns.path)
    url = str(item.get("url") or "")
    if ns.api:
        url = str(loc(item).get("href") or item.get("href") or "")
    if not url:
        raise CLIError("this location has no address")
    if ns.print or not webbrowser.open(url):
        ctx.out.line(url)
    return 0


register(
    Command(
        "open",
        "open a location in the web browser",
        "content",
        args=[Arg("path", "the location (default: the current one)", "path", "?")],
        opts=[
            Opt(("--print",), "print the address instead"),
            Opt(("--api",), "the API address of the location instead of the page"),
        ],
        func=cmd_open,
    )
)


# -- classes ----------------------------------------------------------------------------------------------------


def cmd_classes(ctx: Ctx, ns: argparse.Namespace) -> int:
    out = ctx.out
    if ns.identifier:
        cls = ctx.site.content_class(ns.identifier)
        if ns.json:
            out.json(cls)
            return 0
        out.line(f"{out.style(str(cls.get('name')), 'bold')} ({cls.get('identifier')})"
                 + ("  container" if cls.get("container") else ""))  # fmt: skip
        if cls.get("description"):
            out.line(str(cls["description"]))
        rows = []
        for f in cls.get("fields") or []:
            flags = ("required " if f.get("required") else "") + ("translatable" if f.get("translatable") else "")
            rows.append([out.style(str(f.get("identifier")), "cyan"), str(f.get("datatype")), str(f.get("name")),
                         out.style(flags.strip(), "dim")])  # fmt: skip
        out.write(table(rows, header=["field", "datatype", "name", ""]))
        return 0
    items = ctx.site.classes()
    classes_cache.store(ctx.profile.name, items)
    if emit_items(ctx, ns, items):
        return 0
    rows = [[out.style(str(c.get("identifier")), "cyan"), str(c.get("name")),
             str(len(c.get("fields") or [])), "container" if c.get("container") else ""] for c in items]  # fmt: skip
    out.page(table(rows, header=["class", "name", "fields", ""], right=(2,)))
    return 0


register(
    Command(
        "classes",
        "the content classes of the site, or the fields of one (signed in, where the site says so)",
        "content",
        args=[Arg("identifier", "a class to describe", "class", "?")],
        opts=list(JSON_OPTS),
        examples=[("exp classes", ""), ("exp classes ng_recipe", "its fields and datatypes")],
        func=cmd_classes,
    )
)


# -- export -----------------------------------------------------------------------------------------------------


def flat(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, dict) and isinstance(value.get("html"), str):
        return html_to_text(value["html"], Out(io.StringIO(), "never"), 10_000)
    if isinstance(value, dict) and isinstance(value.get("url"), str):
        return str(value["url"])
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def cmd_export(ctx: Ctx, ns: argparse.Namespace) -> int:
    start = ctx.nav.resolve(ns.path)
    items: List[JSON] = [start] if not ns.below else []
    if ns.recursive or ns.below:
        items += [i for _r, i in walk(ctx, start, ns.maxdepth if ns.recursive else 1, ns.classes or None)]
    if ns.classes:
        items = [i for i in items if i.get("classIdentifier") in ns.classes]
    stream = open(ns.output, "w", encoding="utf-8", newline="") if ns.output else ctx.out.stream
    try:
        fmt = ns.format
        if fmt == "json":
            stream.write(json.dumps(items, ensure_ascii=False, indent=2) + "\n")
        elif fmt == "ndjson":
            for item in items:
                stream.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
        elif fmt == "csv":
            fields = ns.fields.split(",") if ns.fields else sorted({k for i in items for k in (i.get("fields") or {})})
            writer = csv.writer(stream)
            writer.writerow(["location", "content", "path", "class", "name", "published", "modified", "url", *fields])
            for item in items:
                values = item.get("fields") or {}
                writer.writerow([item_id(item), item.get("id"), ctx.nav.path_of(item), item.get("classIdentifier"),
                                 item.get("name"), item.get("published"), item.get("modified"), item.get("url"),
                                 *[flat(values.get(f)) for f in fields]])  # fmt: skip
        else:  # md
            plain = Out(io.StringIO(), "never")
            for item in items:
                stream.write(f"# {item.get('name')}\n\n")
                stream.write(f"- path: `{ctx.nav.path_of(item)}`\n- class: `{item.get('classIdentifier')}`\n")
                stream.write(f"- url: <{item.get('url')}>\n- modified: {item.get('modified')}\n\n")
                values = item.get("fields") or {}
                for key in ns.fields.split(",") if ns.fields else list(values):
                    value = values.get(key)
                    if value in (None, "", [], {}):
                        continue
                    stream.write(f"## {key}\n\n{markdown(value, plain)}\n\n")
    finally:
        if ns.output:
            stream.close()
    if ns.output:
        print(f"exp: {len(items)} items written to {ns.output}", file=sys.stderr)
    return 0


def markdown(value: Any, plain: Out) -> str:
    if isinstance(value, dict) and isinstance(value.get("html"), str):
        return html_markdown(value["html"])
    if isinstance(value, dict) and isinstance(value.get("url"), str):
        alt = value.get("alt") or value.get("fileName") or ""
        return f"![{alt}]({value['url']})" if value.get("width") else f"[{alt or value['url']}]({value['url']})"
    return field_text(value, plain, 10_000)


def html_markdown(html: str) -> str:
    """Rich text as Markdown: headings, emphasis, links, lists; tables and the rest as text."""
    from html.parser import HTMLParser

    class P(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.buf: List[str] = []
            self.lists: List[List[int]] = []
            self.href: List[str] = []

        def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
            a = dict(attrs)
            if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                self.buf.append("\n\n" + "#" * min(6, int(tag[1]) + 1) + " ")
            elif tag == "p":
                self.buf.append("\n\n")
            elif tag in ("strong", "b"):
                self.buf.append("**")
            elif tag in ("em", "i"):
                self.buf.append("*")
            elif tag == "code":
                self.buf.append("`")
            elif tag == "br":
                self.buf.append("  \n")
            elif tag in ("ul", "ol"):
                self.lists.append([1 if tag == "ol" else -1])
                self.buf.append("\n")
            elif tag == "li":
                counter = self.lists[-1] if self.lists else [-1]
                indent = "  " * (len(self.lists) - 1)
                self.buf.append(f"\n{indent}" + ("- " if counter[0] < 0 else f"{counter[0]}. "))
                if counter[0] >= 0:
                    counter[0] += 1
            elif tag == "a" and a.get("href"):
                self.href.append(str(a["href"]))
                self.buf.append("[")
            elif tag == "tr":
                self.buf.append("\n|")
            elif tag in ("td", "th"):
                self.buf.append(" ")

        def handle_endtag(self, tag: str) -> None:
            if tag in ("strong", "b"):
                self.buf.append("**")
            elif tag in ("em", "i"):
                self.buf.append("*")
            elif tag == "code":
                self.buf.append("`")
            elif tag in ("ul", "ol") and self.lists:
                self.lists.pop()
                self.buf.append("\n")
            elif tag == "a" and self.href:
                self.buf.append(f"]({self.href.pop()})")
            elif tag in ("td", "th"):
                self.buf.append(" |")

        def handle_data(self, data: str) -> None:
            self.buf.append(re.sub(r"\s+", " ", data))

    p = P()
    p.feed(html)
    p.close()
    text = "".join(p.buf)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


register(
    Command(
        "export",
        "write content as JSON, NDJSON, CSV or Markdown",
        "content",
        args=[Arg("path", "the location (default: the current one)", "path", "?")],
        opts=[
            Opt(
                ("-F", "--format"),
                "json (default), ndjson, csv, md",
                "FORMAT",
                "choice",
                choices=("json", "ndjson", "csv", "md"),
                default="json",
            ),
            Opt(("-R", "--recursive"), "the location and everything below it"),
            Opt(("--below",), "only what is directly below the location"),
            Opt(("--maxdepth",), "with -R: at most this deep (default 10)", "N", type=int, default=10),
            Opt(
                ("-c", "--class"),
                "only this class (repeat for more)",
                "CLASS",
                "class",
                dest="classes",
                action="append",
            ),
            Opt(("--fields",), "csv/md: these fields, comma separated (default: all)", "LIST", "field"),
            Opt(("-o", "--output"), "write to this file instead of standard output", "FILE", "file"),
        ],
        examples=[
            ("exp export -R -c ng_recipe -F csv -o recipes.csv /recipes", ""),
            ("exp export -F md /about > about.md", ""),
            ("exp export -R -F ndjson / | jq -c '{id, name}'", ""),
        ],
        func=cmd_export,
    )
)
