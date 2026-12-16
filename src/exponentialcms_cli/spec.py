"""The command table. One description drives argparse, the completion of every shell, the interactive shell's
highlighting, ``exp help``, the man page and docs/commands/.

``complete`` names what a value is, so every completer offers the same candidates:
``path`` (content locations), ``container`` (the same), ``class``, ``field``, ``profile``, ``bookmark``, ``alias``,
``command``, ``shell``, ``file``, ``language``, ``topic``, or ``choice`` (from ``choices``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Sequence, Tuple

if TYPE_CHECKING:
    import argparse

    from exponentialcms_cli.context import Ctx


@dataclass
class Opt:
    flags: Tuple[str, ...]
    help: str
    metavar: Optional[str] = None  # set: the option takes a value
    complete: Optional[str] = None
    choices: Sequence[str] = ()
    dest: Optional[str] = None
    default: Any = None
    action: Optional[str] = None  # "append" | "count" | None
    type: Optional[Callable[[str], Any]] = None

    @property
    def takes_value(self) -> bool:
        return self.metavar is not None

    @property
    def long(self) -> str:
        return next((f for f in self.flags if f.startswith("--")), self.flags[0])


@dataclass
class Arg:
    name: str
    help: str
    complete: Optional[str] = None
    nargs: Optional[str] = None  # None (one), "?", "*", "+"
    choices: Sequence[str] = ()


@dataclass
class Command:
    name: str
    help: str
    group: str = "content"
    args: List[Arg] = field(default_factory=list)
    opts: List[Opt] = field(default_factory=list)
    examples: List[Tuple[str, str]] = field(default_factory=list)
    func: Optional[Callable[[Ctx, argparse.Namespace], int]] = None
    sub: List[Command] = field(default_factory=list)
    aliases: List[str] = field(default_factory=list)
    description: str = ""
    hidden: bool = False
    writes: bool = False  # changes content: needs a signed-in user with write rights

    def find(self, name: str) -> Optional[Command]:
        for cmd in self.sub:
            if name == cmd.name or name in cmd.aliases:
                return cmd
        return None


# Options every command has; also completed after any command.
GLOBAL_OPTS: List[Opt] = [
    Opt(("-P", "--profile"), "the site profile to use (default: `exp site use`)", "NAME", "profile"),
    Opt(("--color",), "colors: auto (a terminal without NO_COLOR), always, never", "WHEN", "choice",
        choices=("auto", "always", "never"), default="auto"),
    Opt(("--no-pager",), "never page the output"),
    Opt(("--language",), "the translation to read (eng-GB); default: the siteaccess languages", "LANG", "language"),
]  # fmt: skip

JSON_OPTS: List[Opt] = [
    Opt(("--json",), "write JSON (the site's own shape; jq-friendly)"),
    Opt(("--ndjson",), "write one JSON object per line"),
]

COMMANDS: List[Command] = []
GROUPS: Dict[str, str] = {
    "content": "Reading the content tree",
    "navigate": "Moving around",
    "write": "Changing content (signed in, write scope)",
    "site": "Sites, sign-in and settings",
    "shell": "Shells",
}


def register(cmd: Command) -> Command:
    COMMANDS.append(cmd)
    return cmd


def find_command(name: str) -> Optional[Command]:
    for cmd in COMMANDS:
        if name == cmd.name or name in cmd.aliases:
            return cmd
    return None


def visible_commands() -> List[Command]:
    return [c for c in COMMANDS if not c.hidden]
