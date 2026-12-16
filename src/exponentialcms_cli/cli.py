"""The ``exp`` command: parses the command line from the command table and runs one command."""

from __future__ import annotations

import argparse
import shlex
import sys
from typing import Any, Dict, List, NoReturn, Optional, Sequence

from exponentialcms_cli import __version__
from exponentialcms_cli.context import Ctx
from exponentialcms_cli.errors import INTERRUPTED, USAGE, CLIError
from exponentialcms_cli.spec import COMMANDS, GLOBAL_OPTS, Command, Opt, find_command


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise CLIError(f"{self.prog}: {message}", USAGE, f"see `{self.prog} --help`")


def _add_opt(parser: argparse.ArgumentParser, opt: Opt, suppress: bool = False) -> None:
    kwargs: Dict[str, Any] = {"help": opt.help}
    if opt.dest:
        kwargs["dest"] = opt.dest
    if opt.action == "count":
        kwargs["action"] = "count"
        kwargs["default"] = 0
    elif opt.takes_value:
        kwargs["metavar"] = opt.metavar
        if opt.action == "append":
            kwargs["action"] = "append"
            kwargs["default"] = []
        else:
            kwargs["default"] = opt.default
        if opt.choices:
            kwargs["choices"] = list(opt.choices)
        if opt.type:
            kwargs["type"] = opt.type
    else:
        kwargs["action"] = "store_true"
    if suppress:
        kwargs["default"] = argparse.SUPPRESS
    parser.add_argument(*opt.flags, **kwargs)


def _epilog(cmd: Command) -> Optional[str]:
    if not cmd.examples:
        return None
    lines = ["examples:"]
    for line, what in cmd.examples:
        lines.append(f"  {line}")
        if what:
            lines.append(f"      {what}")
    return "\n".join(lines)


def _add_command(subparsers: argparse._SubParsersAction[argparse.ArgumentParser], cmd: Command, prog: str) -> None:
    parser = subparsers.add_parser(
        cmd.name,
        aliases=cmd.aliases,
        help=cmd.help,
        description=(cmd.description or cmd.help),
        epilog=_epilog(cmd),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        prog=f"{prog} {cmd.name}",
    )
    for opt in GLOBAL_OPTS:
        _add_opt(parser, opt, suppress=True)
    for opt in cmd.opts:
        _add_opt(parser, opt)
    for arg in cmd.args:
        kwargs: Dict[str, Any] = {"help": arg.help}
        if arg.nargs:
            kwargs["nargs"] = arg.nargs
        if arg.choices:
            kwargs["choices"] = list(arg.choices)
        parser.add_argument(arg.name, **kwargs)
    if cmd.sub:
        inner = parser.add_subparsers(dest=f"{cmd.name}_command", metavar="COMMAND", parser_class=_Parser)
        for sub in cmd.sub:
            _add_command(inner, sub, f"{prog} {cmd.name}")
    parser.set_defaults(_command=cmd)


def build_parser() -> argparse.ArgumentParser:
    from exponentialcms_cli import commands_meta, commands_read, commands_write  # noqa: F401  (they register)

    parser = _Parser(
        prog="exp",
        description="The content tree of an Exponential site as a shell. `exp help` lists the commands.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"exp {__version__}")
    for opt in GLOBAL_OPTS:
        _add_opt(parser, opt)
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND", parser_class=_Parser)
    for cmd in COMMANDS:
        _add_command(subparsers, cmd, "exp")
    return parser


_PARSER: Optional[argparse.ArgumentParser] = None


def parser() -> argparse.ArgumentParser:
    global _PARSER
    if _PARSER is None:
        _PARSER = build_parser()
    return _PARSER


def expand_alias(ctx: Ctx, argv: List[str]) -> List[str]:
    """A first word that is an alias (`exp alias ll='ls -l'`) is replaced, once per alias name."""
    seen = set()
    while argv and argv[0] in ctx.config.aliases and argv[0] not in seen and not find_command(argv[0]):
        seen.add(argv[0])
        argv = shlex.split(ctx.config.aliases[argv[0]]) + argv[1:]
    return argv


def run(ctx: Ctx, argv: Sequence[str]) -> int:
    """Run one command line (already split into words). Errors are printed, never raised."""
    words = list(argv)
    try:
        # global options before the command, then an alias in the command's place
        lead: List[str] = []
        while words and words[0].startswith("-") and words[0] not in ("-h", "--help", "--version"):
            lead.append(words.pop(0))
            if lead[-1] in ("-P", "--profile", "--color", "--language") and words:
                lead.append(words.pop(0))
        words = lead + expand_alias(ctx, words)
        try:
            ns = parser().parse_args(words)
        except SystemExit as exc:  # --help and --version end here
            return int(exc.code or 0) if isinstance(exc.code, int) else 0
        cmd: Optional[Command] = getattr(ns, "_command", None)
        if cmd is None:
            from exponentialcms_cli.commands_meta import print_help

            print_help(ctx, None)
            return USAGE if not words else 0
        if cmd.sub:
            name = getattr(ns, f"{cmd.name}_command", None)
            sub = cmd.find(name) if name else None
            if sub is None:
                from exponentialcms_cli.commands_meta import print_help

                print_help(ctx, cmd.name)
                return USAGE
            cmd = sub
        if getattr(ns, "profile", None):
            ctx.profile_name = ns.profile
            ctx.reset()
        if getattr(ns, "language", None):
            ctx.language = ns.language
        if getattr(ns, "color", None):
            ctx.out.color_mode = ns.color
        if getattr(ns, "no_pager", False):
            ctx.out.use_pager = False
        if ctx.config.pager:
            ctx.out.pager_command = ctx.config.pager
        assert cmd.func is not None, cmd.name
        return int(cmd.func(ctx, ns) or 0)
    except CLIError as exc:
        _report(ctx, exc)
        return exc.code
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return INTERRUPTED
    except BrokenPipeError:
        return 0


def _report(ctx: Ctx, exc: CLIError) -> None:
    err = sys.stderr
    tty = err.isatty()
    prefix = "\x1b[31mexp:\x1b[0m" if tty and ctx.out.color else "exp:"
    print(f"{prefix} {exc.message}", file=err)
    if exc.hint:
        print(f"     {exc.hint}", file=err)


def main(argv: Optional[Sequence[str]] = None) -> int:
    words = list(sys.argv[1:] if argv is None else argv)
    try:
        ctx = Ctx()
    except CLIError as exc:
        print(f"exp: {exc.message}", file=sys.stderr)
        return exc.code
    try:
        code = run(ctx, words)
        sys.stdout.flush()
    except BrokenPipeError:
        # the reader of a pipe went away (`exp ls | head`): not an error
        import os

        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        code = 0
    return code
