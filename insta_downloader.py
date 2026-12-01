#!/usr/bin/env python3
"""
Instagram video downloader (highest available quality) using yt-dlp.

Setup:
    pip install -U yt-dlp
    Install ffmpeg (needed to merge best video + audio):
        Windows: winget install ffmpeg
        macOS:   brew install ffmpeg
        Linux:   sudo apt install ffmpeg

Usage:
    python insta_downloader.py "https://www.instagram.com/reel/XXXXXXXX/"
    python insta_downloader.py URL1 URL2 URL3 -o my_videos
    python insta_downloader.py URL --cookies-from-browser chrome   # private/age-gated posts you can access
    python insta_downloader.py URL --cookies cookies.txt

Only download content you own or have permission to save.
"""
import argparse
import sys

try:
    import yt_dlp
except ImportError:
    sys.exit("yt-dlp is not installed. Run: pip install -U yt-dlp")


def download(urls, out_dir, cookies_file=None, browser=None):
    opts = {
        # Best video + best audio, merged; falls back to best single file
        "format": "bestvideo*+bestaudio/best",
        "merge_output_format": "mp4",
        "outtmpl": f"{out_dir}/%(uploader)s_%(id)s.%(ext)s",
        "noplaylist": False,   # carousels with multiple videos download too
        "retries": 5,
        "quiet": False,
    }
    if cookies_file:
        opts["cookiefile"] = cookies_file
    if browser:
        opts["cookiesfrombrowser"] = (browser,)

    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download(urls)


def main():
    p = argparse.ArgumentParser(description="Download Instagram videos in best quality")
    p.add_argument("urls", nargs="+", help="Instagram post/reel/IGTV links")
    p.add_argument("-o", "--output", default="downloads", help="Output folder")
    p.add_argument("--cookies", help="Path to a Netscape-format cookies.txt")
    p.add_argument("--cookies-from-browser", dest="browser",
                   help="Use your logged-in browser session (chrome, firefox, edge, safari...)")
    args = p.parse_args()

    try:
        download(args.urls, args.output, args.cookies, args.browser)
        print(f"\nDone. Files saved in: {args.output}/")
    except Exception as e:
        sys.exit(f"Download failed: {e}\n"
                 "Tip: update yt-dlp (pip install -U yt-dlp) or pass --cookies-from-browser chrome")


if __name__ == "__main__":
    main()

