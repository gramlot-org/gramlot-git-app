"""Read Git objects without opening worktree files or following symlinks."""

import os
import re
import subprocess
from pathlib import PurePosixPath

SHA = re.compile("[0-9a-f]{40}")
MAX_BYTES = 512 * 1024


def git(root, *args):
    return subprocess.run(
        ["git", "--no-replace-objects", "-C", str(root), *args],
        env={
            **{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GITAPP_"))},
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_LITERAL_PATHSPECS": "1",
        },
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
    ).stdout


def document(root, repository_id, sha, path, line):
    if (
        not isinstance(sha, str)
        or not SHA.fullmatch(sha)
        or not isinstance(path, str)
        or not path
        or path.startswith("/")
        or ".." in path.split("/")
        or "\\" in path
        or str(PurePosixPath(path)) != path
        or any(ord(c) < 32 for c in path)
        or type(line) is not int
        or line < 1
    ):
        raise LookupError
    try:
        entry = git(root, "ls-tree", "-z", sha, "--", path)
        meta, name = entry.removesuffix(b"\0").split(b"\t", 1)
        mode, kind, oid = meta.split()
        if mode not in (b"100644", b"100755") or kind != b"blob" or name != path.encode():
            raise LookupError
        if int(git(root, "cat-file", "-s", oid)) > MAX_BYTES:
            raise LookupError
        text = git(root, "cat-file", "blob", oid).decode()
        if "\x00" in text or line > max(1, len(text.splitlines())):
            raise LookupError
        return dict(repository_id=repository_id, sha=sha, path=path, line=line, text=text)
    except (ValueError, subprocess.SubprocessError, OSError) as exc:
        raise LookupError from exc
