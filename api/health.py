"""Health and capability endpoint: GET /api/health."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import yt_dlp
from _extractor import has_ffmpeg, is_vercel_runtime
from _http import send_json


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        send_json(
            self,
            200,
            {
                "ok": True,
                "yt_dlp_version": getattr(yt_dlp.version, "__version__", "unknown"),
                "ffmpeg": has_ffmpeg(),
                "runtime": "vercel" if is_vercel_runtime() else "local",
            },
        )

