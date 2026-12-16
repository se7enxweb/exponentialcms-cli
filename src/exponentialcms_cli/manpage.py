"""The manual page, generated from the command table (``exp man``; ``man/exp.1`` in the repository)."""

from __future__ import annotations

from exponentialcms_cli import __version__
from exponentialcms_cli.spec import GLOBAL_OPTS, GROUPS, Command, Opt, visible_commands


def _esc(text: str) -> str:
    text = text.replace("\\", "\\e").replace("-", "\\-")
    return "\n".join(("\\&" + line) if line.startswith((".", "'")) else line for line in text.split("\n"))


def _opt(opt: Opt) -> str:
    flags = ", ".join(f"\\fB{_esc(f)}\\fR" for f in opt.flags)
    if opt.takes_value:
        flags += f" \\fI{_esc(str(opt.metavar))}\\fR"
    return f".TP\n{flags}\n{_esc(opt.help)}\n"


def _usage(cmd: Command, prefix: str) -> str:
    parts = [f"\\fBexp {_esc(prefix + cmd.name)}\\fR"]
    if cmd.opts:
        parts.append("[\\fIoptions\\fR]")
    for arg in cmd.args:
        name = f"\\fI{_esc(arg.name.upper())}\\fR"
        parts.append({"?": f"[{name}]", "*": f"[{name}...]", "+": f"{name}..."}.get(arg.nargs or "", name))
    return " ".join(parts)


def _command(cmd: Command, prefix: str = "") -> str:
    out = [f".SS {_esc(prefix + cmd.name)}\n{_usage(cmd, prefix)}\n.br\n{_esc(cmd.description or cmd.help)}\n"]
    for arg in cmd.args:
        out.append(f".TP\n\\fI{_esc(arg.name.upper())}\\fR\n{_esc(arg.help)}\n")
    for opt in cmd.opts:
        out.append(_opt(opt))
    if cmd.examples:
        out.append(".PP\nExamples:\n.RS\n")
        for line, what in cmd.examples:
            out.append(f".nf\n{_esc(line)}\n.fi\n")
            if what:
                out.append(f".RS\n{_esc(what)}\n.RE\n")
        out.append(".RE\n")
    for sub in cmd.sub:
        out.append(_command(sub, prefix + cmd.name + " "))
    return "".join(out)


def manpage() -> str:
    from exponentialcms_cli.cli import parser
    from exponentialcms_cli.commands_meta import TOPICS

    parser()  # registers the commands
    out = [
        f'.TH EXP 1 "" "exponentialcms-cli {__version__}" "User Commands"\n',
        ".SH NAME\nexp \\- the content tree of an Exponential site as a shell\n",
        ".SH SYNOPSIS\n\\fBexp\\fR [\\fB\\-P\\fR \\fIPROFILE\\fR] \\fICOMMAND\\fR "
        "[\\fIoptions\\fR] [\\fIargs\\fR]\n.br\n"
        "\\fBexp shell\\fR\n.br\n\\fBpython \\-m exponentialcms_cli\\fR ...\n",
        ".SH DESCRIPTION\n"
        + _esc(
            "exp reads the content of an Exponential site through its content REST API and treats the content tree "
            "like a file system: ls, cd, cat, tree, find, grep. It changes content through the GraphQL mutations "
            "of the same contract. `exp shell` is an interactive shell with completion of live content names; "
            "`exp completion` and `exp init` bring the same completion and helpers to bash, zsh, fish and sh."
        )
        + "\n",
        ".SH GLOBAL OPTIONS\n",
    ]
    out.extend(_opt(o) for o in GLOBAL_OPTS)
    for group, title in GROUPS.items():
        cmds = [c for c in visible_commands() if c.group == group]
        if cmds:
            out.append(f".SH {_esc(title.upper())}\n")
            out.extend(_command(c) for c in cmds)
    for name, title in (("paths", "PATHS"), ("globs", "GLOBS"), ("environment", "ENVIRONMENT"),
                        ("exit-codes", "EXIT STATUS"), ("capabilities", "WHAT A SITE OFFERS")):  # fmt: skip
        out.append(f".SH {title}\n.nf\n{_esc(TOPICS[name])}.fi\n")
    out.append(
        ".SH FILES\n.TP\n\\fI$XDG_CONFIG_HOME/exponentialcms/config.json\\fR\nprofiles, aliases, named "
        "locations, the prompt\n.TP\n\\fI$XDG_STATE_HOME/exponentialcms/\\fR\nthe current location per "
        "profile, the shell history\n.TP\n\\fI$XDG_CACHE_HOME/exponentialcms/\\fR\ncontent names and "
        "classes for completion\n"
    )
    out.append(".SH SEE ALSO\nhttps://github.com/se7enxweb/exponentialcms-cli\n")
    return "".join(out)
