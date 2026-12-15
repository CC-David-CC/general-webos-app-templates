# Files, projects and downloads

Start by deciding **which object the Save action updates**. A catalog entry and a file can have the same title and contents while belonging to different revision chains. Keep one editable source per open document.

| Action in To Do | Where the result lives | What happens on the next edit |
| --- | --- | --- |
| New list, add task, rename, check or remove | Private app catalog, keyed by a stable project ID | The same project receives a conditional save |
| Save copy to My Files | Independent UTF-8 `.todo.json` snapshot at a chosen workspace path | The original project changes. The snapshot stays put. |
| Import from My Files | A new private project with a new ID | The imported project changes. The source file stays put. |
| Download text | A `checklist.txt` download on the user's device | No project, workspace file or public link is created |

## Portable files

The [sample snapshot](../examples/workshop.todo.json) contains a title and ordered tasks. Each task contains text and a boolean. It carries no account identity, database keys, access grants, credentials or revision tokens. The sample limits a list to 250 tasks, 80 characters for its title, 240 characters per task and 512 KiB in UTF-8. If your format evolves, version its envelope, document how older examples migrate and reject unknown versions before changing a project.

1. Obtain the account-bound context from `host.storage.workspaceFileContext()`. Pass `host.signal` to `host.storage.pickWorkspaceFile({extensions: ['.todo.json'], signal})`. Cancellation returns no selection.
2. The picker returns a workspace path such as `/Documents/Workshop prep.todo.json`. The server Files client takes a relative path. Strip the single leading slash and check every component. [list.mjs](../webos/list.mjs) rejects empty segments, dot paths, separators inside a name, reserved characters and unsupported extensions.
3. Call `files.version(path)` for a size check, then `files.read(path)`. The client verifies the transferred bytes. Compare the read receipt against the version you inspected, enforce your own size limit again, decode UTF-8 strictly and validate the shape. A picker filter alone cannot validate content.
4. For a new snapshot, pick a folder with `{foldersOnly: true, signal}`, prompt for one filename and use `files.write(path, bytes, null, {signal})`. This requests creation only. If the path exists, let the user choose a new name. Keep the app's project binding unchanged.
5. Recheck the captured account and view after waits. On a lost file-write response, inspect the destination and compare it with the intended bytes before deciding what to do. The example never automatically overwrites a destination.

A signed workspace operation goes through the WebOS Files client. A local path on a laptop, a path in a browser mirror and a signed account path have different ownership and synchronization rules. Apps using the optional browser mirror should sync and verify the server receipt, handle mirror conflicts and surface unsynced work. This example uses the account service directly.

## When the file is the project

A text editor or drawing tool may use a named workspace file as its only editable object. In that design the document state includes `owner`, `path`, `sha256`, `acceptedRevision` and an edit counter. Save the bytes captured for a particular edit. On success bind the returned receipt. Clear the dirty flag only if the user has made no further edits since that capture.

```js
// In a view that has already checked the captured session and path.
const opened = await files.read(path);
checkAccount();
const next = await files.write(path, editedBytes, opened.sha256, {
  signal: host.signal,
  previousRevision: opened.acceptedRevision ?? null,
});
checkAccount();
// Update the binding with next.sha256 and next.acceptedRevision.
```

Use **Save As** to create and switch bindings after a confirmed write. Use **Save Copy** to keep editing the existing binding. Handle a stale version, rename, deletion or permission change by retaining the draft, offering reload or a separate copy, and verifying the new binding before continuing. A digest alone cannot detect a change away from and back to identical bytes.

### Opening from My Files

If the app should appear in **Open with**, review `accountFileOpenChoices` and `accountFileApp` in the WebOS parent's `assembly/viewer/file-associations.mjs`. Choose a specific suffix, preserve existing defaults for shared formats and test missing or disabled handlers. Use the desktop's `openAccountFile` and associated binding functions. In `mount`, validate `host.w.launchContext` against the current account and compare its expected hash and revision with what Files returns. Check new windows, already-open documents and restored layouts.

The example handles explicit import only. It leaves the default handler for JSON untouched. A file association controls routing. Registering a generated file extension in PostgreSQL changes how Files stores and reconstructs that format. Decide on each separately. At the reference pin, `webos_files.project_extension` accepts a single suffix such as `.myformat`. Registering all `.json` files for one app would be inappropriate.

## One-time downloads through the signed gateway

The [browser](../webos/index.mjs) sends `project-export` with the app resource, project ID and exact accepted revision through `files.request(operation, fields, null, true)`. The last argument requests a binary response. WebOS handles authentication and request signing.

The [server](../server/__init__.py) reopens that revision through the actor-scoped SQL wrapper. A stale request fails. For this small checklist, the handler creates UTF-8 text, duplicates a temporary file descriptor at offset zero and returns a binary `ReadResponse` with the byte count, output SHA-256 and source revision. The gateway streams the response, accounts for transfer limits, sets `Cache-Control: no-store` and closes the descriptor.

The Files client checks the response length and digest. The view also checks the returned revision, starts a browser download and revokes the temporary Blob URL. The downloaded text has its own digest because its bytes differ from the editable JSON. No permanent download path or public URL is needed.

The gateway can stream while the client still buffers the result in memory. Put explicit limits on conversion cost and output size for larger formats. Decide how to handle retries, cancellation, timeouts, temporary storage and cleanup before adding high-volume exports. Once downloaded, a file is under the user's control.

## Platform source map

| Look in the WebOS checkout | What to inspect |
| --- | --- |
| `platform/desktop/active-system/desktop-apps.js` | Workspace context, file picker, account validity |
| `platform/desktop/active-system/app.js` | File launch, window owner, binding, reuse and restore |
| `assembly/viewer/binary-studio.mjs` | Private project helper and file editor examples |
| `platform/storage/src/webos_storage/client.mjs` | Version, read, conditional write, signed request and binary integrity |
| `platform/storage/src/webos_storage/http.py` | Descriptor ownership, response headers, transfer limits and cancellation |
| `platform/storage/migrations/postgres/GENERATED-PROJECTS.md` | Generated representations, upload receipts and historical readers |
