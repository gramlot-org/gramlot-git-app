# Gitlot for Sage on GPKube

The server operator mounts sage.json read-only and passes its path as
`GitApp(..., sage_config=path)`. Keep personal preferences separate.
inventory.json records GitHub default heads observed on 2026-12-18 CET.
Use (host, external_id) as the key. IDs are decimal strings, full_name is
display metadata. No other repository or legacy GenroPy source is in scope.

## Bootstrap

Follow the PostgreSQL, Asqueel, webhook secret and mirror setup in the
repository README. Map each approved pair to one internal repository ID.
Restrict mirrors and can_read to those IDs. Verify origin identity against
the GitHub API before provisioning each mirror. Use read-only Git access.
Enable the signed ingress before taking the initial snapshot and buffer
events during indexing. Verify each SHA resolves to a commit on its trusted
mirror, index its tree by SHA and record a durable checkpoint. Reconcile
against the current main heads before serving queries and periodically
afterwards. A missing commit requires an explicit new snapshot.

## Delivery

Mount gramlot_git_app.application.GitHooks(service=service) in the Kajenn
site at /hooks with request(body="raw"). It answers POST /hooks/{git_host_id}. Run
service.process_one() and service.deliver_one("sage", accept) in workers.
The synchronous accept(event) callback receives version 1 branch pushes
with host and external_id from PostgreSQL, internal host_id and repository_id,
event_id, delivery_id, received_at, kind, ref, before, after, current,
complete, changes (status, path, old_path) and optional superseded.

Persist the inbox and deduplicate by event_id before returning True.
Record ignored branches durably. To follow the initial scope, index only
refs/heads/main. Serialize per repository and ref. Apply changes only if
complete, before matches the checkpoint and after matches the verified
current head. Otherwise reconcile the authoritative ref, including on
superseded events and deletion (40 zeros). Never deploy from this stream.
Tags stay outside Sage. False or exceptions leave delivery pending.

## Verification boundary

With Kajenn importable and GITAPP_TEST_DSN set to disposable PostgreSQL,
run python -m pytest -q. tests/test_push.py exercises signed requests
through a Kajenn server, local mirrors and the
transactional dispatcher. The cluster ingress, durable Sage consumer,
GitHub subscriptions and end-to-end rollout are operator responsibilities.

## Provisioning job and Watch

Use an empty, dedicated PostgreSQL database owned by the provisioning role.
Keep its DSN in GITLOT_SAGE_DSN. The job creates the Asqueel gitapp schema
and the minimal adm.user key required by its foreign keys. Do not run this
on a personal or shared database. Use a single job before starting workers.
Mount this directory read-only as SAGE_PROFILE and a dedicated, persistent
Git volume as SAGE_MIRRORS. Use the same non-root UID for the job and
the single mirror writer. The job requires Git, Python 3.12+, the installed
Gitlot package with its bootstrap extra (`pip install '.[bootstrap]'`)
and HTTPS access to api.github.com and github.com. The worker image
does not need migration dependencies once the schema is provisioned.
No GitHub token is required for these public repositories. The job also copies
all the branches and commits of the mirrors to the database.

```sh
python -m gramlot_git_app.sage "$SAGE_PROFILE" "$SAGE_MIRRORS"
```

The job prints host, external ID and internal ID. Reruns preserve the latter
within the same database. Never reuse IDs printed by another database.
The job checks GitHub metadata, mirror origin and pinned commit, then fetches
current refs. Treat a mismatch as a provisioning error. Use a trusted volume
and Git configuration. Do not change the inventory while workers run.

```python
from gramlot_git_app.sage import open_service

service, mapping = open_service(dsn, profile_dir, mirror_dir)
internal = mapping[("https://api.github.com", "1087908449")]
mirror = service.mirrors[internal]
```

Startup performs local read checks only. The runtime needs DML privileges
on gitapp and a separate writable symbol store for Watch. Set
GITAPP_WEBHOOK_SECRET_SAGE on the ingress via a secret mount or environment
injection. Use POST /hooks/github-sage for signed GitHub push deliveries.
Neither the bootstrap nor Watch startup registers GitHub subscriptions.
The initial deployment must reconcile live heads after enabling subscriptions
to cover pushes between cloning and ingress activation.

## Shared webhook subscriptions

Use one JSON webhook with the `push`, `issues` and `pull_request` events per GitHub organization (gramlot-org,
asqueel-org, kajenn-org, genro-org) at /hooks/github-sage. Configure the
Forgejo system push webhook separately at /hooks/forgejo-sage with
GITAPP_WEBHOOK_SECRET_SAGE_FORGEJO, distinct from GITAPP_WEBHOOK_SECRET_SAGE.
Expose only these exact paths for POST. Keep TLS verification enabled.

SageGitApp authenticates the raw body before decoding. A signed ping needs
no repository. A signed push must have an explicit JSON false in
repository.private, a stable API base and repository ID in the startup
mapping and current profile, read permission and a matching internal ID.
Issue and pull request events follow the same rules. Out-of-scope events return 200 without queueing or storing the payload.
No Forgejo identity is admitted by the seven-project public profile.
The system hook alone does not grant access to private sources.

Before retiring individual hooks, check every organization ping delivery
and the owner and repository IDs against the current profile. Preserve all
unrelated subscriptions. Do not copy secret values into manifests or logs.
