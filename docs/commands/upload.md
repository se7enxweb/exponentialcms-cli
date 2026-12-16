# exp upload

upload an image (or another file class) below a location

```text
exp upload [options] FILE [PARENT]
```

| Argument | |
|---|---|
| `FILE` | the file (with --from-url: an address on a host the site allows) |
| `PARENT` | the location to create it below (default: the current one) |

| Option | |
|---|---|
| `--name` `NAME` | its name (default: the file name) |
| `--alt` `TEXT` | the alternative text of the image |
| `--class` `CLASS` | the content class (default: image) |
| `--field` `FIELD` | the file field of that class (default: image) |
| `--from-url` | FILE is an address the site fetches itself (UploadFromUrlHostList) |
| `--draft` | do not publish it |
| `--json` | write the mutation's answer as JSON |

Changes content: needs a sign-in allowed to write (an API key with `graphql:write`). See [capabilities](../capabilities.md).

Examples:

```sh
exp upload photo.jpg /media/images --alt 'A smoothie'
```
