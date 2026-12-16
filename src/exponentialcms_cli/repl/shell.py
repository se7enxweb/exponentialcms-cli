"""``exp shell``: the interactive shell on prompt_toolkit.

Tab completes commands, options and live content names, classes and fields (with descriptions, fuzzy, in a menu);
the history is kept per user and searched with Ctrl-R; suggestions from the history appear in gray as you type
(Right arrow takes them); the line is highlighted as you type. See `help shell` inside it.
"""

from __future__ import annotations

import io
import os
import re
import shlex
import subprocess
import sys
from typing import IO, Callable, Dict, Iterable, List, Optional, Tuple

from exponentialcms_cli import __version__
from exponentialcms_cli.cli import run as run_command
from exponentialcms_cli.complete import Candidate, complete_words, split_line
from exponentialcms_cli.config import state_dir
from exponentialcms_cli.context import Ctx
from exponentialcms_cli.errors import CLIError
from exponentialcms_cli.repl.parse import Item, ParseError, Word, expand_history, expand_words, parse
from exponentialcms_cli.spec import find_command

BUILTINS: Dict[str, str] = {
    "exit": "leave the shell (also Ctrl-D)",
    "quit": "leave the shell",
    "history": "the history; -c clears it",
    "set": "NAME=value: a variable ($NAME); none: list them",
    "export": "NAME=value: a variable that commands after | see too",
    "unset": "forget variables",
    "echo": "print words (after expansion)",
    "source": "run the lines of a file",
    "prompt": "show or set the prompt (%s site, %p path, %~ path with ~names, %u user, %? status, %# > or #)",
    "clear": "clear the screen",
}

SHELL_HELP = """\
exp shell: the content tree of {site} as a shell.

  ls -l, cd /recipes, cd -, cat x, tree, find, grep ...   every exp command, without `exp`
  Tab                complete commands, options, content names, classes, fields (fuzzy: `rcp` finds recipes)
  Ctrl-R, Up         search the history; Right arrow takes the gray suggestion from the history
  a; b   a && b   a || b       chains;  !!  !$  !^  !*  !n  !text   history expansion
  ls | sort | head   the part after | runs in your OS shell with exp's output as input
  ls > out.txt       write the output to a file (>> appends)
  ! git status       a whole line for the OS shell
  ls /media/**/*.jpg, cat /recipes/*smoothie*      globs over the content tree (** any depth)
  ls /{{recipes,blog}}  {{1..3}}                       brace expansion
  set X=/recipes; ls $X       variables;  alias ll='ls -l'; ll      aliases (kept for exp too)
  pushd /a, popd, dirs -v, hash -d rec=/recipes, cd ~rec           the location stack and named locations
  prompt '%s:%~ %# '          the prompt; `exp help` lists every command; help COMMAND for one
"""


class Shell:
    def __init__(self, ctx: Ctx, echo: bool = False) -> None:
        self.ctx = ctx
        self.ctx.interactive = True
        self.status = 0
        self.echo = echo
        self.history: List[str] = []
        self.exported: Dict[str, str] = {}
        self._user: Optional[str] = None
        history_file = state_dir() / "history"
        self.history_file = str(history_file)
        try:
            with open(history_file, encoding="utf-8") as handle:
                self.history = [line[1:].rstrip("\n") for line in handle if line.startswith("+")]
        except OSError:
            pass

    # -- running lines ------------------------------------------------------------------------------------------

    def run_line(self, line: str, record: bool = True) -> int:
        line = line.strip()
        if not line or line.startswith("#"):
            return self.status
        try:
            expanded = expand_history(line, self.history)
        except ParseError as exc:
            self.error(str(exc))
            self.status = 1
            return self.status
        if expanded != line:
            print(expanded)
        if record and (not self.history or self.history[-1] != expanded):
            self.history.append(expanded)
        try:
            items = parse(expanded, self.variables())
        except ParseError as exc:
            self.error(str(exc))
            self.status = 2
            return self.status
        for item in items:
            if item.op == "&&" and self.status != 0:
                continue
            if item.op == "||" and self.status == 0:
                continue
            self.status = self.run_item(item)
            if self.status == -1:
                break
        return self.status

    def variables(self) -> Dict[str, str]:
        out = dict(os.environ)
        out.update(self.ctx.variables)
        out["?"] = str(self.status)
        return out

    def run_item(self, item: Item) -> int:
        if item.raw_shell is not None:
            return self.os_shell(item.raw_shell, None)
        words = list(item.words)
        if not words:
            return 0
        # aliases (once per name)
        seen = set()
        while words and words[0].text in self.ctx.config.aliases and words[0].text not in seen:
            if find_command(words[0].text):
                break
            seen.add(words[0].text)
            from exponentialcms_cli.repl.parse import lex

            replaced, _pipe, _redirect = lex(self.ctx.config.aliases[words[0].text], self.variables())
            words = replaced + words[1:]
        try:
            argv = expand_words(words, self.glob, lambda i: self.is_path_position(words, i))
        except ParseError as exc:
            self.error(str(exc))
            return 1
        except CLIError as exc:
            self.error(exc.message)
            return exc.code
        if not argv:
            return 0
        name = argv[0]
        if name in BUILTINS:
            return self.builtin(name, argv[1:])
        if name == "help" and len(argv) > 1 and argv[1] == "shell":
            print(SHELL_HELP.format(site=self.site_name()), end="")
            return 0
        if name == "exp":  # `exp ls` inside the shell works too
            argv = argv[1:]
        if item.pipe is None and item.redirect is None:
            return self.call(argv)
        buffer = io.StringIO()
        code = self.call(argv, buffer)
        text = buffer.getvalue()
        if item.redirect:
            op, target = item.redirect
            try:
                with open(os.path.expanduser(target), "a" if op == ">>" else "w", encoding="utf-8") as handle:
                    handle.write(text)
            except OSError as exc:
                self.error(f"{target}: {exc.strerror}")
                return 1
            if item.pipe is None:
                return code
            text = ""
        assert item.pipe is not None
        return self.os_shell(item.pipe, text)

    def call(self, argv: List[str], stream: Optional[IO[str]] = None) -> int:
        out = self.ctx.out
        saved_stream, saved_pager = out.stream, out.use_pager
        if stream is not None:
            out.stream = stream
            out.use_pager = False
        try:
            if stream is not None:
                saved_stdout = sys.stdout
                sys.stdout = stream  # print() of commands goes into the pipe too
                try:
                    return run_command(self.ctx, argv)
                finally:
                    sys.stdout = saved_stdout
            return run_command(self.ctx, argv)
        finally:
            out.stream, out.use_pager = saved_stream, saved_pager

    def os_shell(self, command: str, text: Optional[str]) -> int:
        env = dict(os.environ)
        env.update(self.exported)
        try:
            proc = subprocess.run(command, shell=True, input=text, text=True, env=env)
        except OSError as exc:
            self.error(str(exc))
            return 127
        except KeyboardInterrupt:
            return 130
        return proc.returncode

    def is_path_position(self, words: List[Word], index: int) -> bool:
        """Whether word ``index`` is a content path of its command (globs expand only there)."""
        cmd = find_command(words[0].text)
        if cmd is None:
            return False
        texts = [w.text for w in words]
        position = 0
        skip = False
        for i in range(1, index + 1):
            word = texts[i]
            if skip:
                skip = False
                if i == index:
                    return False
                continue
            if word.startswith("-") and len(word) > 1:
                opt = next((o for o in cmd.opts if word.split("=")[0] in o.flags), None)
                skip = bool(opt and opt.takes_value and "=" not in word)
                if i == index:
                    return False
                continue
            if cmd.sub and position == 0 and cmd.find(word):
                sub = cmd.find(word)
                assert sub is not None
                cmd = sub
                continue
            if i == index:
                arg = next((a for n, a in enumerate(cmd.args) if n == position or a.nargs in ("*", "+")), None)
                return arg is not None and arg.complete in ("path", "container")
            position += 1
        return False

    def glob(self, pattern: str) -> List[str]:
        from exponentialcms_cli.globbing import expand

        return [written for written, _item in expand(self.ctx.nav, pattern)]

    # -- builtins -----------------------------------------------------------------------------------------------

    def builtin(self, name: str, args: List[str]) -> int:
        if name in ("exit", "quit"):
            raise SystemExit(int(args[0]) if args and args[0].isdigit() else self.status)
        if name == "history":
            if args[:1] == ["-c"]:
                self.history = []
                try:
                    open(self.history_file, "w").close()
                except OSError:
                    pass
                return 0
            count = int(args[0]) if args and args[0].isdigit() else len(self.history)
            start = max(0, len(self.history) - count)
            for n, line in enumerate(self.history[start:], start + 1):
                print(f"{n:5}  {line}")
            return 0
        if name in ("set", "export"):
            if not args:
                for key, value in sorted(self.ctx.variables.items()):
                    print(f"{key}={shlex.quote(value)}")
                return 0
            for arg in args:
                key, sep, value = arg.partition("=")
                if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                    self.error(f"{name}: cannot read {arg!r} (NAME=value)")
                    return 2
                self.ctx.variables[key] = value
                if name == "export":
                    self.exported[key] = value
            return 0
        if name == "unset":
            for key in args:
                self.ctx.variables.pop(key, None)
                self.exported.pop(key, None)
            return 0
        if name == "echo":
            print(" ".join(args))
            return 0
        if name == "source":
            if not args:
                self.error("source: a file is needed")
                return 2
            try:
                with open(os.path.expanduser(args[0]), encoding="utf-8") as handle:
                    lines = handle.read().splitlines()
            except OSError as exc:
                self.error(f"source: {exc.strerror}")
                return 1
            for line in lines:
                self.run_line(line, record=False)
            return self.status
        if name == "prompt":
            if args:
                self.ctx.config.prompt = " ".join(args)
                self.ctx.config.save()
            else:
                print(self.ctx.config.prompt)
            return 0
        if name == "clear":
            print("\x1b[2J\x1b[H", end="")
            return 0
        return 0

    # -- the prompt ---------------------------------------------------------------------------------------------

    def site_name(self) -> str:
        try:
            return self.ctx.profile.name
        except CLIError:
            return "(no site)"

    def user(self) -> str:
        if self._user is None:
            try:
                user = self.ctx.site.current_user()
                self._user = "anonymous" if user.get("anonymous") else str(user.get("login") or user.get("name") or "?")
            except CLIError:
                self._user = "?"
        return self._user

    def prompt_parts(self) -> List[Tuple[str, str]]:
        """(style class, text) pieces of the prompt from its format."""
        fmt = self.ctx.config.prompt
        try:
            path = self.ctx.nav.cwd_path() if self.site_name() != "(no site)" else "-"
        except CLIError:
            path = "-"
        tilde = path
        marks = self.ctx.config.bookmarks.get(self.site_name(), {})
        for name, target in sorted(marks.items(), key=lambda kv: -len(kv[1])):
            if target != "/" and (path == target or path.startswith(target.rstrip("/") + "/")):
                tilde = f"~{name}" + path[len(target.rstrip("/")) :]
                break
        values = {
            "s": ("class:site", self.site_name()),
            "p": ("class:path", path),
            "~": ("class:path", tilde),
            "u": ("class:user", "%u"),
            "?": ("class:status", str(self.status)),
            "#": ("class:sign", "#" if os.environ.get("EXP_PROMPT_ROOT") else ">"),
            "h": (
                "class:site",
                re.sub(r"^https?://", "", self.ctx.profile.url) if self.site_name() != "(no site)" else "",
            ),
            "%": ("", "%"),
        }
        parts: List[Tuple[str, str]] = []
        i = 0
        while i < len(fmt):
            if fmt[i] == "%" and i + 1 < len(fmt) and fmt[i + 1] in values:
                style, text = values[fmt[i + 1]]
                if fmt[i + 1] == "u":
                    text = self.user()
                if fmt[i + 1] == "?" and self.status == 0:
                    i += 2
                    continue
                parts.append((style, text))
                i += 2
            else:
                parts.append(("", fmt[i]))
                i += 1
        return parts

    def prompt_text(self) -> str:
        return "".join(text for _style, text in self.prompt_parts())

    def error(self, message: str) -> None:
        print(f"exp: {message}", file=sys.stderr)


# -- prompt_toolkit pieces --------------------------------------------------------------------------------------


def fuzzy_score(pattern: str, text: str) -> Optional[int]:
    """Lower is better; None when the letters of pattern do not appear in order in text."""
    if not pattern:
        return 0
    low, pat = text.lower(), pattern.lower()
    if low.startswith(pat):
        return 0
    if pat in low:
        return 10 + low.index(pat)
    pos = -1
    gaps = 0
    for ch in pat:
        nxt = low.find(ch, pos + 1)
        if nxt < 0:
            return None
        gaps += nxt - pos - 1
        pos = nxt
    return 100 + gaps


def candidates_for(shell: Shell, text: str) -> Tuple[List[Candidate], str]:
    """Candidates for the end of ``text`` (the line up to the cursor) and the word being completed."""
    segment = text
    for sep in (";", "&&", "||"):
        segment = segment.rsplit(sep, 1)[-1]
    if "|" in segment:
        return [], ""
    words, current = split_line(segment.lstrip())
    if words and words[0] == "exp":
        words = words[1:] or [""]
    # fuzzy: ask the engine for everything at this level, then filter here
    base = current[: current.rfind("/") + 1] if "/" in current else ("-" if current.startswith("-") else "")
    if current.startswith("--"):
        base = "--"
    if current.startswith("~") and "/" not in current:
        base = "~"
    words[-1] = base
    cands = complete_words(shell.ctx, words, len(words) - 1, BUILTINS)
    rest = current[len(base) :]
    scored = []
    for c in cands:
        name = c.value[len(base) :] if c.value.startswith(base) else c.value
        score = fuzzy_score(rest, name)
        if score is not None:
            scored.append((score, name.lower(), c))
    scored.sort(key=lambda t: (t[0], t[1]))
    return [c for _s, _n, c in scored], current


def make_session(shell: Shell) -> object:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
    from prompt_toolkit.completion import Completer, Completion, ThreadedCompleter
    from prompt_toolkit.document import Document
    from prompt_toolkit.formatted_text import FormattedText
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.lexers import Lexer
    from prompt_toolkit.shortcuts import CompleteStyle
    from prompt_toolkit.styles import Style

    class ExpCompleter(Completer):
        def get_completions(self, document: Document, complete_event: object) -> Iterable[Completion]:
            cands, current = candidates_for(shell, document.text_before_cursor)
            for c in cands:
                if c.value == ":files":
                    continue
                display = c.bare if c.bare is not None else c.value
                yield Completion(c.value + ("" if c.nospace else " "), start_position=-len(current),
                                 display=display, display_meta=c.description)  # fmt: skip

    class ExpLexer(Lexer):
        def lex_document(self, document: Document) -> Callable[[int], FormattedText]:
            lines = document.lines

            def get_line(n: int) -> FormattedText:
                return FormattedText(highlight(shell, lines[n]))

            return get_line

    style = Style.from_dict({
        "site": "ansigreen bold", "path": "ansiblue bold", "user": "ansicyan", "status": "ansired bold",
        "sign": "", "cmd": "ansigreen", "builtin": "ansigreen italic", "alias": "ansigreen underline",
        "unknown": "ansired", "option": "ansicyan", "string": "ansiyellow", "op": "ansimagenta bold",
        "var": "ansimagenta", "pathword": "underline", "shellpart": "ansibrightblack",
        "pl.site": "bg:ansigreen fg:ansiblack bold", "pl.site-sep": "fg:ansigreen bg:ansiblue",
        "pl.path": "bg:ansiblue fg:ansiwhite bold", "pl.path-sep": "fg:ansiblue",
        "auto-suggestion": "fg:ansibrightblack",
    })  # fmt: skip

    def prompt_message() -> FormattedText:
        if shell.ctx.config.powerline:
            parts = shell.prompt_parts()
            site = shell.site_name()
            path = next((t for s, t in parts if s == "class:path"), "")
            return FormattedText([
                ("class:pl.site", f" {site} "), ("class:pl.site-sep", "\ue0b0"),
                ("class:pl.path", f" {path} "), ("class:pl.path-sep", "\ue0b0"), ("", " "),
            ])  # fmt: skip
        return FormattedText(shell.prompt_parts())

    keys = KeyBindings()

    @keys.add("c-space")
    def _(event: object) -> None:
        buf = event.current_buffer  # type: ignore[attr-defined]
        buf.start_completion(select_first=False)

    os.makedirs(os.path.dirname(shell.history_file), exist_ok=True)
    return PromptSession(
        message=prompt_message,
        history=FileHistory(shell.history_file),
        auto_suggest=AutoSuggestFromHistory(),
        completer=ThreadedCompleter(ExpCompleter()),
        complete_while_typing=False,
        complete_style=CompleteStyle.MULTI_COLUMN,
        lexer=ExpLexer(),
        style=style,
        key_bindings=keys,
        enable_history_search=False,
        reserve_space_for_menu=8,
    )


def highlight(shell: Shell, line: str) -> List[Tuple[str, str]]:
    """Styled pieces of a line: the command green (red when unknown), options, strings, operators, variables."""
    out: List[Tuple[str, str]] = []
    expect_command = True
    in_shell_part = False
    for m in re.finditer(
        r"""(\s+)|(&&|\|\||;|\||>>|>)|('(?:[^']*)'?|"(?:\\.|[^"\\])*"?)|(\$\{?[A-Za-z_?][A-Za-z0-9_]*\}?)|([^\s;|&>'"$]+|.)""",
        line,
    ):
        space, op, string, var, word = m.groups()
        if in_shell_part:
            out.append(("class:shellpart", m.group(0)))
            continue
        if space:
            out.append(("", space))
        elif op:
            out.append(("class:op", op))
            if op == "|":
                in_shell_part = True
            expect_command = op in (";", "&&", "||")
        elif string:
            out.append(("class:string", string))
            expect_command = False
        elif var:
            out.append(("class:var", var))
            expect_command = False
        elif word:
            if expect_command:
                if word == "!" or word.startswith("!"):
                    style = "class:builtin"
                elif find_command(word) or word == "exp":
                    style = "class:cmd"
                elif word in BUILTINS:
                    style = "class:builtin"
                elif word in shell.ctx.config.aliases:
                    style = "class:alias"
                else:
                    style = "class:unknown"
                expect_command = word == "exp"
            elif word.startswith("-"):
                style = "class:option"
            elif word.startswith(("/", "~", "@", "./", "../")):
                style = "class:pathword"
            else:
                style = ""
            out.append((style, word))
    return out


# -- the loop ---------------------------------------------------------------------------------------------------


def run_shell(ctx: Ctx, command: Optional[str] = None, script: Optional[str] = None) -> int:
    shell = Shell(ctx)
    if command is not None:
        try:
            return shell.run_line(command, record=False)
        except SystemExit as exc:
            return int(exc.code or 0) if isinstance(exc.code, int) else 0
    if script is not None or not sys.stdin.isatty():
        return run_script(shell, script)
    session = make_session(shell)
    print(f"exp {__version__} shell on {shell.site_name()}. Tab completes; `help shell` explains; Ctrl-D leaves.")
    while True:
        try:
            line = session.prompt()  # type: ignore[attr-defined]
        except KeyboardInterrupt:
            continue
        except EOFError:
            print()
            return shell.status
        try:
            shell.run_line(line)
        except SystemExit as exc:
            return int(exc.code or 0) if isinstance(exc.code, int) else 0
        except KeyboardInterrupt:
            print()
            shell.status = 130


def run_script(shell: Shell, script: Optional[str]) -> int:
    """Lines from a file or standard input; each is echoed after the prompt, as in a transcript."""
    if script in (None, "-"):
        lines = sys.stdin.read().splitlines()
    else:
        assert script is not None
        with open(script, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    for line in lines:
        if not line.strip():
            continue
        print(shell.prompt_text() + line, flush=True)
        try:
            shell.run_line(line)
        except SystemExit as exc:
            return int(exc.code or 0) if isinstance(exc.code, int) else 0
        sys.stdout.flush()
        sys.stderr.flush()
    return shell.status
