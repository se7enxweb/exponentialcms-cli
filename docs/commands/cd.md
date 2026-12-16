# exp cd

change the current location (kept per profile)

```text
exp cd [options] [PATH]
```

| Argument | |
|---|---|
| `PATH` | where to go: a path, @id, ~, ~name, - (default: ~, the root) |

| Option | |
|---|---|
| `-v`, `--verbose` | print the new location |

Examples:

```sh
exp cd /recipes
exp cd ..    # up one level
exp cd -    # back to the previous location
exp cd @170    # the location with id 170
```
