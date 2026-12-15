"""Exercise the actual desktop, signed gateway and disposable PostgreSQL cluster."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import secrets
import subprocess as sp

from playwright.sync_api import expect, sync_playwright

from lab import lab

TITLE = "Workshop prep"
TASKS = ["Book a meeting room", "Print the agenda", "Check the projector & audio"]
SNAPSHOT = "Documents/Workshop prep.todo.json"


def verify_bundle(build):
    backend = json.loads((build / "backend/backend-release.json").read_bytes())
    viewer = json.loads((build / "site/assets/desktop/apps.json").read_bytes())
    host = build / "host"
    component = "apps/todo-example"
    pin = backend["components"][component]
    assert backend["lockedSources"][component]["commit"] == pin
    assert backend["sourceObjectFormats"][component] == "sha256"
    assert sp.check_output(["git", "-C", host / component, "rev-parse", "HEAD"], text=True).strip() == pin

    app, = [row for row in viewer["apps"] if row["id"] == "todo-example"]
    assert set(app["files"]) == {"index.mjs", "list.mjs", "style.css", "binary-studio.mjs"}
    folder = (build / "site" / app["path"]).parent
    assert {entry.name for entry in folder.iterdir()} == set(app["files"])
    for name, info in app["files"].items():
        source = host / ("assembly/viewer" if name == "binary-studio.mjs" else component + "/webos") / name
        data = (folder / name).read_bytes()
        assert data == source.read_bytes()
        assert (len(data), hashlib.sha256(data).hexdigest()) == (info["bytes"], info["sha256"])
    package = "webos_todo_example_backend/"
    entries = {row["path"]: row for row in backend["files"] if row["path"].startswith(package)}
    assert set(entries) == {package + "__init__.py", package + "migrations/001_todo.psql"}
    for name, info in entries.items():
        data = (build / "backend" / name).read_bytes()
        assert data == (host / component / "server" / name.removeprefix(package)).read_bytes()
        assert (len(data), hashlib.sha256(data).hexdigest()) == (info["bytes"], info["sha256"])
    print("PASS  Viewer and server packages match the same source pin and allowlists")
    return app["path"]


def button(view, name):
    return view.get_by_role("button", name=name, exact=True)


def field(view, name):
    return view.get_by_role("textbox", name=name, exact=True)


def sign_in(page, origin, username, password, register=True):
    page.set_default_timeout(8000)
    page.goto(origin)
    button(page, "Session: Anon").click()
    action = "Register" if register else "Sign in"
    button(page, action).click()
    field(page, "Username").fill(username)
    field(page, "Password").fill(password)
    if register:
        field(page, "Confirm password").fill(password)
    button(page, action).click()
    expect(button(page, "Session: " + username)).to_be_visible(timeout=15000)


def menu(page):
    button(page, "Applications").click()
    page.get_by_role("menuitem", name="Office", exact=True).hover()
    expect(page.get_by_role("menu", name="Office", exact=True)).to_be_visible()
    return page.get_by_role("menuitem", name="To Do", exact=True)


def admit(page, db, username):
    db.execute("""INSERT INTO webos_files.app_preview(app, subject)
                  SELECT 'todo-example', subject FROM webos_identity.account WHERE username=%s""", (username,))
    page.evaluate("refreshPreviewApps()")


def launch(page):
    menu(page).click()
    app = page.locator(".todo-example")
    idle(app)
    return app


def idle(app):
    expect(app).to_have_attribute("aria-busy", "false")


def inspect(app):
    idle(app)
    return app.evaluate("el => el.closest('.window').appView.inspect()")


def add(app, text):
    box = field(app, "New task")
    box.fill(text)
    box.press("Enter")
    idle(app)


def signed(page, op, **fields):
    """Use the same authenticated service as a mounted window, including negative tests."""
    return page.evaluate("""async ([op, fields]) => {
        const {files} = await serverFileContext();
        try {
          return await files.request(op, {resource: 'todo-example', ...fields}, null, op === 'project-export');
        } catch (e) { return {status: e.status}; }
    }""", [op, fields])


def payload(document):
    return base64.b64encode(json.dumps(document, ensure_ascii=False).encode()).decode()


def verify_db(db, item):
    revisions = db.execute("""
        SELECT ordinal, digest, export_size, webos_files.revision_bytes(subject,id,ordinal)
          FROM webos_files.revision WHERE id=%s AND codec='todo-example/1' ORDER BY ordinal
    """, (item,)).fetchall()
    assert [row[0] for row in revisions] == list(range(1, 6))
    for _, digest, size, data in revisions:
        assert (hashlib.sha256(data).hexdigest(), len(data)) == (digest, size)
    first, latest = json.loads(revisions[0][3]), json.loads(revisions[-1][3])
    assert first == {"title": TITLE, "tasks": []}
    assert latest == {"title": TITLE, "tasks": [{"text": t, "done": i == 0} for i, t in enumerate(TASKS)]}
    assert db.execute("SELECT count(*) FROM webos_todo_example.task WHERE item=%s", (item,)).fetchone() == (9,)
    assert db.execute("SELECT count(*) FROM webos_files.location WHERE id=%s", (item,)).fetchone() == (0,)
    assert db.execute("""SELECT
        has_table_privilege('demo_files','webos_todo_example.task','SELECT'),
        has_table_privilege('demo_files','webos_todo_example.list_version','INSERT'),
        has_function_privilege('demo_files','webos_todo_example.cleanup(text,uuid)','EXECUTE'),
        has_function_privilege('demo_files','webos_todo_example.read_v1(text,uuid,bigint)','EXECUTE'),
        has_function_privilege('demo_files','webos_todo_example.open_project(uuid,text)','EXECUTE')
    """).fetchone() == (False, False, False, False, True)
    assert not db.execute("SELECT 1 FROM webos_files.released_app WHERE app='todo-example'").fetchone()
    print("PASS  Ordered app rows, immutable revision bytes, digests, sizes and restricted grants")
    return latest


def check_files(page, app, item, latest):
    for attempt in range(2):
        button(app, "Save copy to My Files").click()
        button(page, "Open folder Documents").click()
        button(page, "Use this folder").click()
        button(page, "Save").click()
        idle(app)
        expect(app.get_by_role("status")).to_contain_text("already exists" if attempt else SNAPSHOT)
        assert inspect(app)["id"] == item
    info = page.evaluate("""async path => {
        const {files} = await serverFileContext();
        const result = await files.read(path);
        return {doc: JSON.parse(new TextDecoder().decode(result.data)), revision: result.acceptedRevision};
    }""", SNAPSHOT)
    assert info["doc"] == latest and info["revision"].endswith(".1")

    with page.expect_download() as event, page.expect_response(
        lambda r: r.url.endswith("/gateway/use") and r.request.post_data_json.get("operation") == "project-export"
    ) as response:
        button(app, "Download text").click()
    downloaded = event.value.path().read_bytes()
    headers = response.value.headers
    assert downloaded.decode() == TITLE + "\n\n[x] " + "\n[ ] ".join(TASKS) + "\n"
    assert headers["x-codi-file-sha256"] == hashlib.sha256(downloaded).hexdigest()
    assert headers["x-codi-file-revision"] == inspect(app)["acceptedRevision"]
    assert headers["cache-control"] == "no-store" and event.value.suggested_filename == "checklist.txt"

    button(app, "Import from My Files").click()
    button(page, "Open folder Documents").click()
    button(page, "Choose file " + Path(SNAPSHOT).name).click()
    copy = inspect(app)
    assert copy["id"] != item and copy["acceptedRevision"] == copy["id"] + ".1"
    assert sorted(app.locator("option").all_text_contents()) == [TITLE, TITLE + " (2)"]
    button(app, "Rename").click()
    field(page, "List name").fill("Workshop copy")
    button(page, "Rename").last.click()
    idle(app)
    button(app, "Remove " + TASKS[-1]).click()
    idle(app)
    expect(app.get_by_role("checkbox")).to_have_count(2)
    app.get_by_role("combobox").select_option(value=item)
    idle(app)
    expect(app.get_by_role("checkbox")).to_have_count(3)
    expect(app.get_by_role("checkbox").first).to_be_checked()
    print("PASS  My Files create-only copy, collision, import, independent edits and signed text download")


def check_requests(page, db, item, revision, latest):
    def save(doc, title=TITLE):
        return signed(page, "project-save", project=item, title=title, expectedRevision=revision, data=payload(doc))

    assert save(latest)["acceptedRevision"] == revision
    assert signed(page, "project-export", project=item, expectedRevision=None)["status"] == 403
    assert signed(page, "project-list", after=None, owner="someone")["status"] == 403
    for malformed in [dict(latest, extra=1), dict(latest, tasks=[{"text": "x", "done": "false"}]),
                      dict(latest, tasks=[{"text": "\u00a0", "done": True}]),
                      dict(latest, tasks=[{"text": "a\u2028b", "done": False}]),
                      dict(latest, tasks=latest["tasks"] * 84)]:
        assert save(malformed)["status"] == 403
    assert save(dict(latest, title="Mismatch"))["status"] == 403
    assert db.execute("SELECT count(*) FROM webos_todo_example.list_version WHERE item=%s", (item,)).fetchone() == (5,)
    print("PASS  No-op save, malformed data, extra fields, title mismatch and rollback")

    # Simulate a second editor saving a newer version. Preserve the local change
    # as a separate project after the stale conditional write is refused.
    newer = dict(latest, tasks=latest["tasks"] + [{"text": "Another editor", "done": False}])
    accepted = save(newer)
    assert accepted["acceptedRevision"] != revision
    assert signed(page, "project-export", project=item, expectedRevision=revision)["status"] == 409
    app = page.locator(".todo-example")
    add(app, "My unsaved task")
    assert inspect(app)["dirty"]
    expect(app.get_by_role("status")).to_contain_text("changed elsewhere")
    button(app, "Save as new list").click()
    assert inspect(app)["id"] != item
    expect(app.get_by_role("checkbox", name="My unsaved task")).to_be_visible()
    remote = signed(page, "project-open", project=item, expectedRevision=accepted["acceptedRevision"])
    assert json.loads(base64.b64decode(remote["data"])) == newer
    print("PASS  Stale export and save refused, local draft rescued, remote changes retained")


def lost_response(page, app):
    committed = []

    def intercept(route):
        if route.request.post_data_json.get("operation") == "project-save":
            response = route.fetch()
            committed.append(response.status)
            route.abort("failed")  # The actual signed save succeeded but its reply was lost.
        else:
            route.continue_()

    page.route("**/gateway/use", intercept)
    try:
        add(app, "After a lost reply")
        assert committed == [200] and not inspect(app)["dirty"]
        expect(app.get_by_role("status")).to_have_text("Saved privately")
    finally:
        page.unroute("**/gateway/use", intercept)
    print("PASS  Lost response reconciled without repeating the mutation")


def exercise(browser, origin, db, screenshots, asset):
    password = secrets.token_urlsafe(14)
    page = browser.new_page(viewport={"width": 1100, "height": 780})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    assert page.request.get(origin + "/" + asset).status == 403
    sign_in(page, origin, "alex", password)
    expect(menu(page)).to_have_count(0)
    page.keyboard.press("Escape")
    assert signed(page, "project-list", after=None)["status"] == 403
    admit(page, db, "alex")
    app = launch(page)
    expect(app.get_by_role("status")).to_have_text("No lists yet")
    button(app, "New list").click()
    field(page, "List name").fill(TITLE)
    button(page, "Create").click()
    idle(app)
    for text in TASKS:
        add(app, text)
    app.get_by_role("checkbox").first.check()
    state = inspect(app)
    item, revision = state["id"], state["acceptedRevision"]
    assert revision == item + ".5" and not state["dirty"]
    print("PASS  Account preview enrollment, Office launcher, create, Enter to add, complete")
    latest = verify_db(db, item)

    if screenshots:
        screenshots.mkdir(exist_ok=True)
        app.locator(".todo-page").screenshot(path=screenshots / "desktop.png")
    page.set_viewport_size({"width": 375, "height": 730})
    expect(app).to_have_css("width", "375px")
    assert app.evaluate("el => el.scrollWidth <= el.clientWidth")
    if screenshots:
        app.screenshot(path=screenshots / "mobile.png")
    page.set_viewport_size({"width": 1100, "height": 780})
    field(app, "New task").fill("Unsubmitted")
    button(page, "Close").click()
    button(page, "Cancel").click()
    expect(field(app, "New task")).to_have_value("Unsubmitted")
    field(app, "New task").fill("")
    button(page, "Close").click()
    expect(app).to_have_count(0)
    app = launch(page)
    assert inspect(app)["acceptedRevision"] == revision
    print("PASS  Narrow layout, close cancellation, teardown and reopen")
    check_files(page, app, item, latest)
    check_requests(page, db, item, revision, latest)
    lost_response(page, app)

    other = browser.new_page()
    sign_in(other, origin, "blair", secrets.token_urlsafe(14))
    admit(other, db, "blair")
    assert signed(other, "project-list", after=None) == {"projects": [], "next": None}
    for op, token in [("project-open", None), ("project-export", revision)]:
        assert signed(other, op, project=item, expectedRevision=token)["status"] == 404
    assert signed(other, "project-save", project=item, expectedRevision=revision, title=TITLE, data=payload(latest))["status"] == 404
    assert signed(other, "read", resource="my-files", path=SNAPSHOT)["status"] == 404
    db.execute("""DELETE FROM webos_files.app_preview WHERE app='todo-example'
                  AND subject=(SELECT subject FROM webos_identity.account WHERE username='blair')""")
    assert signed(other, "project-list", after=None)["status"] == 403
    other.close()
    print("PASS  Second account cannot read, export or overwrite the first account's data, revocation works")

    reopened = browser.new_page()
    sign_in(reopened, origin, "alex", password, register=False)
    reopened.evaluate("refreshPreviewApps()")
    view = launch(reopened)
    view.get_by_role("combobox").select_option(value=item)
    idle(view)
    expect(view.get_by_role("checkbox", name="Another editor")).to_be_visible()
    assert not errors, errors
    print("PASS  New browser session restores the accepted project from PostgreSQL")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Run without Python optimization so all assertions execute")
    build = args.build.resolve(strict=True)
    entry = verify_bundle(build)
    with lab(build) as (origin, db, _), sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            print("Chromium", browser.version, "PostgreSQL", db.info.server_version)
            exercise(browser, origin, db, args.screenshots, entry)
        finally:
            browser.close()
    print("PASS  Local browser, gateway and temporary database stopped")
