"""GramlotX desktop entry point."""

import os

from gramlot_py_server.kajennspa import Page as BasePage

from packages.main.views import Browser
from packages.main.initialize import prepare


class Page(Browser, BasePage):
    title = "Git App"
    desktop = True
    locale = "it-IT"
    css = ("/themes/gramlot-compact/theme.css",)
    css_requires = "index"

    @property
    def database_url(self):
        return os.environ["GRAMLOT_DATABASE_URL"]

    def main(self, root):
        prepare(self.database_url)
        super().main(root)
