#!/usr/bin/env python3
"""Write docs/commands/<command>.md and man/exp.1 from the command table (`--check`: fail when they differ)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from exponentialcms_cli.cli import parser  # noqa: E402
from exponentialcms_cli.manpage import manpage  # noqa: E402
from exponentialcms_cli.spec import GLOBAL_OPTS, GROUPS, Command, Opt, visible_commands  # noqa: E402


def opt_row(opt: Opt) -> str:
    flags = ", ".join(f"`{f}`" for f in opt.flags)
    if opt.takes_value:
        flags += f" `{opt.metavar}`"
    extra = f" ({', '.join(opt.choices)})" if opt.choices else ""
    text = opt.help.replace("|", "\\|")
    return f"| {flags} | {text}{extra} |"


def usage(cmd: Command, prefix: str) -> str:
    parts = [f"exp {prefix}{cmd.name}"]
    if cmd.opts:
        parts.append("[options]")
    for arg in cmd.args:
        name = arg.name.upper()
        parts.append({"?": f"[{name}]", "*": f"[{name}...]", "+": f"{name}..."}.get(arg.nargs or "", name))
    return " ".join(parts)


def command_md(cmd: Command, prefix: str = "", level: int = 1) -> str:
    out: List[str] = [f"{'#' * level} exp {prefix}{cmd.name}", "", cmd.description or cmd.help, ""]
    if cmd.aliases:
        out += [f"Also: {', '.join('`exp ' + prefix + a + '`' for a in cmd.aliases)}", ""]
    if not cmd.sub:
        out += ["```text", usage(cmd, prefix), "```", ""]
    if cmd.args:
        out += ["| Argument | |", "|---|---|"]
        out += [f"| `{a.name.upper()}` | {a.help} |" for a in cmd.args]
        out.append("")
    if cmd.opts:
        out += ["| Option | |", "|---|---|"] + [opt_row(o) for o in cmd.opts] + [""]
    if cmd.writes:
        out += [
            "Changes content: needs a sign-in allowed to write (an API key with `graphql:write`). "
            "See [capabilities](../capabilities.md).",
            "",
        ]
    if cmd.examples:
        out += ["Examples:", "", "```sh"]
        for line, what in cmd.examples:
            out.append(line + (f"    # {what}" if what else ""))
        out += ["```", ""]
    for sub in cmd.sub:
        out.append(command_md(sub, prefix + cmd.name + " ", level + 1))
    return "\n".join(out)


def files() -> Dict[Path, str]:
    parser()
    out: Dict[Path, str] = {}
    index = [
        "# Commands",
        "",
        "Generated from the command table by `scripts/gen_docs.py`; `exp help COMMAND` shows the same.",
        "",
        "Options of every command:",
        "",
        "| Option | |",
        "|---|---|",
    ]
    index += [opt_row(o) for o in GLOBAL_OPTS] + [""]
    for group, title in GROUPS.items():
        cmds = [c for c in visible_commands() if c.group == group]
        if not cmds:
            continue
        index += [f"## {title}", ""]
        for cmd in cmds:
            index.append(f"- [`exp {cmd.name}`]({cmd.name}.md): {cmd.help}")
            out[ROOT / "docs" / "commands" / f"{cmd.name}.md"] = command_md(cmd).rstrip() + "\n"
        index.append("")
    out[ROOT / "docs" / "commands" / "README.md"] = "\n".join(index).rstrip() + "\n"
    out[ROOT / "man" / "exp.1"] = manpage()
    return out


def main() -> int:
    check = "--check" in sys.argv
    stale = []
    for path, text in files().items():
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if old != text:
            stale.append(path.relative_to(ROOT))
            if not check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
    for path in stale:
        print(("stale: " if check else "wrote: ") + str(path))
    return 1 if (check and stale) else 0


if __name__ == "__main__":
    sys.exit(main())
