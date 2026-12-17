import subprocess
import sys
from types import SimpleNamespace
import pytest
from gramlot_git_app import accounts, onepassword as op


@pytest.fixture
def desktop(monkeypatch):
    entries = {}

    def keychain(service, base, action, value):
        k = service, base
        if action == "read":
            return entries.get(k, "")
        if action == "status":
            return k in entries
        if action == "write":
            entries[k] = value
        if action == "delete":
            entries.pop(k, None)

    monkeypatch.setattr(accounts, "desktop_credentials", lambda: True)
    monkeypatch.setattr(op, "desktop_credentials", lambda: True)
    monkeypatch.setitem(sys.modules, "providers", SimpleNamespace(system_credential=keychain))
    monkeypatch.setattr(op, "binary", lambda: "/opt/homebrew/bin/op")
    return entries


def test_switch_resolve_and_unlink(desktop, monkeypatch):
    base = accounts.GITHUB
    accounts.credential(base, "write", "original-token")
    ref = "op://Team Italia/GitHub/Accesso/token"
    calls = []

    def run(args, **kw):
        if args[0] == "/usr/bin/osascript":
            return SimpleNamespace(
                returncode=0, stdout="confirmed" if args[-1] == "remove" else ref
            )
        calls.append(args)
        assert args == ["/opt/homebrew/bin/op", "read", "--no-newline", ref]
        assert kw["stderr"] == subprocess.DEVNULL and "OP_SERVICE_ACCOUNT_TOKEN" not in kw["env"]
        return SimpleNamespace(returncode=0, stdout=f"example-{len(calls)}".encode())

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setenv("OP_SERVICE_ACCOUNT_TOKEN", "fake")
    assert ref not in accounts.manage("github", "", "op_save")
    assert "1Password" in accounts.manage("github", "", "status")
    assert accounts.credential("https://test.invalid/api/v1", "read") == ""
    assert not calls
    assert accounts.credential(base, "read") == "example-1"
    assert accounts.credential(base, "read") == "example-2"
    assert "example-2" not in repr(desktop)
    with pytest.raises(accounts.ConnectionProblem):
        accounts.manage("github", "", "remove")
    accounts.manage("github", "", "op_remove")
    assert accounts.credential(base, "read") == "original-token"


@pytest.mark.parametrize(
    "ref",
    ["", "plain-token", "op://a/b", "op://a//c", "op://a/b/c?attribute=otp", "op://a/b/c\nextra"],
)
def test_reference_format(ref):
    with pytest.raises(accounts.ConnectionProblem):
        op.validate(ref)


@pytest.mark.parametrize("failure", ["error", "timeout", "empty", "multiline", "missing"])
def test_no_fallback_or_secret_in_errors(desktop, monkeypatch, failure):
    accounts.credential(accounts.GITHUB, "write", "original-token")
    op.reference(accounts.GITHUB, "write", "op://vault/item/token")

    def run(*a, **kw):
        if failure == "missing":
            raise FileNotFoundError
        if failure == "timeout":
            raise subprocess.TimeoutExpired("op", 1)
        return SimpleNamespace(
            returncode=int(failure == "error"),
            stdout=b"" if failure == "empty" else b"example-secret\nextra",
        )

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(accounts.ConnectionProblem) as exc:
        accounts.credential(accounts.GITHUB, "read")
    assert "example-secret" not in str(exc.value)


def test_preview_cannot_resolve(monkeypatch):
    monkeypatch.setattr(op, "desktop_credentials", lambda: False)
    with pytest.raises(accounts.ConnectionProblem):
        op.resolve("op://vault/item/token")
