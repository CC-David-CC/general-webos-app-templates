"""Build a local, account-gated WebOS fixture in a NEW directory.

Only disposable clones are edited. The caller supplies trusted, initialized
WebOS components. No credentials, deployment target or database are accepted.
"""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys

APP = Path(__file__).resolve().parents[1]
WEBOS = "01f69992619c79bcdb42d89ebec3107f9e349808"
URL = "https://github.com/CC-David-CC/general-webos-app-templates.git"


def git(directory, *args):
    return sp.check_output(["git", "--no-optional-locks", "-c", "core.hooksPath=/dev/null",
                            "-C", directory, *args], text=True).strip()


def clone(source, destination, pin):
    if not (source / ".git").exists():
        raise ValueError(f"Initialize the component at {source} first")
    # --shared borrows local immutable objects. Keep the source checkouts
    # available for the lifetime of this throwaway build.
    git(source, "clone", "--quiet", "--shared", "--no-checkout", str(source), str(destination))
    git(destination, "checkout", "--quiet", "--detach", pin)
    git(destination, "remote", "remove", "origin")
    if git(destination, "rev-parse", "HEAD") != pin:
        raise ValueError(f"Incorrect checkout for {destination}")


def commit(directory, *files):
    git(directory, "add", "--", *files)
    git(directory, "-c", "user.name=Local fixture", "-c", "user.email=fixture@example.invalid",
        "-c", "commit.gpgSign=false", "commit", "-qm", "Assemble disposable To Do preview")


def edit(path, *changes):
    source = path.read_text()
    for old, new in changes:
        if source.count(old) != 1:
            raise ValueError(f"Review integration point in {path}: {old}")
        source = source.replace(old, new)
    path.write_text(source)


def integrate_desktop(host):
    desktop = host / "platform/desktop"
    edit(desktop / "active-system/app.js",
         ("const integratedEditors = [", "const integratedEditors = [\n  ['todo-example','To Do','Office','document-editor'],"),
         ("const signedInMenuApps=new Set([", "const signedInMenuApps=new Set(['todo-example',"),
         ("if(app==='turnover'&&!signedInSubject())",
          "if(app==='todo-example'&&!signedInSubject()){feedback('Sign in to use To Do.');return null;}\n"
          "    if(app==='turnover'&&!signedInSubject())"),
         ("if(['account-management','webos-chat','remote-desktop','turnover',",
          "if(['todo-example','account-management','webos-chat','remote-desktop','turnover',"),
         ("if (['turnover','mailcraft','account-management',",
          "if (['todo-example','turnover','mailcraft','account-management',"),
         ("const life=[...Object.keys(drakonApps)", "const life=['todo-example',...Object.keys(drakonApps)"))
    commit(desktop, "active-system/app.js")
    catalog = host / "apps/launchers.json"
    data = json.loads(catalog.read_text())
    data["apps"].append({"id": "todo-example", "path": ["Office", "To Do"],
                         "guest": False, "source": "apps/todo-example"})
    catalog.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


VIEWER = """
if (flags['--todo-example'] !== undefined) {
  if (flags['--todo-example'] !== 'preview') throw Error('To Do requires preview mode.');
  const component = 'apps/todo-example';
  const pin = componentCommit(root, component, filesPreview ? ':' : 'HEAD');
  const repo = path.join(root, component);
  const git = (cwd, ...args) => execFileSync('git', ['-C', cwd, ...args]);
  if (git(repo, 'rev-parse', 'HEAD').toString().trim() !== pin) throw Error('To Do source pin mismatch');
  const files = [];
  for (const name of ['index.mjs', 'list.mjs', 'style.css']) {
    const bytes = git(repo, 'show', pin + ':webos/' + name);
    sourceInputs.set(component + '/webos/' + name, hash(bytes));
    files.push({name, bytes});
  }
  const helper = 'assembly/viewer/binary-studio.mjs';
  const bytes = git(root, 'show', 'HEAD:' + helper);
  sourceInputs.set(helper, hash(bytes));
  files.push({name: 'binary-studio.mjs', bytes});
  await registerFiles('todo-example', files, ['style.css']);
}
"""


def integrate_host(host, pin):
    lock = host / "component-sources.json"
    data = json.loads(lock.read_text())
    data["components"]["apps/todo-example"] = {"url": URL, "objectFormat": "sha256", "commit": pin}
    lock.write_text(json.dumps(data, indent=2) + "\n")
    with (host / ".gitignore").open("a") as ignore:
        ignore.write("\n/apps/todo-example/\n")

    scripts = host / "scripts"
    edit(scripts / "build_viewer.mjs",
         ("const knownFlags = [", "const knownFlags = ['--todo-example',"),
         ("for (const id of browserProjects) {", VIEWER + "\nfor (const id of browserProjects) {"),
         ("apps:apps.map(a=>a.id),guest:terminalEnabled",
          "apps:apps.map(a=>a.id),accountCanaries:flags['--todo-example']?['todo-example']:[],guest:terminalEnabled"))
    edit(scripts / "package_viewer_backend.py",
         ("for app, package in (", "for app, package in (\n            ('todo-example', 'webos_todo_example_backend'),"))
    # Only route after the existing preview guard. The SQL wrappers enforce
    # admission again. An unconfigured service cannot enable this app.
    edit(scripts / "run_development.py",
         ("*, accounting=None, records=None", "*, todo=None, accounting=None, records=None"),
         ("if not (monitor_enabled or", "if not (todo or monitor_enabled or"),
         ("            if resource in ('fleet',",
          "            if resource == 'todo-example' and todo is not None:\n"
          "                return todo(self.store, principal, request)\n"
          "            if resource in ('fleet',"),
         ("        gateway_type = compute_gateway_type(",
          "        todo = None\n"
          "        if postgres_admission and previews and 'todo-example' in previews.apps:\n"
          "            load_app('webos_todo_example_backend', 'todo-example')\n"
          "            from webos_todo_example_backend import dispatch as todo\n"
          "        gateway_type = compute_gateway_type("),
         ("accounting=accounting, records=records", "todo=todo, accounting=accounting, records=records"))
    commit(host, ".gitignore", "component-sources.json", "apps/launchers.json", "platform/desktop",
           "scripts/build_viewer.mjs", "scripts/package_viewer_backend.py", "scripts/run_development.py")


def assemble(webos, output):
    pin = git(APP, "rev-parse", "HEAD")
    if not re.fullmatch("[a-f0-9]{64}", pin):
        raise ValueError("This fixture exercises a SHA-256 app lock. See docs/integration.md for gitlinks.")
    if git(APP, "status", "--porcelain", "--", "server", "webos", "integration"):
        raise ValueError("Commit app and fixture changes before assembling a pin")
    output.mkdir(mode=0o700)
    host = output / "host"
    clone(webos, host, WEBOS)
    pins = json.loads(sp.check_output([sys.executable, "scripts/component_sources.py", "list"], cwd=host))
    # Use all npm workspaces plus the components needed by the pinned backend.
    paths = {p.removesuffix("/webos") for p in json.loads((host / "package.json").read_text())["workspaces"]}
    backend = (host / "scripts/package_viewer_backend.py").read_text()
    paths.update("apps/" + slug for slug in re.findall(r"\('([a-z-]+)', 'webos_.*_backend'", backend))
    paths.update(re.findall(r"'(apps/[a-z-]+)'", backend))
    paths.update(["apps/terminal", "apps/linux", "apps/pohoda", "platform/ledger"])
    for path in sorted(paths):
        clone(webos / path, host / path, pins[path]["commit"])
    clone(APP, host / "apps/todo-example", pin)
    integrate_desktop(host)
    integrate_host(host, pin)
    sp.run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=host, check=True)
    sp.run(["node", "scripts/build_viewer.mjs", "--profile", "files-preview",
            "--todo-example", "preview", "--output", output / "site"], cwd=host, check=True)
    sp.run([sys.executable, "scripts/package_viewer_backend.py", "--pinned-components",
            "--output", output / "backend", "--archive", output / "backend.tgz"], cwd=host, check=True)
    print("Local preview built from", pin)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("webos", type=Path, help="Initialized local WebOS checkout")
    parser.add_argument("output", type=Path, help="New private scratch directory")
    args = parser.parse_args()
    assemble(args.webos.resolve(strict=True), args.output.absolute())
