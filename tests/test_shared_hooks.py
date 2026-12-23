"""Shared subscriptions must never persist payloads outside the public profile."""

import hmac
import json

import pytest

from gramlot_git_app.sage import HOST, SageGitApp
from gramlot_git_app.web import Webhook
from test_push import request


@pytest.fixture
def ingress(monkeypatch, tmp_path):
    monkeypatch.setenv("GITAPP_WEBHOOK_SECRET_SAGE", "github-test")
    monkeypatch.setenv("GITAPP_WEBHOOK_SECRET_SAGE_FORGEJO", "forgejo-test")
    profile = tmp_path / "sage.json"
    profile.write_text(json.dumps({"profile": "sage", "hosts": {HOST: {"42": "org/project"}}}))
    service = SageGitApp("invalid", {"local": tmp_path}, {(HOST, "42"): "local"}, profile)
    return Webhook(service)


def send(ingress, provider, event, data, secret=None):
    body = json.dumps(data).encode()
    digest = hmac.digest((secret or provider + "-test").encode(), body, "sha256").hex()
    headers = {f"x-{provider}-delivery": "one", f"x-{provider}-event": event}
    if provider == "github":
        headers["x-hub-signature-256"] = "sha256=" + digest
    else:
        headers["x-forgejo-signature"] = digest
    return request(ingress, "POST", "/hooks/" + provider + "-sage", headers=headers, content=body)


@pytest.mark.parametrize("provider", ["github", "forgejo"])
def test_signed_ping_without_repository(ingress, provider):
    assert send(ingress, provider, "ping", {"zen": "ok"}).status_code == 200
    assert send(ingress, provider, "ping", {}, "bad").status_code == 403


def test_ignore_before_database(ingress):
    for provider, repo in [
        ("github", {"id": 43, "private": False}),
        ("github", {"id": 42}),
        ("github", {"id": 42, "private": True}),
        ("forgejo", {"id": 42, "private": False}),
    ]:
        response = send(ingress, provider, "push", {"repository": repo})
        assert response.status_code == 200 and not response.json()["accepted"]
    ingress.app.sage_config.unlink()
    assert (
        send(ingress, "github", "push", {"repository": {"id": 42, "private": False}}).status_code
        == 200
    )


def test_wrong_or_reused_secret(ingress, monkeypatch):
    assert send(ingress, "forgejo", "ping", {}, "github-test").status_code == 403
    monkeypatch.setenv("GITAPP_WEBHOOK_SECRET_SAGE_FORGEJO", "github-test")
    assert send(ingress, "forgejo", "ping", {}, "github-test").status_code == 403
