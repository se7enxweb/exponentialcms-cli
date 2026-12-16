# exp hash

named locations, as zsh's `hash -d`: ~name in any path

```text
exp hash [options] [ASSIGNMENTS...]
```

| Argument | |
|---|---|
| `ASSIGNMENTS` | name=path to set, name to show (none: list them) |

| Option | |
|---|---|
| `-d` | named locations (the only kind; accepted for zsh habits) |
| `-r`, `--remove` `NAME` | forget a name |

Examples:

```sh
exp hash -d rec=/recipes    # then: exp ls ~rec, exp cd ~rec/power-up-smoothie
exp hash -d    # list the names
```
