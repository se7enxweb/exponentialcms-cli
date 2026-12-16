# exp export

write content as JSON, NDJSON, CSV or Markdown

```text
exp export [options] [PATH]
```

| Argument | |
|---|---|
| `PATH` | the location (default: the current one) |

| Option | |
|---|---|
| `-F`, `--format` `FORMAT` | json (default), ndjson, csv, md (json, ndjson, csv, md) |
| `-R`, `--recursive` | the location and everything below it |
| `--below` | only what is directly below the location |
| `--maxdepth` `N` | with -R: at most this deep (default 10) |
| `-c`, `--class` `CLASS` | only this class (repeat for more) |
| `--fields` `LIST` | csv/md: these fields, comma separated (default: all) |
| `-o`, `--output` `FILE` | write to this file instead of standard output |

Examples:

```sh
exp export -R -c ng_recipe -F csv -o recipes.csv /recipes
exp export -F md /about > about.md
exp export -R -F ndjson / | jq -c '{id, name}'
```
