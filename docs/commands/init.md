# exp init

print shell helpers for eval: expcd, a prompt segment, completion, optional keys

```text
exp init [options] SHELL
```

| Argument | |
|---|---|
| `SHELL` | bash, zsh, fish or sh (POSIX: dash, ksh, busybox) |

| Option | |
|---|---|
| `--no-completion` | leave completion out |
| `--keys` | bind Alt-E (insert a content path chosen in a list) where the shell can |

Examples:

```sh
eval "$(exp init zsh)"    # in ~/.zshrc; then: expcd /recipes, RPROMPT='$(exp_prompt)'
eval "$(exp init bash)"    # in ~/.bashrc
exp init fish | source    # in ~/.config/fish/config.fish
eval "$(exp init sh)"    # in ~/.profile or $ENV (no completion: POSIX sh has none)
```
