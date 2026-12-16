# exp discard

delete a draft version (the site must allow draft editing)

```text
exp discard [options] PATH
```

| Argument | |
|---|---|
| `PATH` | the content |

| Option | |
|---|---|
| `--version` `N` | the draft's version number |
| `--json` | write the mutation's answer as JSON |

Changes content: needs a sign-in allowed to write (an API key with `graphql:write`). See [capabilities](../capabilities.md).
