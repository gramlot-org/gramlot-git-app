"""Generate a deterministic local PR head without touching an existing checkout."""

import os
import subprocess
from pathlib import Path


def fixture(directory):
    root = Path(directory) / "demo"
    root.mkdir()

    def git(*args):
        env = dict(
            {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GITAPP_"))},
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
        )
        for role in ("AUTHOR", "COMMITTER"):
            env.update(
                {
                    f"GIT_{role}_NAME": "Studio",
                    f"GIT_{role}_EMAIL": "studio@example.test",
                    f"GIT_{role}_DATE": "2026-12-17T10:00:00Z",
                }
            )
        return subprocess.check_output(["git", *args], cwd=root, env=env, text=True).strip()

    git("init", "-q", "-b", "main", "--object-format=sha1")
    path = "src/demo.py"
    (root / "src").mkdir()
    text = "def answer():\n    return 42\n"
    (root / path).write_text(text)
    git("add", path)
    git("commit", "-qm", "PR #7")
    sha = git("rev-parse", "HEAD")
    (root / path).write_text(text.replace("42", "99"))
    return dict(repository_id="repo-a", sha=sha, path=path, line=2, text=text)


class Demo:
    def __init__(self, directory):
        self.head = fixture(directory)
        self.root = Path(directory) / "demo"

    def source(self, repository_id, sha, path, line=1):
        from .revision import document

        if (repository_id, sha, path) != tuple(
            self.head[k] for k in ("repository_id", "sha", "path")
        ):
            raise LookupError
        return document(self.root, repository_id, sha, path, line)

    def links(self):
        target = {k: v for k, v in self.head.items() if k != "text"}
        return [{"title": title, **target} for title in ("PR #7", "Push · main")]


def demo_app(directory):
    return Demo(directory)
