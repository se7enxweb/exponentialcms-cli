# exp classes

the content classes of the site, or the fields of one (signed in, where the site says so)

```text
exp classes [options] [IDENTIFIER]
```

| Argument | |
|---|---|
| `IDENTIFIER` | a class to describe |

| Option | |
|---|---|
| `--json` | write JSON (the site's own shape; jq-friendly) |
| `--ndjson` | write one JSON object per line |

Examples:

```sh
exp classes
exp classes ng_recipe    # its fields and datatypes
```
