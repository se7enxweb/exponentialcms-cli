# exp resolve

turn a URL alias, an address or @id into a location, and back

```text
exp resolve [options] TARGETS...
```

| Argument | |
|---|---|
| `TARGETS` | URL alias path, https:// address of the site, @id, ~name |

| Option | |
|---|---|
| `--json` | write JSON (the site's own shape; jq-friendly) |
| `--ndjson` | write one JSON object per line |

Examples:

```sh
exp resolve /recipes/power-up-smoothie    # @170 /recipes/power-up-smoothie https://... ng_recipe ...
exp resolve @170 --json | jq -r .url
exp resolve https://demo.exponential.earth/recipes
```
