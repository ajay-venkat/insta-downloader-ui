#!/usr/bin/env python3
"""Local development server serving public/ and the /api/* Vercel Python handlers."""

from __future__ import annotations

import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
import sys
from urllib.parse import urlparse

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(ROOT_DIR, "public")
sys.path.insert(0, os.path.join(ROOT_DIR, "api"))

from download import handler as DownloadHandler  # noqa: E402
from extract import handler as ExtractHandler  # noqa: E402
from health import handler as HealthHandler  # noqa: E402


class LocalDevHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=PUBLIC_DIR, **kwargs)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/health":
            HealthHandler.do_GET(self)
            return
        if path == "/api/download":
            DownloadHandler.do_GET(self)
            return
        if path == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/extract":
            ExtractHandler.do_POST(self)
            return
        self.send_error(404, "Endpoint not found")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local server for Instagram Downloader UI")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), LocalDevHandler)
    print(f"Serving UI at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
