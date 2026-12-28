"""Assemble a fresh, editable project for the official gramlotx export command."""

import argparse
from pathlib import Path
import shutil


def assemble(project):
    template = Path(__file__).resolve().parent
    src = template.parent / "src/gramlot_git_app"
    project.mkdir(mode=0o700)
    shutil.copyfile(template / "manifest.json", project / "manifest.json")
    shutil.copytree(
        template / "packages", project / "packages", ignore=shutil.ignore_patterns("__pycache__")
    )
    package = project / "packages/main"
    for name in (
        "catalog.py",
        "subscriptions.py",
        "sync.py",
        "views.py",
        "direct.py",
        "accounts.py",
        "onepassword.py",
        "browser_seed.py",
    ):
        shutil.copyfile(src / name, package / name)
    shutil.copytree(src / "model", package / "model", ignore=shutil.ignore_patterns("__pycache__"))
    (package / "pages/index.css").write_text(
        (src / "pages/browser.css").read_text() + (template / "desktop.css").read_text()
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    assemble(parser.parse_args().parent / "gitapp")
