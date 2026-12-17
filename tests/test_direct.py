import pytest
from gramlot_git_app import direct


def test_direct_scope_refresh_and_types(monkeypatch):
    calls = []

    def fetch(base, path, params=None):
        calls.append(path)
        if path == "orgs/sample":
            return {"id": 7, "login": "sample"}
        if path.endswith("/repos"):
            return [
                dict(id=i, owner={"login": org}, private=private, full_name=org + "/demo")
                for i, org, private in [
                    (1, "sample", False),
                    (2, "foreign", True),
                    (3, "other", False),
                ]
            ]
        assert path.startswith("repos/sample/demo/")
        return {
            "issues": [{"title": "real issue", "body": "^not_binding"}, {"pull_request": {}}],
            "pulls": [{"head": {"ref": "fix"}, "base": {"ref": "main"}}],
            "branches": [{"name": "main", "commit": {"sha": "abc"}}],
            "commits": [{"sha": "abc", "commit": {"message": "new", "author": {"name": "Sam"}}}],
        }[path.split("/")[-1]]

    monkeypatch.setattr(direct, "fetch", fetch)
    org = direct.organization("sample", 0)
    assert list(org["repository"]) == ["1"]
    assert direct.section("sample", 0, "1", "branch")["branch"]["0"]["commit_sha"] == "abc"
    assert direct.section("sample", 0, "1", "commit")["commit"]["0"]["author_name"] == "Sam"
    assert (
        direct.section("sample", 0, "1", "pull_request")["pull_request"]["0"]["head_ref"] == "fix"
    )
    issues = direct.section("sample", 0, "1", "issue")["issue"]
    assert len(issues) == 1 and issues["0"]["title"] == "real issue"
    assert not issues["0"]["body"].startswith("^")
    assert not org["issue"]
    with pytest.raises(direct.ConnectionProblem):
        direct.section("sample", 0, "2", "branch")
    direct.organization("sample", 1)
    assert calls.count("orgs/sample") == 2


@pytest.mark.parametrize("owner", ["", "../foo", "https://example.test", "org/repo", "bad org"])
def test_direct_invalid_org(owner):
    with pytest.raises(direct.ConnectionProblem):
        direct.organization(owner, 0)
