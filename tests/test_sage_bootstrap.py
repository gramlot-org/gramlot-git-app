import hmac
import json
from pathlib import Path

import psycopg
import pytest

from gramlot_git_app import sage
from gramlot_git_app.demo import demo_app
from gramlot_git_app.push import ZERO
from gramlot_git_app.revision import git


def test_bootstrap(empty_dsn, tmp_path, monkeypatch):
    demo = demo_app(tmp_path)
    source = Path(__file__).parents[1] / "deploy" / "sage"
    root = tmp_path / "mirrors"
    profile = tmp_path / "profile"
    profile.mkdir()
    (profile / "sage.json").write_bytes((source / "sage.json").read_bytes())
    rows = sage._inventory(source)
    for row in rows:
        row["sha"] = demo.head["sha"]
    (profile / "inventory.json").write_text(json.dumps(rows))
    monkeypatch.setattr(sage, "_verify_public", lambda row: None)
    monkeypatch.setattr(sage, "_origin", lambda row: str(demo.root))
    _, first = sage.bootstrap(empty_dsn, profile, root)
    service, mapping = sage.bootstrap(empty_dsn, profile, root)
    assert mapping == first and len(set(mapping.values())) == 7
    assert not service.can_read("unknown")
    monkeypatch.setenv("GITAPP_WEBHOOK_SECRET_SAGE", "synthetic")
    for row in rows:
        rid = row["external_id"]
        internal = mapping[sage.HOST, rid]
        assert service.mirrors[internal] == root.resolve() / f"{rid}.git"
        body = json.dumps(
            dict(
                repository={"id": int(rid), "private": False},
                ref=row["ref"],
                before=ZERO,
                after=row["sha"],
            )
        ).encode()
        headers = {
            "x-github-event": "push",
            "x-github-delivery": rid,
            "x-hub-signature-256": "sha256=" + hmac.digest(b"synthetic", body, "sha256").hex(),
        }
        assert service.receive(sage.HOST_ID, headers, body)
        assert service.process_one()["repository_id"] == internal
        assert service.deliver_one(
            "sage",
            lambda e: (e["host"], e["external_id"], e["repository_id"])
            == (sage.HOST, rid, internal),
        )
    with psycopg.connect(empty_dsn) as db:
        db.execute("UPDATE gitapp.repository SET inactive=true WHERE id=%s", (internal,))
        with pytest.raises(ValueError):
            sage._mapping(db, rows)
        db.rollback()
    git(service.mirrors[internal], "remote", "set-url", "origin", "wrong")
    with pytest.raises(ValueError, match="Untrusted"):
        sage.open_service(empty_dsn, profile, root)
