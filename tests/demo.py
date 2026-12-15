"""Verify the standalone demo without loading any WebOS packages or database."""

from pathlib import Path
from subprocess import Popen, PIPE
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    with Popen(["node", ROOT / "demo/serve.mjs"], stdout=PIPE, text=True) as server:
        try:
            origin = server.stdout.readline().strip()
            assert origin.startswith("http://127.0.0.1:")
            with sync_playwright() as engine:
                browser = engine.chromium.launch()
                page = browser.new_page(viewport={"width": 360, "height": 740})
                page.set_default_timeout(5000)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(origin)
                for path in ["/.git/config", "/server/__init__.py", "/.lab/", "/tests/lab.py"]:
                    assert page.request.get(origin + path).status == 404
                app = page.locator(".todo-example")
                expect(app.get_by_role("status")).to_have_text("No lists yet")
                page.on("dialog", lambda dialog: dialog.accept(dialog.default_value))
                app.get_by_text("Import from My Files").click()
                expect(app.get_by_role("checkbox")).to_have_count(3)
                expect(app.get_by_role("checkbox").first).to_be_checked()
                box = app.get_by_role("textbox")
                box.fill("New <task> & review")
                box.press("Enter")
                expect(app.get_by_role("checkbox")).to_have_count(4)
                app.get_by_text("Save copy to My Files").click()
                expect(app.get_by_role("status")).to_contain_text("Workshop prep.todo.json")
                app.get_by_text("Import from My Files").click()
                expect(app.locator("option")).to_have_count(2)
                with page.expect_download() as event:
                    app.get_by_text("Download text").click()
                assert "[ ] New <task> & review" in event.value.path().read_text()
                page.reload()
                expect(page.get_by_role("status")).to_have_text("No lists yet")
                assert not errors, errors
                browser.close()
        finally:
            server.terminate()
    print("PASS  Local demo, sample, edits, copy, import, download, reload reset and route limits")


if __name__ == "__main__":
    main()
