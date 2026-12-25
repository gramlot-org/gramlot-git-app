"""Branches and commits from a dedicated mirror. This module never calls the forge API."""

import secrets

from .revision import git

FIELDS = 5  # SHA, author name, author e-mail, author date, message


def key():
    return secrets.token_urlsafe(16)


def fetch(root):
    """Update a bare mirror. Never derive a remote URL from a webhook."""
    if (
        git(root, "rev-parse", "--is-bare-repository").strip() != b"true"
        or git(root, "config", "--get", "remote.origin.mirror").strip() != b"true"
    ):
        raise PermissionError
    git(root, "fetch", "--atomic", "--prune", "origin")


def heads(root):
    """The commit of each branch."""
    rows = git(root, "for-each-ref", "--format=%(objectname) %(refname)", "refs/heads").decode()
    return {
        name.removeprefix("refs/heads/"): sha
        for sha, name in (row.split(" ", 1) for row in rows.splitlines())
    }


def commits(root):
    """Each commit of each branch, one time."""
    text = git(root, "log", "--branches", "-z", "--format=tformat:%H%x00%an%x00%ae%x00%aI%x00%B")
    fields = text.decode(errors="replace").split("\0")[:-1]
    return [fields[at : at + FIELDS] for at in range(0, len(fields), FIELDS)]


def save(db, root, repo):
    """Make the branches and commits of a repository equal to its mirror.

    Only the branches that moved are written. The caller holds the lock of the repository."""
    current = heads(root)
    db.execute(
        """DELETE FROM gitapp.branch_commit bc USING gitapp.branch b WHERE bc.branch_id=b.id
        AND b.repository_id=%s AND NOT (b.name=ANY(%s::text[]))""",
        (repo, list(current)),
    )
    db.execute(
        "DELETE FROM gitapp.branch WHERE repository_id=%s AND NOT (name=ANY(%s::text[]))",
        (repo, list(current)),
    )
    # A branch without last_sync_ts has no complete history yet.
    saved = dict(
        db.execute(
            """SELECT name,commit_sha FROM gitapp.branch
            WHERE repository_id=%s AND last_sync_ts IS NOT NULL""",
            (repo,),
        )
    )
    moved = {name: sha for name, sha in current.items() if saved.get(name) != sha}
    if moved:
        _commits(db, root, repo)
    default = db.execute(
        "SELECT default_branch FROM gitapp.repository WHERE id=%s", (repo,)
    ).fetchone()[0]
    for name, sha in moved.items():
        _branch(db, root, repo, name, sha, name == default)
    db.execute("UPDATE gitapp.repository SET last_pull_ts=now() WHERE id=%s", (repo,))
    return sorted(moved)


def _commits(db, root, repo):
    known = {
        sha
        for (sha,) in db.execute(
            'SELECT sha FROM gitapp."commit" WHERE repository_id=%s AND message IS NOT NULL',
            (repo,),
        )
    }
    rows = [(key(), repo, *row) for row in commits(root) if row[0] not in known]
    with db.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO gitapp."commit"
            (id,repository_id,sha,author_name,author_email,author_date,message)
            VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (repository_id,sha) DO UPDATE SET
            author_name=excluded.author_name,author_email=excluded.author_email,
            author_date=excluded.author_date,message=excluded.message""",
            rows,
        )


def _branch(db, root, repo, name, sha, default):
    branch = db.execute(
        """INSERT INTO gitapp.branch (id,repository_id,name,commit_sha,is_default,last_sync_ts)
        VALUES (%s,%s,%s,%s,%s,now()) ON CONFLICT (repository_id,name) DO UPDATE SET
        commit_sha=excluded.commit_sha,is_default=excluded.is_default,last_sync_ts=now()
        RETURNING id""",
        (key(), repo, name, sha, default),
    ).fetchone()[0]
    history = git(root, "rev-list", sha).decode().split()
    # A force push can remove commits from a branch. The commits stay readable.
    db.execute(
        """DELETE FROM gitapp.branch_commit bc USING gitapp."commit" c
        WHERE bc.branch_id=%s AND c.id=bc.commit_id AND NOT (c.sha=ANY(%s::text[]))""",
        (branch, history),
    )
    db.execute(
        """INSERT INTO gitapp.branch_commit (id,branch_id,commit_id)
        SELECT n.id,%s,c.id FROM unnest(%s::text[],%s::text[]) AS n(id,sha)
        JOIN gitapp."commit" c ON c.repository_id=%s AND c.sha=n.sha
        ON CONFLICT (branch_id,commit_id) DO NOTHING""",
        (branch, [key() for _ in history], history, repo),
    )
