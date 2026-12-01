"""Shared Instagram metadata & format extraction helpers built on yt-dlp."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from typing import Any
from urllib.parse import urlparse

import yt_dlp

ALLOWED_INSTAGRAM_HOSTS = (
    "instagram.com",
    "www.instagram.com",
    "m.instagram.com",
    "ddinstagram.com",
    "instagr.am",
)

ALLOWED_MEDIA_HOST_SUFFIXES = (
    ".cdninstagram.com",
    ".fbcdn.net",
    ".instagram.com",
)


def is_vercel_runtime() -> bool:
    return bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))


def has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def is_valid_instagram_url(raw_url: str) -> bool:
    """Validate that the input is an HTTP(S) URL pointing to Instagram."""
    try:
        parsed = urlparse(raw_url.strip())
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    return host in ALLOWED_INSTAGRAM_HOSTS or host.endswith(".instagram.com")


def is_allowed_media_url(raw_url: str) -> bool:
    """Restrict proxy downloads to official Instagram / Meta CDN hostnames."""
    try:
        parsed = urlparse(raw_url.strip())
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    return any(host == suffix.lstrip(".") or host.endswith(suffix) for suffix in ALLOWED_MEDIA_HOST_SUFFIXES)


def sanitize_filename(name: str, fallback: str = "instagram_video") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ._")
    return (cleaned[:80] if cleaned else fallback)


def _format_size(num_bytes: int | float | None) -> str | None:
    if not num_bytes or num_bytes <= 0:
        return None
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return None


def _classify_formats(entry: dict[str, Any]) -> list[dict[str, Any]]:
    raw_formats = entry.get("formats") or []
    combined: list[dict[str, Any]] = []
    video_only: list[dict[str, Any]] = []
    audio_only: list[dict[str, Any]] = []

    seen_urls: set[str] = set()
    for fmt in raw_formats:
        url = fmt.get("url")
        if not url or url in seen_urls:
            continue
        # Skip manifest-only HLS/DASH playlists when direct media URLs exist,
        # unless needed later, as browsers cannot save m3u8 directly as mp4.
        protocol = (fmt.get("protocol") or "").lower()
        if "m3u8" in protocol or protocol == "http_dash_segments":
            continue

        seen_urls.add(url)
        vcodec = fmt.get("vcodec") or "none"
        acodec = fmt.get("acodec") or "none"
        has_video = vcodec != "none"
        has_audio = acodec != "none"
        ext = (fmt.get("ext") or "mp4").lower()
        height = fmt.get("height") or 0
        width = fmt.get("width") or 0
        tbr = fmt.get("tbr") or fmt.get("vbr") or fmt.get("abr") or 0
        filesize = fmt.get("filesize") or fmt.get("filesize_approx")

        res_label = f"{height}p" if height else (fmt.get("format_note") or "Standard")
        size_label = _format_size(filesize)
        suffix = f" • {size_label}" if size_label else ""

        item = {
            "format_id": str(fmt.get("format_id") or ""),
            "url": url,
            "ext": ext,
            "width": width,
            "height": height,
            "filesize": filesize,
            "size_label": size_label,
            "has_video": has_video,
            "has_audio": has_audio,
            "tbr": tbr,
        }

        if has_video and has_audio:
            item["kind"] = "combined"
            item["label"] = f"{res_label} {ext.upper()} (Video + Audio){suffix}"
            combined.append(item)
        elif has_video:
            item["kind"] = "video"
            item["label"] = f"{res_label} {ext.upper()} (Video only){suffix}"
            video_only.append(item)
        elif has_audio:
            item["kind"] = "audio"
            abr = int(fmt.get("abr") or 0)
            abr_text = f"{abr}kbps " if abr else ""
            item["label"] = f"Audio {abr_text}{ext.upper()}{suffix}"
            audio_only.append(item)

    combined.sort(key=lambda f: (f["ext"] == "mp4", f["height"], f["tbr"]), reverse=True)
    video_only.sort(key=lambda f: (f["ext"] == "mp4", f["height"], f["tbr"]), reverse=True)
    audio_only.sort(key=lambda f: (f["ext"] == "m4a", f["tbr"]), reverse=True)

    ordered = combined + video_only + audio_only
    if not ordered and entry.get("url"):
        ext = (entry.get("ext") or "mp4").lower()
        height = entry.get("height") or 0
        res_label = f"{height}p" if height else "Best"
        ordered.append({
            "format_id": str(entry.get("format_id") or "default"),
            "url": entry["url"],
            "ext": ext,
            "width": entry.get("width") or 0,
            "height": height,
            "filesize": entry.get("filesize") or entry.get("filesize_approx"),
            "size_label": _format_size(entry.get("filesize") or entry.get("filesize_approx")),
            "has_video": True,
            "has_audio": True,
            "tbr": entry.get("tbr") or 0,
            "kind": "combined",
            "label": f"{res_label} {ext.upper()} (Direct)",
        })

    return ordered


def _serialize_entry(entry: dict[str, Any], source_url: str, index: int | None = None) -> dict[str, Any]:
    formats = _classify_formats(entry)
    best = formats[0] if formats else None
    uploader = entry.get("uploader") or entry.get("channel") or entry.get("uploader_id") or "instagram"
    media_id = entry.get("id") or f"item_{index or 1}"
    ext = (best["ext"] if best else entry.get("ext")) or "mp4"
    filename = sanitize_filename(f"{uploader}_{media_id}") + f".{ext}"

    return {
        "id": str(media_id),
        "index": index,
        "title": entry.get("title") or entry.get("description") or f"Instagram post {media_id}",
        "description": (entry.get("description") or "")[:280],
        "uploader": uploader,
        "uploader_id": entry.get("uploader_id") or "",
        "thumbnail": entry.get("thumbnail") or "",
        "duration": entry.get("duration"),
        "webpage_url": entry.get("webpage_url") or source_url,
        "filename": filename,
        "best_url": best["url"] if best else None,
        "formats": formats,
    }


def _friendly_error(raw_error: str) -> str:
    lower = raw_error.lower()
    if any(tok in lower for tok in ("login", "cookies", "401", "403", "checkpoint", "rate-limit", "empty media response")):
        return (
            f"{raw_error} — Instagram often blocks anonymous cloud requests or private posts. "
            "Open 'Cookies & Auth' and paste your Netscape cookies.txt from a logged-in browser."
        )
    return raw_error


def extract_instagram_urls(urls: list[str], cookies_text: str | None = None) -> dict[str, Any]:
    """Extract media metadata and downloadable stream URLs for one or more Instagram links."""
    cleaned_urls: list[str] = []
    errors: list[dict[str, str]] = []

    for raw in urls:
        candidate = raw.strip()
        if not candidate:
            continue
        if not is_valid_instagram_url(candidate):
            errors.append({"url": candidate, "error": "Please enter a valid instagram.com URL."})
            continue
        if candidate not in cleaned_urls:
            cleaned_urls.append(candidate)

    if not cleaned_urls and not errors:
        errors.append({"url": "", "error": "No Instagram URL provided."})

    cookie_path: str | None = None
    results: list[dict[str, Any]] = []

    try:
        if cookies_text and cookies_text.strip():
            tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".txt", encoding="utf-8", delete=False)
            tmp.write(cookies_text.strip() + "\n")
            tmp.close()
            cookie_path = tmp.name

        opts: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": False,
            "retries": 3,
            "socket_timeout": 15,
            "extract_flat": False,
        }
        if cookie_path:
            opts["cookiefile"] = cookie_path

        with yt_dlp.YoutubeDL(opts) as ydl:
            for url in cleaned_urls:
                try:
                    info = ydl.extract_info(url, download=False)
                    if not info:
                        errors.append({"url": url, "error": "No media metadata returned by yt-dlp."})
                        continue

                    if "entries" in info and info["entries"]:
                        entries = [e for e in info["entries"] if e]
                        items = [
                            _serialize_entry(entry, url, idx + 1)
                            for idx, entry in enumerate(entries)
                        ]
                        results.append({
                            "source_url": url,
                            "is_carousel": len(items) > 1,
                            "title": info.get("title") or (items[0]["title"] if items else "Instagram Carousel"),
                            "uploader": info.get("uploader") or (items[0]["uploader"] if items else "instagram"),
                            "items": [item for item in items if item["formats"]],
                        })
                    else:
                        item = _serialize_entry(info, url)
                        if not item["formats"]:
                            errors.append({"url": url, "error": "No downloadable video/audio streams found (post may be photo-only)."})
                            continue
                        results.append({
                            "source_url": url,
                            "is_carousel": False,
                            "title": item["title"],
                            "uploader": item["uploader"],
                            "items": [item],
                        })
                except Exception as exc:
                    errors.append({"url": url, "error": _friendly_error(str(exc))})
    finally:
        if cookie_path and os.path.exists(cookie_path):
            try:
                os.remove(cookie_path)
            except OSError:
                pass

    return {
        "results": results,
        "errors": errors,
        "ffmpeg_available": has_ffmpeg(),
        "runtime": "vercel" if is_vercel_runtime() else "local",
    }

