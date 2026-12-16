# Configuration

## Files

| File | Holds |
|---|---|
| `$XDG_CONFIG_HOME/exponentialcms/config.json` (`~/.config`, `%APPDATA%`) | profiles, the default profile, aliases, named locations, prompt, powerline, pager |
| `$XDG_CONFIG_HOME/exponentialcms/credentials.json` (0600) | credentials, only where no keyring exists |
| `$XDG_STATE_HOME/exponentialcms/state.json` (`~/.local/state`) | per profile: current location, previous location, stack |
| `$XDG_STATE_HOME/exponentialcms/history` | the shell history |
| `$XDG_STATE_HOME/exponentialcms/prompt/` | plain text for the prompt helpers |
| `$XDG_CACHE_HOME/exponentialcms/` (`~/.cache`) | content names, classes and languages for completion |

`EXP_CONFIG_DIR`, `EXP_STATE_DIR` and `EXP_CACHE_DIR` replace each directory.

## Profiles

```sh
exp site add prod https://www.example.com --siteaccess site_en --site-language eng-GB
exp site add dev https://dev.example.test --insecure      # no certificate check: development only
exp site use prod
exp -P dev ls /                                           # one command on another profile
EXP_PROFILE=dev exp ls /
EXP_URL=https://www.example.com exp ls /                  # no profile at all
```

## Environment

| Variable | |
|---|---|
| `EXP_PROFILE` | the profile to use |
| `EXP_URL`, `EXP_SITEACCESS` | a site without a profile |
| `EXP_TOKEN`, `EXPONENTIAL_API_KEY` | a credential for one run, never stored |
| `EXP_NO_KEYRING` | keep credentials in the 0600 file |
| `EXP_PAGER`, `PAGER` | the pager (`less` with `LESS=FRX`); `cat` turns paging off |
| `NO_COLOR`, `FORCE_COLOR` | colors off or on; `--color=auto/always/never` decides per command |
| `EXP_TIMEOUT` | seconds per request (30) |
| `EXP_COMPLETION_TTL` | seconds that completion keeps content names (120) |

## Exit codes

| Code | |
|---|---|
| 0 | success |
| 1 | failure; `grep` found nothing; a workflow cancelled a write |
| 2 | the command line could not be read |
| 3 | a path, location, class, field or profile is not there |
| 4 | not signed in, a credential refused, or not allowed |
| 5 | the site could not be reached, a server error, or a rate limit |
| 6 | the site's contract does not support it (yet) |
| 7 | conflict: another version was published in between (`publish --expected`) |
| 130 | interrupted |
