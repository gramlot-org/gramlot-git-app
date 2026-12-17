"""Git App, table explorer for an isolated demonstration database."""

import json

import psycopg
from genro_bag import Bag
from gramlot import source
from .catalog import GROUPS, TABLES, REFS, LABELS, read, caption, related


def route(table, parent="", key=""):
    return json.dumps([table, parent, key])


def jump(pane, label, target, style="jump"):
    pane.button(
        label, action="this.SET('git.route', dest)", dest=target, class_=style + " button--quiet"
    )


class Browser:
    database_url = None
    desktop = False

    def main(self, root):
        app = root.main(class_="gitapp", datapath="git")
        app.dataSetter(".route", route("repository"))
        app.dataSetter(".revision", 0)
        bar = app.header(class_="mast")
        bar.strong("Git App")
        bar.span("Dati dimostrativi  ·  Sola lettura", class_="status")
        bar.button(
            "Aggiorna",
            action="this.SET('.revision',this.GET('.revision')+1)",
            class_="reload button--quiet",
        )
        mobile = app.div(class_="mobile")
        picker = mobile.select(value="^.table", lbl="Tabella", width="100%")
        for table, (label, _) in TABLES.items():
            picker.option(label, value=table)
        mobile.dataController(
            "if (table && JSON.parse(this.GET('.route'))[0] !== table) this.SET('.route', JSON.stringify([table,'','']))",
            table="^.table",
        )
        mobile.dataController(
            "this.SET('.table',JSON.parse(route)[0])", route="^.route", _onStart=True
        )
        app.div(class_="work").remote("workspace", state="^.route", revision="^.revision")

    @source
    def workspace(self, root, state=None, revision=0, **kwargs):
        try:
            table, parent, key = json.loads(state)
            if (
                not all(isinstance(v, str) for v in (table, parent, key))
                or table not in TABLES
                or (parent and parent not in TABLES)
            ):
                raise ValueError
        except (ValueError, TypeError):
            root.p("Vista non disponibile.")
            return
        try:
            data = read(self.database_url)
        except psycopg.Error:
            root.p("Archivio non raggiungibile. Riprova con Aggiorna.")
            return
        nav = root.nav(class_="side")
        for group, entries in GROUPS.items():
            nav.h3(group)
            for name, (label, _) in entries.items():
                jump(
                    nav,
                    label + "   " + str(len(data[name])),
                    route(name),
                    "navitem current" if name == table else "navitem",
                )
        pane = root.div(class_="content", datapath="git.view")
        if self.desktop and table == "repository" and not parent and not key:
            overview = pane.div(class_="overview")
            for name, icon in [
                ("organization", "users"),
                ("issue", "list"),
                ("webhook_event", "clock"),
            ]:
                card = overview.div()
                card.span(TABLES[name][0])
                card.strong(str(len(data[name])))
                card.button(
                    icon=icon,
                    title=TABLES[name][0],
                    aria_label=TABLES[name][0],
                    action="this.SET('git.route', dest)",
                    dest=route(name),
                    variant="quiet",
                )
        title, fields = TABLES[table]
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
            "detail", table=table, record="^.selected", fallback=ids[0], revision=revision
        )

    @source
    def detail(self, root, table=None, record=None, fallback=None, **kwargs):
        key = record or fallback
        if not isinstance(table, str) or table not in TABLES or not isinstance(key, str):
            return
        try:
            data = read(self.database_url)
        except psycopg.Error:
            root.p("Impossibile leggere la scheda. Riprova con Aggiorna.")
            return
        if key not in data[table]:
            root.p("Record non disponibile.")
            return
        root.h2(caption(data, table, key))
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
            if target and value in data[target]:
                jump(cell, caption(data, target, value), route(target, "", value))
            else:
                cell.span(value)
