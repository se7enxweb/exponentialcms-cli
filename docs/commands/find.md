# exp find

search the tree below a location by class, name, date and field values

```text
exp find [options] [PATH]
```

| Argument | |
|---|---|
| `PATH` | where to start (default: the current location) |

| Option | |
|---|---|
| `-c`, `--class` `CLASS` | of this class (repeat for more) |
| `--name` `GLOB` | the slug matches this glob (repeat: any) |
| `--title` `GLOB` | the title matches this glob, case ignored |
| `--field` `TEST` | a field test: name=value, name!=value, name~regex, name? (repeat: all) |
| `--published-after` `WHEN` | published at or after (2026-01-31, 7d, 12h) |
| `--published-before` `WHEN` | published before |
| `--modified-after`, `--newer` `WHEN` | modified at or after |
| `--modified-before` `WHEN` | modified before |
| `--maxdepth` `N` | at most this deep (default 10) |
| `--mindepth` `N` | at least this deep (default 1) |
| `--limit` `N` | stop after this many |
| `-a`, `--all` | also hidden locations |
| `-l`, `--long` | long format |
| `-0`, `--print0` | end each path with NUL (for xargs -0) |
| `--json` | write JSON (the site's own shape; jq-friendly) |
| `--ndjson` | write one JSON object per line |

Examples:

```sh
exp find /recipes -c ng_recipe --newer 30d    # recipes changed in the last 30 days
exp find / --name '*smoothie*'
exp find /blog --field 'author~^Jane' -l
exp find / -c image --ndjson | jq -r .url
```
