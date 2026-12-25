"""Gitlot views for the local archive and connected repositories."""

import json

import psycopg
from genro_bag import Bag
from gramlot import FramePage, SettingsPane, endpoint, source
from . import direct, accounts
from .catalog import (
    GROUPS,
    TABLES,
    REFS,
    LABELS,
    read,
    caption,
    related,
    hierarchy,
    repository_counts,
)


def route(table, parent="", key=""):
    return json.dumps([table, parent, key], separators=(",", ":"), ensure_ascii=False)


def jump(pane, label, target, style="jump"):
    pane.button(
        label, action="this.SET('git.route', dest)", dest=target, class_=style + " button--quiet"
    )


SECTIONS = (
    "branch",
    "pull_request",
    "issue",
    "commit",
    "webhook_event",
    "gh_user_connection",
    "gh_repo_label",
    "gh_topic_link",
    "gh_artifact",
)


def navigation(nav, data, counts=None):
    nodes = Bag()
    paths = {}
    for i, (owner, repos) in enumerate(hierarchy(data).items()):
        path = f"o{i}"
        org = data["organization"].get(owner)
        label = org["login"] + " · " + org["git_host_id"] if org else "Senza organizzazione"
        children = Bag()
        if owner is not None:
            paths[path] = route("organization", "", owner)
        for j, rid in enumerate(repos):
            repo = data["repository"][rid]
            attrs = {"caption": repo["full_name"].split("/")[-1]}
            if counts and rid in counts and any(counts[rid]):
                attrs["prs"], attrs["issues"] = counts[rid]
            children.set_item(f"r{j}", None, **attrs)
            paths[f"{path}.r{j}"] = route("repository", "", rid)
        nodes.set_item(path, children, caption=label, badge=len(repos))
    # Tree search takes a string, including before the first keystroke.
    nav.dataSetter(".filter", "")
    nav.dataSetter(".nodes", nodes)
    nav.dataSetter(".paths", json.dumps(paths))
    nav.textbox(
        variant="search",
        value="^.filter",
        live=True,
        placeholder="Cerca repository",
        aria_label="Cerca repository",
        width="100%",
    )
    nav.tree(
        searchText="^.filter",
        navigation=True,
        storepath=".nodes",
        labelAttribute="caption",
        getLabel="repositoryLabel" if counts is not None else None,
        selectedPath="^.path",
        hideValues=True,
        class_="projecttree",
    )
    nav.dataController(
        """
        const dest=JSON.parse(this.GET('.paths'))[path]
        if(!dest) return
        const [table,parent,key]=JSON.parse(this.GET('.route'))
        if(parent==='repository' && dest===JSON.stringify(['repository','',key])) return
        if(dest!==this.GET('.route')) this.SET('.route',dest)
    """,
        path="^.path",
    )
    nav.dataController(
        """
        const [table,parent,key]=JSON.parse(state)
        const dest=parent==='repository'?JSON.stringify(['repository','',key]):state
        const paths=JSON.parse(this.GET('.paths'))
        const path=Object.keys(paths).find(p=>paths[p]===dest)||null
        if(path!==this.GET('.path'))this.SET('.path',path)
    """,
        state="^.route",
        _onStart=True,
    )


def project(card, data, rid, live=False):
    repo = data["repository"][rid]
    card.span(
        ("Privato" if repo["private"] == "Sì" else "Pubblico" if repo["private"] == "No" else "—")
        + "  ·  "
        + repo["default_branch"],
        class_="meta",
    )
    jump(card, repo["full_name"].split("/")[-1], route("repository", "", rid), "projectname")
    card.p(repo["description"])
    links = related(data, "repository", rid)
    bar = card.div(class_="links")
    for name in SECTIONS[:3]:
        jump(
            bar,
            TABLES[name][0] if live else f"{TABLES[name][0]} · {len(links.get(name, []))}",
            route(name, "repository", rid),
        )


def projects(pane, data, owner=None, live=False):
    groups = hierarchy(data)
    if owner is not None and owner not in data["organization"]:
        pane.p("Organizzazione non disponibile.")
        return
    if owner is not None:
        org = data["organization"][owner]
        jump(pane, "← Organizzazioni", route("home"))
        pane.h1(org["name"] if org["name"] != "—" else org["login"])
        pane.p(org["git_host_id"] + "  /  " + org["login"], class_="meta")
        pane.h2(f"Repository · {len(groups[owner])}")
        items = groups[owner]
    else:
        pane.h1("Organizzazioni")
        pane.p("Scegli un’organizzazione per esplorare i suoi repository.", class_="meta")
        items = list(data["organization"])
    cards = pane.div(class_="projects")
    for rid in items:
        card = cards.div(class_="project")
        if owner is None:
            org = data["organization"][rid]
            card.span(org["git_host_id"], class_="meta")
            jump(card, org["login"], route("organization", "", rid), "projectname")
            card.p(org["name"])
            jump(card, f"Repository · {len(groups[rid])}", route("organization", "", rid))
        else:
            project(card, data, rid, live)
    alone = groups.get(None, []) if owner is None else []
    if alone:
        pane.h2(f"Repository senza organizzazione · {len(alone)}")
        cards = pane.div(class_="projects")
        for rid in alone:
            project(cards.div(class_="project"), data, rid, live)
    if not items and not alone:
        pane.p("Nessun elemento disponibile.")


def repository(pane, data, key, section, owner_source, revision):
    repo = data["repository"][key]
    owner = repo["organization_id"]
    crumb = pane.div(class_="links")
    jump(crumb, "Organizzazioni", route("home"))
    if owner in data["organization"] and key in hierarchy(data)[owner]:
        crumb.span(" / ")
        jump(crumb, caption(data, "organization", owner), route("organization", "", owner))
    pane.h1(repo["full_name"])
    pane.p(
        repo["description"] + "  ·  " + repo["git_host_id"] + "  ·  " + repo["default_branch"],
        class_="meta",
    )
    sections = direct.RESOURCES if owner_source else SECTIONS
    if section not in sections:
        section = "branch"
    counts = {} if owner_source else related(data, "repository", key)
    tabs = pane.tabContainer(
        selectedPage="^.page",
        default_selectedPage=section,
        tabMode="underline",
        height="max(400px, 100dvh - 238px)",
    )
    for name in sections:
        panel = tabs.contentPane(pageName=name, title=TABLES[name][0], overflow="auto")
        if not owner_source:
            panel.set_attr(badge=len(counts.get(name, [])))
        # Keep the host's workspace authorization, including when embedded in Studio.
        panel.div().remote(
            "workspace",
            state=route(name, "repository", key),
            owner=owner_source,
            revision=revision,
            active="^.page",
            section=name,
            _if="active === section",
            _cachedRemote=True,
            _waitingMessage="Caricamento…",
        )


VIEWS = ("home", "archive", "connect", "explore", "changes", "source")


class Browser(FramePage):
    shell_id = "gitlot"
    datapath = "git"
    locale = "it-IT"

    has_explorer = False
    database_url = None
    desktop = False
    demo = True
    # The host application, when it offers the commands of this archive.
    operations = None
    can_write = False

    def main(self, root):
        app = root.main(class_="gitapp", datapath=self.datapath)
        app.dataSetter(".route", route("home"))
        app.dataSetter(".revision", 0)
        # Clear the previous repository's choice on navigation, not on refresh.
        app.dataController("this.SET('.view.page',null)", state="^.route")
        initial = ""
        if self.desktop and accounts.desktop_credentials():
            from pathlib import Path
            from . import onepassword

            try:
                if onepassword.reference(accounts.GITHUB, "status"):
                    initial = direct.MY_ORGS
                elif (Path.home() / "Library/Application Support/GramlotX/gitapp-use-gh").is_file():
                    initial = direct.CLI_ORGS
            except accounts.ConnectionProblem:
                pass
        app.dataSetter(".owner", initial)
        app.dataSetter(".draft", "")
        app.dataSetter(".provider", "github")
        app.dataSetter(".server", "")
        app.dataSetter(".notice", "")
        app.dataSetter(".busy", False)
        app.dataController("this.SET('.notice','')", provider="^.provider", server="^.server")
        app.dataFormula(
            ".status",
            "owner==='@gh-cli' ? 'GitHub CLI · Sola lettura' : owner==='@github' ? 'GitHub · Le mie organizzazioni · Sola lettura' : owner ? (owner.startsWith('forgejo|')?'Forgejo':'GitHub')+' · '+owner.split('|').pop() + ' · Sola lettura' : localLabel",
            localLabel="Archivio locale"
            if self.desktop and accounts.desktop_credentials()
            else "Dati dimostrativi · Sola lettura"
            if self.demo
            else "Archivio del server",
            owner="^.owner",
            _init=True,
        )
        app.dataController(
            "this.SET('.navClosed',window.matchMedia('(max-width: 720px)').matches)", _onStart=True
        )
        app.dataSetter(".chatOpen", False)
        body = app.framePane(height="100dvh", width="100%")
        body.top.set_attr(height="46px")
        bar = body.top.menu(
            presentation="bar",
            labelPosition="tooltip",
            aria_label="Gitlot",
            icon_size=20,
            height="46px",
            class_="gramlot-toolbar-graphite mast",
        )
        bar.menuline(
            caption="Navigazione",
            icon="panel-left",
            action="this.SET('.navClosed',!this.GET('.navClosed'))",
        )
        brand = bar.menuline(group=True)
        brand.strong("Gitlot")
        brand.span("^.status", class_="status")
        bar.spacer(flex=1)
        bar.menuline(
            icon="home",
            caption="Organizzazioni",
            action="this.SET('.route',dest)",
            dest=route("home"),
        )
        if self.has_explorer:
            bar.menuline(
                icon="search",
                caption="Esplora repository",
                action="this.SET('.route',dest)",
                dest=route("explore"),
            )
        bar.menuline(
            icon="refresh",
            caption="Aggiorna",
            action="this.SET('.revision',this.GET('.revision')+1)",
        )
        if self.desktop:
            bar.menuline(
                icon="link",
                caption="Collega organizzazione",
                action="this.SET('.route',dest)",
                dest=route("connect"),
            )
        self.settings_window(root, app, bar)
        if self.operations:
            app.span("^.notice", role="status", class_="notice", hidden="^.notice:=!{}")
        if self.desktop:
            bar.menuline(
                icon="panel-right",
                caption="Chat LLM",
                action="this.SET('.chatOpen',!this.GET('.chatOpen'))",
            )
        if self.has_explorer:
            self.sync_controls(app)
        app.dataSetter(".scope", "*")
        app.dataSetter(".scopeVersion", 0)
        app.dataController("this.SET('.scope','*')", owner="^.owner")
        body.center.remote(
            "shell",
            revision="^.revision",
            owner="^.owner",
            scope="^.scope",
            scopeVersion="^.scopeVersion",
        )
        if self.desktop:
            self.chat_panel(body)

    def settings_window(self, root, app, bar):
        app.dataSetter(".settingsOpen", False)
        app.dataSetter(".themeGroup", "gitlot-desktop" if self.desktop else "gitlot-web")
        app.dataController(
            "const release = gramlot.dom.mountIndexTheme(this.absDatapath('.'));"
            "gramlot.src.renderer.onDispose(this.parentNode, release);",
            _onStart=True,
        )
        bar.menuline(
            id="gitlot-settings-button",
            icon="settings",
            caption=self._texts()["settings"],
            checked="^.settingsOpen",
            action="gramlot_index.indexToggleSettings",
        )
        window = root.floatingPane(
            id="gitlot-settings",
            title=self._texts()["settings"],
            datapath=self.datapath,
            open="^.settingsOpen",
            width="var(--gramlot-comp-settings-width, 44rem)",
            height="var(--gramlot-comp-settings-height, 478px)",
        )
        window.frame.center.set_attr(padding="12px", overflow="auto")
        SettingsPane(window.frame.center, page=self)

    @source
    def shell(self, root, revision=0, owner="", scope="*", **kwargs):
        try:
            data = (
                direct.organization(owner, revision)
                if owner and self.desktop
                else read(self.database_url, inventory_only=True)
            )
        except direct.ConnectionProblem as error:
            self.connect(root.div(class_="content", datapath="git"), str(error))
            return
        except psycopg.Error:
            root.p("Archivio non raggiungibile. Riprova con Aggiorna.")
            return
        if self.has_explorer:
            data = self.following(data, scope)
        layout = root.borderContainer(height="100%", width="100%", datapath="git")
        nav = layout.contentPane(
            region="left",
            width="min(310px, 52vw)",
            minSize=150,
            maxSize=480,
            splitter=True,
            hidden="^.navClosed",
            class_="side",
            overflow="auto",
        )
        jump(nav, "Organizzazioni", route("home"), "navitem")
        if self.has_explorer:
            nav.p(
                "^git.sync.summary", role="status", class_="meta", hidden="^git.sync.summary:=!{}"
            )
        counts = None
        if self.desktop:
            try:
                counts = repository_counts(self.database_url, data, live=bool(owner))
            except psycopg.Error:
                counts = {}
                nav.p("Conteggi locali non disponibili.", class_="note")
        navigation(nav, data, counts)
        if counts and any(any(pair) for pair in counts.values()):
            legend = nav.div(class_="counter-key")
            legend.span("PR aperte", class_="pr-key")
            legend.span("Issue aperte", class_="issue-key")
        if owner:
            nav.p("Repository via API · Conteggi dal database locale", class_="meta")
            nav.button(
                "Archivio locale",
                class_="navitem button--quiet",
                action="this.SET('git.route',home);this.SET('git.owner','')",
                home=route("home"),
            )
            jump(nav, "Cambia organizzazione", route("connect"), "navitem")
        else:
            nav.h3("Archivio")
            jump(nav, "Tutte le tabelle", route("archive"), "navitem")
            jump(nav, "Eventi webhook", route("webhook_event"), "navitem")
            if self.operations:
                jump(nav, "File modificati", route("changes"), "navitem")
        layout.contentPane(region="center", class_="content", overflow="auto").remote(
            "workspace", state="^.route", revision=revision, owner=owner, scope=scope
        )

    def command(self, pane, label, operation, **arguments):
        """A button for the run_command endpoint of the page. It then reads the archive again."""
        pane.button(label, disabled="^git.busy").dataRpc(
            "run_command",
            operation=operation,
            arguments=json.dumps(arguments),
            result_path="git.notice",
            _onCalling="this.SET('git.busy',true);this.SET('git.notice','Operazione in corso…')",
            _onResult="this.SET('git.busy',false);this.SET('git.revision',this.GET('git.revision')+1)",
            _onError="this.SET('git.busy',false);this.SET('git.notice','Operazione non riuscita')",
        )

    def repository_commands(self, pane, repo, key):
        if not self.can_write or self.demo:
            return
        bar = pane.div(class_="links")
        self.command(bar, "Sincronizza dal server Git", "git_sync", repository_id=key)
        if getattr(self.operations.service, "fixed_scope", False):
            return
        for field, on, off in (
            ("webhook_sync", "Abilita webhook", "Disabilita webhook"),
            ("inactive", "Disattiva repository", "Riattiva repository"),
        ):
            active = repo.get(field) == "Sì"
            values = {"repository_id": key, field: not active}
            self.command(bar, off if active else on, "git_repository_update", **values)

    def event(self, pane, key):
        """The branch or tag of a push, its changed files and the retry of a failed event."""
        event = self.operations.git_event(key)
        if event["processing"] == "failed" and self.can_write:
            self.command(
                pane.div(class_="links"), "Rimetti in coda", "git_event_retry", event_id=key
            )
        if event.get("title"):
            pane.p(f"#{event['number']}  ·  {event['action']}  ·  {event['title']}", class_="meta")
        if not event.get("ref"):
            return
        pane.p(f"{event['ref']}  ·  {event['after'][:12]}", class_="meta")
        for change in event.get("changes", [])[:200]:
            label = f"{change['status']}  {change['path']}"
            if change["status"] in ("D", "T"):
                pane.p(label, class_="meta")
            else:
                target = [event["repo_id"], event["after"], change["path"]]
                jump(pane, label, route("source", "", json.dumps(target)), "fileitem")

    def changed_files(self, pane, key=""):
        pane.h1("File modificati")
        files = self.operations.git_changes()["files"]
        pane.p("File degli ultimi 50 push elaborati.", class_="meta")
        if not files:
            pane.p("Nessun file disponibile.")
        for item in files:
            target = json.dumps([item["repository_id"], item["sha"], item["path"]])
            label = f"{item['path']}  ·  {item['title']}  ·  {item['sha'][:12]}"
            jump(pane, label, route("source", "", target), "fileitem")

    def source_file(self, pane, key=""):
        jump(pane, "← File modificati", route("changes"))
        try:
            repository_id, sha, path = json.loads(key)
            if self.operations.service is None:
                raise LookupError
            document = self.operations.service.source(repository_id, sha, path)
        except (ValueError, TypeError, LookupError):
            pane.p("File non disponibile a questa revisione.")
            return
        pane.h1(document["path"])
        pane.p(document["sha"], class_="meta")
        pane.pre(document["text"], class_="sourcetext")

    @endpoint
    def account(self, provider=None, server="", operation=None, **kwargs):
        if not self.desktop:
            return "Usa Gitlot sul Mac."
        try:
            result = accounts.manage(provider, server, operation)
            if operation != "status":
                direct.section.cache_clear()
                direct.organization.cache_clear()
            return result
        except direct.ConnectionProblem as error:
            return str(error)

    def connect(self, pane, error=""):
        pane.h1("Collega organizzazione")
        pane.p(
            "Collega il catalogo in lettura. In Esplora puoi salvare e allineare i repository selezionati sul Mac."
        )
        if error:
            pane.p(error, class_="note")
        if accounts.desktop_credentials():
            pane.h2("Le mie organizzazioni GitHub")
            for label, mode in (
                ("Da 1Password", direct.MY_ORGS),
                ("Da GitHub CLI", direct.CLI_ORGS),
            ):
                pane.button(
                    label,
                    action="""this.SET('git.route',dest)
                    if(this.GET('git.owner')===mode)this.SET('git.revision',this.GET('git.revision')+1)
                    else this.SET('git.owner',mode)""",
                    dest=route("home"),
                    mode=mode,
                )
            settings = pane.formlet(col_min_width="15rem", class_="settings")
            provider = settings.select(value="^git.provider", lbl="Provider")
            provider.option("GitHub", value="github")
            provider.option("Forgejo", value="forgejo")
            settings.textbox(
                value="^git.server",
                live=True,
                lbl="Server (solo Forgejo)",
                placeholder="https://git.example.org",
                width="100%",
            )
            pane.h2("Token del server")
            pane.p(
                "Per ogni server puoi usare il Portachiavi del Mac oppure 1Password. Per GitHub pubblico il token è facoltativo."
            )
            tools = pane.div(class_="connector")
            for label, op in [
                ("Stato token", "status"),
                ("Salva nel Portachiavi", "save"),
                ("Rimuovi token locale", "remove"),
                ("Usa 1Password", "op_save"),
                ("Scollega 1Password", "op_remove"),
            ]:
                tools.button(label, disabled="^git.busy").dataRpc(
                    "account",
                    provider="=git.provider",
                    server="=git.server",
                    operation=op,
                    result_path="git.notice",
                    _onCalling="this.SET('git.busy',true);this.SET('git.notice','Operazione in corso…')",
                    _onResult="this.SET('git.busy',false)",
                    _onError="this.SET('git.busy',false);this.SET('git.notice','Operazione non riuscita')",
                )
            pane.p(
                "Con 1Password incolla solo il riferimento op://cassaforte/elemento/campo nella finestra del Mac. Il token locale resta sospeso finché non scolleghi 1Password.",
                class_="meta",
            )
            pane.p("^git.notice", class_="meta")
        else:
            pane.p(
                "Anteprima pubblica GitHub. I token si gestiscono solo nell’app installata sul Mac."
            )
        form = pane.formlet(col_min_width="15rem", class_="settings")
        form.textbox(
            value="^git.draft",
            live=True,
            lbl="Organizzazione",
            placeholder="es. gramlot-org",
            width="230px",
        )
        actions = pane.div(class_="connector")
        actions.button(
            "Collega",
            action="""const owner=(this.GET('git.draft')||'').trim().toLowerCase()
            if(!owner){this.SET('git.notice','Inserisci il nome dell’organizzazione.');return}
            this.SET('git.route',JSON.stringify(['organization','',owner]))
            const provider=this.GET('git.provider')
            const server=provider==='forgejo'?(this.GET('git.server')||'').trim():''
            const source=provider+'|'+server+'|'+owner
            if(source===this.GET('git.owner'))this.SET('git.revision',this.GET('git.revision')+1)
            else this.SET('git.owner',source)""",
        )
        actions.button(
            "Archivio locale" if accounts.desktop_credentials() else "Torna alla demo",
            action="this.SET('git.route',dest);this.SET('git.owner','')",
            dest=route("home"),
        )

    def repository_section(self, owner, revision, repo, table):
        return direct.section(owner, revision, repo, table), None

    @source
    def workspace(
        self, root, state=None, revision=0, owner="", section=None, active=None, **kwargs
    ):
        try:
            table, parent, key = json.loads(state)
            if (
                not all(isinstance(v, str) for v in (table, parent, key))
                or (table not in TABLES and table not in VIEWS)
                or (parent and parent not in TABLES)
            ):
                raise ValueError
        except (ValueError, TypeError):
            root.p("Vista non disponibile.")
            return
        if table == "connect" and self.desktop:
            return self.connect(root.div())
        if table in ("changes", "source"):
            if self.operations:
                show = self.changed_files if table == "changes" else self.source_file
                show(root.div(datapath="git.view"), key)
            return
        try:
            data = (
                direct.organization(owner, revision)
                if owner and self.desktop
                else read(self.database_url, inventory_only=table in ("home", "explore"))
            )
        except direct.ConnectionProblem as error:
            root.p(str(error))
            return
        except psycopg.Error:
            root.p("Archivio non raggiungibile. Riprova con Aggiorna.")
            return
        pane = root.div(datapath="git.view")
        if self.has_explorer:
            scope = kwargs.get("scope", "*")
            if table == "explore":
                return self.explore(pane, data, owner, revision, scope)
            if table in ("home", "organization"):
                data = self.following(data, scope)
        elif table == "explore":
            return
        if table == "home":
            if self.has_explorer and not data["repository"]:
                pane.h1("Nessun repository seguito")
                jump(pane, "Esplora repository", route("explore"))
                return
            return projects(pane, data)
        if table == "archive":
            pane.h1("Tutte le tabelle")
            for group, entries in GROUPS.items():
                pane.h3(group)
                bar = pane.div(class_="links")
                for name, (label, _) in entries.items():
                    jump(bar, f"{label} · {len(data[name])}", route(name))
            return
        if table == "organization" and not parent and key:
            return projects(pane, data, key, bool(owner))
        if table == "repository" and key and not parent:
            table, parent = "branch", "repository"
        title, fields = TABLES[table]
        if parent == "repository" and table in SECTIONS and key in data[parent]:
            if section is None:
                if not owner:
                    self.repository_commands(pane, data["repository"][key], key)
                return repository(pane, data, key, table, owner, revision)
            if section != table or active != table:
                return
            pane = pane.div(datapath=".sections." + table)
            if owner:
                try:
                    data, stamp = self.repository_section(owner, revision, key, table)
                    pane.p(
                        f"Archivio locale · {stamp} · fino a 100 righe"
                        if stamp
                        else "Prima pagina API · fino a 100 elementi su GitHub e 50 su Forgejo.",
                        class_="meta",
                    )
                except psycopg.Error:
                    pane.p("Archivio locale non raggiungibile.", class_="note")
                    return
                except direct.ConnectionProblem as error:
                    pane.p(str(error), class_="note")
                    return
            ids = related(data, parent, key).get(table, [])
            fields = [field for field in fields if field != "repository_id"]
        else:
            ids = list(data[table])
            if parent:
                ids = related(data, parent, key).get(table, []) if key in data[parent] else []
            elif key:
                ids = [key] if key in data[table] else []
            head = pane.div(class_="heading")
            head.h1(title)
            head.span(str(len(ids)), class_="total")
            if parent:
                jump(head, "← " + caption(data, parent, key), route(parent, "", key))
            if parent or key:
                jump(head, "Mostra tutti", route(table))
        self.records(pane, data, table, fields, ids, key, owner, revision)

    def records(self, pane, data, table, fields, ids, key, owner, revision):
        if not ids:
            pane.p("Nessun record disponibile.")
            return
        if table == "webhook_event":
            if self.demo:
                pane.p(
                    "Consegne di esempio. La ricezione dei webhook è disattivata.", class_="note"
                )
            elif self.can_write and self.operations.service:
                self.command(pane.div(class_="links"), "Elabora eventi in attesa", "git_process")
        rows = Bag()
        for i, rid in enumerate(ids):
            row = data[table][rid]
            values = {
                f: (caption(data, REFS[f], row[f]) if f in REFS else row[f]) for f in fields[:5]
            }
            rows.set_item("r" + str(i), None, recordkey=rid, **values)
        pane.dataSetter(".rows", rows)
        # A grid publishes its selection. Never show an unrelated first row
        # while the user is filtering a multi-record collection.
        pane.dataSetter(".selected", ids[0] if len(ids) == 1 else None)
        grid = pane.frameGrid(
            columnFilters=True,
            storepath=".rows",
            rowMode="attributes",
            selectionMode="single",
            selected_recordkey="^.selected",
            height="clamp(208px,39vh,416px)",
            searchOn=True,
            searchLiteral=True,
            width="100%",
            class_="records",
        )
        columns = grid.grid.struct()
        for i, field in enumerate(fields[:5]):
            width = (
                245
                if i == 0
                else 210
                if field in ("repository_id", "commit_id", "commit_sha", "branch_id")
                else 155
            )
            columns.column(
                field,
                name=LABELS.get(field, field.replace("_", " ").capitalize()),
                width=f"{width}px",
            )
        pane.p(
            "Seleziona una riga per vedere i dettagli.", class_="meta", hidden="^.selected:=!!{}"
        )
        pane.div(class_="detail", hidden="^.selected:=!{}").remote(
            "detail",
            table=table,
            record="^.selected",
            _if="record != null && record !== ''",
            revision=revision,
            owner=owner,
            repo=key,
        )

    @source
    def detail(
        self, root, table=None, record=None, fallback=None, owner="", repo="", revision=0, **kwargs
    ):
        key = record or fallback
        if not isinstance(table, str) or table not in TABLES or not isinstance(key, str):
            return
        try:
            data = (
                self.repository_section(owner, revision, repo, table)[0]
                if owner and self.desktop
                else read(self.database_url)
            )
        except direct.ConnectionProblem as error:
            root.p(str(error))
            return
        except psycopg.Error:
            root.p("Impossibile leggere la scheda. Riprova con Aggiorna.")
            return
        if key not in data[table]:
            root.p("Record non disponibile.")
            return
        root.h2(caption(data, table, key))
        if table == "webhook_event" and self.operations:
            self.event(root, key)
        if table in ("repository", "organization"):
            jump(root, "Apri pagina", route(table, "", key))
        links = related(data, table, key)
        if links:
            group = root.div(class_="links")
            for child, ids in links.items():
                jump(group, f"{TABLES[child][0]} · {len(ids)}", route(child, table, key))
        details = root.formlet(col_min_width="210px", gap="16px", class_="facts")
        for field, value in data[table][key].items():
            cell = details.div(
                lbl=LABELS.get(field, field.replace("_", " ").capitalize()),
                overflow_wrap="anywhere",
            )
            target = REFS.get(field)
            if target and value in data[target] and (not owner or target == "repository"):
                jump(cell, caption(data, target, value), route(target, "", value))
            else:
                cell.span(value)
