"""Shared HTTP helpers for Vercel Python Serverless Functions and local server."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler
import json
from typing import Any


def send_json(handler: BaseHTTPRequestHandler, status: int, payload: dict[str, Any]) -> None:
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def read_json_body(handler: BaseHTTPRequestHandler, max_bytes: int = 1_048_576) -> dict[str, Any]:
    raw_len = handler.headers.get("Content-Length")
    if not raw_len:
        return {}
    try:
        length = int(raw_len)
    except ValueError as exc:
        raise ValueError("Invalid Content-Length header") from exc
    if length <= 0:
        return {}
    if length > max_bytes:
        raise ValueError("Request body too large")
    raw = handler.rfile.read(length)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid JSON request body") from exc
    if not isinstance(data, dict):
        raise ValueError("JSON body must be an object")
    return data

