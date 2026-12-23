"""Disposable PostgreSQL database for each integration test module."""

import os
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql


@pytest.fixture(scope="module")
def empty_dsn():
    if "GITAPP_TEST_DSN" not in os.environ:
        pytest.skip("Set GITAPP_TEST_DSN to run PostgreSQL integration tests")
    dsn = os.environ["GITAPP_TEST_DSN"]
    name = "test_gitapp_" + uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            yield psycopg.conninfo.make_conninfo(dsn, dbname=name)
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
