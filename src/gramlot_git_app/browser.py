"""The Git app alone on the local computer. A site mounts the applications in its own recipe."""

import argparse
import os

import uvicorn
from kajenn import AsgiServer, Response
from kajenn.config.templates import DefaultConfiguration
from kajenn.middleware import BaseMiddleware
from kajenn.session.avatar import Avatar

from .application import PAGES, READ, WRITE, GitApplication, GitHooks

LOCAL_NAMES = ("localhost", "127.0.0.1")


class LocalAccess(BaseMiddleware):
    """Give the local person each operation. Refuse other host names and foreign origins."""

    middleware_order = 75

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            host = headers.get(b"host", b"").decode("latin-1")
            name = host.partition(":")[0]
            origin = headers.get(b"origin", b"").decode("latin-1")
            known = name in LOCAL_NAMES or name.endswith(".localhost")
            if not known or origin not in ("", f"http://{host}", f"https://{host}"):
                return await Response("Forbidden", 403)(scope, receive, send)
            if not scope["path"].startswith("/hooks/"):
                scope = dict(scope, auth=Avatar("local", [READ, WRITE]))
        await self.app(scope, receive, send)


def create(dsn=None, service=None, demo=False):
    class Site(DefaultConfiguration):
        def applications_section(self, cfg):
            apps = cfg.applications(default="git")
            apps.application(
                code="git",
                mount="git",
                app_class=GitApplication,
                pages=PAGES,
                dsn=dsn,
                service=service,
                demo=demo,
            ).request(body="raw")
            if service:
                apps.application(
                    code="hooks", mount="hooks", app_class=GitHooks, service=service
                ).request(body="raw")

    return AsgiServer(
        config=Site,
        middleware_registry={"local_access": LocalAccess},
        middleware={"local_access": True},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--demo", action="store_true", help="the database holds the synthetic seed")
    args = parser.parse_args()
    if os.environ.get("GITLOT_SAGE_DSN"):
        from .sage import open_service

        service, _ = open_service(
            os.environ["GITLOT_SAGE_DSN"], os.environ["SAGE_PROFILE"], os.environ["SAGE_MIRRORS"]
        )
        app = create(service=service)
    else:
        app = create(os.environ["GITAPP_BROWSER_DSN"], demo=args.demo)
    uvicorn.run(app, host="127.0.0.1", port=args.port, ws="none")
