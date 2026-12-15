# Run the checks locally

There are three levels. The first two work with this repository alone. The third needs access to an initialized WebOS source checkout. No test accepts a remote database URL.

## 1. Model and file tests

Use Node.js 24 from the template root. No installation step is needed.

```sh
node --test tests/lists.test.mjs
```

This checks JSON round trips, task limits, Unicode, invalid file paths, stale saves and lost responses.

## 2. Browser demo

Use Python 3.12 with Playwright and Chromium. The commands below use a new local virtual environment on Linux.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install playwright==1.56.0
python -m playwright install chromium
python tests/demo.py
```

The browser imports the sample, adds a task, saves and reimports a copy, downloads the checklist and checks that reload resets the demo. The test also checks that the server refuses repository metadata, tests and backend paths. The demo uses an in-memory host adapter.

## 3. Actual WebOS and PostgreSQL

This path builds the real Desktop, Files client, small viewer profile and signed gateway from a trusted local WebOS checkout. The browser uses native account registration. All test identities, sessions and files are disposable.

### Prerequisites

- A Linux non-root user, Git with SHA-256 support, Node.js 24, npm, Python 3.12 and the browser setup above.
- PostgreSQL 18 tools `initdb`, `pg_ctl`, `postgres` and `psql` on PATH. No existing server is needed.
- The WebOS parent at or containing commit `01f69992619c79bcdb42d89ebec3107f9e349808`, with the pinned npm workspaces, Desktop, terminal, Linux, weather, Ledger and backend components initialized locally. See [the assembly code](../integration/assemble.py) for the exact selection. A missing source object must be obtained through the normal component setup process.
- A committed SHA-256 checkout of this template. The script reads the current commit. It rejects uncommitted edits to the app or assembly code.

### Build and run

Set `WEBOS_SOURCE` to your own initialized checkout. Start in the template root with the Python environment active. Choose a fresh output directory on each build.

```sh
export WEBOS_SOURCE=/path/to/initialized/WebOS
mkdir -p .lab
python integration/assemble.py "$WEBOS_SOURCE" .lab/preview
python -m pip install -r .lab/preview/backend/backend-requirements.lock
python tests/qualify.py .lab/preview --screenshots .lab/screenshots
```

The build borrows Git objects through local shared clones. It edits only the disposable clones, removes their origin remotes, pins the template, runs npm with install scripts disabled and packages the viewer and backend separately. Keep the source checkouts available while using the fixture. npm, pip and browser installation may require dependency downloads.

The test checks bundle membership and hashes, creates a fresh cluster under a private `/tmp` directory, disables TCP for PostgreSQL and uses test-only Unix socket connections. It applies 17 Accounts, 11 Ledger, 58 Files and one app migration. It generates a temporary signing key and runs the development gateway on loopback. Only the fixture's test accounts receive preview grants. The browser, gateway, database and temporary account state are removed at the end of the run. The selected build directory and optional screenshots remain local.

### What to verify

| Scenario | Expected evidence |
| --- | --- |
| Packaging | Four viewer files including the platform helper, two backend files, matching source pin and SHA-256 receipts |
| Access | Direct preview asset blocked, launcher hidden before enrollment, signed commands refused before admission and after revocation |
| Editing | Creating a list, adding three tasks and checking one produces five revisions. The initial edition still reconstructs an empty list. |
| Files | Snapshot creation succeeds once. A collision preserves the file. Import creates a different project. Editing the copy leaves the original untouched. |
| Download | Exact checklist text, no-store response, matching output digest and source revision |
| Integrity | Invalid types, extra fields, excessive tasks, Unicode edge cases and title mismatches leave accepted rows unchanged |
| Concurrency | A second writer wins a conditional save. The stale view can rescue its draft separately. A lost success response is reconciled after one write. |
| Account boundaries | A different enrolled account cannot read, export or overwrite another account's data. A fresh sign-in by the owner reopens it. |
| Window behavior | Canceling a close preserves typed text. Reopening restores the list. A 375-pixel viewport has no horizontal overflow. |

The reference run used Chromium 141 and PostgreSQL 18.3. These are functional checks on a local viewer. They do not establish production capacity, compatibility with other browsers, or a successful live rollout.

<img src="mobile.png" alt="The local WebOS To Do view at 375 pixels wide" width="375">
