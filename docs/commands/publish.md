# exp publish

publish a draft version

```text
exp publish [options] PATH
```

| Argument | |
|---|---|
| `PATH` | the content |

| Option | |
|---|---|
| `--version` `N` | the draft's version number (as `create --draft`/`edit --draft` print it) |
| `--expected` `N` | refuse (exit 7) when another version than this one was published meanwhile |
| `--json` | write the mutation's answer as JSON |

Changes content: needs a sign-in allowed to write (an API key with `graphql:write`). See [capabilities](../capabilities.md).

Examples:

```sh
exp publish /about --version 7
exp publish /about --version 7 --expected 6
```
