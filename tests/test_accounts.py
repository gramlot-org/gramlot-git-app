import httpx
import pytest
from gramlot_git_app import accounts, direct


def test_preview_is_public(monkeypatch):
    monkeypatch.delenv("GRAMLOT_APP_ROOT", raising=False)
    assert accounts.credential(accounts.GITHUB, "read") == ""
    with pytest.raises(accounts.ConnectionProblem):
        accounts.manage("github", "", "save")
    with pytest.raises(accounts.ConnectionProblem):
        accounts.base_url("forgejo", "https://example.org")


def test_host_tokens(monkeypatch):
    monkeypatch.setattr("gramlot_git_app.onepassword.reference", lambda *args: False)
    monkeypatch.setattr(accounts, "desktop_credentials", lambda: True)
    entries = {}

    def vault(base, action, token=""):
        if action == "write":
            entries[base] = token
        if action == "delete":
            entries.pop(base, None)
        if action == "status":
            return base in entries
        if action == "read":
            return entries.get(base, "")

    monkeypatch.setattr(accounts, "credential", vault)
    monkeypatch.setattr(direct, "credential", vault)
    github = accounts.GITHUB
    one = accounts.base_url("forgejo", "https://one.test/api/v1/")
    two = accounts.base_url("forgejo", "https://two.test/git")
    assert one == "https://one.test/api/v1"
    assert two == "https://two.test/git/api/v1"
    secrets = {github: "test-a", one: "test-b", two: "test-c"}
    monkeypatch.setattr(
        accounts, "prompt", lambda base, remove: "confirmed" if remove else secrets[base]
    )
    for host in secrets:
        provider = "github" if host == github else "forgejo"
        assert secrets[host] not in accounts.manage(provider, host, "save")
        assert "configurato" in accounts.manage(provider, host, "status")

    def get(url, **options):
        base = url.removesuffix("/orgs/test")
        assert (
            options["headers"]["Authorization"]
            == ("Bearer " if base == github else "token ") + secrets[base]
        )
        assert not options["follow_redirects"]
        return httpx.Response(200, json={"id": 1}, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)
    for base in secrets:
        assert direct.fetch(base, "orgs/test") == {"id": 1}
    accounts.manage("forgejo", one, "remove")
    assert entries == {github: "test-a", two: "test-c"}


@pytest.mark.parametrize(
    "url",
    [
        "http://example.test",
        "https://user@host",
        "https://host?key=test",
        "https://host/../other",
        "https://api.github.com",
    ],
)
def test_invalid_forgejo(monkeypatch, url):
    monkeypatch.setattr(accounts, "desktop_credentials", lambda: True)
    with pytest.raises(accounts.ConnectionProblem):
        accounts.base_url("forgejo", url)
