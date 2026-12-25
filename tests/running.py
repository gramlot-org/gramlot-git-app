"""One request to a new running Kajenn server. A stopped server does not start again."""

import asyncio

import httpx


def call(build, method, path, **options):
    async def run():
        app = build()
        incoming, outgoing = asyncio.Queue(), asyncio.Queue()
        life = asyncio.create_task(app({"type": "lifespan"}, incoming.get, outgoing.put))
        await incoming.put({"type": "lifespan.startup"})
        assert (await outgoing.get())["type"] == "lifespan.startup.complete"
        while not all(app.is_enabled(code) for code in app.applications):
            await asyncio.sleep(0)  # An application starts after the server.
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://localhost"
            ) as client:
                return await client.request(method, path, **options)
        finally:
            await incoming.put({"type": "lifespan.shutdown"})
            await life

    return asyncio.run(run())
