# Private projects in PostgreSQL

The app's [migration](../server/migrations/001_todo.psql) is an example for an existing WebOS database. It needs the platform's Accounts, Ledger and Files schemas. Running the standalone demo never loads it. The [local test](../tests/lab.py) starts an empty PostgreSQL cluster with a private Unix socket, creates synthetic roles and removes the cluster on exit.

## What gets saved

```text
WebOS window
  └─ signed Files client
       └─ gateway verifies the session and preview enrollment
            └─ app dispatch validates the command and binds the actor
                 └─ app SQL wrapper selects one fixed codec
                      ├─ Files owns item, title, revision, size, digest and quota
                      └─ To Do owns list_version and ordered task rows
```

A private catalog item has a stable ID without a named My Files location. Both storage models consume Files capacity. The browser supplies an ID, title and document, plus the current accepted revision when replacing. The authenticated subject comes from WebOS. Never let a request supply a database owner, table name, function name or codec.

| Signed command | Purpose | Required condition |
| --- | --- | --- |
| `project-list` | Return up to 64 receipts and a cursor | Start with `after: null`, follow `next` until null |
| `project-open` | Read the current document and receipt | Use null for latest or require the exact current revision |
| `project-save` | Create or update one project | Use null for creation or send the accepted revision being edited |
| `project-export` | Render a text checklist for download | Require the exact current revision |

[dispatch](../server/__init__.py) checks the signed resource, operation, exact fields, UUID, revision shape and bounded payload. The Files store supplies actor-bound read and mutation transactions. Database wrappers check the fixed codec, current account, admission, ownership and operation rights. The gateway role can execute the three wrappers. It has no direct table access or grant to invoke the writer, reader or cleanup function.

## Reconstruction is part of saving

1. Generate a UUID once for a new list. Use the WebOS `createAppProjectStore` helper to send UTF-8 JSON through the signed channel.
2. Files checks admission and the expected revision. For a new edition it calls `write_v1(who, target, edition, doc)`. This writes one list row and zero or more ordered task rows, scoped by subject, item and ordinal. The foreign key to the Files revision is deferred because the revision row is inserted later in the transaction.
3. Files immediately calls `read_v1(who, target, edition)`. It reconstructs that edition with an explicit task order and an empty array for a new list. Files compares the rebuilt document with the submitted JSON and records the generated UTF-8 byte length, digest and versioned codec. Validation failures roll back the transaction.
4. The browser keeps the returned `acceptedRevision`, `sha256` and `bytes`. PostgreSQL can change JSON key order and whitespace. The accepted digest describes the reconstructed bytes. A semantically unchanged save can keep its revision.
5. Later, `webos_files.revision_bytes` can render a particular accepted edition and verify its size and digest. The app's public open command reads the current edition only. Keep historical access behind the appropriate platform authorization.

Treat revision tokens as opaque. Keep unsaved work on conflicts. If a response disappears after dispatch, read the same ID and compare normalized content. If the match is inconclusive, preserve the original draft and condition for an explicit retry or allow a new copy. [saveChange](../webos/list.mjs) and the [lost-response browser test](../tests/qualify.py) show how.

## Adapting the schema

- Replace the sample tables and validators with your domain. Bound array lengths, text, nesting and total bytes. Preserve an unambiguous order and stable child IDs where the domain needs them. The sample writes every task on each revision. Estimate history growth for larger projects.
- Keep the app schema private. Use a controlled migration owner, row security, a fixed function search path, qualified identifiers and minimal grants. Review default privileges in the target environment. The browser never receives a connection string.
- Register a versioned codec in `webos_files.project_codec`. If a schema or serializer change alters historical bytes, retain old readers and explicitly plan conversion or routing to a new codec. A codec change also affects which projects the fixed wrappers can see.
- Register `webos_files.private_project_cleanup` so the platform can remove eligible private data during account retirement. The example deletes child versions for one subject and item and returns an empty attachment list. Apps with attachments must track references, preserve required historical content and test cleanup on a disposable copy.
- The template makes no grants for collaboration, team workspaces or shared files. Those capabilities require their own access model and tests.

## Connecting a future installation

For an approved installation, first check that the existing WebOS environment has a matching registered identity issuer, account homes, PostgreSQL file tree and signed admission service. Use the platform's scoped Files login and its server-side service configuration. Confirm that the issuer and Files store are bound to the same database and the correct gateway volume. Preserve those bindings through restores.

Apply only the outstanding app migrations under the migration owner, supplying the existing Files role name as the psql variable `files_role`. Record checksums and ordering. Migration 001 creates objects once. It contains no connection target, user passwords, preview enrollment or release grant. Never replay the blank-cluster fixture against an existing database.

Read the platform migrations in `platform/storage/migrations/postgres/`. Start with 020–021 for preview membership, 026–028 for generated projects, 032 for catalog operations, 037 for registered admission and 043 onward for private cleanup and retirement. Review later replacements at your actual pin.

For runtime configuration, backfill, rollout and rollback considerations see [operator notes](release.md).
