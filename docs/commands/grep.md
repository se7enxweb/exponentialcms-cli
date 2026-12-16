# exp grep

full-text search with the site's search engine (exit 1 when nothing is found)

```text
exp grep [options] TEXT [PATH]
```

| Argument | |
|---|---|
| `TEXT` | the words to search for |
| `PATH` | only below this location |

| Option | |
|---|---|
| `-c`, `--class` `CLASS` | only this class (repeat for more) |
| `-l`, `--files-with-matches` | only the paths |
| `--limit` `N` | at most this many (default 50) |
| `--json` | write JSON (the site's own shape; jq-friendly) |
| `--ndjson` | write one JSON object per line |

Examples:

```sh
exp grep smoothie
exp grep -l 'protein' /recipes | xargs -n1 exp cat -f title
```
