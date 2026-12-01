# InstaSave — Instagram Video & Reel Downloader UI

Web UI + Python Serverless API (built on `yt-dlp`) ready to deploy on **Vercel**, alongside the original CLI script (`insta_downloader.py`).

## Project Structure

```text
├── public/               # Static web UI served at /
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── api/                  # Vercel Python Serverless Functions
│   ├── _extractor.py     # Shared yt-dlp extraction & validation helpers
│   ├── _http.py          # Shared JSON request/response helpers
│   ├── health.py         # GET /api/health
│   ├── extract.py        # POST /api/extract
│   └── download.py       # GET /api/download (attachment proxy)
├── insta_downloader.py   # Original CLI script (uses local ffmpeg for DASH merging)
├── local_dev.py          # Local dev server (serves public/ + /api/*)
├── requirements.txt      # Python dependencies for Vercel
└── vercel.json           # Vercel outputDirectory & function config
```

## Deploy to Vercel

1. Go to [vercel.com/new](https://vercel.com/new) and import this GitHub repository.
2. Leave the framework preset as **Other** (configured via `vercel.json`).
3. Click **Deploy**.

### Vercel Notes & Limits

- **Cookies for rate-limited or private posts:** Instagram frequently blocks anonymous requests from cloud/datacenter IPs. Use the **Cookies & Auth** panel in the UI to paste or upload a Netscape-format `cookies.txt` file (sent per request and never stored on the server).
- **Large files (> 4.5 MB):** Vercel Serverless Functions have a 4.5 MB response payload limit. Files under ~4.2 MB download directly as attachments through `/api/download`; larger files automatically fall back to a direct browser download from Instagram's CDN.
- **No `ffmpeg` in serverless:** Vercel selects the best single progressive MP4/media stream available. For full `bestvideo+bestaudio` merging, run `insta_downloader.py` or `local_dev.py` locally with `ffmpeg` installed.

## Run Locally

```bash
pip install -r requirements.txt
python local_dev.py
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000).

