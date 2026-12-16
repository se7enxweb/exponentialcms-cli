"""Profiles, settings and per-profile state, kept in the XDG directories.

* configuration: ``$XDG_CONFIG_HOME/exponentialcms/config.json`` (``~/.config``; ``%APPDATA%`` on Windows)
* state (current location, directory stack, shell history): ``$XDG_STATE_HOME/exponentialcms/``
* cache (content names for completion): ``$XDG_CACHE_HOME/exponentialcms/``

``EXP_CONFIG_DIR``, ``EXP_STATE_DIR`` and ``EXP_CACHE_DIR`` replace each directory (tests, containers).
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from exponentialcms_cli.errors import USAGE, CLIError, NotFound

JSON = Dict[str, Any]
APP = "exponentialcms"
PROFILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


def _base(env: str, xdg: str, fallback: str, windows: str) -> Path:
    override = os.environ.get(env)
    if override:
        return Path(override)
    if sys.platform == "win32":
        root = os.environ.get(windows) or str(Path.home() / "AppData" / "Local")
        kind = {"XDG_CONFIG_HOME": "config", "XDG_STATE_HOME": "state"}.get(xdg, "cache")
        return Path(root) / APP / kind
    xdg_dir = os.environ.get(xdg)
    root = Path(xdg_dir) if xdg_dir else Path.home() / fallback
    return root / APP


def config_dir() -> Path:
    return _base("EXP_CONFIG_DIR", "XDG_CONFIG_HOME", ".config", "APPDATA")


def state_dir() -> Path:
    return _base("EXP_STATE_DIR", "XDG_STATE_HOME", ".local/state", "LOCALAPPDATA")


def cache_dir() -> Path:
    return _base("EXP_CACHE_DIR", "XDG_CACHE_HOME", ".cache", "LOCALAPPDATA")


def write_json(path: Path, data: Any, private: bool = False) -> None:
    """Write atomically (a temporary file renamed over the old one); 0600 when private."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
        if private or sys.platform != "win32":
            os.chmod(tmp, 0o600 if private else 0o644)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def read_json(path: Path) -> Dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise CLIError(f"cannot read {path}: {exc}") from exc
    return data if isinstance(data, dict) else {}


@dataclass
class Profile:
    """One site: where it is and how to sign in. The credential itself is in the secret store."""

    name: str
    url: str
    siteaccess: Optional[str] = None
    language: Optional[str] = None
    auth: str = "none"  # none | apikey | oauth
    client_id: Optional[str] = None
    insecure: bool = False

    @property
    def api_base(self) -> str:
        return self.url.rstrip("/")

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data.pop("name")
        return {k: v for k, v in data.items() if v not in (None, False)}


@dataclass
class Config:
    default: Optional[str] = None
    profiles: Dict[str, Profile] = field(default_factory=dict)
    aliases: Dict[str, str] = field(default_factory=dict)
    bookmarks: Dict[str, Dict[str, str]] = field(default_factory=dict)
    prompt: str = "%s:%p %# "
    powerline: bool = False
    pager: Optional[str] = None

    @classmethod
    def load(cls) -> Config:
        raw = read_json(config_dir() / "config.json")
        profiles = {}
        for name, data in (raw.get("profiles") or {}).items():
            if isinstance(data, dict) and isinstance(data.get("url"), str):
                known = {k: v for k, v in data.items() if k in Profile.__dataclass_fields__}
                profiles[name] = Profile(name=name, **known)
        return cls(
            default=raw.get("default"),
            profiles=profiles,
            aliases=dict(raw.get("aliases") or {}),
            bookmarks={k: dict(v) for k, v in (raw.get("bookmarks") or {}).items()},
            prompt=str(raw.get("prompt") or cls.prompt),
            powerline=bool(raw.get("powerline", False)),
            pager=raw.get("pager"),
        )

    def save(self) -> None:
        if self.default:
            write_prompt(self.default, None, default=True)
        data: Dict[str, Any] = {
            "default": self.default,
            "profiles": {name: p.to_dict() for name, p in sorted(self.profiles.items())},
            "aliases": self.aliases,
            "bookmarks": self.bookmarks,
            "prompt": self.prompt,
            "powerline": self.powerline,
        }
        if self.pager:
            data["pager"] = self.pager
        write_json(config_dir() / "config.json", data)

    def profile(self, name: Optional[str] = None) -> Profile:
        """The profile to use: the name given, ``EXP_PROFILE``, the default, or ``EXP_URL`` alone."""
        wanted = name or os.environ.get("EXP_PROFILE") or self.default
        url = os.environ.get("EXP_URL")
        if wanted:
            if wanted in self.profiles:
                return self.profiles[wanted]
            if not url:
                raise NotFound(f"no profile {wanted!r}", "list them with `exp site list`")
        if url:
            return Profile(name=wanted or "env", url=url, siteaccess=os.environ.get("EXP_SITEACCESS"))
        raise CLIError(
            "no site configured",
            USAGE,
            "add one: `exp site add demo https://demo.exponential.earth`",
        )

    def add(self, profile: Profile) -> None:
        if not PROFILE_NAME.match(profile.name):
            raise CLIError(f"invalid profile name {profile.name!r} (letters, digits, . _ -)", USAGE)
        self.profiles[profile.name] = profile
        if self.default is None or self.default not in self.profiles:
            self.default = profile.name


class State:
    """Per-profile state: current location, previous location, directory stack."""

    def __init__(self, profile: str) -> None:
        self.profile = profile
        self.path = state_dir() / "state.json"
        self._all = read_json(self.path)
        self.data: Dict[str, Any] = dict(self._all.get(profile) or {})

    @property
    def cwd(self) -> Optional[Dict[str, Any]]:
        value = self.data.get("cwd")
        return value if isinstance(value, dict) else None

    @property
    def oldpwd(self) -> Optional[Dict[str, Any]]:
        value = self.data.get("oldpwd")
        return value if isinstance(value, dict) else None

    @property
    def stack(self) -> List[Dict[str, Any]]:
        value = self.data.get("stack")
        return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []

    def set_cwd(self, loc: Dict[str, Any], previous: Optional[Dict[str, Any]] = None) -> None:
        current = self.cwd or previous
        if current and current.get("id") != loc.get("id"):
            self.data["oldpwd"] = current
        self.data["cwd"] = {"id": loc["id"], "path": loc["path"]}

    def set_stack(self, stack: List[Dict[str, Any]]) -> None:
        self.data["stack"] = stack

    def save(self) -> None:
        self._all = read_json(self.path)
        self._all[self.profile] = self.data
        write_json(self.path, self._all)
        write_prompt(self.profile, str((self.cwd or {}).get("path") or "/"))


def write_prompt(profile: str, path: Optional[str] = None, default: bool = False) -> None:
    """Plain-text files the shell helpers read for the prompt without starting Python:
    ``prompt/<profile>`` holds the current location, ``prompt/default`` the profile in use."""
    folder = state_dir() / "prompt"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if path is not None:
            (folder / profile).write_text(path + "\n", encoding="utf-8")
        if default:
            (folder / "default").write_text(profile + "\n", encoding="utf-8")
    except OSError:
        pass
