"""Provision a dedicated Sage database and open its verified Gitlot service."""

import argparse
import hmac
import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

import psycopg
from asqueel import AsqueelDb, SqlDatabaseConfig

from . import model
from .credentials import webhook_secret
from .mirror import key
from .push import GitApp, authenticate, repository_number
from .revision import SHA, git
from .subscriptions import read_config

HOST = "https://api.github.com"
HOST_ID = "github-sage"
PROJECTS = {
    "gramlot-org/gramlot",
    "asqueel-org/asqueel",
    "kajenn-org/kajenn",
    "genro-org/genro-bag",
    "genro-org/genro-builders",
    "genro-org/genro-toolbox",
    "genro-org/genro-routes",
}


class SageDatabase(SqlDatabaseConfig):
    def __init__(self, dsn):
        self.dsn = dsn
        super().__init__()

    def main(self, root):
        packages = root.db("sage", implementation="postgres", conninfo=self.dsn).packages()
        # Gitlot's optional identity links require the host's user primary key.
        adm = packages.package("adm", sqlschema="adm", sqlprefix=False)
        adm.table("user", pkey="id").column("id", size="22")
        model.register(packages)


def _inventory(directory):
    hosts = read_config(directory / "sage.json", "sage")
    rows = json.loads((directory / "inventory.json").read_text())
    if (
        set(hosts) != {HOST}
        or len(rows) != len(PROJECTS)
        or len(hosts[HOST]) != len(rows)
        or {r["full_name"] for r in rows} != PROJECTS
    ):
        raise ValueError("Unexpected Sage scope")
    for row in rows:
        rid = row["external_id"]
        if (
            row["host"] != HOST
            or not re.fullmatch("[1-9][0-9]*", rid)
            or hosts[HOST].get(rid) != row["full_name"]
            or row["ref"] != "refs/heads/main"
            or not SHA.fullmatch(row["sha"])
        ):
            raise ValueError("Invalid Sage identity or revision")
    return rows


def _verify_public(row):
    with urlopen(f"{HOST}/repos/{row['full_name']}", timeout=20) as response:
        info = json.load(response)
    if (
        str(info["id"]) != row["external_id"]
        or info["full_name"] != row["full_name"]
        or info["private"]
        or info["archived"]
        or info["default_branch"] != "main"
    ):
        raise ValueError("GitHub repository does not match Sage inventory")


def _origin(row):
    return f"https://github.com/{row['full_name']}.git"


def _verify_mirror(path, row):
    if (
        path.is_symlink()
        or not path.is_dir()
        or git(path, "rev-parse", "--is-bare-repository").strip() != b"true"
        or git(path, "config", "--get", "remote.origin.mirror").strip() != b"true"
        or git(path, "remote", "get-url", "--all", "origin").decode().splitlines() != [_origin(row)]
    ):
        raise ValueError(f"Untrusted mirror for {row['full_name']}")
    if git(path, "cat-file", "-t", row["sha"]).strip() != b"commit":
        raise ValueError("Missing inventory commit")


def _prepare(root, row):
    _verify_public(row)
    path = root / (row["external_id"] + ".git")
    if path.exists() or path.is_symlink():
        _verify_mirror(path, row)
        git(path, "fetch", "--atomic", "--prune", "origin")
    else:
        with TemporaryDirectory(dir=root) as temp:
            clone = Path(temp) / "mirror"
            subprocess.run(
                ["git", "clone", "--mirror", "--", _origin(row), str(clone)],
                check=True,
                timeout=900,
                env={"PATH": os.environ["PATH"], "GIT_TERMINAL_PROMPT": "0"},
            )
            _verify_mirror(clone, row)
            clone.rename(path)
    _verify_mirror(path, row)
    git(path, "rev-parse", "--verify", "refs/heads/main^{commit}")


def _mapping(db, rows):
    host = db.execute(
        "SELECT id::text,url,type::text,webhook_secret_ref FROM gitapp.git_host"
    ).fetchall()
    if host != [(HOST_ID, HOST, "github", "SAGE")]:
        raise ValueError("Expected dedicated Sage host")
    result = {}
    names = {r["external_id"]: r["full_name"] for r in rows}
    for internal, external, name, enabled in db.execute(
        """SELECT id::text,github_id::text,full_name,
        webhook_sync IS TRUE AND inactive IS NOT TRUE FROM gitapp.repository
        WHERE git_host_id=%s""",
        (HOST_ID,),
    ):
        if external not in names or names[external] != name or not enabled:
            raise ValueError("Unexpected Sage repository mapping")
        result[HOST, external] = internal
    if len(result) != len(rows):
        raise ValueError("Incomplete Sage database")
    return result


class SageGitApp(GitApp):
    """Authenticate shared hooks before opening a database connection."""

    fixed_scope = True  # The Sage profile lists the repositories.
    endpoints = {
        HOST_ID: ("github", HOST, "SAGE"),
        "forgejo-sage": ("forgejo", "https://hub.genro.com/api/v1", "SAGE_FORGEJO"),
    }

    def __init__(self, dsn, mirrors, mapping, profile):
        self.mapping = dict(mapping)
        super().__init__(dsn, mirrors, frozenset(mirrors).__contains__, sage_config=profile)

    def receive(self, host, headers, body):
        if host not in self.endpoints:
            raise PermissionError
        provider, base, reference = self.endpoints[host]
        secret = webhook_secret(reference)
        if provider == "forgejo" and hmac.compare_digest(secret, webhook_secret("SAGE")):
            raise PermissionError
        kind, delivery, data = authenticate(provider, secret, headers, body)
        if kind == "ping":
            # Organization pings do not have a repository.
            return False
        remote = repository_number(data)
        external = str(remote)
        internal = self.mapping.get((base, external))
        if (
            not internal
            or not self.can_read(internal)
            or external not in read_config(self.sage_config, "sage").get(base, {})
            or data["repository"].get("private") is not False
        ):
            return False
        with psycopg.connect(self.dsn) as db:
            return self._enqueue(db, host, remote, kind, delivery, data, expected=internal)


def open_service(dsn, profile_dir, mirror_dir):
    """Read-only startup checks. No migration, fetch or credential resolution."""
    profile = Path(profile_dir)
    rows = _inventory(profile)
    with psycopg.connect(dsn) as db:
        db.execute("SET TRANSACTION READ ONLY")
        mapping = _mapping(db, rows)
    mirrors = {}
    for row in rows:
        rid = row["external_id"]
        path = Path(mirror_dir).resolve() / (rid + ".git")
        _verify_mirror(path, row)
        mirrors[mapping[HOST, rid]] = path
    return SageGitApp(dsn, mirrors, mapping, profile / "sage.json"), mapping


def bootstrap(dsn, profile_dir, mirror_dir):
    """Run as a single provisioning job, before starting any mirror workers."""
    rows = _inventory(Path(profile_dir))
    root = Path(mirror_dir).resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with psycopg.connect(dsn, autocommit=True) as db:
        db.execute("SELECT pg_advisory_lock(74632908)")
        schemas = {
            r[0]
            for r in db.execute(
                """SELECT DISTINCT schemaname FROM pg_tables
            WHERE schemaname NOT IN ('pg_catalog','information_schema')"""
            )
        }
        if schemas:
            if schemas != {"adm", "gitapp"}:
                raise ValueError("Expected empty or dedicated Sage database")
            _mapping(db, rows)
        for row in rows:
            _prepare(root, row)
        schema = AsqueelDb(SageDatabase(dsn))
        try:
            schema.migrate()
        finally:
            schema.close()
        with db.transaction():
            db.execute(
                """INSERT INTO gitapp.git_host
                (id,description,url,type,webhook_secret_ref)
                VALUES (%s,'GitHub Sage',%s,'github','SAGE') ON CONFLICT (id) DO NOTHING""",
                (HOST_ID, HOST),
            )
            for row in rows:
                db.execute(
                    """INSERT INTO gitapp.repository
                    (id,git_host_id,github_id,name,full_name,default_branch,webhook_sync)
                    VALUES (%s,%s,%s,%s,%s,'main',true)
                    ON CONFLICT (git_host_id,github_id) DO NOTHING""",
                    (
                        key(),
                        HOST_ID,
                        int(row["external_id"]),
                        row["full_name"].split("/")[1],
                        row["full_name"],
                    ),
                )
            _mapping(db, rows)
    service, mapping = open_service(dsn, profile_dir, root)
    for repository_id in service.mirrors:
        service.load(repository_id)
    return service, mapping


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile_dir", type=Path)
    parser.add_argument("mirror_dir", type=Path)
    args = parser.parse_args()
    _, mapping = bootstrap(os.environ["GITLOT_SAGE_DSN"], args.profile_dir, args.mirror_dir)
    for (host, external), internal in sorted(mapping.items()):
        print(host, external, internal)
