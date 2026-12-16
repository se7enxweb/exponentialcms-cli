# exp alias

define or list aliases (in exp and in exp shell)

```text
exp alias [DEFINITIONS...]
```

| Argument | |
|---|---|
| `DEFINITIONS` | name='command words' (none: list) |

Examples:

```sh
exp alias ll='ls -l'
exp alias recent='find / --newer 7d -l'
```
