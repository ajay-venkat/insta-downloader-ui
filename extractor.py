"""Shared Instagram & YouTube metadata and stream extraction helpers built on yt-dlp."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from typing import Any
from urllib.parse import urlparse

import yt_dlp

INSTAGRAM_HOSTS = (
    "instagram.com",
    "www.instagram.com",
    "m.instagram.com",
    "ddinstagram.com",
    "instagr.am",
)

YOUTUBE_HOSTS = (
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
)

ALLOWED_MEDIA_HOST_SUFFIXES = (
    ".cdninstagram.com",
    ".fbcdn.net",
    ".instagram.com",
    ".googlevideo.com",
)


def is_vercel_runtime() -> bool:
    return bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))


def get_ffmpeg_exe() -> str | None:
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def has_ffmpeg() -> bool:
    return get_ffmpeg_exe() is not None


def detect_platform(raw_url: str) -> str | None:
    """Return 'instagram', 'youtube', or None if unsupported."""
    try:
        parsed = urlparse(raw_url.strip())
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https"):
        return None
    host = (parsed.hostname or "").lower()
    if host in INSTAGRAM_HOSTS or host.endswith(".instagram.com"):
        return "instagram"
    if host in YOUTUBE_HOSTS or host.endswith(".youtube.com"):
        return "youtube"
    return None


def is_allowed_media_url(raw_url: str) -> bool:
    """Restrict proxy/merge downloads to official Instagram / Meta / YouTube CDN hostnames."""
    try:
        parsed = urlparse(raw_url.strip())
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    return any(host == suffix.lstrip(".") or host.endswith(suffix) for suffix in ALLOWED_MEDIA_HOST_SUFFIXES)


def sanitize_filename(name: str, fallback: str = "media_download") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ._")
    return cleaned[:80] if cleaned else fallback


def _format_size(num_bytes: int | float | None) -> str | None:
    if not num_bytes or num_bytes <= 0:
        return None
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return None


def _codec_rank(vcodec: str | None, ext: str) -> tuple[int, int]:
    vc = (vcodec or "").lower()
    is_h264 = int(vc.startswith("avc1") or vc.startswith("h264"))
    is_mp4 = int(ext == "mp4")
    return (is_mp4, is_h264)


def _classify_formats(entry: dict[str, Any], ffmpeg_available: bool) -> list[dict[str, Any]]:
    raw_formats = entry.get("formats") or []
    combined: list[dict[str, Any]] = []
    video_only: list[dict[str, Any]] = []
    audio_only: list[dict[str, Any]] = []

    seen_urls: set[str] = set()
    for fmt in raw_formats:
        url = fmt.get("url")
        if not url or url in seen_urls:
            continue

        ext = (fmt.get("ext") or "mp4").lower()
        protocol = (fmt.get("protocol") or "").lower()
        if ext == "mhtml" or "m3u8" in protocol or protocol in ("mhtml", "http_dash_segments"):
            continue

        vcodec = fmt.get("vcodec")
        acodec = fmt.get("acodec")
        # In yt-dlp, explicit "none" means stream absent; None means unknown (e.g. Instagram muxed video_versions).
        has_video = vcodec != "none"
        has_audio = acodec != "none"
        if not has_video and not has_audio:
            continue

        seen_urls.add(url)
        height = fmt.get("height") or 0
        width = fmt.get("width") or 0
        tbr = fmt.get("tbr") or fmt.get("vbr") or fmt.get("abr") or 0
        filesize = fmt.get("filesize") or fmt.get("filesize_approx")

        res_label = f"{height}p" if height else (fmt.get("format_note") or "Standard")
        size_label = _format_size(filesize)
        suffix = f" • {size_label}" if size_label else ""

        item: dict[str, Any] = {
            "format_id": str(fmt.get("format_id") or ""),
            "url": url,
            "audio_url": None,
            "ext": ext,
            "width": width,
            "height": height,
            "filesize": filesize,
            "size_label": size_label,
            "has_video": has_video,
            "has_audio": has_audio,
            "vcodec": vcodec,
            "acodec": acodec,
            "tbr": tbr,
        }

        if has_video and has_audio:
            item["kind"] = "combined"
            item["label"] = f"{res_label} {ext.upper()} (Video + Audio){suffix}"
            combined.append(item)
        elif has_video:
            item["kind"] = "video"
            item["label"] = f"{res_label} {ext.upper()} (Video only • No Audio){suffix}"
            video_only.append(item)
        else:
            item["kind"] = "audio"
            abr = int(fmt.get("abr") or 0)
            abr_text = f"{abr}kbps " if abr else ""
            drc_tag = " DRC" if str(fmt.get("format_id") or "").endswith("-drc") else ""
            item["label"] = f"Audio {abr_text}{ext.upper()}{drc_tag}{suffix}"
            audio_only.append(item)

    combined.sort(key=lambda f: (f["ext"] == "mp4", f["height"], f["tbr"]), reverse=True)
    video_only.sort(key=lambda f: (f["height"], *_codec_rank(f.get("vcodec"), f["ext"]), f["tbr"]), reverse=True)
    audio_only.sort(key=lambda f: (f["ext"] == "m4a", not f["format_id"].endswith("-drc"), f["tbr"]), reverse=True)

    # Pair video-only streams with the best audio stream when ffmpeg is available.
    merged: list[dict[str, Any]] = []
    if ffmpeg_available and video_only and audio_only:
        best_m4a = next((a for a in audio_only if a["ext"] == "m4a"), None)
        best_audio = best_m4a or audio_only[0]
        max_combined_height = max((c["height"] for c in combined), default=0)

        # Pick best MP4/H.264 video-only stream per resolution.
        by_height: dict[int, dict[str, Any]] = {}
        for v in video_only:
            h = v["height"] or 0
            if h <= max_combined_height and h > 0:
                continue
            # Avoid pairing non-MP4/non-H264 with m4a if an MP4/H264 stream exists at this height.
            existing = by_height.get(h)
            if not existing or (_codec_rank(v.get("vcodec"), v["ext"]), v["tbr"]) > (
                _codec_rank(existing.get("vcodec"), existing["ext"]),
                existing["tbr"],
            ):
                by_height[h] = v

        for h in sorted(by_height.keys(), reverse=True):
            v = by_height[h]
            # For non-MP4 streams (e.g., WebM VP9 at 1440p/4K), pair with WebM audio if needed or transcode/mux cleanly.
            chosen_audio = best_audio
            out_ext = "mp4"
            if v["ext"] == "webm" and best_m4a is None:
                out_ext = "webm"
            elif v["ext"] == "webm":
                webm_audio = next((a for a in audio_only if a["ext"] == "webm"), None)
                if webm_audio:
                    chosen_audio = webm_audio
                    out_ext = "webm"

            est_size = None
            if v.get("filesize") and chosen_audio.get("filesize"):
                est_size = int(v["filesize"]) + int(chosen_audio["filesize"])
            size_label = _format_size(est_size)
            suffix = f" • ~{size_label}" if size_label else ""
            res_label = f"{h}p" if h else "HD"

            merged.append({
                "format_id": f"{v['format_id']}+{chosen_audio['format_id']}",
                "url": v["url"],
                "audio_url": chosen_audio["url"],
                "ext": out_ext,
                "width": v["width"],
                "height": h,
                "filesize": est_size,
                "size_label": size_label,
                "has_video": True,
                "has_audio": True,
                "tbr": v["tbr"],
                "kind": "merged",
                "label": f"{res_label} {out_ext.upper()} (Video + Audio • Merged){suffix}",
            })

    playable_with_audio = merged + combined
    playable_with_audio.sort(
        key=lambda f: (f["height"], f["kind"] == "combined", f["ext"] == "mp4", f["tbr"]),
        reverse=True,
    )

    ordered = playable_with_audio + audio_only + video_only
    if not ordered and entry.get("url"):
        ext = (entry.get("ext") or "mp4").lower()
        height = entry.get("height") or 0
        res_label = f"{height}p" if height else "Best"
        ordered.append({
            "format_id": str(entry.get("format_id") or "default"),
            "url": entry["url"],
            "audio_url": None,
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


def _serialize_entry(entry: dict[str, Any], source_url: str, platform: str, ffmpeg_available: bool, index: int | None = None) -> dict[str, Any]:
    formats = _classify_formats(entry, ffmpeg_available)
    best = formats[0] if formats else None
    uploader = entry.get("uploader") or entry.get("channel") or entry.get("uploader_id") or platform
    media_id = entry.get("id") or f"item_{index or 1}"
    ext = (best["ext"] if best else entry.get("ext")) or "mp4"
    title_hint = entry.get("title") if platform == "youtube" else f"{uploader}_{media_id}"
    filename = sanitize_filename(title_hint or f"{uploader}_{media_id}", fallback=f"{platform}_{media_id}") + f".{ext}"

    return {
        "id": str(media_id),
        "platform": platform,
        "index": index,
        "title": entry.get("title") or entry.get("description") or f"{platform.title()} video {media_id}",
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


def _friendly_error(raw_error: str, platform: str) -> str:
    lower = raw_error.lower()
    if any(tok in lower for tok in ("login", "cookies", "401", "403", "checkpoint", "rate-limit", "empty media response", "sign in", "bot")):
        return (
            f"{raw_error} — {platform.title()} may block anonymous cloud requests or private/age-gated videos. "
            "Open 'Cookies & Auth' and paste your Netscape cookies.txt from a logged-in browser."
        )
    return raw_error


def extract_media_urls(urls: list[str], cookies_text: str | None = None) -> dict[str, Any]:
    """Extract media metadata and downloadable stream URLs for Instagram and YouTube links."""
    cleaned_urls: list[tuple[str, str]] = []
    errors: list[dict[str, str]] = []

    for raw in urls:
        candidate = raw.strip()
        if not candidate:
            continue
        platform = detect_platform(candidate)
        if not platform:
            errors.append({"url": candidate, "error": "Please enter a valid Instagram or YouTube URL."})
            continue
        if (candidate, platform) not in cleaned_urls:
            cleaned_urls.append((candidate, platform))

    if not cleaned_urls and not errors:
        errors.append({"url": "", "error": "No Instagram or YouTube URL provided."})

    ffmpeg_available = has_ffmpeg()
    cookie_path: str | None = None
    results: list[dict[str, Any]] = []

    try:
        if cookies_text and cookies_text.strip():
            tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".txt", encoding="utf-8", delete=False)
            tmp.write(cookies_text.strip() + "\n")
            tmp.close()
            cookie_path = tmp.name

        for url, platform in cleaned_urls:
            is_yt_playlist = platform == "youtube" and "/playlist" in urlparse(url).path.lower()
            opts: dict[str, Any] = {
                "quiet": True,
                "no_warnings": True,
                "noplaylist": (platform == "youtube" and not is_yt_playlist),
                "retries": 3,
                "socket_timeout": 15,
                "extract_flat": False,
                "extractor_args": {"youtube": {"player_client": ["default", "android"]}},
            }
            if cookie_path:
                opts["cookiefile"] = cookie_path

            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                    if not info:
                        errors.append({"url": url, "error": "No media metadata returned by yt-dlp."})
                        continue

                    if "entries" in info and info["entries"]:
                        entries = [e for e in info["entries"] if e][:15]
                        items = [
                            _serialize_entry(entry, url, platform, ffmpeg_available, idx + 1)
                            for idx, entry in enumerate(entries)
                        ]
                        playable_items = [item for item in items if item["formats"]]
                        if not playable_items:
                            errors.append({"url": url, "error": "No downloadable video or audio streams found."})
                            continue
                        results.append({
                            "source_url": url,
                            "platform": platform,
                            "is_carousel": len(playable_items) > 1,
                            "title": info.get("title") or playable_items[0]["title"],
                            "uploader": info.get("uploader") or playable_items[0]["uploader"],
                            "items": playable_items,
                        })
                    else:
                        item = _serialize_entry(info, url, platform, ffmpeg_available)
                        if not item["formats"]:
                            errors.append({"url": url, "error": "No downloadable video/audio streams found (post may be photo-only)."})
                            continue
                        results.append({
                            "source_url": url,
                            "platform": platform,
                            "is_carousel": False,
                            "title": item["title"],
                            "uploader": item["uploader"],
                            "items": [item],
                        })
            except Exception as exc:
                errors.append({"url": url, "error": _friendly_error(str(exc), platform)})
    finally:
        if cookie_path and os.path.exists(cookie_path):
            try:
                os.remove(cookie_path)
            except OSError:
                pass

    return {
        "results": results,
        "errors": errors,
        "ffmpeg_available": ffmpeg_available,
        "runtime": "vercel" if is_vercel_runtime() else "local",
    }
