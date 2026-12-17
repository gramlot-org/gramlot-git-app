"""GramlotX desktop entry point."""

import os
from gramlot import ChatPane
from gramlot.collections.chat import mygramlot as chat
from packages.main.chat import GitChatStore, models

from gramlot_py_server.kajennspa import Page as BasePage

from packages.main.views import Browser
from packages.main.initialize import prepare


class Page(Browser, BasePage):
    title = "Git App"
    desktop = True
    gramlots = [chat]
    js_auto_requires = "{page}_aux"
    locale = "it-IT"
    css = ("/themes/gramlot-compact/theme.css",)
    css_requires = "index"

    @property
    def database_url(self):
        return os.environ["GRAMLOT_DATABASE_URL"]

    def main(self, root):
        prepare(self.database_url)
        super().main(root)

    def chat_panel(self, body):
        panel = body.aside(
            class_="assistant", id="git-assistant", aria_label="Chat LLM", hidden="^.chatOpen:=!{}"
        )
        header = panel.div(class_="chat-head")
        header.strong("Chat LLM")
        header.button(
            icon="panel-right",
            title="Chiudi chat",
            aria_label="Chiudi chat",
            variant="quiet",
            class_="chat-command",
            action="this.SET('.chatOpen',false)",
        )
        choices = models()
        panel.p(
            "Invia solo ciò che scrivi e gli ultimi scambi con lo stesso modello. Non incollare token. /aiuto apre la guida locale."
            if choices
            else "Guida locale con /aiuto. I modelli si usano nell’app installata sul Mac.",
            class_="chat-note",
        )
        ui = ChatPane(
            panel,
            datapath=".assistant",
            models=choices or {"offline": "Guida locale"},
            flex=1,
            min_height=0,
        )
        ui.attachmentButton.set_attr(hidden=True)
        ui.editor.set_attr(placeholder="Scrivi un messaggio…", aria_label="Messaggio")
        ui.modelSelector.set_attr(title="Modello", aria_label="Modello", max_width="70%")
        ui.sendButton.set_attr(title="Invia messaggio", aria_label="Invia messaggio")
        ui.toolbar.button(
            icon="chat-new",
            title="Nuova chat",
            aria_label="Nuova chat",
            variant="quiet",
            disabled="^.pending",
            class_="chat-command",
        ).dataController(func="chatReset", chat_id="main")


class PageStore(GitChatStore):
    pass
