import json

import psycopg
from gramlot import endpoint
from kajenn.exceptions import HTTPException

from gramlot_git_app.application import WRITE
from gramlot_git_app.views import Browser

RESULTS = {
    "git_event_retry": lambda r: "Evento rimesso in coda.",
    "git_process": lambda r: (
        f"Eventi elaborati: {len(r['processed'])}. Non riusciti: {r['failed']}."
    ),
    "git_repository_update": lambda r: "Repository aggiornato.",
    "git_sync": lambda r: f"{r['full_name']} sincronizzato.",
}


class Page(Browser):
    title = "Gitlot · Archivio Git"
    css = ("/themes/gramlot-index/theme.css", "/browser.css")

    @property
    def database_url(self):
        return self.application.dsn

    @property
    def demo(self):
        return self.application.demo

    @property
    def operations(self):
        return self.application

    @property
    def can_write(self):
        return self.application.allows(self.request_identity, WRITE)

    @endpoint
    def run_command(self, operation=None, arguments="{}", **kwargs):
        """Run one write operation for a person that has the tag. Return the text of the result."""
        if not self.can_write or operation not in RESULTS:
            return "Operazione non autorizzata."
        try:
            result = getattr(self.application, operation)(**json.loads(arguments))
        except HTTPException as error:
            return error.detail
        except psycopg.Error:
            return "Archivio non raggiungibile."
        return RESULTS[operation](result)
