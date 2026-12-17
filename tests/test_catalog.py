from gramlot_git_app.catalog import TABLES, caption, related, read
from gramlot_git_app.browser_seed import seed
import psycopg
from test_model import database  # noqa: F401


def test_catalog(database, monkeypatch):  # noqa: F811
    _, dsn = database
    monkeypatch.setenv("GITAPP_BROWSER_DSN", dsn)
    with psycopg.connect(dsn) as conn:
        seed(conn)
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
