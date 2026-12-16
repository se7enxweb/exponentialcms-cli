# exp edit

change fields of content: from -f, or in $EDITOR (a new version, published unless --draft)

```text
exp edit [options] PATH
```

| Argument | |
|---|---|
| `PATH` | the content |

| Option | |
|---|---|
| `-f`, `--field` `FIELD` | identifier=value; identifier=@file reads a file, @- standard input (repeat) |
| `--html` `FIELD` | this rich text field's value is HTML (p, h1-h6, strong, em, a, ul, ol, table ...) |
| `--text` `FIELD` | this rich text field's value is plain text (a paragraph per block) |
| `--draft` | write a draft, do not publish it (publish later with `exp publish`) |
| `--json` | write the mutation's answer as JSON |

Changes content: needs a sign-in allowed to write (an API key with `graphql:write`). See [capabilities](../capabilities.md).

Examples:

```sh
exp edit /about    # opens $EDITOR with the text fields; publishes what you change
exp edit /about -f title='About us' --draft    # a draft with a new title
```
