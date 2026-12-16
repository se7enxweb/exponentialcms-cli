# Commands

Generated from the command table by `scripts/gen_docs.py`; `exp help COMMAND` shows the same.

Options of every command:

| Option | |
|---|---|
| `-P`, `--profile` `NAME` | the site profile to use (default: `exp site use`) |
| `--color` `WHEN` | colors: auto (a terminal without NO_COLOR), always, never (auto, always, never) |
| `--no-pager` | never page the output |
| `--language` `LANG` | the translation to read (eng-GB); default: the siteaccess languages |

## Reading the content tree

- [`exp ls`](ls.md): list the content below a location
- [`exp cat`](cat.md): print the fields of content, rich text rendered for the terminal
- [`exp show`](show.md): like cat, with the metadata first: class, ids, path, address, dates, languages
- [`exp tree`](tree.md): draw the tree below a location
- [`exp find`](find.md): search the tree below a location by class, name, date and field values
- [`exp grep`](grep.md): full-text search with the site's search engine (exit 1 when nothing is found)
- [`exp resolve`](resolve.md): turn a URL alias, an address or @id into a location, and back
- [`exp open`](open.md): open a location in the web browser
- [`exp classes`](classes.md): the content classes of the site, or the fields of one (signed in, where the site says so)
- [`exp export`](export.md): write content as JSON, NDJSON, CSV or Markdown

## Moving around

- [`exp cd`](cd.md): change the current location (kept per profile)
- [`exp pwd`](pwd.md): print the current location
- [`exp pushd`](pushd.md): go to a location and remember the current one on the stack
- [`exp popd`](popd.md): go back to the location on top of the stack
- [`exp dirs`](dirs.md): show the location stack
- [`exp hash`](hash.md): named locations, as zsh's `hash -d`: ~name in any path

## Changing content (signed in, write scope)

- [`exp create`](create.md): create content below a location
- [`exp edit`](edit.md): change fields of content: from -f, or in $EDITOR (a new version, published unless --draft)
- [`exp publish`](publish.md): publish a draft version
- [`exp discard`](discard.md): delete a draft version (the site must allow draft editing)
- [`exp upload`](upload.md): upload an image (or another file class) below a location
- [`exp mv`](mv.md): move content to another parent
- [`exp rm`](rm.md): move content to the trash (asks first; --yes in scripts)
- [`exp hide`](hide.md): hide locations (and what is below them)
- [`exp reveal`](reveal.md): show hidden locations again
- [`exp cp`](cp.md): copy content (not supported: no contract has a copy operation yet; exits 6)

## Sites, sign-in and settings

- [`exp site`](site.md): site profiles: add, use, list, remove
- [`exp auth`](auth.md): sign in and out: API key now, OAuth with PKCE in the browser
- [`exp info`](info.md): the site, the signed-in user and the current location
- [`exp version`](version.md): the versions of exp, the client, Python and the site's kernel
- [`exp capabilities`](capabilities.md): what the site's contract lets this CLI do (read, which writes)

## Shells

- [`exp alias`](alias.md): define or list aliases (in exp and in exp shell)
- [`exp unalias`](unalias.md): remove aliases
- [`exp completion`](completion.md): print the completion script of a shell
- [`exp init`](init.md): print shell helpers for eval: expcd, a prompt segment, completion, optional keys
- [`exp shell`](shell.md): the interactive shell: completion, history, globs, pipes, aliases, prompt
- [`exp help`](help.md): commands, a command's options and examples, topics
- [`exp man`](man.md): print the manual page (roff): exp man | man -l -
