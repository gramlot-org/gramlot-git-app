import asyncio
import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import psycopg
import pytest

from gramlot_git_app.demo import demo_app
from gramlot_git_app.push import GitApp, ZERO
from gramlot_git_app.revision import git
from gramlot_git_app.web import StudioGit, Webhook
from test_model import database  # noqa: F401


def request(app, method, path, **options):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://test"
        ) as client:
            return await client.request(method, path, **options)

    return asyncio.run(run())


def test_fixture(tmp_path):
    app = demo_app(tmp_path)
    doc = json.loads((Path(__file__).parent / "fixtures/studio.json").read_text())
    assert app.head == doc
    assert "99" in (app.root / doc["path"]).read_text()
    views = StudioGit(app, None, "/app/source")
    assert "/app/source?" in request(views, "GET", "/git/").text
    args = doc.copy()
    del args["text"]
    assert request(views, "GET", "/git/source", params=args).json() == doc
    for invalid in [
        dict(path="../demo.py"),
        dict(sha=ZERO),
        dict(line=3),
        dict(repository_id="repo-b"),
    ]:
        assert request(views, "GET", "/git/source", params=args | invalid).status_code == 404


def test_push(database, tmp_path, monkeypatch):  # noqa: F811
    exercise_push(database, tmp_path, monkeypatch, Webhook)


def exercise_push(db_info, tmp_path, monkeypatch, ingress):
    _, dsn = db_info
    demo = demo_app(tmp_path)
    sha = demo.head["sha"]
    root = demo.root
    mirror = tmp_path / "mirror"
    git(root, "clone", "--mirror", str(root), str(mirror))
    with psycopg.connect(dsn) as db:
        for host, kind in [("a", "github"), ("b", "forgejo")]:
            monkeypatch.setenv("GITAPP_WEBHOOK_SECRET_" + host.upper(), host)
            db.execute(
                "INSERT INTO gitapp.git_host (id,description,url,type,webhook_secret_ref) VALUES (%s,%s,%s,%s,%s)",
                (host, host, "https://" + host, kind, host.upper()),
            )
            db.execute(
                "INSERT INTO gitapp.repository(id,git_host_id,github_id,webhook_sync) VALUES (%s,%s,42,true)",
                ("repo-" + host, host),
            )
    allowed = {"repo-a"}
    mirror_b = tmp_path / "mirror-b"
    git(root, "clone", "--mirror", str(root), str(mirror_b))
    config = tmp_path / "sage.json"
    service = GitApp(
        dsn, {"repo-a": mirror, "repo-b": mirror_b}, allowed.__contains__, sage_config=config
    )
    hooks = ingress(service)

    def send(host="a", delivery="one", secret=None, **updates):
        body = json.dumps(
            dict(repository={"id": 42}, ref="refs/heads/main", before=ZERO, after=sha) | updates
        ).encode()
        digest = hmac.digest((secret or host).encode(), body, "sha256").hex()
        prefix = "x-github-" if host == "a" else "x-forgejo-"
        signature = (
            {"x-hub-signature-256": "sha256=" + digest}
            if host == "a"
            else {"x-forgejo-signature": digest}
        )
        return request(
            hooks,
            "POST",
            "/hooks/" + host,
            headers={prefix + "event": "push", prefix + "delivery": delivery, **signature},
            content=body,
        ).status_code

    ping = b'{"repository":{"id":42}}'
    headers = {"x-github-event": "ping", "x-github-delivery": "check"}
    assert request(hooks, "POST", "/hooks/a", headers=headers, content=ping).status_code == 403
    headers["x-hub-signature-256"] = "sha256=" + hmac.digest(b"a", ping, "sha256").hex()
    assert request(hooks, "POST", "/hooks/a", headers=headers, content=ping).status_code == 200
    assert service.process_one() is None
    assert send(secret="bad") == 403
    assert send(repository={"id": 99}) == 403
    assert send(ref="refs/heads/../oops") == 400
    assert send(after="main") == 400
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(lambda _: send(), range(2))) == [200, 202]
    assert send("b") == 202
    service.mirrors["repo-a"] = tmp_path / "missing"
    assert service.process_one() is False
    service.mirrors["repo-a"] = mirror
    events = [service.process_one(), service.process_one()]
    assert {e["repository_id"] for e in events} == {"repo-a", "repo-b"}
    assert service.process_one() is None
    assert len(service.links()) == 1
    views = StudioGit(service, None)
    target = service.links()[0]
    del target["title"]
    target["line"] = 2
    assert request(views, "GET", "/git/source", params=target).json() == demo.head
    allowed.clear()
    assert not service.links()
    assert request(views, "GET", "/git/source", params=target).status_code == 404
    allowed.add("repo-a")
    git(root, "restore", "src/demo.py")
    git(root, "mv", "src/demo.py", "src/new.py")
    (root / "src/link").symlink_to("new.py")
    git(root, "add", "src/link")
    git(
        root,
        "-c",
        "user.name=A",
        "-c",
        "user.email=a@example.test",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-m",
        "rename",
    )
    new = git(root, "rev-parse", "HEAD").decode().strip()
    assert send(delivery="rename", before=sha, after=new) == 202
    result = service.process_one()
    assert dict(status="R", old_path="src/demo.py", path="src/new.py") in result["changes"]
    with pytest.raises(LookupError):
        service.source("repo-a", new, "src/link")
    assert send(delivery="late") == 202
    assert service.process_one()["superseded"]
    git(
        root,
        "-c",
        "user.name=A",
        "-c",
        "user.email=a@example.test",
        "tag",
        "-a",
        "v1",
        "-m",
        "release",
    )
    tag = git(root, "rev-parse", "v1").decode().strip()
    assert send(delivery="tag", ref="refs/tags/v1", after=tag) == 202
    assert service.process_one()["commit_sha"] == new
    with psycopg.connect(dsn) as db:
        assert db.execute(
            "SELECT commit_sha FROM gitapp.branch WHERE repository_id='repo-a'"
        ).fetchall() == [(new,)]
    git(root, "branch", "other")
    git(root, "switch", "other")
    git(root, "branch", "-D", "main")
    assert send(delivery="delete", before=new, after=ZERO) == 202
    assert service.process_one()["changes"][0]["status"] == "D"
    with psycopg.connect(dsn) as db:
        assert db.execute(
            "SELECT commit_sha FROM gitapp.branch WHERE repository_id='repo-a'"
        ).fetchone() == (None,)
    git(root, "branch", "main", sha)
    assert send(delivery="restore", after=sha) == 202
    assert service.process_one()["current"] == sha
    git(root, "branch", "-f", "main", new)
    assert send(delivery="advance", before=sha, after=new) == 202
    assert service.process_one()["current"] == new
    git(root, "branch", "-f", "main", sha)
    assert send(delivery="force", before=new, after=sha) == 202
    forced = service.process_one()
    assert forced["current"] == sha and forced["complete"]
    assert service.source("repo-a", new, "src/new.py", 2)["text"] == demo.head["text"]
    assert service.deliver_one("sage", lambda e: True) is None
    config.write_text(json.dumps({"profile": "sage", "hosts": {"https://b": {"42": "org/b"}}}))
    assert service.deliver_one("sage", lambda e: True) is None
    config.write_text(
        json.dumps(
            {
                "profile": "sage",
                "hosts": {"https://a": {"42": "org/a"}, "https://b": {"42": "org/b"}},
            }
        )
    )
    assert service.deliver_one("sage", lambda e: False) is False
    allowed.add("repo-b")
    for consumer in ("sage", "ci"):
        seen = {}

        def accept(event):
            if consumer == "sage":
                assert event["host"] == "https://" + event["host_id"]
                assert event["external_id"] == "42"
            else:
                assert "external_id" not in event
            seen[event["event_id"]] = event
            return True

        assert service.deliver_one(consumer, lambda event: False) is False
        while service.deliver_one(consumer, accept):
            pass
        assert len(seen) == (8 if consumer == "sage" else 9)
        assert any(e["kind"] == "tag" for e in seen.values()) == (consumer == "ci")
        assert service.deliver_one(consumer, accept) is None
