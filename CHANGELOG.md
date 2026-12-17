# Changelog

## 0.2.1

Updated: `resolve` (and every command that takes an address) sends the address as both `urlAlias` and `path`. 0.2.0 sent only `urlAlias`, which installations on a kernel before the 6.0.15 contract do not know: they answered "path is required", so `exp ls /recipes` failed against them (the demo site among them). The kernel takes `urlAlias` when both are sent, so new installations read the same address.

## 0.2.0

Updated: `exp` needs exponentialcms-client 0.0.2 or later, the Python client generated from the kernel's extended contract (schema 50720e4973cc).
Updated: `resolve` (and every command that takes an address) sends it as `urlAlias`, which `GET /resolve` takes now; `path` is deprecated. The mock server of the tests reads either.

## 0.1.0

Added: `exp`, the content tree of an Exponential site as a file system, on the exponentialcms-client package.
Added: Reading: ls, cd, pwd, cat, show, tree, find, grep, resolve, open, classes, export (JSON, NDJSON, CSV, Markdown), with `--json`/`--ndjson` everywhere, colors that follow NO_COLOR and pipes, a pager and fixed exit codes.
Added: Writing through the kernel's GraphQL mutations: create, edit (with $EDITOR), publish, discard, upload, mv, rm, hide, reveal. cp and the OAuth device flow are marked as not supported yet (exit 6).
Added: Profiles in the XDG directories, credentials in the OS keyring or a 0600 file, API keys and OAuth 2 with PKCE through a loopback redirect.
Added: `exp shell`, the interactive shell on prompt_toolkit: fuzzy completion of commands, options and live content, history with search and suggestions, highlighting, content globs with `**`, brace expansion, variables, aliases, history expansion, chains, pipes into the OS shell, the location stack, named locations and a configurable prompt.
Added: `exp completion bash|zsh|fish` (bash 3.2 and later, a zsh compsys function with groups and descriptions, fish) and `exp init bash|zsh|fish|sh` with expcd and a prompt segment.
Added: The manual page and a page per command generated from the command table, a single-file zipapp per platform, and a Homebrew formula with each release.
