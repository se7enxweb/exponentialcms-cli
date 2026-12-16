# exp site

site profiles: add, use, list, remove

## exp site add

add a site profile (and check that the site answers)

```text
exp site add [options] NAME URL
```

| Argument | |
|---|---|
| `NAME` | a name of your choice |
| `URL` | the address of the site |

| Option | |
|---|---|
| `--siteaccess` `NAME` | the siteaccess to read (X-Siteaccess) |
| `--site-language` `LANG` | the translation to read by default |
| `--insecure` | do not check the TLS certificate (development only) |
| `--use` | use it from now on |
| `--force` | replace a profile of that name |
| `--no-check` | do not contact the site |

Examples:

```sh
exp site add demo https://demo.exponential.earth --use
```

## exp site use

use this profile from now on

```text
exp site use NAME
```

| Argument | |
|---|---|
| `NAME` | the profile |

## exp site list

list the profiles (* the one in use)

Also: `exp site ls`

```text
exp site list [options]
```

| Option | |
|---|---|
| `--json` | as JSON |

## exp site remove

remove a profile and its credential

Also: `exp site rm`

```text
exp site remove NAME
```

| Argument | |
|---|---|
| `NAME` | the profile |
