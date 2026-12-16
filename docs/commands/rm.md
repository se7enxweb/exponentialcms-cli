# exp rm

move content to the trash (asks first; --yes in scripts)

```text
exp rm [options] PATHS...
```

| Argument | |
|---|---|
| `PATHS` | the locations |

| Option | |
|---|---|
| `-y`, `--yes` | do not ask |
| `--every-location` | remove the object with all its locations, not this location only |
| `--no-trash` | delete for good instead of moving to the trash |
| `--json` | write the mutation's answer as JSON |

Changes content: needs a sign-in allowed to write (an API key with `graphql:write`). See [capabilities](../capabilities.md).
