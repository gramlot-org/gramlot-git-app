"""Read-only, explicit projection of gitapp. No raw payloads or credential fields."""

import json
import os
from collections import defaultdict

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

GROUPS = {
    "Progetti": {
        "repository": (
            "Repository",
            "full_name git_host_id default_branch private pushed_at organization_id repo_group description archived webhook_sync inactive last_sync_ts github_id",
        ),
        "organization": ("Organizzazioni", "login name git_host_id inactive github_id"),
        "branch": ("Branch", "name repository_id commit_sha protected is_default pushed_at"),
        "commit": ("Commit", "message repository_id author_name author_date sha files_changed"),
        "branch_commit": ("Branch e commit", "branch_id commit_id"),
    },
    "Collaborazione": {
        "issue": (
            "Issue",
            "title repository_id number state author_id github_updated_at body git_host_id github_id",
        ),
        "issue_comment": (
            "Commenti",
            "body issue_id author_id github_created_at git_host_id github_id",
        ),
        "pull_request": (
            "Pull request",
            "title repository_id number state author_id head_ref base_ref head_sha base_sha merged draft body git_host_id github_id",
        ),
        "gh_user": ("Utenti Git", "login git_host_id user_type github_id"),
        "gh_user_connection": (
            "Collaborazioni",
            "gh_user_id repository_id repo_role_code membership organization_id issue_id pull_request_id",
        ),
    },
    "Catalogo": {
        "repo_group": ("Gruppi", "name code organization_id description"),
        "repo_role": ("Ruoli", "name code repo_level"),
        "gh_repo_label": (
            "Etichette",
            "name repository_id color description git_host_id github_id",
        ),
        "gh_topic": ("Argomenti", "name"),
        "gh_topic_link": ("Argomenti per repo", "topic_name repository_id"),
        "gh_artifact": (
            "Artefatti",
            "name repository_id package_type visibility version_count organization_id git_host_id github_id",
        ),
        "gh_artifact_version": (
            "Versioni",
            "name artifact_id license description git_host_id github_id",
        ),
    },
    "Sistema": {
        "git_host": ("Server Git", "description type url"),
        "webhook_event": (
            "Eventi webhook",
            "delivery_id event repo_id received_at processing action attempts git_host_id organization_id issue_id pull_request_id sage_sent ci_sent",
        ),
    },
}
TABLES = {
    k: (title, fields.split()) for group in GROUPS.values() for k, (title, fields) in group.items()
}
PK = {"repo_group": "code", "repo_role": "code", "gh_topic": "name"}
REFS = {f"{table}_id": table for table in TABLES}
REFS.update(
    author_id="gh_user",
    repo_id="repository",
    repo_group="repo_group",
    repo_role_code="repo_role",
    topic_name="gh_topic",
    artifact_id="gh_artifact",
)
LABELS = dict(
    full_name="Repository",
    name="Nome",
    description="Descrizione",
    git_host_id="Server",
    organization_id="Organizzazione",
    repository_id="Repository",
    repo_id="Repository",
    repo_group="Gruppo",
    default_branch="Branch principale",
    private="Privato",
    pushed_at="Ultimo push",
    inactive="Disattivato",
    webhook_sync="Webhook abilitato",
    last_sync_ts="Ultima sincronizzazione",
    archived="Archiviato",
    github_id="ID sul server",
    protected="Protetto",
    is_default="Principale",
    commit_sha="SHA",
    sha="SHA",
    message="Messaggio",
    author_name="Autore",
    author_id="Autore",
    author_date="Data",
    files_changed="File modificati",
    body="Testo",
    issue_id="Issue",
    title="Titolo",
    number="N.",
    state="Stato",
    github_updated_at="Aggiornamento",
    github_created_at="Creazione",
    merged="Integrata",
    draft="Bozza",
    type="Tipo",
    user_type="Tipo",
    code="Codice",
    repo_level="Accesso",
    gh_user_id="Utente",
    repo_role_code="Ruolo",
    membership="Appartenenza",
    pull_request_id="Pull request",
    branch_id="Branch",
    commit_id="Commit",
    topic_name="Argomento",
    color="Colore",
    artifact_id="Artefatto",
    version_count="Versioni",
    license="Licenza",
    package_type="Formato",
    visibility="Visibilità",
    delivery_id="Consegna",
    event="Evento",
    received_at="Ricezione",
    processing="Elaborazione",
    action="Azione",
    attempts="Tentativi",
    sage_sent="Inviato a Sage",
    ci_sent="Inviato a CI",
    url="URL",
    head_ref="Origine",
    base_ref="Destinazione",
)


def display(value):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Sì" if value else "No"
    if hasattr(value, "strftime"):
        return value.strftime("%d/%m/%Y %H:%M")
    return str(value).strip()


def read(dsn=None, *, inventory_only=False):
    result = {}
    with psycopg.connect(dsn or os.environ["GITAPP_BROWSER_DSN"], row_factory=dict_row) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        db.execute("SET LOCAL TIME ZONE 'Europe/Rome'")
        for table, (_, fields) in TABLES.items():
            if inventory_only and table not in ("git_host", "organization", "repository"):
                result[table] = {}
                continue
            pk = PK.get(table, "id")
            columns = sql.SQL(",").join(map(sql.Identifier, dict.fromkeys([pk, *fields])))
            query = sql.SQL("SELECT {} FROM gitapp.{} ORDER BY {}").format(
                columns, sql.Identifier(table), sql.Identifier(fields[0])
            )
            rows = db.execute(query)
            result[table] = {display(row[pk]): {f: display(row[f]) for f in fields} for row in rows}
    return result


def check_table(table):
    if table not in TABLES:
        raise ValueError(f"Unknown table: {table}. Use git_tables")
    return PK.get(table, "id"), TABLES[table][1]


def plain(value):
    """A value for the API and MCP: text is trimmed and dates use ISO 8601."""
    if isinstance(value, str):
        return value.strip()
    return value.isoformat() if hasattr(value, "isoformat") else value


def counts(dsn):
    with psycopg.connect(dsn) as db:
        return {
            table: db.execute(
                sql.SQL("SELECT count(*) FROM gitapp.{}").format(sql.Identifier(table))
            ).fetchone()[0]
            for table in TABLES
        }


def select(dsn, table, query="", repository="", limit=50, offset=0):
    """One page of records, with the total of the same filter."""
    pk, fields = check_table(table)
    limit, offset = max(1, min(200, limit)), max(0, offset)
    columns = list(dict.fromkeys([pk, *fields]))
    names = sql.SQL(",").join(map(sql.Identifier, columns))
    where, values = [sql.SQL("TRUE")], []
    if query.strip():
        where.append(sql.SQL("strpos(lower(concat_ws(' ',{})),lower(%s))>0").format(names))
        values.append(query.strip())
    if repository:
        link = next((f for f in columns if REFS.get(f) == "repository"), None)
        if table == "repository":
            link = pk
        if link is None:
            raise ValueError(f"{table} has no repository")
        where.append(sql.SQL("{}=%s").format(sql.Identifier(link)))
        values.append(repository)
    source = sql.SQL("FROM gitapp.{} WHERE {}").format(
        sql.Identifier(table), sql.SQL(" AND ").join(where)
    )
    recent = [f for f in ("received_at", "author_date", "pushed_at", "number") if f in columns]
    order = (
        sql.SQL("{} DESC NULLS LAST,").format(sql.Identifier(recent[0])) if recent else sql.SQL("")
    )
    with psycopg.connect(dsn, row_factory=dict_row) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        total = db.execute(sql.SQL("SELECT count(*) AS total ") + source, values).fetchone()[
            "total"
        ]
        rows = db.execute(
            sql.SQL("SELECT {} {} ORDER BY {}{} LIMIT %s OFFSET %s").format(
                names, source, order, sql.Identifier(pk)
            ),
            [*values, limit, offset],
        ).fetchall()
    records = [{name: plain(value) for name, value in row.items()} for row in rows]
    return dict(table=table, key=pk, total=total, limit=limit, offset=offset, records=records)


def record(dsn, table, key):
    """One record and the number of records that point to it."""
    pk, fields = check_table(table)
    columns = sql.SQL(",").join(map(sql.Identifier, dict.fromkeys([pk, *fields])))
    links = {}
    with psycopg.connect(dsn, row_factory=dict_row) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        row = db.execute(
            sql.SQL("SELECT {} FROM gitapp.{} WHERE {}=%s").format(
                columns, sql.Identifier(table), sql.Identifier(pk)
            ),
            (key,),
        ).fetchone()
        if not row:
            raise LookupError(f"Unknown record in {table}: {key}")
        for child, (_, names) in TABLES.items():
            points = [f for f in names if REFS.get(f) == table]
            if points:
                total = db.execute(
                    sql.SQL("SELECT count(*) AS total FROM gitapp.{} WHERE {}").format(
                        sql.Identifier(child),
                        sql.SQL(" OR ").join(
                            sql.SQL("{}=%s").format(sql.Identifier(f)) for f in points
                        ),
                    ),
                    [key] * len(points),
                ).fetchone()["total"]
                if total:
                    links[child] = total
    values = {name: plain(value) for name, value in row.items()}
    return dict(table=table, key=key, record=values, related=links)


def event(dsn, key):
    """One webhook event, without its raw payload."""
    result = record(dsn, "webhook_event", key)["record"]
    with psycopg.connect(dsn) as db:
        text = db.execute(
            "SELECT normalized FROM gitapp.webhook_event WHERE id=%s", (key,)
        ).fetchone()[0]
    data = json.loads(text) if text else {}
    names = ("kind", "action", "number", "title", "ref", "before", "after", "current", "superseded", "complete", "changes")
    return result | {name: data[name] for name in names if name in data}


def caption(data, table, key):
    fields = TABLES[table][1]
    row = data[table].get(key)
    if not row:
        return key
    field = fields[0]
    value = row[field]
    if field in REFS:
        return caption(data, REFS[field], value)
    if table == "branch":
        return caption(data, "repository", row["repository_id"]) + " / " + value
    if table == "commit":
        return row["sha"][:8] + " · " + value
    return value


def related(data, table, key):
    links = defaultdict(list)
    for child, rows in data.items():
        fields = [f for f in TABLES[child][1] if REFS.get(f) == table]
        for rid, row in rows.items():
            if any(row[f] == key for f in fields):
                links[child].append(rid)
    return links


def hierarchy(data):
    """Use internal IDs for grouping, including when two hosts share a login."""
    groups = {key: [] for key in data["organization"]}
    for key, repo in data["repository"].items():
        owner = repo["organization_id"]
        org = data["organization"].get(owner)
        if not org or org["git_host_id"] != repo["git_host_id"]:
            owner = None
        groups.setdefault(owner, []).append(key)
    return groups


def repository_counts(dsn, data, *, live=False):
    """Read both counters in one snapshot. Match remote IDs only within their API host."""
    with psycopg.connect(dsn) as db:
        db.execute("SET TRANSACTION READ ONLY")
        rows = db.execute("""
            SELECT r.id, h.type, h.url, r.github_id,
                   coalesce(p.total, 0), coalesce(i.total, 0)
            FROM gitapp.repository r
            JOIN gitapp.git_host h ON h.id = r.git_host_id
            LEFT JOIN (
                SELECT repository_id, count(*) AS total FROM gitapp.pull_request
                WHERE state = 'open' AND merged IS NOT TRUE GROUP BY repository_id
            ) p ON p.repository_id = r.id
            LEFT JOIN (
                SELECT repository_id, count(*) AS total FROM gitapp.issue
                WHERE state = 'open' GROUP BY repository_id
            ) i ON i.repository_id = r.id
        """).fetchall()
    if not live:
        return {display(key): (prs, issues) for key, _, _, _, prs, issues in rows}

    by_host = {
        (kind, url.rstrip("/"), str(external)): (prs, issues)
        for _, kind, url, external, prs, issues in rows
        if external is not None
    }
    result = {}
    for key, repo in data["repository"].items():
        host = data["git_host"][repo["git_host_id"]]
        identity = host["type"], host["url"].rstrip("/"), repo["github_id"]
        if identity in by_host:
            result[key] = by_host[identity]
    return result
