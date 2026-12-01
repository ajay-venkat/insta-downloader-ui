"""FastAPI entrypoint for Vercel and local execution."""

from __future__ import annotations

import os
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import FastAPI, Query, Request as FastAPIRequest
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
import yt_dlp

from extractor import (
    extract_instagram_urls,
    has_ffmpeg,
    is_allowed_media_url,
    is_vercel_runtime,
)

VERCEL_MAX_PROXY_BYTES = 4_200_000  # Leave headroom under Vercel's 4.5 MB payload cap.
CHUNK_SIZE = 65_536

app = FastAPI(title="InstaSave API", docs_url=None, redoc_url=None)


def _safe_ascii_filename(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (raw or "").strip()).strip("._")
    return cleaned[:90] if cleaned else "instagram_video.mp4"


@app.get("/api/health")
def health() -> JSONResponse:
    return JSONResponse(
        {
            "ok": True,
            "yt_dlp_version": getattr(yt_dlp.version, "__version__", "unknown"),
            "ffmpeg": has_ffmpeg(),
            "runtime": "vercel" if is_vercel_runtime() else "local",
        },
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/extract")
async def extract(request: FastAPIRequest) -> JSONResponse:
    try:
        body: Any = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON request body."}, status_code=400)

    if not isinstance(body, dict):
        return JSONResponse({"error": "JSON body must be an object."}, status_code=400)

    urls = body.get("urls")
    if urls is None and isinstance(body.get("url"), str):
        urls = [body["url"]]
    if not isinstance(urls, list):
        return JSONResponse({"error": "Provide 'urls' as a list of Instagram URLs."}, status_code=400)

    cookies_text = body.get("cookies")
    if cookies_text is not None and not isinstance(cookies_text, str):
        return JSONResponse({"error": "'cookies' must be a string."}, status_code=400)

    payload = extract_instagram_urls([str(u) for u in urls[:10]], cookies_text=cookies_text)
    status = 200 if payload["results"] or not payload["errors"] else 422
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


@app.get("/api/download")
def download(
    url: str = Query(..., description="Direct Instagram/Meta CDN URL"),
    filename: str = Query("instagram_video.mp4"),
) -> Response:
    if not is_allowed_media_url(url):
        return JSONResponse({"error": "Invalid or unsupported media host."}, status_code=400)

    safe_name = _safe_ascii_filename(filename)
    on_vercel = is_vercel_runtime()
    req = Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Referer": "https://www.instagram.com/",
        },
    )

    try:
        upstream = urlopen(req, timeout=20)
    except HTTPError as exc:
        return JSONResponse({"error": f"Upstream CDN returned HTTP {exc.code}.", "fallback": "direct"}, status_code=502)
    except URLError as exc:
        return JSONResponse({"error": f"Failed to reach CDN: {exc.reason}", "fallback": "direct"}, status_code=502)
    except Exception as exc:
        return JSONResponse({"error": f"Proxy download error: {exc}", "fallback": "direct"}, status_code=500)

    content_type = upstream.headers.get("Content-Type") or "application/octet-stream"
    content_length_raw = upstream.headers.get("Content-Length")
    content_length = int(content_length_raw) if content_length_raw and content_length_raw.isdigit() else None

    if on_vercel:
        try:
            if content_length and content_length > VERCEL_MAX_PROXY_BYTES:
                return JSONResponse(
                    {"error": "Video exceeds Vercel's 4.5 MB serverless proxy limit.", "fallback": "direct"},
                    status_code=413,
                )

            buf = bytearray()
            while True:
                chunk = upstream.read(CHUNK_SIZE)
                if not chunk:
                    break
                buf.extend(chunk)
                if len(buf) > VERCEL_MAX_PROXY_BYTES:
                    return JSONResponse(
                        {"error": "Video exceeds Vercel's 4.5 MB serverless proxy limit.", "fallback": "direct"},
                        status_code=413,
                    )

            return Response(
                content=bytes(buf),
                media_type=content_type,
                headers={
                    "Content-Disposition": f'attachment; filename="{safe_name}"',
                    "Cache-Control": "no-store",
                },
            )
        finally:
            upstream.close()

    def _stream():
        try:
            while True:
                chunk = upstream.read(CHUNK_SIZE)
                if not chunk:
                    break
                yield chunk
        finally:
            upstream.close()

    headers = {
        "Content-Disposition": f'attachment; filename="{safe_name}"',
        "Cache-Control": "no-store",
    }
    if content_length is not None:
        headers["Content-Length"] = str(content_length)

    return StreamingResponse(_stream(), media_type=content_type, headers=headers)


PUBLIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public")
if os.path.isdir(PUBLIC_DIR):
    app.mount("/", StaticFiles(directory=PUBLIC_DIR, html=True), name="public")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
