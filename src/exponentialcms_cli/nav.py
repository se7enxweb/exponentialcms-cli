"""The content tree as a file system.

A path names a location:

* ``/recipes/power-up-smoothie``: by URL alias from the root of the siteaccess (``/`` is that root)
* ``recipes``, ``./recipes``, ``..``: relative to the current location (``exp cd``)
* ``@170``: the location with id 170; ``@170/child`` goes on from there
* ``~``: the root; ``~name``: the named location (``exp hash -d name=/path``, as zsh's ``hash -d``)
* ``-``: the previous location (as ``cd -``)
* ``https://site/recipes``: an address of the site, read as its URL alias

The segment shown for an item is the last part of its URL alias (its "slug"); an item without an alias is shown
as ``@<id>``.
"""

from __future__ import annotations

import json
import os
import time
from typing import TYPE_CHECKING, Any, Dict, Iterable, List, Optional
from urllib.parse import unquote, urlparse

from exponentialcms_cli.config import JSON, State, cache_dir
from exponentialcms_cli.errors import NotFound

if TYPE_CHECKING:
    from exponentialcms_cli.api import Site

CACHE_TTL = float(os.environ.get("EXP_COMPLETION_TTL", "120"))


def loc(item: JSON) -> JSON:
    value = item.get("location")
    return value if isinstance(value, dict) else {}


def item_id(item: JSON) -> int:
    return int(loc(item).get("id") or item.get("mainLocationId") or 0)


def alias(item: JSON) -> str:
    return str(loc(item).get("urlAlias") or "")


def slug(item: JSON) -> str:
    value = alias(item)
    return value.rsplit("/", 1)[-1] if value else f"@{item_id(item)}"


def is_hidden(item: JSON) -> bool:
    location = loc(item)
    return bool(location.get("hidden") or location.get("invisible"))


def file_extension(item: JSON) -> str:
    """The extension of the first file or image field (``.jpg``), so ``*.jpg`` globs find images."""
    for value in (item.get("fields") or {}).values():
        if isinstance(value, dict):
            name = value.get("fileName") or value.get("url")
            if isinstance(name, str) and value.get("mimeType"):
                base = name.split("?", 1)[0].rsplit("/", 1)[-1]
                if "." in base:
                    return "." + base.rsplit(".", 1)[-1].lower()
    return ""


class Nav:
    def __init__(self, site: Site, state: State, bookmarks: Optional[Dict[str, str]] = None) -> None:
        self.site = site
        self.state = state
        self.bookmarks = bookmarks if bookmarks is not None else {}
        self._root: Optional[JSON] = None
        self._children: Dict[int, List[JSON]] = {}

    # -- names ---------------------------------------------------------------------------------------------------

    def root(self) -> JSON:
        if self._root is None:
            self._root = self.site.resolve("/")
        return self._root

    def root_id(self) -> int:
        return item_id(self.root())

    def path_of(self, item: JSON) -> str:
        if item_id(item) == self.root_id():
            return "/"
        value = alias(item)
        return "/" + value if value else f"@{item_id(item)}"

    def cwd(self) -> JSON:
        current = self.state.cwd
        if current and current.get("id"):
            try:
                return self.site.location(int(current["id"]))
            except NotFound:
                pass
        return self.root()

    def cwd_path(self) -> str:
        current = self.state.cwd
        return str(current.get("path")) if current and current.get("path") else "/"

    # -- resolving -----------------------------------------------------------------------------------------------

    def resolve(self, path: Optional[str]) -> JSON:
        path = (path or ".").strip()
        if path.startswith(("http://", "https://")):
            path = unquote(urlparse(path).path) or "/"
            base_path = urlparse(self.site.profile.url).path.rstrip("/")
            if base_path and path.startswith(base_path):
                path = path[len(base_path) :] or "/"
        if path == "-":
            old = self.state.oldpwd
            if not old:
                raise NotFound("no previous location", "`cd -` needs a `cd` before it")
            return self.site.location(int(old["id"]))
        head, _, rest = path.partition("/")
        if head.startswith("@") and head[1:].isdigit():
            return self._walk(self.site.location(int(head[1:])), rest)
        if head.startswith("~"):
            name = head[1:]
            if not name:
                return self._walk(self.root(), rest)
            if name not in self.bookmarks:
                raise NotFound(f"no named location ~{name}", "list them with `exp hash -d`")
            return self._walk(self.resolve(self.bookmarks[name]), rest)
        if path.startswith("/"):
            segments = [s for s in path.split("/") if s]
            if not segments:
                return self.root()
            if not any(s in (".", "..") or s.startswith("@") for s in segments):
                try:
                    return self.site.resolve("/" + "/".join(segments))
                except NotFound:
                    raise NotFound(f"{path}: no such location") from None
            return self._walk(self.root(), "/".join(segments))
        return self._walk(self.cwd(), path)

    def _walk(self, item: JSON, rest: str) -> JSON:
        for segment in [s for s in rest.split("/") if s]:
            if segment == ".":
                continue
            if segment == "..":
                item = self.parent(item)
                continue
            item = self.child(item, segment)
        return item

    def parent(self, item: JSON) -> JSON:
        if item_id(item) == self.root_id():
            return item
        parent_id = loc(item).get("parentId")
        if not parent_id or int(parent_id) <= 1:
            return item
        return self.site.location(int(parent_id))

    def child(self, item: JSON, segment: str) -> JSON:
        if segment.startswith("@") and segment[1:].isdigit():
            return self.site.location(int(segment[1:]))
        base = alias(item)
        if base or item_id(item) == self.root_id():
            try:
                found = self.site.resolve("/" + (base + "/" if base else "") + segment)
                if loc(found).get("parentId") == item_id(item):
                    return found
            except NotFound:
                pass
        lowered = segment.lower()
        for child in self.children(item):
            if slug(child) == segment or str(child.get("name", "")).lower() == lowered:
                return child
        where = self.path_of(item)
        raise NotFound(f"{where.rstrip('/')}/{segment}: no such location")

    # -- lists ---------------------------------------------------------------------------------------------------

    def children(self, item: JSON, **kwargs: Any) -> List[JSON]:
        key = item_id(item)
        if kwargs:
            return list(self.site.children(key, **kwargs))
        if key not in self._children:
            items = list(self.site.children(key))
            self._children[key] = items
            write_completion_cache(self.site.profile.name, key, items)
        return self._children[key]


# -- the completion cache ---------------------------------------------------------------------------------------


def _cache_file(profile: str, location_id: int) -> str:
    return str(cache_dir() / "children" / profile / f"{location_id}.json")


def write_completion_cache(profile: str, location_id: int, items: Iterable[JSON]) -> None:
    rows = [
        {"slug": slug(i), "name": i.get("name"), "class": i.get("classIdentifier"), "id": item_id(i)} for i in items
    ]
    path = _cache_file(profile, location_id)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + f".{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({"time": time.time(), "items": rows}, handle)
        os.replace(tmp, path)
    except OSError:
        pass


def read_completion_cache(profile: str, location_id: int) -> Optional[List[Dict[str, Any]]]:
    try:
        with open(_cache_file(profile, location_id), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if time.time() - float(data.get("time", 0)) > CACHE_TTL:
        return None
    items = data.get("items")
    return items if isinstance(items, list) else None
