"""Authenticated ingestion and transactional processing for dedicated Git mirrors."""

import hmac
import json
import re
import secrets
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import psycopg

from .subscriptions import read_config

from .credentials import webhook_secret
from .revision import SHA, document, git

ZERO = "0" * 40
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def key():
    return secrets.token_urlsafe(16)


def changes(root, before, after):
    args = [EMPTY_TREE if sha == ZERO else sha for sha in (before, after)]
    fields = iter(
        git(
            root, "diff", "--no-ext-diff", "--no-textconv", "--name-status", "-z", "-M", *args, "--"
        )
        .decode()
        .split("\0")
    )
    result = []
    for status in fields:
        if not status:
            break
        old = next(fields) if status.startswith("R") else None
        result.append(dict(status=status[0], path=next(fields), old_path=old))
    return result


def project(db, root, event):
    repo, ref = event["repository_id"], event["ref"]
    # One writer per dedicated mirror. Never derive a remote URL from a webhook.
    if not db.execute(
        """SELECT id FROM gitapp.repository WHERE id=%s AND git_host_id=%s
        AND webhook_sync IS TRUE AND inactive IS NOT TRUE FOR UPDATE""",
        (repo, event["host_id"]),
    ).fetchone():
        raise PermissionError
    if (
        git(root, "rev-parse", "--is-bare-repository").strip() != b"true"
        or git(root, "config", "--get", "remote.origin.mirror").strip() != b"true"
    ):
        raise PermissionError
    git(root, "fetch", "--atomic", "--prune", "origin")
    head = git(root, "for-each-ref", "--format=%(refname) %(objectname)", ref).decode()
    current = dict(row.split(" ", 1) for row in head.splitlines()).get(ref, ZERO)
    event["current"] = current
    after = event["after"]
    if current != after:
        event["superseded"] = True
    if event["kind"] == "tag":
        if after != ZERO and current == after:
            event["commit_sha"] = (
                git(root, "rev-parse", "--verify", after + "^{commit}").decode().strip()
            )
        return
    name = ref.removeprefix("refs/heads/")
    if current != ZERO:
        git(root, "cat-file", "-e", current + "^{commit}")
        db.execute(
            """INSERT INTO gitapp.branch (id,repository_id,name,commit_sha,pushed_at)
          VALUES (%s,%s,%s,%s,now()) ON CONFLICT (repository_id,name)
          DO UPDATE SET commit_sha=excluded.commit_sha,pushed_at=now()""",
            (key(), repo, name, current),
        )
    else:
        db.execute(
            "UPDATE gitapp.branch SET commit_sha=NULL WHERE repository_id=%s AND name=%s",
            (repo, name),
        )
    if after != current:
        return
    if after != ZERO:
        db.execute(
            """INSERT INTO gitapp."commit" (id,repository_id,sha)
            VALUES (%s,%s,%s) ON CONFLICT (repository_id,sha) DO NOTHING""",
            (key(), repo, after),
        )
        db.execute(
            """INSERT INTO gitapp.branch_commit (id,branch_id,commit_id)
          SELECT %s,b.id,c.id FROM gitapp.branch b JOIN gitapp."commit" c USING(repository_id)
          WHERE b.repository_id=%s AND b.name=%s AND c.sha=%s ON CONFLICT DO NOTHING""",
            (key(), repo, name, after),
        )
    try:
        event["changes"] = changes(root, event["before"], after)
        event["complete"] = True
    except (subprocess.CalledProcessError, UnicodeDecodeError):
        # Old objects may be missing after a force push. Consumers must rescan.
        event["complete"] = False


def authenticate(provider, secret, headers, body):
    prefix = "x-" + provider + "-"
    digest = hmac.digest(secret.encode(), body, "sha256").hex()
    signature = headers.get("x-hub-signature-256", "")
    valid = hmac.compare_digest(signature, "sha256=" + digest)
    if provider == "forgejo" and not signature:
        valid = hmac.compare_digest(headers.get("x-forgejo-signature", ""), digest)
    if not valid:
        raise PermissionError
    delivery = headers.get(prefix + "delivery", "")
    kind = headers.get(prefix + "event")
    if kind not in ("ping", "push") or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", delivery):
        raise ValueError
    data = json.loads(body)
    return kind, delivery, data


def repository_number(data):
    remote = data["repository"]["id"]
    if type(remote) is not int or not 0 < remote < 2**63:
        raise ValueError
    return remote


class GitApp:
    def __init__(self, dsn, mirrors, can_read, *, sage_config=None):
        self.sage_config = Path(sage_config) if sage_config else None
        self.dsn, self.mirrors, self.can_read = dsn, mirrors, can_read

    def receive(self, host, headers, body):
        with psycopg.connect(self.dsn) as db:
            row = db.execute(
                "SELECT type,webhook_secret_ref FROM gitapp.git_host WHERE id=%s", (host,)
            ).fetchone()
            if not row or not row[1] or row[0] not in ("github", "forgejo"):
                raise PermissionError
            kind, delivery, data = authenticate(row[0], webhook_secret(row[1]), headers, body)
            remote = repository_number(data)
            return self._enqueue(db, host, remote, kind, delivery, data)

    def _enqueue(self, db, host, remote, kind, delivery, data, *, expected=None):
        row = db.execute(
            """SELECT id::text FROM gitapp.repository WHERE git_host_id=%s AND github_id=%s
           AND webhook_sync IS TRUE AND inactive IS NOT TRUE""",
            (host, remote),
        ).fetchone()
        if not row or row[0] not in self.mirrors:
            raise PermissionError
        repo = row[0]
        if expected is not None and repo != expected:
            raise PermissionError
        if kind == "ping":
            # Acknowledge a signed subscription check without queueing work.
            return False
        ref, before, after = data["ref"], data["before"], data["after"]
        if (
            not SHA.fullmatch(before)
            or not SHA.fullmatch(after)
            or not isinstance(ref, str)
            or not ref.startswith(("refs/heads/", "refs/tags/"))
            or len(ref) > 1024
            or "\x00" in ref
            or subprocess.run(["git", "check-ref-format", ref]).returncode
        ):
            raise ValueError
        event = dict(
            version=1,
            received_at=datetime.now(timezone.utc).isoformat(),
            event_id=key(),
            host_id=host,
            repository_id=repo,
            delivery_id=delivery,
            kind="tag" if ref.startswith("refs/tags/") else "push",
            ref=ref,
            before=before,
            after=after,
            changes=[],
            complete=False,
        )
        inserted = db.execute(
            """INSERT INTO gitapp.webhook_event
          (id,git_host_id,repo_id,delivery_id,event,received_at,processing,attempts,normalized)
          VALUES (%s,%s,%s,%s,'push',now(),'pending',0,%s)
          ON CONFLICT (git_host_id,delivery_id) DO NOTHING RETURNING id""",
            (event["event_id"], host, repo, delivery, json.dumps(event)),
        ).fetchone()
        return bool(inserted)

    def process_one(self):
        with psycopg.connect(self.dsn) as db:
            row = db.execute("""SELECT id,normalized FROM gitapp.webhook_event
                WHERE processing='pending' ORDER BY attempts,received_at
                LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
            if not row:
                return None
            event = json.loads(row[1])
            try:
                with db.transaction():
                    project(db, self.mirrors[event["repository_id"]], event)
            except (OSError, subprocess.SubprocessError, KeyError):
                db.execute(
                    """UPDATE gitapp.webhook_event SET attempts=attempts+1,
                 processing=CASE WHEN attempts>=4 THEN 'failed' ELSE 'pending' END WHERE id=%s""",
                    (row[0],),
                )
                return False
            db.execute(
                """UPDATE gitapp.webhook_event SET processing='ready',attempts=attempts+1,
                 normalized=%s WHERE id=%s""",
                (json.dumps(event), row[0]),
            )
            return event

    def source(self, repository_id, sha, path, line=1):
        if (
            not isinstance(repository_id, str)
            or not isinstance(sha, str)
            or not SHA.fullmatch(sha)
            or not self.can_read(repository_id)
            or repository_id not in self.mirrors
        ):
            raise LookupError
        with psycopg.connect(self.dsn) as db:
            if not db.execute(
                """SELECT 1 FROM gitapp."commit" c JOIN gitapp.repository r ON r.id=c.repository_id
              WHERE r.id=%s AND r.inactive IS NOT TRUE AND c.sha=%s""",
                (repository_id, sha),
            ).fetchone():
                raise LookupError
        return document(self.mirrors[repository_id], repository_id, sha, path, line)

    def links(self):
        with psycopg.connect(self.dsn) as db:
            rows = db.execute(
                """SELECT e.normalized FROM gitapp.webhook_event e JOIN gitapp.repository r
              ON r.id=e.repo_id AND r.git_host_id=e.git_host_id WHERE e.processing='ready'
              AND r.inactive IS NOT TRUE AND r.id::text = ANY(%s) ORDER BY e.received_at DESC LIMIT 50""",
                ([repo for repo in self.mirrors if self.can_read(repo)],),
            ).fetchall()
        links = []
        for row in rows:
            e = json.loads(row[0])
            repo = e["repository_id"]
            if repo in self.mirrors and self.can_read(repo):
                for change in e["changes"]:
                    if change["status"] not in ("D", "T"):
                        links.append(
                            dict(
                                title=e["ref"],
                                repository_id=repo,
                                sha=e["after"],
                                path=change["path"],
                                line=1,
                            )
                        )
        return links

    def deliver_one(self, consumer, accept):
        """At-least-once delivery. A consumer must deduplicate on event_id."""
        column = {"sage": "sage_sent", "ci": "ci_sent"}[consumer]
        hosts = {}
        if consumer == "sage":
            if self.sage_config is None:
                return None
            hosts = read_config(self.sage_config, "sage")
            if not hosts:
                return None
        with psycopg.connect(self.dsn) as db:
            row = db.execute(
                f"""SELECT e.id,e.normalized,rtrim(h.url, '/'),
                    coalesce(r.github_id::text, 'local:' || r.id::text)
                FROM gitapp.webhook_event e
                JOIN gitapp.repository r ON r.id=e.repo_id AND r.git_host_id=e.git_host_id
                JOIN gitapp.git_host h ON h.id=r.git_host_id
                WHERE e.processing='ready' AND e.{column} IS NOT TRUE
                AND r.inactive IS NOT TRUE AND r.webhook_sync IS TRUE
                AND r.id::text = ANY(%s)
                AND (%s OR (e.normalized::jsonb->>'kind'='push'
                    AND (%s::jsonb -> rtrim(h.url, '/')) ? coalesce(r.github_id::text, 'local:' || r.id::text)))
                ORDER BY e.received_at LIMIT 1 FOR UPDATE OF e SKIP LOCKED""",
                (
                    [repo for repo in self.mirrors if self.can_read(repo)],
                    consumer == "ci",
                    json.dumps(hosts),
                ),
            ).fetchone()
            if not row:
                return None
            event = json.loads(row[1])
            if consumer == "sage":
                event.update(host=row[2], external_id=row[3])
            if not self.can_read(event["repository_id"]) or not accept(event):
                return False
            db.execute(f"UPDATE gitapp.webhook_event SET {column}=true WHERE id=%s", (row[0],))
            return True
