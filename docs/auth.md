# Signing in

Without a credential, `exp` reads as the site's anonymous user. That is enough for public content. Listing
classes (`exp classes`), reading unpublished content and every write need a sign-in.

## Personal API keys

A key belongs to a user of the site and acts as that user, limited to the key's scopes. Create one in the site's
user pages or with `./console exp:graphql:keys --create`. Reading needs `graphql:read`; writing also needs
`graphql:write`.

```sh
exp auth login                                   # asks for the key without echoing it
printf %s "$KEY" | exp auth login --api-key -    # from a secret manager, in scripts
exp auth status                                  # who the profile signs in as; exit 4 when anonymous
exp auth logout
```

After `login`, `exp` asks the site who it is (`currentUser`). It does not keep a key that the site refuses.

## OAuth 2 with PKCE

For people who sign in with their own account, the CLI uses the authorization code flow with PKCE (S256) and a
loopback redirect (RFC 8252):

1. The site's administrator registers an application under Setup > oAuth admin > Applications, with the redirect
   address `http://127.0.0.1:<port>/callback`. Choose a fixed port if the site compares the address exactly.
2. `exp auth login --oauth --client-id <id> [--port <port>]` opens the browser at `/oauth/authorize`. It waits on
   the loopback address, checks `state`, and exchanges the code at `/api/auth/v1/oauth/token`.
3. The access token is refreshed with the refresh token once after a `401`, and the new token is stored.

`--no-browser` prints the address instead of opening the browser.

**Not offered yet:** the device flow (RFC 8628), for machines without a browser, needs a device authorization
endpoint in the kernel. `exp auth login --device` says so and exits 6. Until the endpoint exists, use an API key
on such machines.

## Where credentials are kept

- The OS keyring through `keyring`: macOS Keychain, Windows Credential Locker, or the Secret Service on Linux. The
  service name is `exponentialcms-cli` and the user name is the profile.
- Where there is no keyring (a server, a container, a locked keyring), `credentials.json` in the configuration
  directory, written with mode 0600. `EXP_NO_KEYRING=1` chooses the file.
- `EXP_TOKEN` (or `EXPONENTIAL_API_KEY`) gives a credential for one run. It is never written anywhere.

Credentials are sent only in the `Authorization` header, never in an address.
