from gramlot_git_app.catalog import TABLES, caption, related, read, repository_counts
from gramlot_git_app.browser_seed import seed
import psycopg
import pytest
from test_model import database  # noqa: F401


@pytest.fixture(scope="module")
def catalog_dsn(database):  # noqa: F811
    _, dsn = database
    with psycopg.connect(dsn) as conn:
        seed(conn)
    return dsn


def test_catalog(catalog_dsn, monkeypatch):
    monkeypatch.setenv("GITAPP_BROWSER_DSN", catalog_dsn)
    data = read()
    assert len(data) == len(TABLES) == 19
    assert all(data.values())
    assert not {"token_ref", "webhook_secret_ref"} & data["git_host"]["GitHub"].keys()
    assert "payload" not in data["webhook_event"]["gateway"]
    assert data["repository"]["gateway"]["git_host_id"] == "Forgejo"
    links = related(data, "repository", "gateway")
    assert set(links["branch"]) == {"gateway0", "gateway1"}
    assert links["webhook_event"] == ["gateway"]
    assert caption(data, "branch", "gateway0") == "atlante/gateway / main"
    assert related(data, "issue", "gateway")["issue_comment"] == ["gateway"]
    assert set(related(data, "git_host", "GitHub")["repository"]).isdisjoint(
        related(data, "git_host", "Forgejo")["repository"]
    )


def test_hierarchy_respects_hosts_and_unassigned_repositories():
    from gramlot_git_app.catalog import hierarchy

    data = {
        "organization": {
            "o1": {"login": "same", "git_host_id": "a"},
            "o2": {"login": "same", "git_host_id": "b"},
        },
        "repository": {
            "r1": {"organization_id": "o1", "git_host_id": "a"},
            "r2": {"organization_id": "o2", "git_host_id": "b"},
            "r3": {"organization_id": "o1", "git_host_id": "b"},
        },
    }
    assert hierarchy(data) == {"o1": ["r1"], "o2": ["r2"], None: ["r3"]}


def test_repository_counts(catalog_dsn):
    dsn = catalog_dsn
    with psycopg.connect(dsn) as db:
        db.execute("UPDATE gitapp.pull_request SET merged=true WHERE repository_id='gateway'")
        db.execute("UPDATE gitapp.pull_request SET state='closed' WHERE repository_id='report'")
    data = read(dsn)
    counts = repository_counts(dsn, data)
    assert counts["gateway"] == (0, 0)
    assert counts["report"] == (0, 1)
    assert counts["magazzino"] == (1, 0)
    assert counts["portale"] == (1, 1)
    assert repository_counts(dsn, data, live=True) == counts
    data["git_host"]["Forgejo"]["url"] = "https://other.invalid"
    mapped = repository_counts(dsn, data, live=True)
    assert "gateway" not in mapped
    assert mapped["magazzino"] == (1, 0)
