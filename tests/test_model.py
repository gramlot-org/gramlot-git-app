"""Integration checks against a disposable PostgreSQL database."""

import ast
from pathlib import Path

import psycopg
import pytest
from asqueel import AsqueelDb, SqlDatabaseConfig

from gramlot_git_app import model


class TestSiteModel(SqlDatabaseConfig):
    __test__ = False

    def __init__(self, dsn):
        self.dsn = dsn
        super().__init__()

    def main(self, root):
        packages = root.db("kubelot", implementation="postgres", conninfo=self.dsn).packages()
        # Test fixture only. The host owns the user table.
        adm = packages.package("adm", sqlschema="adm", sqlprefix=False)
        adm.table("user", pkey="id").column("id", size="22")
        model.register(packages)


@pytest.fixture(scope="module")
def database(empty_dsn):
    db = AsqueelDb(TestSiteModel(empty_dsn))
    try:
        db.migrate()
        yield db, empty_dsn
    finally:
        db.close()


def test_schema(database):
    db, dsn = database
    assert db.migration_plan()["empty"]
    with psycopg.connect(dsn) as conn:
        assert conn.execute(
            "SELECT count(*) FROM pg_tables WHERE schemaname='gitapp'"
        ).fetchone() == (19,)
        assert conn.execute(
            "SELECT count(*) FROM pg_constraint WHERE connamespace='gitapp'::regnamespace AND contype='f'"
        ).fetchone() == (42,)
        columns = {
            row[0]
            for row in conn.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema='gitapp' AND table_name='git_host'"
            )
        }
        assert {"token_ref", "webhook_secret_ref"} <= columns
        assert not {"token", "webhook_secret"} & columns


def test_delivery_per_host(database):
    _, dsn = database
    with psycopg.connect(dsn) as conn:
        conn.execute("""INSERT INTO gitapp.git_host (id,description,url,type)
            VALUES ('a','a','https://a.test','github'),('b','b','https://b.test','forgejo')""")
        conn.execute("""INSERT INTO gitapp.webhook_event(id,git_host_id,delivery_id)
            VALUES ('1','a','same'),('2','b','same')""")
        with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
            conn.execute(
                "INSERT INTO gitapp.webhook_event(id,git_host_id,delivery_id) VALUES ('3','a','same')"
            )
        conn.rollback()


def test_virtual_columns(database):
    db, _ = database
    context = db.open(user_id="test")
    try:
        count = 0
        for path in (Path(model.__file__).parent / "gitapp/model").glob("*.py"):
            for call in ast.walk(ast.parse(path.read_text())):
                if (
                    isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Attribute)
                    and call.func.attr in {"formulaColumn", "aliasColumn", "bagItemColumn"}
                ):
                    context.table("gitapp." + path.stem).query(
                        columns="$" + call.args[0].value
                    ).fetch()
                    count += 1
        assert count == 56
    finally:
        context.close()
