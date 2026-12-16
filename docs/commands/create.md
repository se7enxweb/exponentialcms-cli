# exp create

create content below a location

```text
exp create [options] PARENT CLASS_IDENTIFIER
```

| Argument | |
|---|---|
| `PARENT` | the location to create it below |
| `CLASS_IDENTIFIER` | its content class |

| Option | |
|---|---|
| `-f`, `--field` `FIELD` | identifier=value; identifier=@file reads a file, @- standard input (repeat) |
| `--html` `FIELD` | this rich text field's value is HTML (p, h1-h6, strong, em, a, ul, ol, table ...) |
| `--text` `FIELD` | this rich text field's value is plain text (a paragraph per block) |
| `--draft` | write a draft, do not publish it (publish later with `exp publish`) |
| `--json` | write the mutation's answer as JSON |
| `--remote-id` `ID` | a remote id of your own (makes retries safe) |

Changes content: needs a sign-in allowed to write (an API key with `graphql:write`). See [capabilities](../capabilities.md).

Examples:

```sh
exp create /blog ng_article -f title='Ten minutes a day' -f body=@post.html --html body
exp create . folder -f name=Archive --draft    # a draft; `exp publish` it later
```
