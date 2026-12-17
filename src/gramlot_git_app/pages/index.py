from gramlot import Page as BasePage
from gramlot_git_app.views import Browser


class Page(Browser, BasePage):
    title = "Git App · Archivio Git"
    css = ("/themes/gramlot-compact/theme.css", "/browser.css")
