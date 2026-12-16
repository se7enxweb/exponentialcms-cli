# exp shell

```sh
exp shell                       # interactive
exp shell -c 'cd /blog && ls'   # one line
exp shell --script lines.txt    # lines from a file (or - for standard input), each echoed after the prompt
```

Every `exp` command works inside the shell without the `exp` in front. `cd` and the other location commands
keep the same per-profile state as `exp cd` outside it, so you can switch between the two.

## Keys

| Key | Does |
|---|---|
| Tab | complete; again to move through the menu |
| Ctrl-Space | open the completion menu |
| Ctrl-R | search the history backwards |
| Up, Down | walk the history |
| Right arrow, End | take the gray suggestion from the history |
| Ctrl-C | cancel the line |
| Ctrl-D | leave |

## Completion

Completion uses the same engine as the shell scripts. It covers commands, aliases and built-ins, options and their
values, content names at any depth of a path (`/media/images/s`, `../`, `@31/`, `~rec/`), classes, fields (of the
class or the content named on the line), profiles, languages and named locations, each with a description.
Matching is fuzzy: a prefix match comes first, then a substring, then letters in order. Content names are fetched
in a background thread and cached for 120 seconds (`EXP_COMPLETION_TTL`). Classes are cached for a day.

## The language

| Write | Means |
|---|---|
| `a; b` `a && b` `a \|\| b` | chains; `$?` is the last status |
| `ls \| sort \| head` | what follows the first `\|` runs in your OS shell, with exp's output as input |
| `ls > f` `ls >> f` | write or append the output to a file |
| `! git status` | the whole line runs in the OS shell (note the space after `!`) |
| `!!` `!$` `!^` `!*` `!3` `!-2` `!cat` | history expansion as in bash and zsh (not inside single quotes) |
| `'...'` `"..."` `\ ` | quoting; `$X` and `${X}` expand outside single quotes |
| `{a,b}` `{1..5}` `{a..e}` | brace expansion, nested too |
| `/media/**/*.jpg` `*smoothie*` | content globs where a command takes a path; no match is an error, as in zsh |
| `set X=v` `export X=v` `unset X` | variables (`export`: the OS shell part sees them too) |
| `alias ll='ls -l'` | aliases, kept in the configuration (also for `exp ll`) |
| `pushd` `popd` `dirs -v` `cd -` | the location stack |
| `hash -d rec=/recipes`, `cd ~rec` | named locations |
| `history [N]`, `history -c` | the history |
| `source FILE` | run the lines of a file |

## The prompt

`prompt '<format>'` sets it and keeps it in the configuration. The default is `%s:%p %# `.

| Code | Shows |
|---|---|
| `%s` | the profile |
| `%h` | the site's host |
| `%p` | the current location |
| `%~` | the location, with a named location's `~name` in front where one fits |
| `%u` | the signed-in user (asked once) |
| `%?` | the last status, only when not 0 |
| `%#` | `>` (`#` with `EXP_PROMPT_ROOT` set) |

With `"powerline": true` in `config.json`, the prompt is drawn as powerline segments. This needs a font with the
powerline glyphs.
