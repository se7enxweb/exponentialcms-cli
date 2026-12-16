# exp shell

the interactive shell: completion, history, globs, pipes, aliases, prompt

```text
exp shell [options]
```

| Option | |
|---|---|
| `-c`, `--command` `LINE` | run this line and leave |
| `--script` `FILE` | run the lines of this file (- for standard input), echoing each |

Examples:

```sh
exp shell
exp shell -c 'cd /recipes && ls -l | head'
```
