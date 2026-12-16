"""The content classes of a site, cached for a day: completion of class and field names, and which classes are
containers (``ls`` colors them as directories)."""

from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional

from exponentialcms_cli.config import cache_dir

TTL = 86400.0


def _file(profile: str) -> str:
    return str(cache_dir() / "classes" / f"{profile}.json")


_memory: Dict[str, Dict[str, Any]] = {}


def store(profile: str, classes: List[Dict[str, Any]]) -> None:
    rows = {
        str(c.get("identifier")): {
            "name": c.get("name"),
            "container": bool(c.get("container")),
            "fields": [
                {"identifier": f.get("identifier"), "name": f.get("name"), "datatype": f.get("datatype")}
                for f in c.get("fields") or []
            ],  # fmt: skip
        }
        for c in classes
    }
    _memory[profile] = rows
    path = _file(profile)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({"time": time.time(), "classes": rows}, handle)
        os.replace(tmp, path)
    except OSError:
        pass


def load(profile: str) -> Optional[Dict[str, Any]]:
    if profile in _memory:
        return _memory[profile]
    try:
        with open(_file(profile), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if time.time() - float(data.get("time", 0)) > TTL:
        return None
    rows = data.get("classes")
    if not isinstance(rows, dict):
        return None
    _memory[profile] = rows
    return rows


def container(profile: str, identifier: str) -> Optional[bool]:
    rows = load(profile)
    if not rows or identifier not in rows:
        return None
    return bool(rows[identifier].get("container"))
