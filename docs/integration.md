# Integrate an independent WebOS app

The example targets WebOS commit `01f69992619c79bcdb42d89ebec3107f9e349808`. [assemble.py](../integration/assemble.py) implements the steps below in temporary clones. Its source edits deliberately fail if the integration points change. Review the corresponding files in the version you maintain before adapting them.

## Give the app one identity

| Purpose | To Do example |
| --- | --- |
| Stable launcher ID and signed resource | `todo-example` |
| Menu and visible name | Applications → Office → To Do |
| Component checkout | `apps/todo-example` |
| App module and scoped style | `webos/index.mjs`, `webos/style.css` |
| Optional package and SQL schema | `webos_todo_example_backend`, `webos_todo_example` |
| Private project codec | `todo-example/1` |
| Portable interchange file | `.todo.json` |

When copying the template, update these names in the UI, server, migration, fixture and tests together. Change the lock URL to the new repository. Assign new codec IDs before accepting data. Keep an installed app's existing IDs stable across display name changes.

## Keep source ownership explicit

1. Commit the app in its own repository. Check the Git storage format with `git rev-parse --show-object-format` and capture `git rev-parse HEAD`. Package committed content. Exclude credentials, user files, database dumps, working directories and compiled dependencies.
2. For matching object formats, use a WebOS gitlink and a reviewed `.gitmodules` entry. For different formats, use the host's `component-sources.json` and ignore that materialized checkout in the parent. This example pairs a SHA-256 app with a SHA-1 parent. The lock entry contains an HTTPS URL, `objectFormat` and the complete commit. A path has one pin mechanism. Validate the merged inventory with `python3 scripts/component_sources.py list` in the host.
3. Commit the Desktop changes in the Desktop component. Record that commit in the WebOS parent alongside the app pin and assembly changes. The fixture uses detached local commits with no remotes in its clones. Real release pins need to resolve from the repositories used by the build system.
4. Keep a source and dependency receipt for any additional build step. The example has no transpiler. The viewer reads the app modules from the exact Git object and takes `assembly/viewer/binary-studio.mjs` from the host pin. That platform module supplies `createAppProjectStore`. The demo adapter is excluded.

## Connect the shell and viewer

| Owner and file | Integration point |
| --- | --- |
| Desktop, `active-system/app.js` | Register the ID, label, category and existing icon. Filter signed-in entries, guard direct launches, bind new and restored windows to the account and include the app in session edit tracking. |
| Desktop, `active-system/desktop-apps.js` | Inspect the public host, session services and picker contracts. The sample consumes the existing API without adding globals. |
| Runtime, `active-system/assets/desktop/app-instance.mjs` | Check the view shape, abort signal and teardown behavior. |
| WebOS parent, `apps/launchers.json` | Record ID, menu path, guest eligibility and source checkout. |
| WebOS parent, `scripts/build_viewer.mjs` | Register the allowlisted entry, modules and styles. Include source hashes, bundle inventory and profile membership. The local fixture sets an online-only account preview. |
| WebOS parent, `scripts/package_viewer_backend.py` | Include the optional server package, numbered migrations and pinned component provenance outside public assets. |
| WebOS parent, `scripts/run_development.py` | Route only the app's signed resource after preview checks. Use the database-backed Files store. The fixture route requires both PostgreSQL admission and an active preview configuration. |
| WebOS parent, `assembly/viewer/file-associations.mjs` | Add an association only for apps that intentionally handle a file launch. [Files guide](files.md) explains the extra work. |

The launcher inventory describes the app. Runtime access also depends on the viewer profile, authenticated session, gateway and database policy. Test a direct command from an ineligible account even if the menu item is hidden.

## Implement a window

[The view](../webos/index.mjs) exports synchronous `mount(host)`. It returns a root with class `window-content`, a `ready` promise for startup, focus handling and `dispose()`. Keep mutable state inside the mount so two windows can edit independently.

- Capture `host.session()` and `host.storage.workspaceOwner()`. Recheck session identity, owner, `context.valid()` and `host.signal` after asynchronous work and before writes, downloads or rendering. Request capabilities through the host. Keep passwords, account keys and database access out of the view.
- Use `host.ui.prompt` and `host.ui.confirm` with the signal. Scope selectors under the app root, render untrusted text as text, provide keyboard controls and check a narrow window. The host owns window chrome.
- Expose `lifecycle.snapshot()` with a monotonically increasing local change counter, `dirty` and `pending`. This counter tracks UI changes. Only the server supplies `acceptedRevision`. Provide `subscribe(listener)` with an unsubscribe function and `quiesce()` with a releasable edit pause.
- Veto closing during a pending operation. Ask before discarding unsaved edits on close, switch or reload. Abort listeners and release timers, object URLs, subscriptions and document resources on teardown. An aborted browser operation may still have committed.
- Choose guest behavior explicitly. This sample requires a registered account. A guest-capable app must handle temporary storage, session transitions and any supported transfer to an account separately. Keep guest and account state isolated.

## Before adding a backend

For a tool with no persisted state, stop at window integration. For a normal document editor, use the existing [My Files service](files.md). Add app-owned commands and a [PostgreSQL codec](postgres.md) when a project needs structured facts, controlled server-side operations or reproducible revision exports. An app-specific server is optional.

[Run the local tests](testing.md) before preparing a [release proposal](release.md).
