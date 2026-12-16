# exp ls

list the content below a location

```text
exp ls [options] [PATHS...]
```

| Argument | |
|---|---|
| `PATHS` | locations or globs (default: the current location) |

| Option | |
|---|---|
| `-l`, `--long` | long format: flags, class, id, modified, name, title |
| `-a`, `--all` | also hidden and invisible locations |
| `-R`, `--recursive` | list containers below too |
| `-d`, `--directory` | list the locations themselves, not what is below |
| `-1` | one name per line |
| `-t` | newest modified first |
| `-r`, `--reverse` | reverse the order |
| `--sort` `KEY` | sort by (site, name, published, modified, priority, class, id, path, section, depth) |
| `-c`, `--class` `CLASS` | only this class (repeat for more) |
| `--limit` `N` | at most this many per location |
| `--json` | write JSON (the site's own shape; jq-friendly) |
| `--ndjson` | write one JSON object per line |

Examples:

```sh
exp ls -l /recipes    # the recipes, long format
exp ls -t --limit 5 /blog    # the five newest posts
exp ls '/media/**/*.jpg'    # every JPEG image below /media (quote globs in your own shell)
exp ls --json /recipes | jq -r '.[].name'    # names through jq
```
