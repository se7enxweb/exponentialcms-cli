# exp cat

print the fields of content, rich text rendered for the terminal

```text
exp cat [options] [PATHS...]
```

| Argument | |
|---|---|
| `PATHS` | locations or globs (default: the current location) |

| Option | |
|---|---|
| `-f`, `--field` `FIELD` | only this field (repeat for more); with --raw and one field: the bare value |
| `--raw` | values as the site sends them: rich text as HTML, the rest as JSON |
| `--json` | write JSON (the site's own shape; jq-friendly) |
| `--ndjson` | write one JSON object per line |

Examples:

```sh
exp cat /recipes/power-up-smoothie
exp cat -f title -f body /about    # two fields
exp cat --raw -f body /about > body.html    # the HTML of one field
```
