"""Explicit repository sets. Never persist credentials, transient tree positions or API payloads."""

import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile


def identity(host, external_id):
    return host.rstrip("/"), str(external_id).strip()


def inventory(data):
    """Stable tree paths survive sorting, filters and new siblings."""
    result = {}
    for key, repo in data["repository"].items():
        host = data["git_host"][repo["git_host_id"]]["url"]
        external = repo["github_id"]
        if external in ("", "—"):
            external = "local:" + key
        url, rid = identity(host, external)
        org = repo["organization_id"]
        branch = hashlib.sha256(f"{url}\0{org}".encode()).hexdigest()[:24]
        leaf = hashlib.sha256(f"{url}\0{rid}".encode()).hexdigest()[:24]
        result[f"o{branch}.r{leaf}"] = (key, url, rid, repo["full_name"])
    return result


def read_config(path, profile):
    if not path.is_file():
        return {}
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("profile") != profile:
        raise ValueError("Wrong selection profile")
    values = document.get("hosts")
    if not isinstance(values, dict) or not all(
        isinstance(repos, dict) and all(isinstance(name, str) for name in repos.values())
        for repos in values.values()
    ):
        raise ValueError("Invalid repository selection")
    return values


def checked(items, config, *, personal):
    return ",".join(
        path
        for path, (_, url, rid, _) in items.items()
        if (personal and url not in config) or rid in config.get(url, {})
    )


def selected(items, paths):
    if not isinstance(paths, str):
        raise ValueError("Missing selection")
    chosen = set(paths.split(",")) if paths else set()
    if not chosen.issubset(items):
        raise ValueError("Unknown repository")
    return chosen


def save_config(path, items, paths, *, profile, partial=False):
    chosen = selected(items, paths)
    values = read_config(path, profile)
    # A connection to one organization must not discard other organizations.
    for _, url, rid, _ in items.values():
        if partial:
            values.setdefault(url, {}).pop(rid, None)
        else:
            values[url] = {}
    for target in chosen:
        _, url, rid, name = items[target]
        values[url][rid] = name
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as temp:
        json.dump({"profile": profile, "hosts": values}, temp, indent=2, sort_keys=True)
    Path(temp.name).replace(path)


def project(data, items, paths):
    keys = {items[path][0] for path in selected(items, paths)}
    repos = {k: v for k, v in data["repository"].items() if k in keys}
    owners = {r["organization_id"] for r in repos.values()}
    orgs = {k: v for k, v in data["organization"].items() if k in owners}
    return data | {"repository": repos, "organization": orgs}
