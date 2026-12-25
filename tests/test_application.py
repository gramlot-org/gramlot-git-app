"""The commands, the pages and the permissions of the Kajenn applications."""

import json
from functools import partial

import psycopg
import pytest
from kajenn import AsgiServer
from kajenn.config.templates import DefaultConfiguration
from kajenn.middleware import BaseMiddleware
from kajenn.session.avatar import Avatar

from gramlot_git_app import direct
from gramlot_git_app.application import READ, GitApplication
from gramlot_git_app.browser import create
from gramlot_git_app.browser_seed import seed
from running import call
from test_model import database  # noqa: F401


@pytest.fixture(scope="module")
def dsn(database):  # noqa: F811
    with psycopg.connect(database[1]) as db:
        seed(db)
    return database[1]


def rpc(app, method, **params):
    message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    return call(app, "POST", "/git/_meta/mcp", json=message).json()


def tool(app, name, **arguments):
    return rpc(app, "tools/call", name=name, arguments=arguments)["result"]["structuredContent"]


def as_reader(dsn, identity):
    """A site whose caller has the identity, not the local person."""

    class Access(BaseMiddleware):
        async def __call__(self, scope, receive, send):
            await self.app(dict(scope, auth=identity), receive, send)

    class Site(DefaultConfiguration):
        def applications_section(self, cfg):
            cfg.applications().application(
                code="git", mount="git", app_class=GitApplication, dsn=dsn
            ).request(body="raw")

    return AsgiServer(
        config=Site, middleware_registry={"access": Access}, middleware={"access": True}
    )


COMMANDS = {
    "git_tables",
    "git_records",
    "git_record",
    "git_event",
    "git_changes",
    "git_source",
    "git_event_retry",
    "git_process",
    "git_repository_update",
    "git_sync",
}


def test_permissions(dsn):
    app = partial(create, dsn)
    assert {t["name"] for t in rpc(app, "tools/list")["result"]["tools"]} == COMMANDS
    paths = call(app, "GET", "/git/_meta/api/schema_json").json()["paths"]
    assert {path.rsplit("/", 1)[-1] for path in paths} >= COMMANDS
    reader = partial(as_reader, dsn, Avatar("reader", [READ]))
    names = {t["name"] for t in rpc(reader, "tools/list")["result"]["tools"]}
    assert "git_records" in names and "git_event_retry" not in names
    assert "error" in rpc(
        reader, "tools/call", name="git_event_retry", arguments={"event_id": "report"}
    )
    assert call(reader, "GET", "/git/").status_code == 200
    unknown = partial(as_reader, dsn, None)
    assert call(unknown, "GET", "/git/").status_code == 401
    assert call(unknown, "GET", "/git/git_tables").status_code == 401
    assert not rpc(unknown, "tools/list")["result"]["tools"]
    foreign = {"origin": "https://foreign.example"}
    assert call(app, "POST", "/git/git_process", headers=foreign).status_code == 403
    assert call(app, "GET", "/git/", headers={"host": "foreign.example"}).status_code == 403


def test_read(dsn):
    app = partial(create, dsn)
    counts = {t["table"]: t["records"] for t in tool(app, "git_tables")["tables"]}
    assert len(counts) == 19 and counts["repository"] == 8 and counts["branch"] == 16
    page = tool(app, "git_records", table="branch", repository="portale", limit=1)
    assert page["total"] == 2 and len(page["records"]) == 1
    assert tool(app, "git_records", table="repository", query="FATTURE")["total"] == 1
    assert tool(app, "git_record", table="repository", key="portale")["related"]["branch"] == 2
    hosts = tool(app, "git_records", table="git_host")["records"]
    assert not {"token_ref", "webhook_secret_ref"} & hosts[0].keys()
    wrong = rpc(app, "tools/call", name="git_records", arguments={"table": "pg_user"})
    assert "Unknown table" in wrong["result"]["content"][0]["text"]
    assert (
        call(app, "GET", "/git/git_record", params=dict(table="issue", key="x")).status_code == 404
    )
    unknown = call(app, "GET", "/git/git_records", params={"table": "pg_user"})
    assert unknown.status_code == 400
    http = call(app, "GET", "/git/git_records", params={"table": "issue", "limit": 2})
    assert len(http.json()["records"]) == 2


def test_write(dsn, monkeypatch):
    app = partial(create, dsn)
    with psycopg.connect(dsn) as db:
        db.execute(
            "UPDATE gitapp.webhook_event SET processing='failed',attempts=5 WHERE id='report'"
        )
    assert tool(app, "git_event_retry", event_id="report")["processing"] == "pending"
    again = rpc(app, "tools/call", name="git_event_retry", arguments={"event_id": "report"})
    assert again["result"]["isError"]
    with psycopg.connect(dsn) as db:
        db.execute("UPDATE gitapp.webhook_event SET processing='demo' WHERE id='report'")
    changed = tool(app, "git_repository_update", repository_id="report", webhook_sync=True)
    assert changed["webhook_sync"] is True and changed["inactive"] is False

    sha = "a" * 40
    rows = {
        "": dict(
            id=101,
            name="report",
            full_name="atlante/report",
            default_branch="main",
            owner=dict(id=42, login="atlante"),
        ),
        "branches": [dict(name="release", commit=dict(sha=sha))],
        "pulls": [],
        "issues": [],
        "commits": [dict(sha=sha, commit=dict(message="first"))],
    }

    def fetch(base, path, params, *, token):
        assert base == "https://forgejo.example.test" and token == ""
        resource = path.removeprefix("repos/atlante/report").strip("/")
        return rows[resource] if params.get("page", 1) == 1 else []

    monkeypatch.setattr(direct, "fetch", fetch)
    assert tool(app, "git_sync", repository_id="report")["full_name"] == "atlante/report"
    names = tool(app, "git_records", table="branch", repository="report")["records"]
    assert "release" in json.dumps(names)
