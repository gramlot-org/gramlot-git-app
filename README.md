# Gitlot
GitHub application built with Gramlot; progressive successor to the legacy gnrgh application.

## Gitlot browser

The UI requires a runtime that exports native FramePage and SettingsPane.
Check the target browser or GramlotX Python environment before updating
the pages with `python -c "from gramlot import FramePage, SettingsPane"`.
If the installed release lacks either component, use a compatible runtime
with the browser assets built from Gramlot develop. The desktop and
web previews use independent appearance preferences. Account credentials
and selected repositories stay outside those preferences.

Run tests/settings.mjs with Playwright and GITAPP_DEMO_URL or GITAPP_WEB_URL
pointing to the corresponding isolated previews.

The standalone Gramlot page at /app/ displays 19 related tables. Install
the browser extra. This preview is intended for small synthetic datasets.
It loads the projected fields in memory on each request. It has no login.
Do not expose real repository data or credentials through this preview.

Use a fresh isolated PostgreSQL cluster on a private Unix socket. Create an
empty database named gitapp_preview. With GITAPP_BROWSER_DSN pointing at
that database as the owner, run python -m gramlot_git_app.browser_seed once.
The initializer refuses an existing gitapp schema. Its adm.user is a stub.

Create a separate login with USAGE on schema gitapp and SELECT on its tables
only. Set GITAPP_BROWSER_DSN for the web process to this reader login.
Run python -m gramlot_git_app.browser --port 8179 behind the local development
proxy. The browser requests read-only transactions. Refresh reloads the
database. No forge sync, webhook receiver or event worker runs in this app.

Use the navigation to choose a table, filter the grid, select a row and
follow a link to related records. On small screens, use the left toolbar opener to show the tree.
An event marked demo is a seeded record, never a delivery receipt.

## Separate signed push and Studio adapters

Python 3.12+, Git with SHA-1 repositories, Asqueel 0.10.2 or newer and
PostgreSQL are required. The host supplies adm.user.id (22 characters).
Register gramlot_git_app.model.register(packages) and apply the Asqueel
migration before enabling ingress. This adds processing, attempts, normalized,
sage_sent and ci_sent to webhook_event. No legacy data is imported.

Configure a distinct secret per git_host using webhook_secret_ref and
GITAPP_WEBHOOK_SECRET_<REF>. Pre-register the repository with git_host_id,
github_id and webhook_sync=true. Supply a separate trusted bare mirror
(created with git clone --mirror) per internal repository ID. The worker
fetches and prunes origin. Never point it at a developer checkout or accept
a mirror path or remote URL from the request.

```python
from gramlot_git_app.push import GitApp
from gramlot_git_app.web import StudioGit, Webhook

service = GitApp(dsn, mirrors, can_read)
ingress = Webhook(service)
private_routes = StudioGit(service, studio_app, source_url="/app/source")
```

Expose only the ingress to the forge. POST /hooks/{git_host_id} accepts
JSON push bodies up to 2 MiB, GitHub or Forgejo event and delivery headers,
and a SHA-256 signature over the raw body. A 202 queues work, 200 acknowledges
a duplicate. Use HTTPS and keep the ingress separate from Studio.

Run process_one() in a background worker with bounded polling and backoff.
None indicates no work, False indicates a failed attempt, and a dict is the
committed v1 event. Inspect failed rows after five attempts. A superseded
event must not trigger a build of the old head. For incomplete branch
changes, reconcile against current. Tag after may be a tag object. Resolve
and independently verify the target before any release decision.

For Sage, pass `sage_config=Path(".../sage.json")` when constructing GitApp.
Gitlot exports this file from Esplora repository. It contains a profile and
a hosts mapping from exact API base URLs to external repository IDs and display
names. Keep the approved copy under server administration. The worker reads
it for each delivery and intersects the selected identities with configured
mirrors and can_read. Missing or empty configuration sends nothing to Sage.
An invalid file, including a personal profile, fails before delivery. A blocked
event remains pending. CI ignores this file. This policy covers the Gitlot
event dispatcher only. It does not configure other indexers or grant access.

Call deliver_one("sage", accept) or deliver_one("ci", accept) on a service
bound to the respective consumer permissions. Return true from accept only
after durable receipt. Use a short timeout and deduplicate by event_id.
False or an exception leaves the delivery unacknowledged. Sage receives
branch events only. No deployment or external consumer is configured here.

Mount private_routes inside Studio authentication. Bind can_read(repo_id)
to the current principal, and recheck permissions on every read. Do not share
a principal-bound instance among users. /git/ links to the configured view.
GET /git/source and source(repository_id, sha, path, line=1) return the
same document. Only known commits, regular UTF-8 files up to 512 KiB and
one-based lines are supported. Git object retention depends on the mirror.

## Local verification

Install the test extra. Run python -m pytest with GITAPP_TEST_DSN pointing
only to a disposable PostgreSQL cluster with database creation privileges.
Without it the database tests skip. Tests use synthetic signatures and local
repositories. For a database-free Studio UI fixture, call
gramlot_git_app.demo.demo_app(empty_directory) and use links() and source().
Both demo links refer to the commit in tests/fixtures/studio.json. They do
not represent remote PR ingestion or a live webhook subscription.
