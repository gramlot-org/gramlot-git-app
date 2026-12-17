import pytest

from gramlot_git_app.credentials import access_token, webhook_secret


def test_separate_namespaces(monkeypatch):
    monkeypatch.setenv("GITAPP_TOKEN_TEST", "test-token")
    monkeypatch.setenv("GITAPP_WEBHOOK_SECRET_TEST", "test-secret")
    assert access_token("TEST") == "test-token"
    assert webhook_secret("TEST") == "test-secret"


@pytest.mark.parametrize("lookup", [access_token, webhook_secret])
def test_invalid_or_missing(monkeypatch, lookup):
    with pytest.raises(ValueError):
        lookup("../TEST")
    for prefix in ("GITAPP_TOKEN_", "GITAPP_WEBHOOK_SECRET_"):
        monkeypatch.delenv(prefix + "TEST", raising=False)
    with pytest.raises(KeyError):
        lookup("TEST")
    for prefix in ("GITAPP_TOKEN_", "GITAPP_WEBHOOK_SECRET_"):
        monkeypatch.setenv(prefix + "TEST", " ")
    with pytest.raises(ValueError):
        lookup("TEST")
