# MediaSave — Instagram & YouTube Downloader UI

Web UI + FastAPI backend (built on `yt-dlp` and `ffmpeg`) ready to deploy on **Vercel**, alongside the original CLI script (`insta_downloader.py`).

## Features

- **Instagram** Reels, Posts, Carousels, and IGTV
- **YouTube** Videos and Shorts (including HD streams merged with audio via `ffmpeg` / `imageio-ffmpeg`)
- Properly preserves audio tracks on Instagram progressive MP4s and muxes HD video + audio streams automatically
- Optional Netscape `cookies.txt` upload/paste for private, age-gated, or rate-limited content

## Project Structure

```text
├── app.py                # FastAPI entrypoint (API routes + static public/ mount)
├── extractor.py          # Shared yt-dlp extraction, audio pairing & validation helpers
├── public/               # Static web UI served at /
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── insta_downloader.py   # Original CLI script
└── requirements.txt      # Python dependencies for Vercel (fastapi, imageio-ffmpeg, yt-dlp)
```

## Deploy to Vercel

1. Go to [vercel.com/new](https://vercel.com/new) and import this GitHub repository.
2. Vercel auto-detects FastAPI via `app.py` and serves `public/` via CDN.
3. Click **Deploy**.

### Vercel Notes

- **Cookies for rate-limited or private posts:** Instagram and YouTube sometimes block anonymous requests from cloud/datacenter IPs. Use the **Cookies & Auth** panel in the UI to paste or upload a Netscape-format `cookies.txt` file (sent per request and never stored on the server).
- **Audio + Video merging:** `imageio-ffmpeg` bundles `ffmpeg` so HD streams merge into `.mp4` with sound and stream back via FastAPI `StreamingResponse`. Very long/large videos may exceed Vercel's serverless execution timeout on Hobby plans.

## Run Locally

```bash
pip install -r requirements.txt uvicorn
python app.py
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000).
