# Planning a future WebOS release

**Documentation only.** This template has no deployment target or database credentials. Publishing its source to GitHub creates no WebOS launcher, service, account enrollment or database connection. The local assembly intentionally builds a development-only viewer. Keep its test issuer, preview server, database, cloned host, receipts and archives in the local test environment.

## 1. Agree on what would ship

Choose the app ID and owner, eligible users, supported browsers, guest behavior, data model, retention and recovery expectations. Specify the behavior of Save, Save As, export and import. Decide whether any file association is needed. Identify the people responsible for migrations, monitoring, data recovery and release approval.

Capture the app, Desktop and parent commits. Include dependency locks, immutable component pins, viewer inventory, backend release metadata, migration checksums and acceptance evidence. Verify both the browser bundle and backend package come from the same app pin. Publish only intended client assets through the host.

## 2. Prepare an isolated candidate

- Build the maintained WebOS release profile with the new component. Preserve the other installed apps, account services, file associations, cache rules and version receipts. The reduced `files-preview` profile is for testing.
- For a file-only app, reuse the signed Files service. For an app with private projects, review [PostgreSQL setup](postgres.md) with the platform operator. Confirm a tested backup and restore of the database, private gateway state, issuer bindings and any associated content store before applying schema changes.
- Use the environment's existing issuer and scoped Files service. At the reference pin, the development harness exposes `--postgres-service`, `--postgres-issuer-dir`, `--postgres-homes-service`, `--postgres-file-tree` and `--postgres-admission`. These identify the corresponding dependencies for the managed service. Use the site's normal secrets and service configuration outside source control. Never hand the gateway the migration owner role.
- Apply reviewed, forward-compatible migrations before routing new commands. Check restricted role grants, previous readers, schema versions and app availability. Plan backfills separately and rehearse with synthetic data.

## 3. Restrict a preview

At the reference pin, a designated-account preview requires agreement between the built viewer's `apps` and `accountCanaries`, the gateway's `WEBOS_ACCOUNT_CANARIES` and admission rows in `webos_files.app_preview`. Preserve unrelated entries. The profile must disable offline caching for the preview. Enroll only approved immutable account subjects. Do not make a global release grant during this phase.

Use the platform's protected preview asset route. Check both the unscoped asset path and signed commands from an unenrolled account. Verify launch, close, fresh-session restore, editing, Files access, quota errors, revocation and recovery on the intended devices. The [local suite](testing.md) covers the core paths. Add representative project sizes, load, accessibility, backup restore and account retirement checks for the candidate.

## 4. Promote only with a separate release decision

The sample gateway route is **preview-only**. A permanent integration needs an intentionally registered resource handler in the maintained gateway, with the same authenticated dispatch and database admission checks. Simply removing the preview setting disables the example handler.

Coordinate the compatible viewer, gateway and database transition. At this platform pin, `webos_files.released_app` records availability to eligible registered accounts, including future accounts. Moving an app out of the preview set requires updating the viewer profile and gateway configuration together. Keep owner checks, operation permissions and signed downloads in force. Verify from an eligible account, an unrelated account and a guest. Remove temporary grants when they are no longer needed.

Monitor failed launches, rejected saves by status, conflict rates, latency, per-account storage, history growth and failed exports. Log identifiers only as needed by operational policy. Exclude document contents, signed requests, credentials and private file paths from routine diagnostics.

## 5. Contain and roll back

If data integrity or access checks fail, stop new writes and restrict admission first. Revoke any broad release grant and check remaining preview grants. Restore the last compatible viewer, backend and profile as a set. Verify cached and newly opened windows, manual signed requests and fresh login.

Preserve accepted revisions and the codecs needed to read them. Leave additive schema changes in place when older code can tolerate them. Never drop project tables or replay bootstrap migrations as a routine rollback. If recovery requires restoring data, restore a consistent checkpoint of all bound services, reconcile later writes and validate representative revision digests before reopening access.
