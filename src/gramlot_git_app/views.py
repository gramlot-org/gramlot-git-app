"""Git App, table explorer for an isolated demonstration database."""

import json

import psycopg
from genro_bag import Bag
from gramlot import source, endpoint
from . import direct, accounts
from .catalog import GROUPS, TABLES, REFS, LABELS, read, caption, related, hierarchy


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


def navigation(nav, data):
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
            children.set_item(f"r{j}", None, caption=repo["full_name"].split("/")[-1])
            paths[f"{path}.r{j}"] = route("repository", "", rid)
        nodes.set_item(path, children, caption=label, badge=len(repos))
    nav.dataSetter(".nodes", nodes)
    nav.dataSetter(".paths", json.dumps(paths))
    nav.tree(
        storepath=".nodes",
        labelAttribute="caption",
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
            repo = data["repository"][rid]
            card.span(
                (
                    "Privato"
                    if repo["private"] == "Sì"
                    else "Pubblico"
                    if repo["private"] == "No"
                    else "—"
                )
                + "  ·  "
                + repo["default_branch"],
                class_="meta",
            )
            jump(
                card, repo["full_name"].split("/")[-1], route("repository", "", rid), "projectname"
            )
            card.p(repo["description"])
            links = related(data, "repository", rid)
            bar = card.div(class_="links")
            for name in SECTIONS[:3]:
                jump(
                    bar,
                    TABLES[name][0] if live else f"{TABLES[name][0]} · {len(links.get(name, []))}",
                    route(name, "repository", rid),
                )
    if not items:
        pane.p("Nessun elemento disponibile.")


def repository(pane, data, key, section, live=False):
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
    links = related(data, "repository", key)
    bar = pane.div(class_="links tabs")
    for name in direct.RESOURCES if live else SECTIONS:
        jump(
            bar,
            TABLES[name][0] if live else f"{TABLES[name][0]} · {len(links.get(name, []))}",
            route(name, "repository", key),
            "jump active" if section == name else "jump",
        )
    return links.get(section, [])


class Browser:
    database_url = None
    desktop = False

    def main(self, root):
        app = root.main(class_="gitapp", datapath="git")
        app.dataSetter(".route", route("home"))
        app.dataSetter(".revision", 0)
        app.dataSetter(".owner", "")
        app.dataSetter(".draft", "")
        app.dataSetter(".provider", "github")
        app.dataSetter(".server", "")
        app.dataSetter(".notice", "")
        app.dataSetter(".busy", False)
        app.dataController("this.SET('.notice','')", provider="^.provider", server="^.server")
        app.dataFormula(
            ".status",
            "owner ? (owner.startsWith('forgejo|')?'Forgejo':'GitHub')+' · '+owner.split('|').pop() + ' · Sola lettura' : 'Dati dimostrativi · Sola lettura'",
            owner="^.owner",
            _init=True,
        )
        bar = app.header(class_="mast")
        bar.strong("Git App")
        bar.span("^.status", class_="status")
        tools = bar.div(class_="mast-tools", role="toolbar", aria_label="Comandi Git App")

        def command(icon, label, action, **kw):
            tools.button(
                icon=icon,
                title=label,
                aria_label=label,
                action=action,
                variant="quiet",
                class_="mast-command",
                **kw,
            )

        command("home", "Organizzazioni", "this.SET('.route',dest)", dest=route("home"))
        command("refresh", "Aggiorna", "this.SET('.revision',this.GET('.revision')+1)")
        if self.desktop:
            command(
                "link", "Collega organizzazione", "this.SET('.route',dest)", dest=route("connect")
            )
            app.dataSetter(".chatOpen", False)
            command(
                "chat",
                "Chat LLM",
                "this.SET('.chatOpen',!this.GET('.chatOpen'))",
                aria_expanded="^.chatOpen",
                aria_controls="git-assistant",
                id="chat-opener",
            )
        body = app.div(class_="git-body")
        body.div(class_="work").remote("shell", revision="^.revision", owner="^.owner")
        if self.desktop:
            self.chat_panel(body)

    @source
    def shell(self, root, revision=0, owner="", **kwargs):
        try:
            data = (
                direct.organization(owner, revision)
                if owner and self.desktop
                else read(self.database_url)
            )
        except direct.ConnectionProblem as error:
            root.div()
            self.connect(root.div(class_="content", datapath="git"), str(error))
            return
        except psycopg.Error:
            root.p("Archivio non raggiungibile. Riprova con Aggiorna.")
            return
        nav = root.nav(class_="side", datapath="git")
        jump(nav, "Organizzazioni", route("home"), "navitem")
        navigation(nav, data)
        if owner:
            nav.p("Lettura diretta via API", class_="meta")
            jump(nav, "Cambia organizzazione", route("connect"), "navitem")
        else:
            nav.h3("Archivio")
            jump(nav, "Tutte le tabelle", route("archive"), "navitem")
            jump(nav, "Eventi webhook", route("webhook_event"), "navitem")
        root.div(class_="content", datapath="git").remote(
            "workspace", state="^.route", revision=revision, owner=owner
        )

    @endpoint
    def account(self, provider=None, server="", operation=None, **kwargs):
        if not self.desktop:
            return "Usa Git App sul Mac."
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
            "Lettura diretta via API. I risultati restano in memoria e non modificano le tabelle della demo."
        )
        if error:
            pane.p(error, class_="note")
        if accounts.desktop_credentials():
            settings = pane.div(class_="connector")
            provider = settings.select(value="^git.provider", lbl="Provider")
            provider.option("GitHub", value="github")
            provider.option("Forgejo", value="forgejo")
            settings.textbox(
                value="^git.server",
                live=True,
                lbl="Server (solo Forgejo)",
                placeholder="https://git.example.org",
                width="280px",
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
        form = pane.div(class_="connector")
        form.textbox(
            value="^git.draft",
            live=True,
            lbl="Organizzazione",
            placeholder="es. gramlot-org",
            width="230px",
        )
        form.button(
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
        form.button(
            "Torna alla demo",
            action="this.SET('git.route',dest);this.SET('git.owner','')",
            dest=route("home"),
        )

    @source
    def workspace(self, root, state=None, revision=0, owner="", **kwargs):
        try:
            table, parent, key = json.loads(state)
            if (
                not all(isinstance(v, str) for v in (table, parent, key))
                or (table not in TABLES and table not in ("home", "archive", "connect"))
                or (parent and parent not in TABLES)
            ):
                raise ValueError
        except (ValueError, TypeError):
            root.p("Vista non disponibile.")
            return
        if table == "connect" and self.desktop:
            return self.connect(root.div())
        try:
            data = (
                direct.organization(owner, revision)
                if owner and self.desktop
                else read(self.database_url)
            )
        except direct.ConnectionProblem as error:
            root.p(str(error))
            return
        except psycopg.Error:
            root.p("Archivio non raggiungibile. Riprova con Aggiorna.")
            return
        pane = root.div(datapath="git.view")
        if table == "home":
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
            if owner:
                try:
                    data = direct.section(owner, revision, key, table)
                except direct.ConnectionProblem as error:
                    repository(pane, data, key, table, True)
                    pane.p(str(error), class_="note")
                    return
            ids = repository(pane, data, key, table, bool(owner))
            if owner:
                pane.p(
                    "Prima pagina API · fino a 100 elementi su GitHub e 50 su Forgejo. Aggiorna per rileggere.",
                    class_="meta",
                )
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
        if not ids:
            pane.p("Nessun record disponibile.")
            return
        if table == "webhook_event":
            pane.p("Consegne di esempio. La ricezione dei webhook è disattivata.", class_="note")
        rows = Bag()
        for i, rid in enumerate(ids):
            row = data[table][rid]
            values = {
                f: (caption(data, REFS[f], row[f]) if f in REFS else row[f]) for f in fields[:5]
            }
            rows.set_item("r" + str(i), None, recordkey=rid, **values)
        pane.dataSetter(".rows", rows)
        pane.dataSetter(".selected", ids[0])
        grid = pane.frameGrid(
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
        grid.grid.set_attr(columnFilters=True)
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
        pane.div(class_="detail").remote(
            "detail",
            table=table,
            record="^.selected",
            fallback=ids[0],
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
                direct.section(owner, revision, repo, table)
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
        if table in ("repository", "organization"):
            jump(root, "Apri pagina", route(table, "", key))
        links = related(data, table, key)
        if links:
            group = root.div(class_="links")
            for child, ids in links.items():
                jump(group, f"{TABLES[child][0]} · {len(ids)}", route(child, table, key))
        details = root.div(class_="facts")
        for field, value in data[table][key].items():
            item = details.dl()
            item.dt(LABELS.get(field, field.replace("_", " ").capitalize()))
            cell = item.dd()
            target = REFS.get(field)
            if target and value in data[target] and (not owner or target == "repository"):
                jump(cell, caption(data, target, value), route(target, "", value))
            else:
                cell.span(value)
