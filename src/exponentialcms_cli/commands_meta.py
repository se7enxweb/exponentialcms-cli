"""Sites, sign-in, settings and the shells: site, auth, info, version, capabilities, alias, completion, init,
shell, help, man, and the hidden __complete the completion scripts call."""

from __future__ import annotations

import argparse
import getpass
import platform
import shlex
import sys
from typing import Optional

from exponentialcms_cli import __version__, secrets
from exponentialcms_cli.config import Profile
from exponentialcms_cli.context import Ctx
from exponentialcms_cli.errors import AUTH, USAGE, CLIError, CredentialRefused, NotFound
from exponentialcms_cli.output import table
from exponentialcms_cli.spec import GROUPS, Arg, Command, Opt, find_command, register, visible_commands

TOPICS = {
    "paths": """\
Paths name locations of the content tree:

  /recipes/power-up-smoothie   by URL alias from the root of the siteaccess (/ is that root)
  recipes, ./recipes, ..       relative to the current location (exp cd)
  @170, @170/child             the location with id 170 (and on from there)
  ~                            the root; ~name a named location (exp hash -d name=/path)
  -                            the previous location (cd -)
  https://site/recipes         an address of the site, read as its URL alias

A segment is the last part of an item's URL alias (its slug); an item without one is @<id>.
""",
    "globs": """\
Globs work on the content tree in every command that takes paths:

  *  ?  [abc]     inside one segment, matched against the slug (and slug.ext for files and images)
  **              any number of levels (at most 8; at most 5000 matches)
  {a,b} {1..3}    brace expansion (in `exp shell`)

  exp ls '/media/**/*.jpg'        quote globs in your own shell, so it does not expand them itself
  exp cat /recipes/*smoothie*
""",
    "exit-codes": """\
0 success, 1 failure (grep: nothing found), 2 usage, 3 not found, 4 not signed in or not allowed,
5 network or server error, 6 not supported by the site's contract, 7 conflict, 130 interrupted.
""",
    "capabilities": """\
Reading uses the content REST API (/api/content/v1), which every site with the API has.
Writing (create, edit, publish, discard, upload, mv, rm, hide, reveal) uses the GraphQL mutations of the same
contract (/api/graphql): the site must have GraphQL on and allow mutations, and the credential must be allowed to
write (an API key with the scope graphql:write). `exp capabilities` shows what a site offers.
When the kernel adds write operations to the REST contract (G1), `exp capabilities` lists them. A command that no
contract offers (cp) says so and exits 6; nothing is emulated.
""",
    "environment": """\
EXP_PROFILE       the profile to use          EXP_URL, EXP_SITEACCESS   a site without a profile
EXP_TOKEN         a credential for one run (also EXPONENTIAL_API_KEY); never stored
EXP_NO_KEYRING    keep credentials in the 0600 file, not the OS keyring
EXP_CONFIG_DIR, EXP_STATE_DIR, EXP_CACHE_DIR   instead of the XDG directories
EXP_PAGER, PAGER  the pager (less -FRX by default)     NO_COLOR, FORCE_COLOR   colors
EXP_TIMEOUT       seconds per request (30)    EXP_COMPLETION_TTL   seconds completion keeps names (120)
""",
}


# -- site -------------------------------------------------------------------------------------------------------


def cmd_site_add(ctx: Ctx, ns: argparse.Namespace) -> int:
    url = ns.url.rstrip("/")
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    profile = Profile(name=ns.name, url=url, siteaccess=ns.siteaccess, language=ns.site_language,
                      insecure=ns.insecure)  # fmt: skip
    if ns.name in ctx.config.profiles and not ns.force:
        raise CLIError(f"the profile {ns.name} exists", USAGE, "--force replaces it")
    ctx.config.add(profile)
    if ns.use:
        ctx.config.default = ns.name
    ctx.config.save()
    ctx.reset()
    if not ns.no_check:
        from exponentialcms_cli.api import Site

        version = Site(profile).version()
        ctx.out.line(f"{ns.name}: {url}  kernel {version.get('kernel')}, API {version.get('api')}, "
                     f"siteaccess {version.get('siteaccess')}")  # fmt: skip
    if ctx.config.default == ns.name:
        ctx.out.line(f"{ns.name} is the profile in use")
    return 0


def cmd_site_use(ctx: Ctx, ns: argparse.Namespace) -> int:
    if ns.name not in ctx.config.profiles:
        raise NotFound(f"no profile {ns.name!r}", "list them with `exp site list`")
    ctx.config.default = ns.name
    ctx.config.save()
    ctx.profile_name = None
    ctx.reset()
    return 0


def cmd_site_list(ctx: Ctx, ns: argparse.Namespace) -> int:
    profiles = ctx.config.profiles
    if ns.json:
        ctx.out.json({n: {**p.to_dict(), "default": n == ctx.config.default} for n, p in profiles.items()})
        return 0
    rows = []
    for name, p in sorted(profiles.items()):
        mark = "*" if name == ctx.config.default else " "
        cred = secrets.get(name)
        rows.append([mark, ctx.out.style(name, "bold") if mark == "*" else name, p.url, p.siteaccess or "",
                     (cred or {}).get("type", "anonymous")])  # fmt: skip
    ctx.out.write(table(rows))
    return 0


def cmd_site_remove(ctx: Ctx, ns: argparse.Namespace) -> int:
    if ns.name not in ctx.config.profiles:
        raise NotFound(f"no profile {ns.name!r}")
    del ctx.config.profiles[ns.name]
    ctx.config.bookmarks.pop(ns.name, None)
    if ctx.config.default == ns.name:
        ctx.config.default = next(iter(sorted(ctx.config.profiles)), None)
    ctx.config.save()
    secrets.delete(ns.name)
    ctx.reset()
    return 0


register(
    Command(
        "site",
        "site profiles: add, use, list, remove",
        "site",
        sub=[
            Command(
                "add",
                "add a site profile (and check that the site answers)",
                "site",
                args=[Arg("name", "a name of your choice"), Arg("url", "the address of the site")],
                opts=[
                    Opt(("--siteaccess",), "the siteaccess to read (X-Siteaccess)", "NAME"),
                    Opt(("--site-language",), "the translation to read by default", "LANG", "language"),
                    Opt(("--insecure",), "do not check the TLS certificate (development only)"),
                    Opt(("--use",), "use it from now on"),
                    Opt(("--force",), "replace a profile of that name"),
                    Opt(("--no-check",), "do not contact the site"),
                ],
                examples=[("exp site add demo https://demo.exponential.earth --use", "")],
                func=cmd_site_add,
            ),
            Command(
                "use",
                "use this profile from now on",
                "site",
                args=[Arg("name", "the profile", "profile")],
                func=cmd_site_use,
            ),  # fmt: skip
            Command(
                "list",
                "list the profiles (* the one in use)",
                "site",
                aliases=["ls"],
                opts=[Opt(("--json",), "as JSON")],
                func=cmd_site_list,
            ),  # fmt: skip
            Command(
                "remove",
                "remove a profile and its credential",
                "site",
                aliases=["rm"],
                args=[Arg("name", "the profile", "profile")],
                func=cmd_site_remove,
            ),  # fmt: skip
        ],
    )
)


# -- auth -------------------------------------------------------------------------------------------------------


def cmd_auth_login(ctx: Ctx, ns: argparse.Namespace) -> int:
    profile = ctx.profile
    if ns.device:
        raise CLIError("the device flow is not offered by the site's contract yet (kernel G2)", 6,
                       "use --oauth (a browser on this machine) or --api-key")  # fmt: skip
    if ns.oauth:
        from exponentialcms_cli.auth import oauth_loopback

        client_id = ns.client_id or profile.client_id or ""
        cred = oauth_loopback(profile.url, client_id, ns.port or 0, not ns.no_browser, profile.insecure)
        if ns.client_id and profile.name in ctx.config.profiles:
            ctx.config.profiles[profile.name].client_id = ns.client_id
            ctx.config.profiles[profile.name].auth = "oauth"
            ctx.config.save()
    else:
        key = ns.api_key
        if key in (None, "-"):
            if key == "-" or not sys.stdin.isatty():
                key = sys.stdin.readline().strip()
            else:
                key = getpass.getpass("API key (expk_...): ").strip()
        if not key:
            raise CLIError("no key given", USAGE)
        cred = {"type": "apikey", "token": key}
        if profile.name in ctx.config.profiles:
            ctx.config.profiles[profile.name].auth = "apikey"
            ctx.config.save()
    where = secrets.put(profile.name, cred)
    ctx.reset()
    try:
        user = ctx.site.current_user()
    except CredentialRefused:
        secrets.delete(profile.name)
        raise CLIError("the site refused the credential; it was not kept", AUTH) from None
    if user.get("anonymous") and not user.get("unknown"):
        secrets.delete(profile.name)
        raise CLIError("the site does not accept the credential (still anonymous); it was not kept", AUTH)
    who = user.get("login") or user.get("name") or "(the site does not say who)"
    ctx.out.line(f"signed in to {profile.name} as {who}; credential kept in {where}")
    return 0


def cmd_auth_logout(ctx: Ctx, ns: argparse.Namespace) -> int:
    removed = secrets.delete(ctx.profile.name)
    ctx.out.line("signed out" if removed else "was not signed in")
    return 0


def cmd_auth_status(ctx: Ctx, ns: argparse.Namespace) -> int:
    cred = secrets.get(ctx.profile.name)
    user = ctx.site.current_user()
    data = {
        "profile": ctx.profile.name,
        "credential": (cred or {}).get("type", "none"),
        "source": (cred or {}).get("source", secrets.where() if cred else None),
        "user": user,
    }
    if ns.json:
        ctx.out.json(data)
        return 0
    ctx.out.line(f"profile     {data['profile']}")
    ctx.out.line(f"credential  {data['credential']}" + (f" ({data['source']})" if data["source"] else ""))
    if user.get("unknown"):
        ctx.out.line("user        (the site does not answer currentUser to this credential)")
    else:
        ctx.out.line(
            f"user        {user.get('login') or user.get('name')}"
            f" ({'anonymous' if user.get('anonymous') else 'signed in by ' + str(user.get('signedInBy'))})"
        )
    return 0 if not user.get("anonymous") else AUTH


register(
    Command(
        "auth",
        "sign in and out: API key now, OAuth with PKCE in the browser",
        "site",
        sub=[
            Command(
                "login",
                "sign in (default: ask for a personal API key)",
                "site",
                opts=[
                    Opt(("--api-key",), "the key; - reads it from standard input (default: ask)", "KEY"),
                    Opt(("--oauth",), "OAuth 2 in the browser, authorization code with PKCE, loopback redirect"),
                    Opt(("--client-id",), "the OAuth application's client id (kept in the profile)", "ID"),
                    Opt(("--port",), "the loopback port (default: any free one)", "PORT", type=int),
                    Opt(("--no-browser",), "print the address instead of opening the browser"),
                    Opt(("--device",), "the device flow (not offered yet: kernel G2)"),
                ],
                examples=[
                    ("exp auth login", "asks for the key, keeps it in the keyring"),
                    ('printf %s "$KEY" | exp auth login --api-key -', "from a secret store in a script"),
                    ("exp auth login --oauth --client-id exp-cli --port 8765", ""),
                ],
                func=cmd_auth_login,
            ),
            Command("logout", "forget the credential of the profile", "site", func=cmd_auth_logout),
            Command(
                "status",
                "who the profile signs in as (exit 4 when anonymous)",
                "site",
                opts=[Opt(("--json",), "as JSON")],
                func=cmd_auth_status,
            ),  # fmt: skip
        ],
    )
)


# -- info, version, capabilities --------------------------------------------------------------------------------


def cmd_info(ctx: Ctx, ns: argparse.Namespace) -> int:
    version = ctx.site.version()
    user = ctx.site.current_user()
    data = {"profile": ctx.profile.name, "url": ctx.profile.url, "site": version, "user": user,
            "location": ctx.nav.cwd_path()}  # fmt: skip
    if ns.json:
        ctx.out.json(data)
        return 0
    out = ctx.out
    gql = version.get("graphql") or {}
    rows = [
        ["profile", ctx.profile.name],
        ["site", ctx.profile.url + (f" ({ctx.profile.siteaccess})" if ctx.profile.siteaccess else "")],
        ["kernel", str(version.get("kernel"))],
        ["siteaccess", str(version.get("siteaccess"))],
        ["REST API", f"v{version.get('api')}, schema {version.get('schemaHash')}"],
        ["GraphQL", f"schema {gql.get('schemaHash')}" if gql.get("enabled") else "off"],
        ["classes", str(version.get("classes"))],
        ["user", "anonymous" if user.get("anonymous") else str(user.get("login") or user.get("name") or "?")],
        ["location", ctx.nav.cwd_path()],
    ]
    out.write(table([[out.style(k, "dim"), v] for k, v in rows]))
    return 0


def cmd_version(ctx: Ctx, ns: argparse.Namespace) -> int:
    from importlib.metadata import PackageNotFoundError, version

    try:
        client = version("exponentialcms-client")
    except PackageNotFoundError:
        client = "?"
    data = {"exp": __version__, "exponentialcms-client": client, "python": platform.python_version()}
    if not ns.local:
        try:
            v = ctx.site.version()
            data["kernel"] = str(v.get("kernel"))
            data["schemaHash"] = str(v.get("schemaHash"))
        except CLIError as exc:
            data["site"] = f"({exc.message})"
    if ns.json:
        ctx.out.json(data)
    else:
        ctx.out.line("  ".join(f"{k} {v}" for k, v in data.items()))
    return 0


def cmd_capabilities(ctx: Ctx, ns: argparse.Namespace) -> int:
    caps = ctx.site.capabilities()
    signed_in = ctx.site.signed_in
    from exponentialcms_cli.spec import COMMANDS

    writes = [c.name for c in COMMANDS if c.writes and c.name != "cp"]
    data = {
        "read": True,
        "graphql": caps.graphql,
        "signedIn": signed_in,
        "write": dict.fromkeys(writes, "graphql" if caps.graphql else None),
        "restWriteOperations": sorted(caps.rest_writes),
        "unsupported": {"cp": "no contract has a copy operation", "auth login --device": "kernel G2"},
    }
    if ns.json:
        ctx.out.json(data)
        return 0
    out = ctx.out
    out.line(f"read      {out.style('yes', 'green')} (content REST API)")
    out.line("write     " + (out.style("GraphQL mutations", "green") if caps.graphql else out.style("no", "red"))
             + ("" if signed_in else out.style("  (sign in first: exp auth login)", "yellow")))  # fmt: skip
    out.line(f"commands  {', '.join(writes)}")
    out.line("REST writes (G1) " + (", ".join(sorted(caps.rest_writes)) or "none in this site's contract yet"))
    out.line("unsupported  cp (no copy operation in any contract), auth login --device (kernel G2)")
    return 0


register(Command("info", "the site, the signed-in user and the current location", "site",
                 opts=[Opt(("--json",), "as JSON")], func=cmd_info))  # fmt: skip
register(Command("version", "the versions of exp, the client, Python and the site's kernel", "site",
                 opts=[Opt(("--json",), "as JSON"), Opt(("--local",), "do not ask the site")],
                 func=cmd_version))  # fmt: skip
register(Command("capabilities", "what the site's contract lets this CLI do (read, which writes)", "site",
                 opts=[Opt(("--json",), "as JSON")], func=cmd_capabilities))  # fmt: skip


# -- alias ------------------------------------------------------------------------------------------------------


def cmd_alias(ctx: Ctx, ns: argparse.Namespace) -> int:
    aliases = ctx.config.aliases
    if not ns.definitions:
        for name, value in sorted(aliases.items()):
            ctx.out.line(f"{name}={shlex.quote(value)}")
        return 0
    changed = False
    for definition in ns.definitions:
        name, sep, value = definition.partition("=")
        if not sep:
            if name not in aliases:
                raise NotFound(f"no alias {name}")
            ctx.out.line(f"{name}={shlex.quote(aliases[name])}")
            continue
        if find_command(name):
            raise CLIError(f"{name} is a command; an alias cannot replace it", USAGE)
        aliases[name] = value
        changed = True
    if changed:
        ctx.config.save()
    return 0


def cmd_unalias(ctx: Ctx, ns: argparse.Namespace) -> int:
    for name in ns.names:
        if ctx.config.aliases.pop(name, None) is None:
            raise NotFound(f"no alias {name}")
    ctx.config.save()
    return 0


register(Command("alias", "define or list aliases (in exp and in exp shell)", "shell",
                 args=[Arg("definitions", "name='command words' (none: list)", "alias", "*")],
                 examples=[("exp alias ll='ls -l'", ""), ("exp alias recent='find / --newer 7d -l'", "")],
                 func=cmd_alias))  # fmt: skip
register(Command("unalias", "remove aliases", "shell", args=[Arg("names", "the aliases", "alias", "+")],
                 func=cmd_unalias))  # fmt: skip


# -- shells -----------------------------------------------------------------------------------------------------


def _lf(ctx: Ctx) -> None:
    """Shell scripts keep LF line ends on Windows too (Git Bash, MSYS2, WSL read them)."""
    reconfigure = getattr(ctx.out.stream, "reconfigure", None)
    if reconfigure is not None:
        try:
            reconfigure(newline="\n")
        except (ValueError, OSError):
            pass


def cmd_completion(ctx: Ctx, ns: argparse.Namespace) -> int:
    from exponentialcms_cli.shellscripts import completion_script

    _lf(ctx)
    ctx.out.write(completion_script(ns.shell))
    return 0


def cmd_init(ctx: Ctx, ns: argparse.Namespace) -> int:
    from exponentialcms_cli.shellscripts import init_script

    _lf(ctx)
    ctx.out.write(init_script(ns.shell, completion=not ns.no_completion, keys=ns.keys))
    return 0


def cmd_complete(ctx: Ctx, ns: argparse.Namespace) -> int:
    import os

    from exponentialcms_cli.complete import bash_strip, complete_words, format_candidates, split_line

    strip = ""
    if ns.line is not None:
        words, current = split_line(ns.line)
        words = words[1:] if len(words) > 1 else [""]
        cword = len(words) - 1
        strip = bash_strip(current, os.environ.get("COMP_WORDBREAKS", "\"'><=;|&(:"))
    else:
        words = list(ns.words)
        cword = ns.cword if ns.cword is not None else len(words) - 1
    if not words:
        words, cword = [""], 0
    candidates = complete_words(ctx, words, cword)
    ctx.out.write(format_candidates(candidates, ns.shell, strip))
    return 0


def cmd_shell(ctx: Ctx, ns: argparse.Namespace) -> int:
    from exponentialcms_cli.repl.shell import run_shell

    return run_shell(ctx, command=ns.command, script=ns.script)


register(
    Command(
        "completion",
        "print the completion script of a shell",
        "shell",
        args=[
            Arg(
                "shell",
                "bash (3.2 and later), zsh, fish; sh has no completion (see exp init sh)",
                "choice",
                choices=("bash", "zsh", "fish"),
            )
        ],  # fmt: skip
        examples=[
            ("exp completion bash > ~/.local/share/bash-completion/completions/exp", ""),
            ('exp completion zsh > "${fpath[1]}/_exp"', ""),
            ("exp completion fish > ~/.config/fish/completions/exp.fish", ""),
        ],
        func=cmd_completion,
    )
)
register(
    Command(
        "init",
        "print shell helpers for eval: expcd, a prompt segment, completion, optional keys",
        "shell",
        args=[
            Arg(
                "shell",
                "bash, zsh, fish or sh (POSIX: dash, ksh, busybox)",
                "choice",
                choices=("bash", "zsh", "fish", "sh"),
            )
        ],  # fmt: skip
        opts=[
            Opt(("--no-completion",), "leave completion out"),
            Opt(("--keys",), "bind Alt-E (insert a content path chosen in a list) where the shell can"),
        ],
        examples=[
            ('eval "$(exp init zsh)"', "in ~/.zshrc; then: expcd /recipes, RPROMPT='$(exp_prompt)'"),
            ('eval "$(exp init bash)"', "in ~/.bashrc"),
            ("exp init fish | source", "in ~/.config/fish/config.fish"),
            ('eval "$(exp init sh)"', "in ~/.profile or $ENV (no completion: POSIX sh has none)"),
        ],
        func=cmd_init,
    )
)
register(
    Command(
        "__complete",
        "the candidates for a command line (used by the completion scripts)",
        "shell",
        hidden=True,
        args=[Arg("words", "the words of the command line, without exp", None, "*")],
        opts=[
            Opt(("--shell",), "the output format", "SHELL", choices=("bash", "zsh", "fish", "plain"), default="plain"),
            Opt(("--cword",), "the index of the word being completed (default: the last)", "N", type=int),
            Opt(("--line",), "the command line up to the cursor, exp included (bash)", "LINE"),
        ],
        func=cmd_complete,
    )
)
register(
    Command(
        "shell",
        "the interactive shell: completion, history, globs, pipes, aliases, prompt",
        "shell",
        opts=[
            Opt(("-c", "--command"), "run this line and leave", "LINE"),
            Opt(("--script",), "run the lines of this file (- for standard input), echoing each", "FILE", "file"),
        ],
        examples=[("exp shell", ""), ("exp shell -c 'cd /recipes && ls -l | head'", "")],
        func=cmd_shell,
    )
)


# -- help, man --------------------------------------------------------------------------------------------------


def print_help(ctx: Ctx, name: Optional[str]) -> None:
    out = ctx.out
    if name and name in TOPICS:
        out.write(TOPICS[name])
        return
    if name:
        from exponentialcms_cli.cli import parser

        cmd = find_command(name.split()[0])
        if cmd is None:
            raise NotFound(f"no command or topic {name!r}", f"topics: {', '.join(TOPICS)}")
        try:
            parser().parse_args(name.split() + ["--help"])
        except SystemExit:
            pass
        return
    out.line(f"{out.style('exp', 'bold')} {__version__}: the content tree of an Exponential site as a shell\n")
    out.line("usage: exp [-P PROFILE] COMMAND [options] [args]\n")
    for group, title in GROUPS.items():
        cmds = [c for c in visible_commands() if c.group == group]
        if not cmds:
            continue
        out.line(out.style(title, "bold"))
        out.write(table([["  " + out.style(c.name, "cyan"), c.help] for c in cmds]))
        out.line()
    out.line(f"help on a command: exp help COMMAND; topics: {', '.join(TOPICS)}")


def cmd_help(ctx: Ctx, ns: argparse.Namespace) -> int:
    print_help(ctx, " ".join(ns.topic) if ns.topic else None)
    return 0


def cmd_man(ctx: Ctx, ns: argparse.Namespace) -> int:
    from exponentialcms_cli.manpage import manpage

    ctx.out.write(manpage())
    return 0


register(Command("help", "commands, a command's options and examples, topics", "shell",
                 args=[Arg("topic", "a command or a topic (paths, globs, exit-codes, capabilities, environment)",
                           "topic", "*")], func=cmd_help))  # fmt: skip
register(Command("man", "print the manual page (roff): exp man | man -l -", "shell", func=cmd_man))
