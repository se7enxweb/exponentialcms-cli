# exp completion

print the completion script of a shell

```text
exp completion SHELL
```

| Argument | |
|---|---|
| `SHELL` | bash (3.2 and later), zsh, fish; sh has no completion (see exp init sh) |

Examples:

```sh
exp completion bash > ~/.local/share/bash-completion/completions/exp
exp completion zsh > "${fpath[1]}/_exp"
exp completion fish > ~/.config/fish/completions/exp.fish
```
