# InstaSave — Instagram Video & Reel Downloader UI

Web UI + FastAPI backend (built on `yt-dlp`) ready to deploy on **Vercel**, alongside the original CLI script (`insta_downloader.py`).

## Project Structure

```text
├── app.py                # FastAPI entrypoint (API routes + static public/ mount)
├── extractor.py          # Shared yt-dlp extraction & validation helpers
├── public/               # Static web UI served at /
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── insta_downloader.py   # Original CLI script (uses local ffmpeg for DASH merging)
└── requirements.txt      # Python dependencies for Vercel
```

## Deploy to Vercel

1. Go to [vercel.com/new](https://vercel.com/new) and import this GitHub repository.
2. Vercel auto-detects FastAPI via `app.py` and serves `public/` via CDN.
3. Click **Deploy**.

### Vercel Notes & Limits

- **Cookies for rate-limited or private posts:** Instagram frequently blocks anonymous requests from cloud/datacenter IPs. Use the **Cookies & Auth** panel in the UI to paste or upload a Netscape-format `cookies.txt` file (sent per request and never stored on the server).
- **Large files (> 4.5 MB):** Vercel Serverless Functions have a 4.5 MB response payload limit. Files under ~4.2 MB download directly as attachments through `/api/download`; larger files automatically fall back to a direct browser download from Instagram's CDN.
- **No `ffmpeg` in serverless:** Vercel selects the best single progressive MP4/media stream available. For full `bestvideo+bestaudio` merging, run `insta_downloader.py` or `app.py` locally with `ffmpeg` installed.

## Run Locally

```bash
pip install -r requirements.txt uvicorn
python app.py
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000).
