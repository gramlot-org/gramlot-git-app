"""Read-only forge snapshots. A complete repository is published in one transaction."""

import json
import re
import secrets
from datetime import datetime, timezone
from tempfile import SpooledTemporaryFile

import psycopg
from psycopg import sql

from . import accounts, direct, subscriptions


def _key():
    return secrets.token_urlsafe(16)


def _upsert(db, table, keys, **fields):
    """Update only fields owned by the importer, preserving local IDs and settings."""

    def columns(names):
        return sql.SQL(",").join(map(sql.Identifier, names))

    updates = [name for name in fields if name not in keys]
    query = sql.SQL(
        "INSERT INTO gitapp.{} (id,{}) VALUES (%s,{}) "
        "ON CONFLICT ({}) DO UPDATE SET ({}) = ROW({}) RETURNING id"
    ).format(
        sql.Identifier(table),
        columns(fields),
        sql.SQL(",").join(sql.Placeholder() for _ in fields),
        columns(keys),
        columns(updates),
        sql.SQL(",").join(sql.Identifier("excluded", name) for name in updates),
    )
    return db.execute(query, [_key(), *fields.values()]).fetchone()[0].strip()


def _pages(request, path, github, **filters):
    # Forgejo can cap page sizes below the requested limit. Only an empty page
    # is terminal there. Reject servers that silently ignore the page number.
    seen = set()
    for page in range(1, 10001):
        params = {"per_page": 100} if github else {"limit": 50}
        rows = request(path, dict(params, page=page, **filters))
        if not isinstance(rows, list):
            raise accounts.ConnectionProblem("Risposta incompleta dal server Git.")
        if not rows:
            return
        for row in rows:
            key = row.get("sha", row.get("id", row.get("name")))
            if key is None or key in seen:
                raise accounts.ConnectionProblem("Paginazione incoerente. Riprova.")
            seen.add(key)
            yield row
        if github and len(rows) < 100:
            return
    raise accounts.ConnectionProblem("Limite di pagine raggiunto.")


def _ref(item, field):
    return (item.get(field) or {}).get("sha") or (item.get(field) or {}).get("id")


def _tickets(db, table, rows, host, repo, users):
    """Write issues or pull requests. Return the forge ID and the local ID of each one."""
    ids = {}
    for item in rows:
        if table == "issue" and item.get("pull_request") is not None:
            continue
        user = item.get("user") or {}
        uid = user.get("id")
        if uid is not None and uid not in users:
            users[uid] = _upsert(
                db,
                "gh_user",
                ("git_host_id", "github_id"),
                git_host_id=host,
                github_id=uid,
                login=user.get("login") or user.get("username"),
                user_type=user.get("type"),
            )
        extra = {}
        if table == "pull_request":
            extra = dict(
                merged=bool(item.get("merged") or item.get("merged_at")),
                draft=item.get("draft"),
                github_merged_at=item.get("merged_at"),
                merge_commit_sha=item.get("merge_commit_sha"),
            )
            for end in ("head", "base"):
                extra[end + "_ref"] = (item.get(end) or {}).get("ref")
                extra[end + "_sha"] = _ref(item, end)
        else:
            extra["state_reason"] = item.get("state_reason")
        ids[item["id"]] = _upsert(
            db,
            table,
            ("git_host_id", "github_id"),
            git_host_id=host,
            github_id=item["id"],
            repository_id=repo,
            author_id=users.get(uid),
            number=item["number"],
            state=item["state"],
            title=item["title"],
            body=item.get("body"),
            html_url=item.get("html_url"),
            github_created_at=item.get("created_at"),
            github_updated_at=item.get("updated_at"),
            github_closed_at=item.get("closed_at"),
            **extra,
        )
    return ids


def _retire(db, table, repo, ids):
    """A transferred or removed ticket is no longer open here. Keep its references."""
    db.execute(
        sql.SQL(
            "UPDATE gitapp.{} SET state=NULL WHERE repository_id=%s AND state='open' "
            "AND github_id IS NOT NULL AND NOT (github_id=ANY(%s::bigint[]))"
        ).format(sql.Identifier(table)),
        (repo, list(ids)),
    )


def save_ticket(db, event):
    """Write the issue or the pull request of one webhook event."""
    table, host, repo = event["kind"], event["host_id"], event["repository_id"]
    item = event.pop("item")
    event.update(number=item["number"], title=item["title"])
    if event["action"] in ("deleted", "transferred"):
        db.execute(
            sql.SQL("UPDATE gitapp.{} SET state=NULL WHERE git_host_id=%s AND github_id=%s").format(
                sql.Identifier(table)
            ),
            (host, item["id"]),
        )
        return
    # Deliveries can arrive in another order. An older one must not undo a newer one.
    if db.execute(
        sql.SQL(
            "SELECT 1 FROM gitapp.{} WHERE git_host_id=%s AND github_id=%s "
            "AND github_updated_at > %s::timestamptz"
        ).format(sql.Identifier(table)),
        (host, item["id"], item["updated_at"]),
    ).fetchone():
        event["superseded"] = True
        return
    for local in _tickets(db, table, [item], host, repo, {}).values():
        db.execute(
            sql.SQL("UPDATE gitapp.webhook_event SET {}=%s WHERE id=%s").format(
                sql.Identifier(table + "_id")
            ),
            (local, event["event_id"]),
        )


def _history(db, repo, branches, history, default, now):
    names = [b["name"] for b in branches]
    # The physical FK can be restrictive even with cascade declared in the model.
    db.execute(
        "DELETE FROM gitapp.branch_commit bc USING gitapp.branch b WHERE bc.branch_id=b.id "
        "AND b.repository_id=%s AND b.last_sync_ts IS NOT NULL AND NOT (b.name=ANY(%s::text[]))",
        (repo, names),
    )
    db.execute(
        "DELETE FROM gitapp.branch WHERE repository_id=%s AND last_sync_ts IS NOT NULL "
        "AND NOT (name=ANY(%s::text[]))",
        (repo, names),
    )
    branch_ids = {}
    for branch in branches:
        name = branch["name"]
        branch_ids[name] = _upsert(
            db,
            "branch",
            ("repository_id", "name"),
            repository_id=repo,
            name=name,
            commit_sha=_ref(branch, "commit"),
            protected=branch.get("protected"),
            is_default=name == default,
            last_sync_ts=now,
        )
    history.seek(0)
    saved = set()
    with db.cursor() as cur:
        for line in history:
            names, rows = json.loads(line)
            if not rows:
                for name in names:
                    cur.execute(
                        "DELETE FROM gitapp.branch_commit WHERE branch_id=%s", (branch_ids[name],)
                    )
                continue
            fresh = [row for row in rows if row[0] not in saved]
            saved.update(row[0] for row in fresh)
            cur.executemany(
                """INSERT INTO gitapp."commit"
                (id,repository_id,sha,author_name,author_email,author_date,message)
                VALUES (%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (repository_id,sha) DO UPDATE SET
                author_name=excluded.author_name,author_email=excluded.author_email,
                author_date=excluded.author_date,message=excluded.message""",
                [(_key(), repo, *row) for row in fresh],
            )
            cur.executemany(
                """INSERT INTO gitapp.branch_commit (id,branch_id,commit_id)
                SELECT %s,%s,id FROM gitapp."commit" WHERE repository_id=%s AND sha=%s
                ON CONFLICT (branch_id,commit_id) DO NOTHING""",
                [(_key(), branch_ids[name], repo, row[0]) for name in names for row in rows],
            )


def _write(dsn, base, info, branches, pulls, issues, history):
    now = datetime.now(timezone.utc)
    org = info["owner"]
    with psycopg.connect(dsn) as db:
        kind = "github" if base == accounts.GITHUB else "forgejo"
        host = db.execute(
            "SELECT id FROM gitapp.git_host WHERE url=%s AND type=%s", (base, kind)
        ).fetchone()
        host = (
            host[0].strip()
            if host
            else _upsert(
                db,
                "git_host",
                ("url",),
                url=base,
                description="GitHub" if kind == "github" else base,
                type=kind,
            )
        )
        org_id = _upsert(
            db,
            "organization",
            ("git_host_id", "github_id"),
            git_host_id=host,
            github_id=org["id"],
            login=org["login"],
        )
        repo = _upsert(
            db,
            "repository",
            ("git_host_id", "github_id"),
            git_host_id=host,
            github_id=info["id"],
            organization_id=org_id,
            last_sync_ts=now,
            **{
                key: info.get(key)
                for key in (
                    "name",
                    "full_name",
                    "private",
                    "archived",
                    "description",
                    "default_branch",
                    "pushed_at",
                    "html_url",
                )
            },
        )
        users = {}
        for table, rows in (("pull_request", pulls), ("issue", issues)):
            _retire(db, table, repo, _tickets(db, table, rows, host, repo, users))
        if history is not None:
            _history(db, repo, branches, history, info["default_branch"], now)


def sync_repository(dsn, base, rid, name, request, *, mirrored=False):
    """Read pinned histories before opening the write transaction.

    With ``mirrored``, the branches and the commits come from the mirror, not from the API."""
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", name) or any(
        part in (".", "..") for part in name.split("/")
    ):
        raise accounts.ConnectionProblem("Nome repository non valido.")
    path = "repos/" + name
    info = request(path, {})
    if str(info["id"]) != rid or info["full_name"].lower() != name.lower():
        raise accounts.ConnectionProblem("Identità del repository cambiata. Aggiorna il catalogo.")
    github = base == accounts.GITHUB

    def pages(resource, **kw):
        return _pages(request, path + "/" + resource, github, **kw)

    pulls = list(pages("pulls", state="all"))
    issues = list(pages("issues", state="all"))
    if mirrored:
        return _write(dsn, base, info, None, pulls, issues, None)
    branches = list(pages("branches"))
    with psycopg.connect(dsn) as db:
        previous = dict(
            db.execute(
                """SELECT b.name,b.commit_sha FROM gitapp.branch b
            JOIN gitapp.repository r ON r.id=b.repository_id JOIN gitapp.git_host h ON h.id=r.git_host_id
            WHERE h.url=%s AND r.github_id=%s AND b.last_sync_ts IS NOT NULL
            AND EXISTS (SELECT 1 FROM gitapp.branch_commit bc JOIN gitapp."commit" c ON c.id=bc.commit_id
                WHERE bc.branch_id=b.id AND c.sha=b.commit_sha)""",
                (base, int(rid)),
            )
        )
    tips = {}
    for branch in branches:
        sha = _ref(branch, "commit")
        if not sha:
            raise accounts.ConnectionProblem("Branch senza revisione.")
        if previous.get(branch["name"]) != sha:
            tips.setdefault(sha, []).append(branch["name"])
    with SpooledTemporaryFile(mode="w+t", encoding="utf-8", max_size=4 * 1024 * 1024) as history:
        for sha, names in tips.items():
            history.write(json.dumps([names, []]) + "\n")
            rows = []
            found = False
            for item in pages("commits", sha=sha):
                commit = item["commit"]
                author = commit.get("author") or {}
                found |= item["sha"] == sha
                rows.append(
                    [
                        item["sha"],
                        author.get("name"),
                        author.get("email"),
                        author.get("date"),
                        commit["message"],
                    ]
                )
                if len(rows) == 250:
                    history.write(json.dumps([names, rows]) + "\n")
                    rows = []
            if not found:
                raise accounts.ConnectionProblem("Storico del branch incompleto.")
            if rows:
                history.write(json.dumps([names, rows]) + "\n")
        _write(dsn, base, info, branches, pulls, issues, history)


def selected_targets(owner, items, paths):
    """No implicit all-repository mode. Branch checks resolve to explicit leaves."""
    chosen = subscriptions.selected(items, paths)
    if not owner:
        return []
    base, _ = direct.split(owner)
    result = []
    for path in sorted(chosen):
        _, url, external, name = items[path]
        if url != base.rstrip("/") or not external.isdecimal():
            raise ValueError("Invalid repository identity")
        result.append((base, external, name))
    return sorted(result, key=lambda target: target[2].casefold())


def synchronize(dsn, owner, targets, report):
    """Use one credential per run, without storing it in the job or database."""
    if not targets:
        return
    if owner == direct.CLI_ORGS:
        request = direct.gh_api
    else:
        base = targets[0][0]
        token = accounts.credential(base, "read")
        if owner == direct.MY_ORGS and not token:
            raise accounts.ConnectionProblem("Riferimento 1Password non disponibile.")

        def request(path, params):
            return direct.fetch(base, path, params, token=token)

    for base, rid, name in targets:
        report(name, None)
        try:
            sync_repository(dsn, base, rid, name, request)
        except accounts.ConnectionProblem as error:
            report(name, str(error))
        except psycopg.Error:
            report(name, "Transazione locale non riuscita.")
        except (ValueError, TypeError, KeyError, AttributeError):
            report(name, "Risposta del provider non valida.")
        else:
            report(name, "")


def local_section(dsn, data, rid, table):
    """Use only the last committed snapshot, keeping provider IDs in view routes."""
    from psycopg.rows import dict_row
    from .catalog import TABLES, display

    order = {
        "branch": "is_default DESC NULLS LAST, name",
        "commit": "author_date DESC NULLS LAST, sha",
        "issue": "(state='open') DESC NULLS LAST, number DESC",
        "pull_request": "(state='open') DESC NULLS LAST, number DESC",
    }
    if table not in order or rid not in data["repository"]:
        return None
    repo = data["repository"][rid]
    host = repo["git_host_id"]
    url = data["git_host"][host]["url"]
    with psycopg.connect(dsn, row_factory=dict_row) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        db.execute("SET LOCAL TIME ZONE 'Europe/Rome'")
        entry = db.execute(
            """SELECT r.id,r.last_sync_ts FROM gitapp.repository r
          JOIN gitapp.git_host h ON h.id=r.git_host_id
          WHERE h.url=%s AND r.github_id=%s AND r.last_sync_ts IS NOT NULL""",
            (url, repo["github_id"]),
        ).fetchone()
        if not entry:
            return None
        columns = [sql.Identifier("t", field) for field in ("id", *TABLES[table][1])]
        join = sql.SQL("")
        if table in ("issue", "pull_request"):
            columns.append(sql.SQL("u.login AS login"))
            join = sql.SQL("LEFT JOIN gitapp.gh_user u ON u.id=t.author_id")
        query = sql.SQL(
            "SELECT {} FROM gitapp.{} t {} WHERE t.repository_id=%s ORDER BY {} LIMIT 100"
        ).format(sql.SQL(",").join(columns), sql.Identifier(table), join, sql.SQL(order[table]))
        rows = {}
        for row in db.execute(query, (entry["id"],)):
            row.update(repository_id=rid, git_host_id=host)
            if "login" in row:
                row["author_id"] = row["login"]
            rows[display(row["id"])] = direct.project(table, **row)
    return data | {table: rows}, display(entry["last_sync_ts"])
