"""Changing content: create, edit, publish, discard, upload, mv, rm, hide, reveal; cp is not in any contract yet.

Every write runs one GraphQL mutation of the kernel's contract (``/api/graphql``) as the signed-in user, with that
user's policies; an API key needs the scope ``graphql:write``. The REST contract (``/api/content/v1``) has no write
operations today. When the kernel adds them (G1), `exp capabilities` lists them; a command that no contract offers
says so and exits 6. Nothing is ever emulated with other calls.
"""

from __future__ import annotations

import argparse
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
from typing import Any, Dict, List, Optional, Tuple

from exponentialcms_cli.config import JSON, cache_dir
from exponentialcms_cli.context import Ctx
from exponentialcms_cli.errors import USAGE, CLIError, Unsupported
from exponentialcms_cli.nav import item_id, loc
from exponentialcms_cli.spec import Arg, Command, Opt, register

PAYLOAD = "status contentId nodeId version content { name url }"
NEEDS_WRITE = "GraphQL mutations (rest.ini MutationsEnabled) and a sign-in with the scope graphql:write"


def _require_graphql(ctx: Ctx, operation: str) -> None:
    caps = ctx.site.capabilities()
    if not caps.graphql:
        raise Unsupported(operation, NEEDS_WRITE)


def _forget_children(ctx: Ctx, *location_ids: Any) -> None:
    for lid in location_ids:
        if lid:
            path = cache_dir() / "children" / ctx.profile.name / f"{int(lid)}.json"
            try:
                path.unlink()
            except OSError:
                pass


def _report(ctx: Ctx, ns: argparse.Namespace, payload: JSON) -> int:
    if getattr(ns, "json", False):
        ctx.out.json(payload)
        return 0
    status = str(payload.get("status") or "")
    content = payload.get("content") or {}
    parts = [ctx.out.style(status, "bold", "green" if status in ("PUBLISHED", "DONE") else "yellow")]
    if payload.get("contentId"):
        parts.append(f"content {payload['contentId']}")
    if payload.get("nodeId"):
        parts.append(f"@{payload['nodeId']}")
    if payload.get("version"):
        parts.append(f"version {payload['version']}")
    if content.get("name"):
        parts.append(str(content["name"]))
    if content.get("url"):
        parts.append(str(content["url"]))
    ctx.out.line("  ".join(parts))
    if status == "PENDING":
        print("exp: a workflow holds it (an approval); it is published when the workflow goes on", file=sys.stderr)
    return 0 if status != "CANCELLED" else 1


def parse_fields(specs: List[str], html: List[str], text: List[str]) -> List[Dict[str, Any]]:
    """``-f title=Hello``, ``-f body=@body.html`` (a file), ``-f body=@-`` (standard input)."""
    fields: List[Dict[str, Any]] = []
    seen = set()
    for spec in specs:
        key, sep, value = spec.partition("=")
        if not sep or not re.fullmatch(r"[A-Za-z0-9_]+", key):
            raise CLIError(f"cannot read -f {spec!r} (identifier=value, identifier=@file)", USAGE)
        if key in seen:
            raise CLIError(f"the field {key} is given twice", USAGE)
        seen.add(key)
        if value.startswith("@") and len(value) > 1:
            source = value[1:]
            try:
                value = sys.stdin.read() if source == "-" else open(source, encoding="utf-8").read()
            except OSError as exc:
                raise CLIError(f"cannot read {source}: {exc}", USAGE) from exc
        entry: Dict[str, Any] = {"identifier": key, "value": value}
        if key in html:
            entry["format"] = "HTML"
        elif key in text:
            entry["format"] = "TEXT"
        fields.append(entry)
    for key in html + text:
        if key not in seen:
            raise CLIError(f"--html/--text {key}: no -f {key}=... is given", USAGE)
    return fields


# -- create -----------------------------------------------------------------------------------------------------


def cmd_create(ctx: Ctx, ns: argparse.Namespace) -> int:
    _require_graphql(ctx, "create")
    parent = ctx.nav.resolve(ns.parent)
    fields = parse_fields(ns.fields, ns.html, ns.text)
    data = ctx.site.graphql(
        "mutation Create($parent: Int!, $class: String!, $fields: [FieldInput!]!, $language: String, "
        "$remoteId: String, $publish: Boolean) { createContent(parentId: $parent, classIdentifier: $class, "
        f"fields: $fields, language: $language, remoteId: $remoteId, publish: $publish) {{ {PAYLOAD} }} }}",
        {
            "parent": item_id(parent),
            "class": ns.class_identifier,
            "fields": fields,
            "language": ns.language,
            "remoteId": ns.remote_id,
            "publish": not ns.draft,
        },
    )
    _forget_children(ctx, item_id(parent))
    return _report(ctx, ns, data.get("createContent") or {})


_FIELD_OPTS = [
    Opt(("-f", "--field"), "identifier=value; identifier=@file reads a file, @- standard input (repeat)", "FIELD",
        "field", dest="fields", action="append"),
    Opt(("--html",), "this rich text field's value is HTML (p, h1-h6, strong, em, a, ul, ol, table ...)", "FIELD",
        "field", action="append"),
    Opt(("--text",), "this rich text field's value is plain text (a paragraph per block)", "FIELD", "field",
        action="append"),
    Opt(("--draft",), "write a draft, do not publish it (publish later with `exp publish`)"),
    Opt(("--json",), "write the mutation's answer as JSON"),
]  # fmt: skip

register(
    Command(
        "create",
        "create content below a location",
        "write",
        args=[
            Arg("parent", "the location to create it below", "container"),
            Arg("class_identifier", "its content class", "class"),
        ],
        opts=[*_FIELD_OPTS, Opt(("--remote-id",), "a remote id of your own (makes retries safe)", "ID")],
        examples=[
            ("exp create /blog ng_article -f title='Ten minutes a day' -f body=@post.html --html body", ""),
            ("exp create . folder -f name=Archive --draft", "a draft; `exp publish` it later"),
        ],
        func=cmd_create,
        writes=True,
    )
)


# -- edit -------------------------------------------------------------------------------------------------------

EDIT_HEAD = """\
# Edit the fields of {name} ({cls}, {path}).
# A line is `identifier: value`; rich text is `identifier: |html` with the HTML on the lines below, indented
# two spaces. Lines starting with # are ignored; a field you delete stays as it is. Save and quit to {action};
# an unchanged file changes nothing.
"""


def editable(item: JSON) -> Tuple[Dict[str, Tuple[str, Optional[str]]], List[str]]:
    """{identifier: (value as text, "HTML" or None)} for the fields a text editor can change, and the others."""
    out: Dict[str, Tuple[str, Optional[str]]] = {}
    skipped: List[str] = []
    for key, value in (item.get("fields") or {}).items():
        if isinstance(value, bool):
            out[key] = ("1" if value else "0", None)
        elif isinstance(value, (str, int, float)):
            out[key] = (str(value), None)
        elif value is None:
            out[key] = ("", None)
        elif isinstance(value, dict) and isinstance(value.get("html"), str):
            out[key] = (value["html"], "HTML")
        else:
            skipped.append(key)
    return out, skipped


def to_document(item: JSON, path: str, action: str) -> str:
    fields, skipped = editable(item)
    lines = [EDIT_HEAD.format(name=item.get("name"), cls=item.get("classIdentifier"), path=path, action=action)]
    for key, (value, fmt) in fields.items():
        if fmt == "HTML":
            lines.append(f"{key}: |html")
            lines.extend("  " + x for x in (value.strip().split("\n") if value.strip() else [""]))
        else:
            lines.append(f"{key}: {value}" if "\n" not in value else f"{key}: |text")
            if "\n" in value:
                lines.extend("  " + x for x in value.split("\n"))
    for key in skipped:
        lines.append(f"# {key}: (not editable as text here; use `exp upload` or -f with the datatype's format)")
    return "\n".join(lines) + "\n"


def from_document(text: str) -> Dict[str, Tuple[str, Optional[str]]]:
    result: Dict[str, Tuple[str, Optional[str]]] = {}
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_]+):(?: (.*))?$", line)
        if not m:
            raise CLIError(f"line {i}: cannot read {line!r}", USAGE)
        key, value = m.group(1), m.group(2) or ""
        if value in ("|html", "|text"):
            block = []
            while i < len(lines) and (lines[i].startswith("  ") or lines[i] == ""):
                block.append(lines[i][2:])
                i += 1
            while block and block[-1] == "":
                block.pop()
            result[key] = ("\n".join(block), "HTML" if value == "|html" else None)
        else:
            result[key] = (value, None)
    return result


def run_editor(text: str) -> str:
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or ("notepad" if os.name == "nt" else "vi")
    fd, path = tempfile.mkstemp(suffix=".exp.txt")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        code = subprocess.call(f'{editor} "{path}"', shell=True)
        if code != 0:
            raise CLIError(f"the editor ended with {code}; nothing changed")
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    finally:
        os.unlink(path)


def cmd_edit(ctx: Ctx, ns: argparse.Namespace) -> int:
    _require_graphql(ctx, "edit")
    item = ctx.nav.resolve(ns.path)
    if ns.fields:
        fields = parse_fields(ns.fields, ns.html, ns.text)
    else:
        if not sys.stdin.isatty() and not os.environ.get("EDITOR") and not os.environ.get("VISUAL"):
            raise CLIError("no -f given and no terminal for an editor", USAGE, "exp edit PATH -f identifier=value")
        before_doc = to_document(item, ctx.nav.path_of(item), "save a draft" if ns.draft else "publish")
        after = from_document(run_editor(before_doc))
        before = from_document(before_doc)
        fields = []
        for key, (value, fmt) in after.items():
            if before.get(key, (None, None))[0] != value:
                entry: Dict[str, Any] = {"identifier": key, "value": value}
                if fmt:
                    entry["format"] = fmt
                fields.append(entry)
        if not fields:
            ctx.out.line("nothing changed")
            return 0
    data = ctx.site.graphql(
        "mutation Edit($id: Int!, $fields: [FieldInput!]!, $language: String, $publish: Boolean) "
        f"{{ updateContent(id: $id, fields: $fields, language: $language, publish: $publish) {{ {PAYLOAD} }} }}",
        {"id": int(item["id"]), "fields": fields, "language": ns.language, "publish": not ns.draft},
    )
    _forget_children(ctx, loc(item).get("parentId"))
    return _report(ctx, ns, data.get("updateContent") or {})


register(
    Command(
        "edit",
        "change fields of content: from -f, or in $EDITOR (a new version, published unless --draft)",
        "write",
        args=[Arg("path", "the content", "path")],
        opts=list(_FIELD_OPTS),
        examples=[
            ("exp edit /about", "opens $EDITOR with the text fields; publishes what you change"),
            ("exp edit /about -f title='About us' --draft", "a draft with a new title"),
        ],
        func=cmd_edit,
        writes=True,
    )
)


# -- publish, discard -------------------------------------------------------------------------------------------


def cmd_publish(ctx: Ctx, ns: argparse.Namespace) -> int:
    _require_graphql(ctx, "publish")
    item = ctx.nav.resolve(ns.path)
    data = ctx.site.graphql(
        "mutation Publish($id: Int!, $version: Int!, $expected: Int) "
        f"{{ publishDraft(id: $id, version: $version, expectedVersion: $expected) {{ {PAYLOAD} }} }}",
        {"id": int(item["id"]), "version": ns.version, "expected": ns.expected},
    )
    _forget_children(ctx, loc(item).get("parentId"))
    return _report(ctx, ns, data.get("publishDraft") or {})


def cmd_discard(ctx: Ctx, ns: argparse.Namespace) -> int:
    _require_graphql(ctx, "discard")
    item = ctx.nav.resolve(ns.path)
    data = ctx.site.graphql(
        f"mutation Discard($id: Int!, $version: Int!) {{ discardDraft(id: $id, version: $version) {{ {PAYLOAD} }} }}",
        {"id": int(item["id"]), "version": ns.version},
    )
    return _report(ctx, ns, data.get("discardDraft") or {})


register(
    Command(
        "publish",
        "publish a draft version",
        "write",
        args=[Arg("path", "the content", "path")],
        opts=[
            Opt(
                ("--version",),
                "the draft's version number (as `create --draft`/`edit --draft` print it)",
                "N",
                type=int,
            ),
            Opt(
                ("--expected",),
                "refuse (exit 7) when another version than this one was published meanwhile",
                "N",
                type=int,
            ),
            Opt(("--json",), "write the mutation's answer as JSON"),
        ],
        examples=[("exp publish /about --version 7", ""), ("exp publish /about --version 7 --expected 6", "")],
        func=cmd_publish,
        writes=True,
    )
)
register(
    Command(
        "discard",
        "delete a draft version (the site must allow draft editing)",
        "write",
        args=[Arg("path", "the content", "path")],
        opts=[
            Opt(("--version",), "the draft's version number", "N", type=int),
            Opt(("--json",), "write the mutation's answer as JSON"),
        ],  # fmt: skip
        func=cmd_discard,
        writes=True,
    )
)


# -- upload -----------------------------------------------------------------------------------------------------


def cmd_upload(ctx: Ctx, ns: argparse.Namespace) -> int:
    _require_graphql(ctx, "upload")
    parent = ctx.nav.resolve(ns.parent)
    common: Dict[str, Any] = {
        "parent": item_id(parent),
        "name": ns.name,
        "alt": ns.alt,
        "class": ns.class_identifier,
        "field": ns.field_identifier,
        "language": ns.language,
        "publish": not ns.draft,
    }
    signature = ("$parent: Int!, $name: String, $alt: String, $class: String, $field: String, $language: String, "
                 "$publish: Boolean")  # fmt: skip
    arguments = ("parentId: $parent, name: $name, alt: $alt, classIdentifier: $class, fieldIdentifier: $field, "
                 "language: $language, publish: $publish")  # fmt: skip
    common = {k: v for k, v in common.items() if v is not None}
    if ns.from_url:
        data = ctx.site.graphql(
            f"mutation Up($url: String!, {signature}) {{ uploadFromUrl(url: $url, {arguments}) {{ {PAYLOAD} }} }}",
            {"url": ns.file, **common},
        )
        payload = data.get("uploadFromUrl") or {}
    else:
        try:
            with open(ns.file, "rb") as handle:
                blob = handle.read()
        except OSError as exc:
            raise CLIError(f"cannot read {ns.file}: {exc}", USAGE) from exc
        mime = mimetypes.guess_type(ns.file)[0] or "application/octet-stream"
        common.setdefault("name", os.path.splitext(os.path.basename(ns.file))[0])
        data = ctx.site.graphql(
            f"mutation Up($file: Upload!, {signature}) {{ uploadImage(file: $file, {arguments}) {{ {PAYLOAD} }} }}",
            {"file": None, **common},
            files=[("variables.file", os.path.basename(ns.file), blob, mime)],
        )
        payload = data.get("uploadImage") or {}
    _forget_children(ctx, item_id(parent))
    return _report(ctx, ns, payload)


register(
    Command(
        "upload",
        "upload an image (or another file class) below a location",
        "write",
        args=[
            Arg("file", "the file (with --from-url: an address on a host the site allows)", "file"),
            Arg("parent", "the location to create it below (default: the current one)", "container", "?"),
        ],
        opts=[
            Opt(("--name",), "its name (default: the file name)", "NAME"),
            Opt(("--alt",), "the alternative text of the image", "TEXT"),
            Opt(("--class",), "the content class (default: image)", "CLASS", "class", dest="class_identifier"),
            Opt(
                ("--field",), "the file field of that class (default: image)", "FIELD", "field", dest="field_identifier"
            ),
            Opt(("--from-url",), "FILE is an address the site fetches itself (UploadFromUrlHostList)"),
            Opt(("--draft",), "do not publish it"),
            Opt(("--json",), "write the mutation's answer as JSON"),
        ],
        examples=[("exp upload photo.jpg /media/images --alt 'A smoothie'", "")],
        func=cmd_upload,
        writes=True,
    )
)


# -- mv, rm, hide, reveal, cp -----------------------------------------------------------------------------------


def cmd_mv(ctx: Ctx, ns: argparse.Namespace) -> int:
    _require_graphql(ctx, "mv")
    item = ctx.nav.resolve(ns.path)
    target = ctx.nav.resolve(ns.new_parent)
    data = ctx.site.graphql(
        f"mutation Move($node: Int!, $to: Int!) {{ moveContent(nodeId: $node, newParentId: $to) {{ {PAYLOAD} }} }}",
        {"node": item_id(item), "to": item_id(target)},
    )
    _forget_children(ctx, loc(item).get("parentId"), item_id(target))
    return _report(ctx, ns, data.get("moveContent") or {})


def _confirm(ctx: Ctx, question: str, yes: bool) -> None:
    if yes:
        return
    if not sys.stdin.isatty():
        raise CLIError(f"{question}: confirm with --yes (no terminal to ask)", USAGE)
    answer = input(f"{question} [y/N] ").strip().lower()
    if answer not in ("y", "yes"):
        raise CLIError("nothing changed", 1)


def cmd_rm(ctx: Ctx, ns: argparse.Namespace) -> int:
    _require_graphql(ctx, "rm")
    items = [ctx.nav.resolve(p) for p in ns.paths]
    what = ", ".join(ctx.nav.path_of(i) for i in items)
    verb = "delete for good" if ns.no_trash else "move to the trash"
    _confirm(ctx, f"{verb}: {what}{' (every location)' if ns.every_location else ''}?", ns.yes)
    code = 0
    for item in items:
        if ns.every_location:
            args, values = "id: $id, trash: $trash", {"id": int(item["id"]), "trash": not ns.no_trash}
        else:
            args, values = "nodeId: $id, trash: $trash", {"id": item_id(item), "trash": not ns.no_trash}
        data = ctx.site.graphql(
            f"mutation Rm($id: Int!, $trash: Boolean) {{ deleteContent({args}) {{ {PAYLOAD} }} }}", values
        )
        _forget_children(ctx, loc(item).get("parentId"))
        code = max(code, _report(ctx, ns, data.get("deleteContent") or {}))
    return code


def _visibility(ctx: Ctx, ns: argparse.Namespace, mutation: str) -> int:
    _require_graphql(ctx, mutation)
    code = 0
    for path in ns.paths:
        item = ctx.nav.resolve(path)
        data = ctx.site.graphql(f"mutation V($node: Int!) {{ {mutation}(nodeId: $node) {{ {PAYLOAD} }} }}",
                                {"node": item_id(item)})  # fmt: skip
        _forget_children(ctx, loc(item).get("parentId"))
        code = max(code, _report(ctx, ns, data.get(mutation) or {}))
    return code


def cmd_cp(ctx: Ctx, ns: argparse.Namespace) -> int:
    raise Unsupported("cp (copying content)", "a copy operation, which neither the REST nor the GraphQL contract has")


register(
    Command(
        "mv",
        "move content to another parent",
        "write",
        args=[Arg("path", "the location to move", "path"), Arg("new_parent", "the new parent", "container")],
        opts=[Opt(("--json",), "write the mutation's answer as JSON")],
        func=cmd_mv,
        writes=True,
    )
)
register(
    Command(
        "rm",
        "move content to the trash (asks first; --yes in scripts)",
        "write",
        args=[Arg("paths", "the locations", "path", "+")],
        opts=[
            Opt(("-y", "--yes"), "do not ask"),
            Opt(("--every-location",), "remove the object with all its locations, not this location only"),
            Opt(("--no-trash",), "delete for good instead of moving to the trash"),
            Opt(("--json",), "write the mutation's answer as JSON"),
        ],
        func=cmd_rm,
        writes=True,
    )
)
register(
    Command(
        "hide",
        "hide locations (and what is below them)",
        "write",
        args=[Arg("paths", "the locations", "path", "+")],
        opts=[Opt(("--json",), "write the mutation's answer as JSON")],
        func=lambda ctx, ns: _visibility(ctx, ns, "hideContent"),
        writes=True,
    )
)
register(
    Command(
        "reveal",
        "show hidden locations again",
        "write",
        args=[Arg("paths", "the locations", "path", "+")],
        opts=[Opt(("--json",), "write the mutation's answer as JSON")],
        func=lambda ctx, ns: _visibility(ctx, ns, "revealContent"),
        writes=True,
    )
)
register(
    Command(
        "cp",
        "copy content (not supported: no contract has a copy operation yet; exits 6)",
        "write",
        args=[Arg("path", "the location to copy", "path"), Arg("new_parent", "where to", "container")],
        func=cmd_cp,
        writes=True,
    )
)
