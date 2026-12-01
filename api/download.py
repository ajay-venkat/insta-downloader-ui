"""Media download proxy endpoint: GET /api/download?url=...&filename=..."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _extractor import is_allowed_media_url, is_vercel_runtime
from _http import send_json

VERCEL_MAX_PROXY_BYTES = 4_200_000  # Leave headroom under Vercel's 4.5 MB payload cap.
CHUNK_SIZE = 65_536


def _safe_ascii_filename(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (raw or "").strip()).strip("._")
    return cleaned[:90] if cleaned else "instagram_video.mp4"


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        query = parse_qs(urlparse(self.path).query)
        media_url = (query.get("url") or [""])[0]
        filename = _safe_ascii_filename((query.get("filename") or ["instagram_video.mp4"])[0])

        if not is_allowed_media_url(media_url):
            send_json(self, 400, {"error": "Invalid or unsupported media host."})
            return

        on_vercel = is_vercel_runtime()
        req = Request(
            media_url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
                "Referer": "https://www.instagram.com/",
            },
        )

        try:
            with urlopen(req, timeout=20) as upstream:
                content_type = upstream.headers.get("Content-Type") or "application/octet-stream"
                content_length_raw = upstream.headers.get("Content-Length")
                content_length = int(content_length_raw) if content_length_raw and content_length_raw.isdigit() else None

                if on_vercel and content_length and content_length > VERCEL_MAX_PROXY_BYTES:
                    send_json(
                        self,
                        413,
                        {
                            "error": "Video exceeds Vercel's 4.5 MB serverless proxy limit.",
                            "fallback": "direct",
                        },
                    )
                    return

                if on_vercel:
                    # Buffer up to VERCEL_MAX_PROXY_BYTES so we fail cleanly with JSON if unknown length exceeds limit.
                    buf = bytearray()
                    while True:
                        chunk = upstream.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        buf.extend(chunk)
                        if len(buf) > VERCEL_MAX_PROXY_BYTES:
                            send_json(
                                self,
                                413,
                                {
                                    "error": "Video exceeds Vercel's 4.5 MB serverless proxy limit.",
                                    "fallback": "direct",
                                },
                            )
                            return

                    self.send_response(200)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(len(buf)))
                    self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(bytes(buf))
                    return

                # Local runtime: stream directly with no 4.5 MB limit.
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                if content_length is not None:
                    self.send_header("Content-Length", str(content_length))
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                while True:
                    chunk = upstream.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except HTTPError as exc:
            send_json(self, 502, {"error": f"Upstream CDN returned HTTP {exc.code}.", "fallback": "direct"})
        except URLError as exc:
            send_json(self, 502, {"error": f"Failed to reach CDN: {exc.reason}", "fallback": "direct"})
        except Exception as exc:
            send_json(self, 500, {"error": f"Proxy download error: {exc}", "fallback": "direct"})

