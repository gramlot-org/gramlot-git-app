"""Initialize only an empty Git App database. Never seed an existing schema."""

import psycopg
from asqueel import AsqueelDb
from .browser_seed import Preview, seed


def prepare(dsn):
    with psycopg.connect(dsn) as db:
        if db.info.dbname not in ("gx_gitapp", "gx_dev-gitapp"):
            raise RuntimeError("Expected the Git App database assigned by GramlotX")
        db.execute("SELECT pg_advisory_xact_lock(17410271)")
        if db.execute("SELECT to_regnamespace('gitapp')").fetchone()[0]:
            return
        if db.execute("SELECT to_regnamespace('adm')").fetchone()[0]:
            raise RuntimeError("Refusing to modify an existing application database")
        app = AsqueelDb(Preview(dsn))
        try:
            app.migrate()
        finally:
            app.close()
        seed(db)
