"""Synthetic isolated demo. Run only on a fresh gitapp_preview database."""

from datetime import datetime, timezone, timedelta
from hashlib import sha1
import os

import psycopg
from psycopg import sql
from asqueel import AsqueelDb, SqlDatabaseConfig
from . import model


class Preview(SqlDatabaseConfig):
    def __init__(self, dsn):
        self.dsn = dsn
        super().__init__()

    def main(self, root):
        packages = root.db("preview", implementation="postgres", conninfo=self.dsn).packages()
        packages.package("adm", sqlschema="adm", sqlprefix=False).table("user", pkey="id").column(
            "id", size="22"
        )
        model.register(packages)


def seed(db):
    def insert(table, **row):
        db.execute(
            sql.SQL("INSERT INTO gitapp.{} ({}) VALUES ({})").format(
                sql.Identifier(table),
                sql.SQL(",").join(map(sql.Identifier, row)),
                sql.SQL(",").join([sql.Placeholder()] * len(row)),
            ),
            list(row.values()),
        )

    insert("repo_role", code="maintain", name="Responsabile", repo_level="maintain")
    insert("gh_topic", name="python")
    for h, host in enumerate(("GitHub", "Forgejo")):
        insert(
            "git_host",
            id=host,
            description=host,
            type=host.lower(),
            url="https://" + host.lower() + ".example.test",
        )
        org = ("officina", "atlante")[h]
        insert(
            "organization",
            id=org,
            login=org,
            name=("Officina Digitale", "Atlante Labs")[h],
            git_host_id=host,
            github_id=42,
            inactive=False,
        )
        insert(
            "repo_group", code=org, name=("Applicazioni", "Infrastruttura")[h], organization_id=org
        )
        user = ("elena", "marco")[h]
        insert("gh_user", id=user, git_host_id=host, github_id=7, login=user, user_type="User")
        for i, name in enumerate(
            (
                ("magazzino", "portale", "fatture", "catalogo"),
                ("gateway", "report", "archivio", "notifiche"),
            )[h]
        ):
            now = datetime(2026, 12, 17, 11, 45, tzinfo=timezone.utc) - timedelta(hours=i * 5 + h)
            base = dict(git_host_id=host, github_id=100 + i)
            insert(
                "repository",
                id=name,
                **base,
                name=name,
                full_name=org + "/" + name,
                organization_id=org,
                repo_group=org,
                private=bool(i % 2),
                archived=False,
                inactive=False,
                webhook_sync=False,
                default_branch="main",
                pushed_at=now,
                description=(
                    "Giacenze e movimenti",
                    "Area clienti",
                    "Fatturazione elettronica",
                    "Listino prodotti",
                    "Accesso ai servizi",
                    "Analisi periodiche",
                    "Documenti e allegati",
                    "Avvisi e messaggi",
                )[4 * h + i],
            )
            for n, branch in enumerate(("main", "develop")):
                k = name + str(n)
                sha = sha1(k.encode()).hexdigest()
                insert(
                    "branch",
                    id=k,
                    repository_id=name,
                    name=branch,
                    is_default=not n,
                    protected=not n,
                    commit_sha=sha,
                    pushed_at=now,
                )
                insert(
                    "commit",
                    id=k,
                    repository_id=name,
                    sha=sha,
                    author_name=user,
                    author_date=now,
                    message=("Aggiorna documentazione", "Aggiunge filtro per data")[n],
                    files_changed=n + 1,
                )
                insert("branch_commit", id=k, branch_id=k, commit_id=k)
            insert(
                "issue",
                id=name,
                **base,
                repository_id=name,
                number=12,
                title="Ricerca per data · " + name,
                state="open" if i % 2 else "closed",
                author_id=user,
                github_updated_at=now,
                body="Filtrare i risultati per intervallo di date.",
            )
            insert(
                "issue_comment",
                id=name,
                **base,
                issue_id=name,
                author_id=user,
                body="Aggiunto esempio nella documentazione.",
                github_created_at=now,
            )
            insert(
                "pull_request",
                id=name,
                **base,
                repository_id=name,
                author_id=user,
                title="Filtro date · " + name,
                number=13,
                state="open",
                head_ref="develop",
                head_sha=sha,
                base_ref="main",
                merged=False,
                draft=False,
            )
            insert(
                "gh_user_connection",
                id=name,
                gh_user_id=user,
                repository_id=name,
                repo_role_code="maintain",
                membership="member",
            )
            insert(
                "gh_repo_label",
                id=name,
                **base,
                name="miglioria",
                color="3975ba",
                repository_id=name,
            )
            insert("gh_topic_link", id=name, repository_id=name, topic_name="python")
            insert(
                "gh_artifact",
                id=name,
                **base,
                name=name + "-api",
                repository_id=name,
                organization_id=org,
                package_type="container",
                visibility="private",
                version_count=1,
            )
            insert("gh_artifact_version", id=name, **base, artifact_id=name, name="1.0." + str(i))
            insert(
                "webhook_event",
                id=name,
                git_host_id=host,
                repo_id=name,
                organization_id=org,
                delivery_id="demo-" + name,
                event="issues" if i % 2 else "push",
                issue_id=name if i % 2 else None,
                received_at=now,
                processing="demo",
                attempts=0,
            )


if __name__ == "__main__":
    dsn = os.environ["GITAPP_BROWSER_DSN"]
    with psycopg.connect(dsn) as db:
        if (
            db.info.dbname != "gitapp_preview"
            or db.execute("SELECT to_regnamespace('gitapp')").fetchone()[0]
        ):
            raise RuntimeError("Expected a fresh gitapp_preview database")
    app = AsqueelDb(Preview(dsn))
    try:
        app.migrate()
    finally:
        app.close()
    with psycopg.connect(dsn) as db:
        seed(db)
