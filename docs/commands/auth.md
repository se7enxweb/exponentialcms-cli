# exp auth

sign in and out: API key now, OAuth with PKCE in the browser

## exp auth login

sign in (default: ask for a personal API key)

```text
exp auth login [options]
```

| Option | |
|---|---|
| `--api-key` `KEY` | the key; - reads it from standard input (default: ask) |
| `--oauth` | OAuth 2 in the browser, authorization code with PKCE, loopback redirect |
| `--client-id` `ID` | the OAuth application's client id (kept in the profile) |
| `--port` `PORT` | the loopback port (default: any free one) |
| `--no-browser` | print the address instead of opening the browser |
| `--device` | the device flow (not offered yet: kernel G2) |

Examples:

```sh
exp auth login    # asks for the key, keeps it in the keyring
printf %s "$KEY" | exp auth login --api-key -    # from a secret store in a script
exp auth login --oauth --client-id exp-cli --port 8765
```

## exp auth logout

forget the credential of the profile

```text
exp auth logout
```

## exp auth status

who the profile signs in as (exit 4 when anonymous)

```text
exp auth status [options]
```

| Option | |
|---|---|
| `--json` | as JSON |
