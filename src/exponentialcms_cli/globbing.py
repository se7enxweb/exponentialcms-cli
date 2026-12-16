"""Globs over the content tree: ``*``, ``?``, ``[abc]`` in a segment, ``**`` for any depth (zsh style).

A segment matches an item's slug (the last part of its URL alias); an item with a file or image field also matches
as ``slug.ext`` (``*.jpg``), so ``ls /media/**/*.jpg`` lists images. Globs never match hidden names (starting with
``.``) unless the pattern does, and ``**`` stops at ``MAX_DEPTH`` levels and ``MAX_MATCHES`` items so a glob at the
root of a large site cannot walk it whole by accident.
"""

from __future__ import annotations

import fnmatch
import re
from typing import List, Tuple

from exponentialcms_cli.config import JSON
from exponentialcms_cli.errors import CLIError
from exponentialcms_cli.nav import Nav, file_extension, item_id, slug

MAGIC = re.compile(r"[*?\[]")
MAX_DEPTH = 8
MAX_MATCHES = 5000


def has_magic(text: str) -> bool:
    return bool(MAGIC.search(text))


def _names(item: JSON) -> List[str]:
    name = slug(item)
    ext = file_extension(item)
    return [name, name + ext] if ext else [name]


def _match(item: JSON, pattern: str) -> bool:
    for name in _names(item):
        if name.startswith(".") and not pattern.startswith("."):
            continue
        if fnmatch.fnmatchcase(name, pattern) or fnmatch.fnmatchcase(name.lower(), pattern.lower()):
            return True
    return False


def expand(nav: Nav, pattern: str) -> List[Tuple[str, JSON]]:
    """Every (path as written, item) the pattern matches, in tree order; [] when none."""
    if not has_magic(pattern):
        return [(pattern, nav.resolve(pattern))]
    absolute = pattern.startswith("/")
    segments = [s for s in pattern.split("/") if s]
    # the part before the first magic segment is resolved as a plain path
    fixed: List[str] = []
    while segments and not has_magic(segments[0]) and segments[0] != "**":
        fixed.append(segments.pop(0))
    prefix = ("/" if absolute else "") + "/".join(fixed)
    start = nav.resolve(prefix or ".")
    out: List[Tuple[str, JSON]] = []
    _walk(nav, start, prefix, segments, out, 0)
    seen = set()
    unique = []
    for written, item in out:
        if item_id(item) not in seen:
            seen.add(item_id(item))
            unique.append((written, item))
    return unique


def _join(prefix: str, name: str) -> str:
    if not prefix:
        return name
    return prefix.rstrip("/") + "/" + name if prefix != "/" else "/" + name


def _walk(nav: Nav, item: JSON, prefix: str, segments: List[str], out: List[Tuple[str, JSON]], depth: int) -> None:
    if len(out) >= MAX_MATCHES:
        raise CLIError(f"the glob matches more than {MAX_MATCHES} items; narrow it")
    if not segments:
        out.append((prefix or ".", item))
        return
    head, rest = segments[0], segments[1:]
    if head == "**":
        # zero levels
        _walk(nav, item, prefix, rest, out, depth)
        if depth >= MAX_DEPTH:
            return
        for child in nav.children(item):
            if slug(child).startswith("."):
                continue
            _walk(nav, child, _join(prefix, slug(child)), segments, out, depth + 1)
        return
    if head in (".", ".."):
        _walk(nav, nav.parent(item) if head == ".." else item, _join(prefix, head), rest, out, depth)
        return
    if not has_magic(head):
        try:
            child = nav.child(item, head)
        except CLIError:
            return
        _walk(nav, child, _join(prefix, head), rest, out, depth)
        return
    for child in nav.children(item):
        if _match(child, head):
            _walk(nav, child, _join(prefix, slug(child)), rest, out, depth + 1)
