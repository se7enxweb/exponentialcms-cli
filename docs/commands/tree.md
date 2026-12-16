# exp tree

draw the tree below a location

```text
exp tree [options] [PATH]
```

| Argument | |
|---|---|
| `PATH` | where to start (default: the current location) |

| Option | |
|---|---|
| `-L`, `--level` `N` | how deep (default 2) |
| `-a`, `--all` | also hidden locations |
| `-n`, `--names` | show each title |
| `-i`, `--ids` | show each @id |
| `-c`, `--class` `CLASS` | only this class (containers are kept to reach it) |
| `--json` | the tree as nested JSON |

Examples:

```sh
exp tree -L 3 /recipes
exp tree --json -L 2 / | jq .
```
