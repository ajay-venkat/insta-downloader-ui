"""Extraction endpoint: POST /api/extract."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _extractor import extract_instagram_urls
from _http import read_json_body, send_json


class handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        try:
            body = read_json_body(self)
        except ValueError as exc:
            send_json(self, 400, {"error": str(exc)})
            return

        urls = body.get("urls")
        if urls is None and isinstance(body.get("url"), str):
            urls = [body["url"]]
        if not isinstance(urls, list):
            send_json(self, 400, {"error": "Provide 'urls' as a list of Instagram URLs."})
            return

        cleaned = [str(u) for u in urls[:10]]
        cookies_text = body.get("cookies")
        if cookies_text is not None and not isinstance(cookies_text, str):
            send_json(self, 400, {"error": "'cookies' must be a string."})
            return

        payload = extract_instagram_urls(cleaned, cookies_text=cookies_text)
        status = 200 if payload["results"] or not payload["errors"] else 422
        send_json(self, status, payload)

