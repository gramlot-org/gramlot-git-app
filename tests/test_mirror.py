"""The first load from the clone, then the updates from the webhooks."""

import hmac
import json

import psycopg
import pytest

from gramlot_git_app import direct
from gramlot_git_app.browser import create
from gramlot_git_app.demo import demo_app
from gramlot_git_app.push import ZERO, GitApp
from gramlot_git_app.revision import git
from running import call
from test_model import database  # noqa: F401

API = "https://api.github.com"
TICKET = dict(
    id=8800000001,
    number=7,
    title="First",
    body="Text",
    state="open",
    updated_at="2026-12-01T10:00:00Z",
    user=dict(id=5, login="sam", type="User"),
)


def commit(root, message):
    git(root, "-c", "user.name=Ann", "-c", "user.email=ann@example.test", "-c",
        "commit.gpgsign=false", "commit", "--allow-empty", "-m", message)  # fmt: skip
    return git(root, "rev-parse", "HEAD").decode().strip()


def test_clone_then_webhooks(database, tmp_path, monkeypatch):  # noqa: F811
    _, dsn = database
    root = demo_app(tmp_path).root
    second = commit(root, "Second\n\nWith a body")
    git(root, "branch", "feature")
    clone = tmp_path / "clone"
    git(root, "clone", "--mirror", str(root), str(clone))
    monkeypatch.setenv("GITAPP_WEBHOOK_SECRET_M", "secret")
    with psycopg.connect(dsn) as db:
        db.execute(
            """INSERT INTO gitapp.git_host (id,description,url,type,webhook_secret_ref)
            VALUES ('mirror','M',%s,'github','M')""",
            (API,),
        )
        db.execute(
            """INSERT INTO gitapp.repository
            (id,git_host_id,github_id,name,full_name,default_branch,webhook_sync)
            VALUES ('repo-m','mirror',77,'repo','org/repo','main',true)"""
        )
    service = GitApp(dsn, {"repo-m": clone}, {"repo-m"}.__contains__)

    def rows(query):
        with psycopg.connect(dsn) as db:
            return db.execute(query).fetchall()

    def histories():
        return dict(
            rows("""SELECT b.name,count(*) FROM gitapp.branch b
            JOIN gitapp.branch_commit bc ON bc.branch_id=b.id
            WHERE b.repository_id='repo-m' GROUP BY b.name""")
        )

    def send(event, delivery, **data):
        body = json.dumps(dict(repository={"id": 77}, **data)).encode()
        headers = {
            "x-github-event": event,
            "x-github-delivery": delivery,
            "x-hub-signature-256": "sha256=" + hmac.digest(b"secret", body, "sha256").hex(),
        }
        path = "/hooks/mirror"
        return call(
            lambda: create(service=service), "POST", path, headers=headers, content=body
        ).status_code

    # The clone gives all the branches and commits. The second load has nothing to do.
    assert service.load("repo-m") == ["feature", "main"]
    assert service.load("repo-m") == []
    count = len(git(root, "rev-list", "main").split())
    assert histories() == {"feature": count, "main": count}
    query = f"SELECT author_name,message FROM gitapp.\"commit\" WHERE sha='{second}'"
    assert rows(query) == [("Ann", "Second\n\nWith a body\n")]

    # A push fetches the clone. Only its branch moves.
    third = commit(root, "Third")
    assert send("push", "p1", ref="refs/heads/main", before=second, after=third) == 202
    assert service.process_one()["current"] == third
    assert histories() == {"feature": count, "main": count + 1}
    git(root, "reset", "--hard", second)
    assert send("push", "p2", ref="refs/heads/main", before=third, after=second) == 202
    assert service.process_one()["current"] == second
    assert histories() == {"feature": count, "main": count}
    git(root, "branch", "-D", "feature")
    assert send("push", "p3", ref="refs/heads/feature", before=second, after=ZERO) == 202
    assert service.process_one()["current"] == ZERO
    assert histories() == {"main": count}

    # Issues and pull requests come from their events.
    pull = TICKET | dict(id=8800000002, number=8, head=dict(ref="fix", sha=third), draft=False)
    assert send("issues", "i1", action="opened", issue=TICKET) == 202
    assert send("pull_request", "r1", action="opened", pull_request=pull) == 202
    assert service.process_one()["title"] == "First"
    assert service.process_one()["number"] == 8
    late = TICKET | dict(title="Late", updated_at="2026-11-01T10:00:00Z")
    closed = TICKET | dict(title="Done", state="closed", updated_at="2026-12-02T10:00:00Z")
    merged = pull | dict(state="closed", merged=True, updated_at="2026-12-02T10:00:00Z")
    for number, data in enumerate((closed, late)):
        assert send("issues", f"i2{number}", action="edited", issue=data) == 202
    assert send("pull_request", "r2", action="closed", pull_request=merged) == 202
    assert "superseded" not in service.process_one()
    assert service.process_one()["superseded"]
    assert service.process_one()
    issue = "SELECT title,state FROM gitapp.issue WHERE repository_id='repo-m'"
    assert rows(issue) == [("Done", "closed")]
    assert rows(
        "SELECT state,merged,head_ref FROM gitapp.pull_request WHERE repository_id='repo-m'"
    ) == [("closed", True, "fix")]
    # The queue keeps no text of a processed ticket, and links to its record.
    assert not rows("SELECT 1 FROM gitapp.webhook_event WHERE normalized LIKE '%\"item\"%'")
    linked = "SELECT count(*) FROM gitapp.webhook_event WHERE issue_id IS NOT NULL"
    assert rows(linked) == [(2,)]
    assert send("issues", "bad1", action="opened", issue={"id": 1}) == 400
    assert send("issues", "bad2", action="opened", issue=TICKET | {"id": "x"}) == 400
    assert send("release", "bad3", action="published") == 400
    assert service.deliver_one("ci", lambda e: e["kind"] == "push")
    assert send("issues", "i3", action="deleted", issue=TICKET) == 202
    assert service.process_one()
    assert rows(issue) == [("Done", None)]

    # The first load of the tickets reads only three resources of the API.
    calls = []
    info = dict(id=77, name="repo", full_name="org/repo", default_branch="main")

    def fetch(base, path, params, token=""):
        calls.append(path.removeprefix("repos/org/repo").strip("/"))
        return {
            "": info | {"owner": {"id": 2, "login": "org"}},
            "pulls": [merged],
            "issues": [closed | {"id": 8800000003, "number": 9}],
        }[calls[-1]]

    monkeypatch.setattr(direct, "fetch", fetch)
    app = lambda: create(service=service)  # noqa: E731
    result = call(app, "POST", "/git/git_sync", json={"repository_id": "repo-m"})
    assert result.status_code == 200, result.text
    assert calls == ["", "pulls", "issues"]
    assert histories() == {"main": count}
    assert rows("SELECT count(*) FROM gitapp.issue WHERE repository_id='repo-m'") == [(2,)]
    with psycopg.connect(dsn) as db:
        db.execute("UPDATE gitapp.repository SET inactive=true WHERE id='repo-m'")
    with pytest.raises(PermissionError):
        service.load("repo-m")
