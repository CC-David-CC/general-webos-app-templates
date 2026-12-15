# WebOS app templates

**To Do** is a small application you can copy to start a WebOS integration. It shows how to open a window, save a private project, exchange files and download a report. Each part has a working example and notes on when you need it.

This repository contains source and tests. It installs nothing on a WebOS service, enrolls no real accounts and has no deployment workflow.

![To Do running inside a local WebOS preview with three tasks and one completed](docs/desktop.png)

## Try it locally

With Node.js 24, run the following from this repository. There is no npm install for the demo.

```sh
node demo/serve.mjs
```

Open the loopback address it prints. Choose **Import from My Files**, accept `workshop.todo.json`, add a task with Enter and check it off. Try **Save copy to My Files**, then **Download text**. Stop the server with Ctrl+C.

The demo loads the same UI as WebOS. A [small adapter](demo/adapter.mjs) simulates the host, private lists and My Files in memory. Reloading clears them. The downloaded text file stays on your computer. The demo has no login, signing service, database or external network dependency.

## Start with the right storage model

| What your app needs | Start here |
| --- | --- |
| A tool such as a calculator | [Window, launcher and lifecycle](docs/integration.md) |
| A document that people open, rename and move in My Files | [File-backed editing and associations](docs/files.md#when-the-file-is-the-project) |
| A private catalog of projects with structured records | [PostgreSQL and accepted revisions](docs/postgres.md) |
| An import, independent copy or one-time download | [Files and exports](docs/files.md) |
| A way to check the real integration without a live site | [Local qualification](docs/testing.md) |
| A future preview, release or rollback plan | [Operator notes](docs/release.md) |

## What to copy

| Source | Responsibility |
| --- | --- |
| [webos/index.mjs](webos/index.mjs) and [style.css](webos/style.css) | WebOS API 2 view, session checks, prompts, dirty state, recovery and file actions |
| [webos/list.mjs](webos/list.mjs) | Domain model, validation, file paths and uncertain-save handling |
| [server/](server/) | Optional signed commands and a versioned relational project codec |
| [integration/assemble.py](integration/assemble.py) | Worked host changes applied only to new, disposable local clones |
| [examples/workshop.todo.json](examples/workshop.todo.json) | A portable sample containing just the document |
| [tests/](tests/) | Standalone checks and tests against a real local WebOS desktop and PostgreSQL |

For a new app, choose a new ID, replace the list model and keep only the storage paths you need. The repository root is the example component. The WebOS build includes the three files in `webos/` and the platform's project helper. The standalone demo and test harness stay out of the app bundle.
