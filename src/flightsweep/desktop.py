"""Loopback API owned by the Tauri parent process."""

import secrets
import socket
import sys
import threading
import time
from contextlib import contextmanager

import uvicorn
from fastapi.responses import Response
from starlette.middleware.cors import CORSMiddleware

from .server import app

ORIGINS = ["http://tauri.localhost", "https://tauri.localhost", "tauri://localhost"]


def private_api(token):
    async def authenticated(scope, receive, send):
        if scope["type"] == "http":
            auth = dict(scope["headers"]).get(b"authorization", b"")
            if not secrets.compare_digest(auth, f"Bearer {token}".encode()):
                return await Response(status_code=403)(scope, receive, send)
            scope["desktop"] = True
        await app(scope, receive, send)

    return CORSMiddleware(
        authenticated,
        allow_origins=ORIGINS,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After"],
    )


@contextmanager
def local_server(application):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        config = uvicorn.Config(
            application, log_config=None, access_log=False, ws="none", timeout_graceful_shutdown=2
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("The local API could not start.")
                time.sleep(0.02)
            yield f"http://127.0.0.1:{sock.getsockname()[1]}/"
        finally:
            server.should_exit = True
            thread.join(timeout=4)


def main():
    token = secrets.token_hex(32)
    with local_server(application=private_api(token)) as url:
        # Only the launching process owns these pipes. EOF also covers a parent crash.
        print(url, token, flush=True)
        sys.stdin.buffer.read(1)
