"""Resolve references in the server process, never in page Data or Source."""

import os
import re


def _resolve(prefix: str, reference: str) -> str:
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", reference):
        raise ValueError("Invalid Git App secret reference")
    value = os.environ[prefix + reference]
    if not value.strip():
        raise ValueError("Empty Git App secret")
    return value


def access_token(reference: str) -> str:
    return _resolve("GITAPP_TOKEN_", reference)


def webhook_secret(reference: str) -> str:
    return _resolve("GITAPP_WEBHOOK_SECRET_", reference)
