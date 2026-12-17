"""ASGI views for the private Studio mount."""

import asyncio
import html
import json
from urllib.parse import parse_qsl, urlencode


async def respond(send, status, data, mime="application/json"):
    body = (json.dumps(data) if mime == "application/json" else data).encode()
    await send(
        dict(
            type="http.response.start",
            status=status,
            headers=[
                (b"content-type", (mime + "; charset=utf-8").encode()),
                (b"cache-control", b"private, no-store"),
                (b"x-content-type-options", b"nosniff"),
                (b"content-security-policy", b"default-src 'none'; frame-ancestors 'self'"),
            ],
        )
    )
    await send(dict(type="http.response.body", body=body))


class StudioGit:
    """Mount only inside authentication, with a principal-bound service."""

    def __init__(self, app, fallback, source_url="/git/source"):
        self.app, self.fallback, self.source_url = app, fallback, source_url

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] not in ("/git/", "/git/source"):
            return await self.fallback(scope, receive, send)
        if scope["method"] != "GET":
            return await respond(send, 405, {})
        if scope["path"] == "/git/":
            items = []
            for item in await asyncio.to_thread(self.app.links):
                query = {k: item[k] for k in ("repository_id", "sha", "path", "line")}
                href = html.escape(self.source_url + "?" + urlencode(query))
                label = html.escape(
                    f"{item['title']} · {item['repository_id']} · {item['sha'][:12]} · {item['path']}:{item['line']}"
                )
                items.append(f'<li><a href="{href}">{label}</a></li>')
            return await respond(
                send,
                200,
                '<!doctype html><meta charset="utf-8"><title>Git App</title><h1>Git App</h1><ul>'
                + "".join(items)
                + "</ul>",
                "text/html",
            )
        try:
            pairs = parse_qsl(scope["query_string"].decode(), strict_parsing=True, max_num_fields=4)
            args = dict(pairs)
            if set(args) != {"repository_id", "sha", "path", "line"}:
                raise LookupError
            args["line"] = int(args["line"])
            result = await asyncio.to_thread(self.app.source, **args)
        except (ValueError, LookupError):
            return await respond(send, 404, {})
        await respond(send, 200, result)


class Webhook:
    """Separate ingress. Do not mount the private views on this application."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            raise NotImplementedError
        parts = scope["path"].split("/")
        if len(parts) != 3 or parts[1] != "hooks" or scope["method"] != "POST":
            return await respond(send, 404, {})
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message["body"])
            if len(body) > 2 * 1024 * 1024:
                return await respond(send, 413, {})
            if not message.get("more_body"):
                break
        try:
            headers = {
                k.decode().lower(): v.decode() for k, v in scope["headers"] if k.startswith(b"x-")
            }
            inserted = await asyncio.to_thread(self.app.receive, parts[2], headers, bytes(body))
        except PermissionError:
            return await respond(send, 403, {})
        except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
            return await respond(send, 400, {})
        await respond(send, 202 if inserted else 200, {"accepted": inserted})
