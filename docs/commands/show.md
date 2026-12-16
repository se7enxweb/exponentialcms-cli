# exp show

like cat, with the metadata first: class, ids, path, address, dates, languages

```text
exp show [options] [PATHS...]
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
