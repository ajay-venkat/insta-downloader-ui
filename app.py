"""FastAPI entrypoint for Vercel and local execution."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import FastAPI, Query, Request as FastAPIRequest
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
import yt_dlp

from extractor import (
    extract_media_urls,
    get_ffmpeg_exe,
    has_ffmpeg,
    is_allowed_media_url,
    is_vercel_runtime,
)

CHUNK_SIZE = 65_536
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

app = FastAPI(title="InstaSave & TubeSave API", docs_url=None, redoc_url=None)


def _safe_ascii_filename(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (raw or "").strip()).strip("._")
    return cleaned[:90] if cleaned else "media_video.mp4"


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
        return JSONResponse({"error": "Provide 'urls' as a list of Instagram or YouTube URLs."}, status_code=400)

    cookies_text = body.get("cookies")
    if cookies_text is not None and not isinstance(cookies_text, str):
        return JSONResponse({"error": "'cookies' must be a string."}, status_code=400)

    payload = extract_media_urls([str(u) for u in urls[:10]], cookies_text=cookies_text)
    status = 200 if payload["results"] or not payload["errors"] else 422
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


def _merge_and_stream(video_url: str, audio_url: str, filename: str, inline: bool) -> Response:
    ffmpeg_exe = get_ffmpeg_exe()
    if not ffmpeg_exe:
        return JSONResponse(
            {"error": "ffmpeg is not available on the server to merge separate video and audio streams."},
            status_code=501,
        )

    ext = "webm" if filename.lower().endswith(".webm") else "mp4"
    tmp_file = tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False)
    tmp_path = tmp_file.name
    tmp_file.close()

    cmd = [
        ffmpeg_exe,
        "-y",
        "-loglevel",
        "error",
        "-user_agent",
        BROWSER_UA,
        "-i",
        video_url,
        "-user_agent",
        BROWSER_UA,
        "-i",
        audio_url,
        "-c",
        "copy",
    ]
    if ext == "mp4":
        cmd.extend(["-movflags", "+faststart"])
    cmd.append(tmp_path)

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=55)
        if proc.returncode != 0 or not os.path.exists(tmp_path) or os.path.getsize(tmp_path) == 0:
            err_msg = (proc.stderr or "ffmpeg merge failed").strip()
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            return JSONResponse({"error": f"Failed to merge audio + video: {err_msg}"}, status_code=502)
    except Exception as exc:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return JSONResponse({"error": f"Merge error: {exc}"}, status_code=500)

    file_size = os.path.getsize(tmp_path)
    media_type = "video/webm" if ext == "webm" else "video/mp4"
    disposition = "inline" if inline else f'attachment; filename="{filename}"'

    def _iter_file():
        try:
            with open(tmp_path, "rb") as fh:
                while True:
                    chunk = fh.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    yield chunk
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

    return StreamingResponse(
        _iter_file(),
        media_type=media_type,
        headers={
            "Content-Length": str(file_size),
            "Content-Disposition": disposition,
            "Cache-Control": "no-store",
        },
    )


@app.get("/api/download")
def download(
    url: str = Query(..., description="Direct Instagram/Meta/YouTube CDN URL"),
    filename: str = Query("media_video.mp4"),
    audio_url: str | None = Query(None, description="Optional separate audio stream URL to merge via ffmpeg"),
    inline: bool = Query(False),
) -> Response:
    if not is_allowed_media_url(url):
        return JSONResponse({"error": "Invalid or unsupported media host."}, status_code=400)
    if audio_url and not is_allowed_media_url(audio_url):
        return JSONResponse({"error": "Invalid or unsupported audio stream host."}, status_code=400)

    safe_name = _safe_ascii_filename(filename)

    if audio_url:
        return _merge_and_stream(url, audio_url, safe_name, inline)

    req = Request(
        url,
        headers={
            "User-Agent": BROWSER_UA,
            "Referer": "https://www.instagram.com/",
        },
    )

    try:
        upstream = urlopen(req, timeout=25)
    except HTTPError as exc:
        return JSONResponse({"error": f"Upstream CDN returned HTTP {exc.code}.", "fallback": "direct"}, status_code=502)
    except URLError as exc:
        return JSONResponse({"error": f"Failed to reach CDN: {exc.reason}", "fallback": "direct"}, status_code=502)
    except Exception as exc:
        return JSONResponse({"error": f"Proxy download error: {exc}", "fallback": "direct"}, status_code=500)

    content_type = upstream.headers.get("Content-Type") or "application/octet-stream"
    content_length_raw = upstream.headers.get("Content-Length")
    content_length = int(content_length_raw) if content_length_raw and content_length_raw.isdigit() else None

    def _stream():
        try:
            while True:
                chunk = upstream.read(CHUNK_SIZE)
                if not chunk:
                    break
                yield chunk
        finally:
            upstream.close()

    disposition = "inline" if inline else f'attachment; filename="{safe_name}"'
    headers = {
        "Content-Disposition": disposition,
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
