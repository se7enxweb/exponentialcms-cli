# Completion and helpers in bash, zsh, fish and sh

All completion asks `exp __complete`. The scripts pass it the line and show its answer, so every shell offers the
same candidates as `exp shell`: commands, options, values, live content names, classes, fields and profiles.

## zsh

```zsh
eval "$(exp init zsh)"                        # in ~/.zshrc, after compinit if you call it yourself
# or only completion, as a function on $fpath:
exp completion zsh > "${fpath[1]}/_exp"
# groups and descriptions:
zstyle ':completion:*' group-name ''
zstyle ':completion:*:descriptions' format '%B%d%b'
zstyle ':completion:*' menu select
```

`_exp` is a real compsys function. Candidates are grouped by tag (commands, aliases, options, content, classes,
fields, profiles, named), each with a description. Content paths complete segment by segment
(`compset -P '*/'`), and containers end in `/` without a space.

## bash

```bash
eval "$(exp init bash)"                       # in ~/.bashrc
# or only completion:
exp completion bash > ~/.local/share/bash-completion/completions/exp
```

One script serves bash 3.2 (the macOS default) and bash 4 and 5. It uses `complete -o nospace -F` and reads
`COMP_LINE`/`COMP_POINT`, so `--sort=na` and paths with `:` complete correctly. It uses no associative arrays,
no `mapfile` and no `compopt`; the engine adds the trailing space itself. bash shows no descriptions.

## fish

```fish
exp init fish | source                        # in ~/.config/fish/config.fish
exp completion fish > ~/.config/fish/completions/exp.fish
```

## POSIX sh (dash, ksh, busybox sh)

POSIX sh has no completion interface, so there is no completion there. `exp init sh` gives:

- `expcd PATH`: `exp cd`, after which `$EXP_PROMPT` is updated
- `exp_prompt`: prints `site:location`
- `PS1='$EXP_PROMPT \$ '` works in every POSIX shell. ksh, mksh, bash and busybox sh also take
  `PS1='$(exp_prompt) $ '`.

## Helpers in every shell

| Helper | |
|---|---|
| `expcd PATH` | cd within the content tree (the location every `exp` command starts from) |
| `exp_prompt` | `site:location` for `PS1`/`RPROMPT`/`fish_right_prompt`; reads a small file, so no Python starts per prompt |
| `--keys` | Alt-E inserts a content path picked with fzf (bash 4+, zsh, fish) |

The completion cache keeps the names of each location for 120 seconds (`EXP_COMPLETION_TTL`), so after the first
Tab the next ones do not ask the site again. Completion never prints errors into your line. Without a site, offline
or refused, it offers nothing.

## Tested

CI runs these scripts against a stand-in site in bash 3.2 (`bash:3.2`, and macOS's own `/bin/bash`), bash 5
(`bash:5`), zsh (through a pseudo terminal, capturing every candidate and description), fish, dash and busybox
sh. See `shell-tests/`.
