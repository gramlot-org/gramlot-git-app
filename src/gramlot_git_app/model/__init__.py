"""Register the Git App package on the host's Asqueel database."""

from pathlib import Path


def register(packages):
    packages.package(
        "gitapp", sqlschema="gitapp", sqlprefix=False, path=str(Path(__file__).parent / "gitapp")
    )
