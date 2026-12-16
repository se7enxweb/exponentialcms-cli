# What a site offers

`exp capabilities` shows what the site's contract lets the CLI do, and `--json` gives the same for scripts.

| Area | Contract | Needs |
|---|---|---|
| Reading: ls, cd, cat, show, tree, find, grep, resolve, export | content REST API `/api/content/v1` (OpenAPI) | the API on in the siteaccess; anonymous works for public content |
| Classes: `exp classes`, class and field completion | `/api/content/v1/classes` | a sign-in (the default `SchemaAccess`) |
| Writing: create, edit, publish, discard, upload, mv, rm, hide, reveal | GraphQL mutations at `/api/graphql` | GraphQL on, `MutationsEnabled`, a sign-in allowed to write (`graphql:write`) |
| discard | `discardDraft` | also `DraftEditing=enabled` on the site |
| upload --from-url | `uploadFromUrl` | the host in `UploadFromUrlHostList[]` |

Each command runs one mutation per item. It does not combine other calls to imitate an operation the contract
lacks.

## Not supported yet

| Command | Why | Exit |
|---|---|---|
| `exp cp` | neither contract has a copy operation | 6 |
| `exp auth login --device` | the device authorization flow is planned for the kernel (G2) | 6 |

## REST write operations (G1)

The REST contract is read-only today. When the kernel adds write operations, they appear in the site's
`/api/openapi.json`, and `exp capabilities` lists their `operationId`s under "REST writes". Until a version of the
CLI uses them, the write commands keep using GraphQL, which every 6.0.15 site has.

## Workflows

A publish that a workflow holds (an approval) answers `PENDING`. The content is published when the workflow goes
on. `CANCELLED` means a workflow stopped it and nothing changed (exit 1).
