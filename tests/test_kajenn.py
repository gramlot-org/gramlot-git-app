"""Run the signed push contract through Kajenn's ASGI middleware."""

import pytest

from gramlot_git_app.web import Webhook
from test_model import database  # noqa: F401
from test_push import exercise_push


def test_kajenn_push(database, tmp_path, monkeypatch):  # noqa: F811
    headers = pytest.importorskip("kajenn.middleware.security_headers")

    def ingress(service):
        return headers.SecurityHeadersMiddleware(Webhook(service), server=None)

    exercise_push(database, tmp_path, monkeypatch, ingress)
