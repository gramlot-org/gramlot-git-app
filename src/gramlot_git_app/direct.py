"""Read-only, per-server REST access without webhooks."""

from functools import lru_cache
import re
from .catalog import TABLES, display
from .accounts import ConnectionProblem, GITHUB, base_url, credential

RESOURCES = {"branch": "branches", "pull_request": "pulls", "issue": "issues", "commit": "commits"}


def split(source):
    if not isinstance(source, str):
        raise ConnectionProblem("Organizzazione non valida.")
    parts = source.split("|")
    if len(parts) == 1:
        return GITHUB, source
    if len(parts) != 3:
        raise ConnectionProblem("Indirizzo non valido.")
    return base_url(parts[0], parts[1]), parts[2]


def fetch(base, path, params=None):
    import httpx

    token = credential(base, "read")
    headers = {"Accept": "application/json", "User-Agent": "Gramlot-Git-App"}
    if token:
        headers["Authorization"] = ("Bearer " if base == GITHUB else "token ") + token
    try:
        response = httpx.get(
            base + "/" + path,
            params=params,
            timeout=12,
            headers=headers,
            follow_redirects=False,
            trust_env=False,
        )
        if response.status_code == 401:
            raise ConnectionProblem("Token non valido o scaduto per il server selezionato.")
        if response.status_code == 404:
            raise ConnectionProblem("Organizzazione o repository non trovato o non pubblico.")
        if response.status_code in (403, 429):
            raise ConnectionProblem("Accesso negato o limite API raggiunto. Riprova più tardi.")
        if response.status_code == 409 and path.endswith("/commits"):
            return []
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ConnectionProblem(
            "Server Git non raggiungibile. Controlla la rete e riprova."
        ) from exc


def project(table, **record):
    result = {}
    for field in TABLES[table][1]:
        value = display(record.get(field))
        if value.startswith(("^", "=")):
            value = "\u200b" + value
        result[field] = value
    return result


@lru_cache(maxsize=12)
def organization(source, revision):
    base, owner = split(source)
    host = "GitHub" if base == GITHUB else base.removeprefix("https://").removesuffix("/api/v1")
    if not isinstance(owner, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}", owner):
        raise ConnectionProblem("Inserisci il nome dell’organizzazione senza URL.")
    org = fetch(base, "orgs/" + owner)
    data = {name: {} for name in TABLES}
    data["git_host"][host] = project(
        "git_host", description=host, type="github" if base == GITHUB else "forgejo", url=base
    )
    data["organization"][owner] = project(
        "organization",
        login=org.get("login") or org.get("username") or owner,
        name=org.get("name") or org.get("full_name"),
        github_id=org["id"],
        git_host_id=host,
    )
    for page in range(1, 12):
        items = fetch(
            base,
            f"orgs/{owner}/repos",
            dict(type="all", sort="full_name", per_page=100, page=page)
            if base == GITHUB
            else dict(limit=50, page=page),
        )
        for item in items:
            if item["owner"]["login"].lower() != owner.lower():
                continue
            key = str(item["id"])
            data["repository"][key] = project(
                "repository",
                **item,
                organization_id=owner,
                git_host_id=host,
                github_id=item["id"],
            )
        if len(items) < (100 if base == GITHUB else 50):
            break
    else:
        raise ConnectionProblem(
            "Organizzazione troppo grande per la vista diretta (limite di pagine raggiunto)."
        )
    return data


@lru_cache(maxsize=48)
def section(owner, revision, repo_id, table):
    data = organization(owner, revision)
    if repo_id not in data["repository"] or table not in RESOURCES:
        raise ConnectionProblem("Repository o sezione non disponibile.")
    name = data["repository"][repo_id]["full_name"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", name):
        raise ConnectionProblem("Nome repository non valido.")
    base, _ = split(owner)
    host = data["repository"][repo_id]["git_host_id"]
    params = {"per_page": 100} if base == GITHUB else {"limit": 50}
    if table in ("issue", "pull_request"):
        params["state"] = "all"
    items = fetch(base, f"repos/{name}/{RESOURCES[table]}", params)
    rows = {}
    for i, item in enumerate(items):
        if table == "issue" and item.get("pull_request") is not None:
            continue
        row = dict(item, repository_id=repo_id, git_host_id=host, github_id=item.get("id"))
        if table == "branch":
            row["commit_sha"] = item["commit"].get("sha") or item["commit"].get("id")
        elif table == "commit":
            commit = item["commit"]
            author = commit.get("author") or {}
            row.update(
                message=commit["message"],
                author_name=author.get("name"),
                author_date=author.get("date"),
            )
        else:
            row.update(
                author_id=(item.get("user") or {}).get("login"),
                github_updated_at=item.get("updated_at"),
            )
            for end in ("base", "head"):
                for attr in ("sha", "ref"):
                    row[end + "_" + attr] = (item.get(end) or {}).get(attr)
        rows[str(i)] = project(table, **row)
    return data | {table: rows}
