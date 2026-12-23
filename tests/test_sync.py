import pytest
from gramlot_git_app import accounts, direct, sync, catalog
from test_model import database  # noqa: F401


def test_snapshot(database, monkeypatch):  # noqa: F811
    _, dsn = database
    base = accounts.GITHUB
    items = {"x": ("5", base, "5", "org/repo"), "y": ("6", base, "6", "org/other")}
    targets = sync.selected_targets(direct.CLI_ORGS, items, "x")
    assert targets == [(base, "5", "org/repo")]
    assert not sync.selected_targets(direct.CLI_ORGS, items, "")
    assert not sync.selected_targets("", items, "x")
    with pytest.raises(ValueError):
        sync.selected_targets(direct.CLI_ORGS, items, "bad")
    ticket = dict(id=8800000001, number=1, state="open", title="Fix", user=dict(id=7, login="sam"))
    sha = "a" * 40
    repo = dict(
        id=5,
        name="repo",
        full_name="org/repo",
        default_branch="main",
        owner=dict(id=2, login="org"),
    )
    rows = {
        "": repo,
        "branches": [dict(name=b, commit=dict(sha=sha)) for b in ("main", "feature")],
        "pulls": [ticket],
        "issues": [dict(ticket, pull_request={}), dict(ticket, id=11, number=2)],
        "commits": [dict(sha=sha, commit=dict(message="first"))],
    }
    calls = []

    def api(path, params):
        assert path.startswith("repos/org/repo")
        resource = path.removeprefix("repos/org/repo").strip("/")
        calls.append(resource)
        return rows[resource]

    monkeypatch.setattr(direct, "gh_api", api)
    results = []

    def run():
        sync.synchronize(
            dsn, direct.CLI_ORGS, targets, lambda name, error: results.append((name, error))
        )

    sync.sync_repository(dsn, *targets[0], api)
    run()
    assert results[-1] == ("org/repo", "")
    data = catalog.read(dsn)
    rid = next(iter(data["repository"]))
    assert catalog.repository_counts(dsn, data) == {rid: (1, 1)}
    assert len(data["commit"]) == 1 and len(data["branch_commit"]) == 2 and len(data["branch"]) == 2
    assert len(data["issue"]) == len(data["pull_request"]) == len(data["gh_user"]) == 1
    remote = {
        "repository": {"5": dict(data["repository"][rid], git_host_id="GitHub")},
        "git_host": {"GitHub": {"url": base}},
    }
    for table in direct.RESOURCES:
        section, stamp = sync.local_section(dsn, remote, "5", table)
        assert stamp and len(section[table]) == len(data[table])
        row = next(iter(section[table].values()))
        assert row["repository_id"] == "5"
        if table in ("issue", "pull_request"):
            assert row["author_id"] == "sam"
    rows["branches"].pop()
    rows["pulls"][0]["state"] = "closed"
    rows["issues"][1]["state"] = "closed"
    run()
    assert results[-1] == ("org/repo", "")
    assert calls.count("commits") == 1
    assert catalog.repository_counts(dsn, data) == {rid: (0, 0)}
    assert len(catalog.read(dsn)["branch_commit"]) == 1
    rows["pulls"][0]["state"] = "open"
    rows["issues"][1]["state"] = "invalid" * 10
    run()
    assert results[-1][1]
    assert catalog.repository_counts(dsn, data) == {rid: (0, 0)}
    repo["id"] = 6
    run()
    assert "Identità" in results[-1][1]
    assert len(catalog.read(dsn)["repository"]) == 1


def test_paging():
    def api(path, params):
        start = (params["page"] - 1) * 100
        return [{"id": x} for x in range(start, min(205, start + 100))]

    assert len(list(sync._pages(api, "issues", True))) == 205
    with pytest.raises(accounts.ConnectionProblem):
        list(sync._pages(lambda *args: [{"id": 1}], "branches", False))
