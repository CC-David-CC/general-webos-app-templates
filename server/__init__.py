"""Small app-owned extension to the WebOS signed Files gateway."""

import base64
import hashlib
import json
import os
import re
import tempfile
from uuid import UUID

from webos_storage.http import ReadResponse
from webos_storage.policy import Denied, exact

MAX_BYTES = 512 * 1024
FIELDS = {
    "project-list": ("after",),
    "project-open": ("project", "expectedRevision"),
    "project-save": ("project", "expectedRevision", "title", "data"),
    "project-export": ("project", "expectedRevision"),
}


def identifier(value):
    try:
        if isinstance(value, str) and str(UUID(value)) == value:
            return value
    except ValueError:
        pass
    raise Denied("Invalid list identifier")


def receipt(row):
    item, title, revision, digest, size = row[:5]
    return dict(id=str(item), title=title, acceptedRevision=revision, sha256=digest, bytes=size)


def checklist(row):
    """The gateway closes the duplicated descriptor after the private response."""
    document = json.loads(row[5])
    lines = [document["title"], ""]
    for task in document["tasks"]:
        lines.append(("[x] " if task["done"] else "[ ] ") + task["text"])
    data = ("\n".join(lines) + "\n").encode("utf-8")
    digest = hashlib.sha256(data).hexdigest()
    with tempfile.TemporaryFile() as output:
        output.write(data)
        output.seek(0)
        return ReadResponse(os.dup(output.fileno()), len(data), digest, binary=True, revision=row[2])


def dispatch(store, principal, request):
    """Called after gateway authentication. Never take an owner from the client."""
    op = request.get("operation")
    if (principal.kind != "registered" or request.get("resource") != "todo-example"
            or not isinstance(op, str) or op not in FIELDS):
        raise Denied("Unavailable list operation")
    exact(request, ("resource", "operation", *FIELDS[op]))

    if op == "project-list":
        after = request["after"]
        with store.tree(principal) as db:
            rows = db.execute("SELECT * FROM webos_todo_example.list_projects(%s)",
                              (None if after is None else identifier(after),)).fetchall()
        return {"projects": [receipt(row) for row in rows[:64]],
                "next": str(rows[63][0]) if len(rows) > 64 else None}

    item = identifier(request["project"])
    expected = request["expectedRevision"]
    if expected is not None or op == "project-export":
        if not isinstance(expected, str) or not re.fullmatch(re.escape(item) + r"\.[1-9][0-9]{0,18}", expected):
            raise Denied("Expected a revision of this list")

    if op != "project-save":
        with store.tree(principal) as db:
            row = db.execute("SELECT * FROM webos_todo_example.open_project(%s, %s)",
                             (item, expected)).fetchone()
        if op == "project-export":
            return checklist(row)
        return {**receipt(row), "data": base64.b64encode(row[5]).decode("ascii")}

    title, encoded = request["title"], request["data"]
    if not isinstance(title, str) or title != title.strip() or not 1 <= len(title) <= 80:
        raise Denied("Invalid list name")
    if not isinstance(encoded, str) or not 0 < len(encoded) <= 4 * ((MAX_BYTES + 2) // 3):
        raise Denied("Invalid list size")
    try:
        payload = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise Denied("Invalid list encoding") from None
    if not 0 < len(payload) <= MAX_BYTES:
        raise Denied("Invalid list size")
    with store.mutation(principal) as db:
        row = db.execute("SELECT * FROM webos_todo_example.save_project(%s, %s, %s, %s)",
                         (item, title, expected, payload)).fetchone()
    if store.on_project_activity:
        store.on_project_activity(principal)
    return receipt(row)
