"""Smoke test for the assembled desktop backend on the disposable Actions service."""

import os

import psycopg
from packages.main import accounts, catalog, initialize, sync

dsn = psycopg.conninfo.make_conninfo(os.environ["GITAPP_TEST_DSN"], dbname="gx_dev-gitapp")
with psycopg.connect(dsn) as db:
    assert not db.execute("SELECT to_regnamespace('gitapp')").fetchone()[0]
initialize.prepare(dsn)
initialize.prepare(dsn)
with psycopg.connect(dsn) as db:
    assert (
        db.execute("SELECT count(*) FROM pg_tables WHERE schemaname='gitapp'").fetchone()[0] == 19
    )

name = "fixture/selected"
sha = "a" * 40
ticket = dict(id=91001, number=1, state="open", title="Example", user=dict(id=99001, login="ci"))
responses = {
    "": dict(
        id=99002,
        name="selected",
        full_name=name,
        default_branch="main",
        owner=dict(id=99003, login="fixture"),
    ),
    "branches": [dict(name="main", commit=dict(sha=sha))],
    "commits": [dict(sha=sha, commit=dict(message="first"))],
    "pulls": [ticket],
    "issues": [dict(ticket, pull_request={}), dict(ticket, id=91002, number=2)],
}
calls = []


def request(path, params):
    assert path.startswith("repos/" + name)
    resource = path.removeprefix("repos/" + name).strip("/")
    calls.append(resource)
    return responses[resource]


for index in range(2):
    calls.clear()
    sync.sync_repository(dsn, accounts.GITHUB, "99002", name, request)
    data = catalog.read(dsn)
    (key,) = [k for k, row in data["repository"].items() if row["full_name"] == name]
    assert catalog.repository_counts(dsn, data)[key] == (1, 1)
    for table in ("branch", "commit", "issue", "pull_request"):
        assert sum(row["repository_id"] == key for row in data[table].values()) == 1
    assert calls.count("commits") == 1 - index
    print("Desktop pass", index + 1, "history reads", calls.count("commits"), "badges 1/1")
