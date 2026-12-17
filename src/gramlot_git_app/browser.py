"""Read-only local Gramlot browser. The webhook ASGI application is not mounted."""

import argparse
from pathlib import Path
import uvicorn
from gramlot_py_server.uvicorn import Application


def create():
    return Application(Path(__file__).parent / "pages", mount_path="/app")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    uvicorn.run(create(), host="127.0.0.1", port=parser.parse_args().port)
