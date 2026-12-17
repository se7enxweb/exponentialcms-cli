# exponentialcms-cli

`exp` treats the content tree of an [Exponential](https://github.com/se7enxweb/exponential) site as a file system.
You can `ls`, `cd`, `cat`, `tree`, `find` and `grep` your content, and `create`, `edit`, `publish` and `upload` it.
`exp shell` is an interactive shell with zsh-style completion of live content names. `exp completion` and
`exp init` add the same completion and helpers to bash (3.2 and later), zsh and fish, and give POSIX sh the
helpers it can use.

It is built on [exponentialcms-client](https://pypi.org/project/exponentialcms-client/), the Python client of the
kernel's headless contract. Python 3.9 or later, on Linux, macOS and Windows.

## Install

```sh
pipx install exponentialcms-cli         # or: uv tool install exponentialcms-cli / pip install exponentialcms-cli
brew install --formula ./exponentialcms-cli.rb     # the formula attached to each GitHub release
python exp-linux-x86_64.pyz --version   # a single-file zipapp from the GitHub release (linux, macos, windows)
python -m exponentialcms_cli --version  # the same as exp
```

## First steps

```console
$ exp site add demo https://demo.exponential.earth --use
demo: https://demo.exponential.earth  kernel 6.0.15stable, API 1, siteaccess site
demo is the profile in use

$ exp ls -l /
--  ng_landing_page  100  2018-07-23 03:24  fitness/          Fitness
--  ng_landing_page  138  2018-08-01 06:05  healthy-eating/   Healthy eating
--  ng_category      152  2018-08-21 04:22  recipes/          Recipes
--  ng_topic         171  2018-08-23 00:16  running           Running
...

$ exp cd /recipes && exp ls | head -3
power-up-smoothie
sweet-potato-and-black-bean-veggie-burgers
soft-whole-wheat-dinner-rolls

$ exp cat -f body power-up-smoothie
body:
  INGREDIENTS
  • 85g / 3 ounces organic baby spinach
  • 709 / 2 large oranges, peeled and quartered
  ...
  PREPARATION
  1. Place all ingredients in a large blender or a food processor fitted with a steel blade. Process
     until smooth.
  2. Serve in a glass. Drink. Go be awesome.

$ exp find / --name '*smoothie*'
/recipes/power-up-smoothie

$ exp grep smoothie
/recipes/power-up-smoothie: Power-up Smoothie  ng_recipe

$ exp ls --json /recipes | jq -r '.[].name' | head -2
Power-up Smoothie
Sweet Potato and Black Bean Veggie Burgers
```

The release workflow saves a full transcript of these commands and an `exp shell` session, run against the
demo site. It is attached to the Transcript workflow run of each release.

## The content tree as a file system

| Path | Means |
|---|---|
| `/recipes/power-up-smoothie` | by URL alias, from the root of the siteaccess |
| `recipes`, `..`, `.` | relative to the current location (`exp cd`, kept per profile) |
| `@170` | the location with id 170 |
| `~`, `~rec` | the root; a named location (`exp hash -d rec=/recipes`, as zsh's `hash -d`) |
| `-` | the previous location (`exp cd -`) |
| `https://site/recipes` | an address of the site |
| `/media/**/*.jpg` | globs: `*`, `?`, `[ab]`, `**` at any depth; `*.jpg` matches images by their file |

## Commands

Reading: `ls` (`-l -a -R -d -t -r --sort --class`), `cat` and `show` (rich text rendered with bold, links,
lists and tables; `--raw`, `--json`, `--field`), `tree`, `find` (class, name, title, dates, field tests, depth),
`grep` (the site's full-text search), `resolve` (URL alias to location and back), `open`, `classes`, and `export`
(JSON, NDJSON, CSV, Markdown).
Moving around: `cd`, `pwd`, `pushd`, `popd`, `dirs`, `hash -d`.
Writing: `create`, `edit` (`-f` or `$EDITOR`), `publish`, `discard`, `upload`, `mv`, `rm`, `hide`, `reveal`.
Sites: `site add|use|list|remove`, `auth login|logout|status`, `info`, `version`, `capabilities`.
Shells: `shell`, `completion`, `init`, `alias`, `help`, `man`.

Every listing writes `--json` (the site's own JSON, ready for jq) or `--ndjson`. Colors are used only on a
terminal and follow `NO_COLOR`. Long output goes through `$PAGER`. The exit codes are fixed: 0 success,
1 failure (grep found nothing), 2 usage, 3 not found, 4 not signed in or not allowed, 5 network or server,
6 not supported by the site's contract, 7 conflict.

One page per command: [docs/commands](docs/commands/README.md). Manual page: `exp man | man -l -`
(`man/exp.1`).

## Signing in

```sh
exp auth login                          # asks for a personal API key (expk_...); kept in the OS keyring
printf %s "$KEY" | exp auth login --api-key -
exp auth login --oauth --client-id exp-cli    # OAuth 2, authorization code with PKCE, loopback redirect
```

Credentials go into the OS keyring (`keyring`). Where no keyring exists, they go into a file only you can read
(0600). `EXP_TOKEN` gives a credential for one run and is never stored. Reading works anonymously wherever the
site's anonymous role may read. See [docs/auth.md](docs/auth.md).

## Writing

Writes use the GraphQL mutations of the kernel's contract (`createContent`, `updateContent`, `publishDraft`,
`uploadImage`, `moveContent`, `deleteContent` ...). They run as the signed-in user, with that user's policies. An
API key needs the scope `graphql:write`.

```sh
exp create /blog ng_article -f title='Ten minutes a day' -f body=@post.html --html body --draft
exp publish /blog/ten-minutes-a-day --version 1
exp edit /about                          # the text fields in $EDITOR; what you change is published
exp upload photo.jpg /media/images --alt 'A smoothie'
```

The REST contract has no write operations yet. When the kernel adds them, `exp capabilities` lists them. Commands
that no contract supports are marked as such and exit with code 6 instead of being emulated: `cp` (no copy
operation exists) and `auth login --device` (the device flow is not offered yet). See
[docs/capabilities.md](docs/capabilities.md).

## exp shell

```console
$ exp shell
exp 0.2.0 shell on demo. Tab completes; `help shell` explains; Ctrl-D leaves.
demo:/ > cd /rec<Tab>                     -> cd /recipes/
demo:/recipes > cat pow<Tab>              -> power-up-smoothie   Power-up Smoothie (ng_recipe)
demo:/recipes > ls | sort | head -n 2     the part after | runs in your OS shell
demo:/recipes > ls -d /{recipes,video} && echo ok
demo:/recipes > hash -d rec=/recipes; cd ~rec/power-up-smoothie
demo:~rec/power-up-smoothie > !!          history expansion: !! !$ !^ !* !n !text
```

- Completion is context aware and covers commands, options and their values, live content names, classes and
  fields. Each candidate has a description. Matching is fuzzy (`rcp` finds `recipes`) and shows in a menu. Names
  are fetched in the background and cached.
- History is kept per user. Ctrl-R searches it, and suggestions from it appear in gray as you type (Right arrow
  takes them).
- The line is highlighted as you type: unknown commands in red, options, strings, operators and paths.
- Chains (`;`, `&&`, `||`), pipes into the OS shell, `>` and `>>`, `! command` for a whole OS shell line.
- Content globs (`**`), brace expansion, `$VARIABLES` (`set`, `export`), aliases (kept for `exp` too), `cd -`,
  `pushd`, `popd`, `dirs`, named locations.
- The prompt is configurable: `prompt '%s:%~ %# '`, where `%s` is the site, `%p` the path, `%~` the path with
  `~names`, `%u` the user and `%?` the status. A powerline style is available with `"powerline": true` in the
  configuration.

See [docs/shell.md](docs/shell.md).

## In your own shell

```sh
# zsh (~/.zshrc): completion with groups and descriptions, expcd, a prompt segment
eval "$(exp init zsh)"; setopt prompt_subst; RPROMPT='$(exp_prompt)'
# bash 3.2 (macOS) and 4/5 (~/.bashrc)
eval "$(exp init bash)"; PS1='[$(exp_prompt)] \w \$ '
# fish (~/.config/fish/config.fish)
exp init fish | source
# POSIX sh, dash, ksh (~/.profile): expcd and $EXP_PROMPT; POSIX sh has no completion interface
eval "$(exp init sh)"; PS1='$EXP_PROMPT \$ '
```

`exp completion bash|zsh|fish` prints only the completion script, for the completion directories. `--keys` binds
Alt-E to a content path picker, which needs fzf. The prompt segment reads a small file that `exp` writes, so no
Python starts for each prompt. See [docs/completion.md](docs/completion.md).

## Configuration

Profiles, aliases, named locations and the prompt are kept in `$XDG_CONFIG_HOME/exponentialcms/config.json`. The
current location and the shell history are kept in `$XDG_STATE_HOME/exponentialcms/`, and the names used for
completion are cached in `$XDG_CACHE_HOME/exponentialcms/`. On Windows these are `%APPDATA%` and
`%LOCALAPPDATA%`. See [docs/configuration.md](docs/configuration.md).

## Other clients

The same contract, generated for other platforms. The contract itself is described in the
[headless guides](https://github.com/se7enxweb/exponential/tree/main/doc/eng-us/headless) and on
[eZpedia](https://ezpedia.exponential.earth/en/exp/headless).

- **TypeScript**: typed client for browsers, Node.js and edge runtimes. `npm install @exponentialcms/client-typescript` from [npm](https://www.npmjs.com/package/@exponentialcms/client-typescript), source [exponentialcms-client-typescript](https://github.com/se7enxweb/exponentialcms-client-typescript).
- **Dart and Flutter**: client for Dart and Flutter apps on every Flutter platform. `dart pub add exponentialcms_client` from [pub.dev](https://pub.dev/packages/exponentialcms_client), source [exponentialcms-client-dart](https://github.com/se7enxweb/exponentialcms-client-dart).
- **PHP**: client for PHP applications. `composer require se7enxweb/exponentialcms-client-php` from [Packagist](https://packagist.org/packages/se7enxweb/exponentialcms-client-php), source [exponentialcms-client-php](https://github.com/se7enxweb/exponentialcms-client-php).
- **Python**: client for Python, also from PyQt and PyGObject applications. `pip install exponentialcms-client` from [PyPI](https://pypi.org/project/exponentialcms-client/), source [exponentialcms-client-python](https://github.com/se7enxweb/exponentialcms-client-python).
- **Swift and Objective-C**: Swift package for Linux and Apple platforms, with an Objective-C bridge and SwiftUI examples. `.package(url: "https://github.com/se7enxweb/exponentialcms-client-swift.git", from: "0.0.2")` from [Swift Package Index](https://swiftpackageindex.com/se7enxweb/exponentialcms-client-swift), source [exponentialcms-client-swift](https://github.com/se7enxweb/exponentialcms-client-swift).
- **.NET (C#)**: client for .NET 8 and .NET Standard 2.0 (.NET Framework 4.6.2+, Unity, MAUI). `dotnet add package ExponentialCMS.Client` from [NuGet](https://www.nuget.org/packages/ExponentialCMS.Client), source [exponentialcms-client-dotnet](https://github.com/se7enxweb/exponentialcms-client-dotnet).
- **PowerShell**: module on the .NET client for Windows PowerShell 5.1 and PowerShell 7. `Install-Module ExponentialCMS` from [PowerShell Gallery](https://www.powershellgallery.com/packages/ExponentialCMS), source [exponentialcms-powershell](https://github.com/se7enxweb/exponentialcms-powershell).
- **Rust**: async client on reqwest and Tokio, with an optional blocking feature ([docs.rs](https://docs.rs/exponentialcms-client/0.0.1/exponentialcms_client/)). `cargo add exponentialcms-client` from [crates.io](https://crates.io/crates/exponentialcms-client), source [exponentialcms-client-rust](https://github.com/se7enxweb/exponentialcms-client-rust).
- **Go**: client on the standard library's net/http. `go get github.com/se7enxweb/exponentialcms-client-go@v0.0.1` from [pkg.go.dev](https://pkg.go.dev/github.com/se7enxweb/exponentialcms-client-go), source [exponentialcms-client-go](https://github.com/se7enxweb/exponentialcms-client-go).
- **Zig**: native client on std.http.Client and std.json for Zig 0.17 and 0.16. `zig fetch --save git+https://github.com/se7enxweb/exponentialcms-client-zig#v0.0.1` from [GitHub releases](https://github.com/se7enxweb/exponentialcms-client-zig/releases), source [exponentialcms-client-zig](https://github.com/se7enxweb/exponentialcms-client-zig).
- **WebAssembly (WASI)**: WASI 0.2 component built from the Rust client on wasi-http, for wasmtime, jco (Node.js and browsers), Spin and wasmCloud. `wkg oci pull ghcr.io/se7enxweb/exponentialcms-client-wasm:0.0.1` from [GitHub Container Registry](https://github.com/se7enxweb/exponentialcms-client-wasm/pkgs/container/exponentialcms-client-wasm), source [exponentialcms-client-wasm](https://github.com/se7enxweb/exponentialcms-client-wasm).
- **Kotlin and Java**: client for Android (API 24+) and the JVM (11+). `implementation("earth.exponential:exponentialcms-client:0.0.1")` from [Maven Central](https://central.sonatype.com/artifact/earth.exponential/exponentialcms-client), source [exponentialcms-client-kotlin](https://github.com/se7enxweb/exponentialcms-client-kotlin).
- **Java**: pure Java client for Java 11+ on java.net.http and Jackson, synchronous and CompletableFuture, with a JPMS module. `implementation("earth.exponential:exponentialcms-client-java:0.0.1")` from [Maven Central](https://central.sonatype.com/artifact/earth.exponential/exponentialcms-client-java), source [exponentialcms-client-java](https://github.com/se7enxweb/exponentialcms-client-java).
- **Ruby**: client for Ruby 3.1+ on Faraday 2. `gem install exponentialcms-client` from [RubyGems](https://rubygems.org/gems/exponentialcms-client), source [exponentialcms-client-ruby](https://github.com/se7enxweb/exponentialcms-client-ruby).
- **Elixir and Erlang**: client on Req and Finch with Telemetry events, and the module exponentialcms for Erlang and rebar3. `{:exponentialcms_client, "~> 0.0.1"}` from [Hex](https://hex.pm/packages/exponentialcms_client), source [exponentialcms-client-elixir](https://github.com/se7enxweb/exponentialcms-client-elixir).
- **Lua**: client for Lua 5.1 to 5.4 and LuaJIT, on OpenResty (lua-resty-http), LuaSocket and Neovim. From [GitHub releases](https://github.com/se7enxweb/exponentialcms-client-lua/releases), source [exponentialcms-client-lua](https://github.com/se7enxweb/exponentialcms-client-lua).
- **Perl**: CPAN distribution for Perl 5.16 and later, on HTTP::Tiny, LWP or Mojo::UserAgent. From [GitHub releases](https://github.com/se7enxweb/exponentialcms-client-perl/releases), source [exponentialcms-client-perl](https://github.com/se7enxweb/exponentialcms-client-perl).
- **Tcl**: package for Tcl 8.6 and 9, on the http and tls packages. From [GitHub releases](https://github.com/se7enxweb/exponentialcms-client-tcl/releases), source [exponentialcms-client-tcl](https://github.com/se7enxweb/exponentialcms-client-tcl).
- **R**: R package on httr2, with content lists as data frames (tibbles when installed). From [GitHub releases](https://github.com/se7enxweb/exponentialcms-client-r/releases), source [exponentialcms-client-r](https://github.com/se7enxweb/exponentialcms-client-r).
- **Julia**: Julia package ExponentialCMS on HTTP.jl and JSON3, with typed results. From [GitHub releases](https://github.com/se7enxweb/exponentialcms-client-julia/releases), source [exponentialcms-client-julia](https://github.com/se7enxweb/exponentialcms-client-julia).
- **D**: DUB package on Phobos (std.net.curl, std.json) for DMD and LDC on Linux, macOS and Windows. From [GitHub releases](https://github.com/se7enxweb/exponentialcms-client-d/releases), source [exponentialcms-client-d](https://github.com/se7enxweb/exponentialcms-client-d).
- **C++/Qt**: library for KDE and other Qt 5 and Qt 6 applications, built with CMake. From [GitHub releases](https://exponential.gateway.scarf.sh/exponentialcms-client-qt/releases), source [exponentialcms-client-qt](https://github.com/se7enxweb/exponentialcms-client-qt).
- **Vala/GObject**: library for GNOME applications, built with Meson. From [GitHub releases](https://exponential.gateway.scarf.sh/exponentialcms-client-vala/releases), source [exponentialcms-client-vala](https://github.com/se7enxweb/exponentialcms-client-vala).
- **Haiku**: native C++ on the Network Kit, with a HaikuPorts recipe. From [GitHub releases](https://exponential.gateway.scarf.sh/exponentialcms-client-haiku/releases), source [exponentialcms-client-haiku](https://github.com/se7enxweb/exponentialcms-client-haiku).
- **Amiga**: C89 library for AmigaOS 3.x with HTTPS through AmiSSL, also AmigaOS 4.x and MorphOS, as LHA archives. From [GitHub releases](https://exponential.gateway.scarf.sh/exponentialcms-client-amiga/releases), source [exponentialcms-client-amiga](https://github.com/se7enxweb/exponentialcms-client-amiga).
- **C++/WinRT**: header-only client for Windows 10 1809+ desktop and packaged apps, with a vcpkg port. From [GitHub releases](https://exponential.gateway.scarf.sh/exponentialcms-client-cppwinrt/releases), source [exponentialcms-client-cppwinrt](https://github.com/se7enxweb/exponentialcms-client-cppwinrt).
- **C++**: standard C++17 library on libcurl and nlohmann/json for Linux, macOS and Windows, with a CMake package, pkg-config, a vcpkg port and a Conan recipe. From [GitHub releases](https://exponential.gateway.scarf.sh/exponentialcms-client-cpp/releases), source [exponentialcms-client-cpp](https://github.com/se7enxweb/exponentialcms-client-cpp).
- **C for Windows**: WinHTTP client from Windows 7 SP1 to 11, with a legacy build for Windows 2000 to Vista. From [GitHub releases](https://exponential.gateway.scarf.sh/exponentialcms-client-win32/releases), source [exponentialcms-client-win32](https://github.com/se7enxweb/exponentialcms-client-win32).
- **C for DOS**: client for 32-bit DOS with DJGPP and Watt-32, TLS through Mbed TLS. From [GitHub releases](https://exponential.gateway.scarf.sh/exponentialcms-client-dos/releases), source [exponentialcms-client-dos](https://github.com/se7enxweb/exponentialcms-client-dos).
- **C for POSIX and embedded systems**: libexponentialcms for Linux, the BSDs, macOS and illumos (libcurl or Mbed TLS) and for ESP-IDF, Zephyr and FreeRTOS with lwIP, with expcat and the curses reader expread; the canonical copy of the shared C core. From [GitHub releases](https://exponential.gateway.scarf.sh/exponentialcms-client-c/releases), source [exponentialcms-client-c](https://github.com/se7enxweb/exponentialcms-client-c).
- **COBOL**: batch programs on fixed-length records generated from the contract: GnuCOBOL 3.x on libexponentialcms (Linux, the BSDs, macOS, Windows) and a z/OS Enterprise COBOL set on the Client Web Enablement Toolkit (HWTHTTP, HWTJSON). From [GitHub releases](https://github.com/se7enxweb/exponentialcms-client-cobol/releases), source [exponentialcms-client-cobol](https://github.com/se7enxweb/exponentialcms-client-cobol).
- **Scala**: client for Scala 3 and 2.13 on sttp client 4 and circe, for any sttp backend (JDK HTTP client, Futures, cats-effect, ZIO). `libraryDependencies += "earth.exponential" %% "exponentialcms-client-scala" % "0.0.1"` from [Maven Central](https://central.sonatype.com/artifact/earth.exponential/exponentialcms-client-scala_3), source [exponentialcms-client-scala](https://github.com/se7enxweb/exponentialcms-client-scala).
- **Flutter example**: a reader app built on the Dart client, source [exponentialcms-example-flutter](https://github.com/se7enxweb/exponentialcms-example-flutter).
- **Swift server example**: a Vapor web server that renders a site and serves JSON for apps, built on the Swift client, source [exponential-swift-server](https://github.com/se7enxweb/exponential-swift-server).

### Tools

- **Command line and shells** (this repo): `exp`, the content tree as a file system, with an interactive shell and completion for bash, zsh and fish. `pipx install exponentialcms-cli` from [PyPI](https://pypi.org/project/exponentialcms-cli/), source [exponentialcms-cli](https://github.com/se7enxweb/exponentialcms-cli).
- **DuckDB extension**: table functions exp_children, exp_search, exp_content, exp_resolve and exp_classes, with filter pushdown, paging and secrets. From [GitHub releases](https://github.com/se7enxweb/exponentialcms-duckdb/releases), source [exponentialcms-duckdb](https://github.com/se7enxweb/exponentialcms-duckdb).
- **PostgreSQL foreign data wrapper**: foreign tables exp_locations, exp_content and exp_search, IMPORT FOREIGN SCHEMA per content class, qual and LIMIT pushdown. From [GitHub releases](https://github.com/se7enxweb/exponentialcms-pg-fdw/releases), source [exponentialcms-pg-fdw](https://github.com/se7enxweb/exponentialcms-pg-fdw).

<img referrerpolicy="no-referrer-when-downgrade" src="https://static.scarf.sh/a.png?x-pxid=869297bb-1dda-405a-a9e2-5536a4422dde" alt="" />

## Versions

The first version was 0.1.0; the current one is in `VERSION`. A version is a tag `v<version>` on `main`. A published version is never
changed or replaced: a fix is the next version.

## Licensing

MIT OR LGPL-2.1-or-later OR GPL-2.0-or-later, at your choice. See [LICENSING.md](LICENSING.md).
