const COOKIES_STORAGE_KEY = "instasave_cookies_v1";
const HISTORY_STORAGE_KEY = "instasave_history_v1";

const els = {
  form: document.getElementById("extract-form"),
  urlsInput: document.getElementById("urls-input"),
  pasteBtn: document.getElementById("paste-btn"),
  clearBtn: document.getElementById("clear-btn"),
  fetchBtn: document.getElementById("fetch-btn"),
  cookiesToggle: document.getElementById("cookies-toggle"),
  cookiesDrawer: document.getElementById("cookies-drawer"),
  cookiesBadge: document.getElementById("cookies-badge"),
  cookiesFile: document.getElementById("cookies-file"),
  cookiesInput: document.getElementById("cookies-input"),
  rememberCookies: document.getElementById("remember-cookies"),
  clearCookiesBtn: document.getElementById("clear-cookies-btn"),
  errorsContainer: document.getElementById("errors-container"),
  resultsContainer: document.getElementById("results-container"),
  historySection: document.getElementById("history-section"),
  historyList: document.getElementById("history-list"),
  clearHistoryBtn: document.getElementById("clear-history-btn"),
  statusPill: document.getElementById("status-pill"),
  statusText: document.getElementById("status-text"),
  footerNote: document.getElementById("footer-note"),
  toast: document.getElementById("toast"),
};

let toastTimer = null;

function showToast(message) {
  els.toast.textContent = message;
  els.toast.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => els.toast.classList.add("hidden"), 3800);
}

function formatDuration(seconds) {
  if (!seconds || Number.isNaN(Number(seconds))) return "";
  const total = Math.round(Number(seconds));
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return `${mins}:${String(secs).padStart(2, "0")}`;
}

function parseUrls(rawText) {
  return rawText
    .split(/[\s,]+/)
    .map((part) => part.trim())
    .filter(Boolean);
}

function syncCookiesBadge() {
  const hasCookies = Boolean(els.cookiesInput.value.trim());
  els.cookiesBadge.classList.toggle("hidden", !hasCookies);
}

function persistCookiesIfEnabled() {
  if (els.rememberCookies.checked && els.cookiesInput.value.trim()) {
    localStorage.setItem(COOKIES_STORAGE_KEY, els.cookiesInput.value);
  } else {
    localStorage.removeItem(COOKIES_STORAGE_KEY);
  }
}

function loadSavedState() {
  const savedCookies = localStorage.getItem(COOKIES_STORAGE_KEY);
  if (savedCookies) {
    els.cookiesInput.value = savedCookies;
    els.rememberCookies.checked = true;
  }
  syncCookiesBadge();
  renderHistory();
}

function saveToHistory(results) {
  if (!results.length) return;
  const existing = getHistory();
  const now = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

  for (const group of results) {
    const filtered = existing.filter((entry) => entry.url !== group.source_url);
    filtered.unshift({
      url: group.source_url,
      label: `${group.uploader || group.platform || "media"} • ${group.title || "Video"}`.slice(0, 70),
      time: now,
    });
    existing.splice(0, existing.length, ...filtered.slice(0, 8));
  }

  localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(existing));
  renderHistory();
}

function getHistory() {
  try {
    const raw = localStorage.getItem(HISTORY_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function renderHistory() {
  const items = getHistory();
  els.historyList.innerHTML = "";
  els.historySection.classList.toggle("hidden", items.length === 0);

  for (const item of items) {
    const row = document.createElement("div");
    row.className = "history-item";

    const urlSpan = document.createElement("span");
    urlSpan.className = "history-url";
    urlSpan.title = item.url;
    urlSpan.textContent = `${item.label} — ${item.url}`;

    const loadBtn = document.createElement("button");
    loadBtn.type = "button";
    loadBtn.className = "btn-secondary";
    loadBtn.textContent = "Load";
    loadBtn.addEventListener("click", () => {
      els.urlsInput.value = item.url;
      els.urlsInput.focus();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });

    row.append(urlSpan, loadBtn);
    els.historyList.appendChild(row);
  }
}

function setLoading(loading) {
  els.fetchBtn.disabled = loading;
  const label = els.fetchBtn.querySelector(".btn-label");
  const spinner = els.fetchBtn.querySelector(".spinner");
  label.textContent = loading ? "Fetching…" : "Fetch Media";
  spinner.classList.toggle("hidden", !loading);
}

function renderErrors(errors) {
  els.errorsContainer.innerHTML = "";
  if (!errors || !errors.length) {
    els.errorsContainer.classList.add("hidden");
    return;
  }

  els.errorsContainer.classList.remove("hidden");
  for (const err of errors) {
    const card = document.createElement("div");
    card.className = "error-card";

    const title = document.createElement("strong");
    title.textContent = err.url || "Request Error";

    const msg = document.createElement("div");
    msg.textContent = err.error;

    card.append(title, msg);
    els.errorsContainer.appendChild(card);
  }
}

function buildDownloadUrl(videoUrl, audioUrl, filename, inline = false) {
  const params = new URLSearchParams({
    url: videoUrl,
    filename,
  });
  if (audioUrl) params.set("audio_url", audioUrl);
  if (inline) params.set("inline", "true");
  return `/api/download?${params.toString()}`;
}

async function triggerDownload(videoUrl, audioUrl, filename, buttonEl) {
  const originalText = buttonEl.textContent;
  buttonEl.disabled = true;
  buttonEl.textContent = audioUrl ? "Merging & saving…" : "Downloading…";

  try {
    const downloadUrl = buildDownloadUrl(videoUrl, audioUrl, filename, false);
    const res = await fetch(downloadUrl);

    if (res.ok) {
      const blob = await res.blob();
      const blobUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = blobUrl;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 15000);
      showToast(`Saved ${filename}`);
      return;
    }

    const errData = await res.json().catch(() => ({}));
    if (errData.fallback === "direct" && !audioUrl) {
      window.open(videoUrl, "_blank", "noopener,noreferrer");
      showToast("Opened direct stream in a new tab.");
      return;
    }

    showToast(errData.error || `Download failed (HTTP ${res.status})`);
  } catch (err) {
    showToast(`Download failed: ${err.message}`);
  } finally {
    buttonEl.disabled = false;
    buttonEl.textContent = originalText;
  }
}

function buildMediaCard(item) {
  const card = document.createElement("article");
  card.className = "media-card";

  const preview = document.createElement("div");
  preview.className = "media-preview";

  const img = document.createElement("img");
  img.alt = item.title || "Media thumbnail";
  img.loading = "lazy";
  if (item.thumbnail) {
    img.src = item.thumbnail;
    img.referrerPolicy = "no-referrer";
  }
  preview.appendChild(img);

  const durationText = formatDuration(item.duration);
  if (durationText) {
    const durTag = document.createElement("span");
    durTag.className = "duration-tag";
    durTag.textContent = durationText;
    preview.appendChild(durTag);
  }

  let videoEl = null;
  const previewBtn = document.createElement("button");
  previewBtn.type = "button";
  previewBtn.className = "preview-toggle";
  previewBtn.textContent = "Play Preview";

  const body = document.createElement("div");
  body.className = "media-body";

  const select = document.createElement("select");
  select.className = "format-select";
  select.setAttribute("aria-label", "Select media quality");

  for (const fmt of item.formats || []) {
    const opt = document.createElement("option");
    opt.value = fmt.url;
    opt.dataset.audioUrl = fmt.audio_url || "";
    opt.dataset.ext = fmt.ext || "mp4";
    opt.textContent = fmt.label;
    select.appendChild(opt);
  }

  previewBtn.addEventListener("click", () => {
    const chosen = select.selectedOptions[0];
    const selectedUrl = select.value;
    const audioUrl = chosen?.dataset.audioUrl || "";
    const ext = chosen?.dataset.ext || "mp4";
    if (!selectedUrl) return;

    const previewSrc = buildDownloadUrl(selectedUrl, audioUrl, `preview.${ext}`, true);

    if (!videoEl) {
      videoEl = document.createElement("video");
      videoEl.src = previewSrc;
      videoEl.controls = true;
      videoEl.playsInline = true;
      videoEl.preload = "metadata";
      img.classList.add("hidden");
      preview.insertBefore(videoEl, preview.firstChild);
      videoEl.play().catch(() => {});
      previewBtn.textContent = "Show Thumbnail";
    } else {
      const showingVideo = !videoEl.classList.contains("hidden");
      videoEl.classList.toggle("hidden", showingVideo);
      img.classList.toggle("hidden", !showingVideo);
      if (showingVideo) {
        videoEl.pause();
        previewBtn.textContent = "Play Preview";
      } else {
        if (videoEl.getAttribute("src") !== previewSrc) {
          videoEl.src = previewSrc;
        }
        videoEl.play().catch(() => {});
        previewBtn.textContent = "Show Thumbnail";
      }
    }
  });
  preview.appendChild(previewBtn);

  const actions = document.createElement("div");
  actions.className = "media-actions";

  const downloadBtn = document.createElement("button");
  downloadBtn.type = "button";
  downloadBtn.className = "btn-primary";
  downloadBtn.textContent = "Download";
  downloadBtn.addEventListener("click", () => {
    const chosen = select.selectedOptions[0];
    const ext = chosen?.dataset.ext || "mp4";
    const audioUrl = chosen?.dataset.audioUrl || "";
    const base = (item.filename || "media_video.mp4").replace(/\.[^.]+$/, "");
    triggerDownload(select.value, audioUrl, `${base}.${ext}`, downloadBtn);
  });

  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "btn-secondary";
  copyBtn.textContent = "Copy Link";
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(select.value);
      showToast("Copied stream URL to clipboard");
    } catch {
      showToast("Clipboard permission denied");
    }
  });

  actions.append(downloadBtn, copyBtn);
  body.append(select, actions);
  card.append(preview, body);
  return card;
}

function renderResults(results) {
  els.resultsContainer.innerHTML = "";
  for (const group of results) {
    const section = document.createElement("article");
    section.className = "post-group";

    const header = document.createElement("div");
    header.className = "post-header";

    const meta = document.createElement("div");
    const title = document.createElement("h3");
    title.className = "post-meta-title";
    title.textContent = group.title || "Extracted Media";

    const sub = document.createElement("p");
    sub.className = "post-meta-sub";
    sub.textContent = `${group.uploader || group.platform || "creator"} • ${group.items.length} item${group.items.length === 1 ? "" : "s"}`;

    meta.append(title, sub);
    header.appendChild(meta);

    const pills = document.createElement("div");
    pills.className = "post-pills";

    if (group.platform) {
      const platPill = document.createElement("span");
      platPill.className = `platform-pill ${group.platform}`;
      platPill.textContent = group.platform === "youtube" ? "YouTube" : "Instagram";
      pills.appendChild(platPill);
    }

    if (group.is_carousel) {
      const pill = document.createElement("span");
      pill.className = "carousel-pill";
      pill.textContent = `Playlist / Carousel (${group.items.length})`;
      pills.appendChild(pill);
    }

    header.appendChild(pills);

    const grid = document.createElement("div");
    grid.className = "media-grid";
    for (const item of group.items) {
      grid.appendChild(buildMediaCard(item));
    }

    section.append(header, grid);
    els.resultsContainer.appendChild(section);
  }
}

async function checkHealth() {
  try {
    const res = await fetch("/api/health");
    if (!res.ok) throw new Error("Health check failed");
    const data = await res.json();
    els.statusPill.classList.add("ready");
    const mode = data.runtime === "vercel" ? "Vercel Serverless" : "Local Server";
    els.statusText.textContent = `${mode} • yt-dlp ${data.yt_dlp_version}`;
    els.footerNote.textContent = data.ffmpeg
      ? "ffmpeg enabled (HD Video + Audio merging)"
      : "Direct single-file MP4 streams";
  } catch {
    els.statusText.textContent = "API unreachable";
  }
}

els.pasteBtn.addEventListener("click", async () => {
  try {
    const text = await navigator.clipboard.readText();
    if (text) {
      const existing = els.urlsInput.value.trim();
      els.urlsInput.value = existing ? `${existing}\n${text.trim()}` : text.trim();
      els.urlsInput.focus();
    }
  } catch {
    showToast("Clipboard permission unavailable — paste directly into the box.");
  }
});

els.clearBtn.addEventListener("click", () => {
  els.urlsInput.value = "";
  els.errorsContainer.classList.add("hidden");
  els.resultsContainer.innerHTML = "";
  els.urlsInput.focus();
});

els.cookiesToggle.addEventListener("click", () => {
  const isHidden = els.cookiesDrawer.classList.toggle("hidden");
  els.cookiesToggle.setAttribute("aria-expanded", String(!isHidden));
});

els.cookiesFile.addEventListener("change", async (event) => {
  const file = event.target.files?.[0];
  if (!file) return;
  els.cookiesInput.value = await file.text();
  syncCookiesBadge();
  persistCookiesIfEnabled();
  showToast(`Loaded ${file.name}`);
});

els.cookiesInput.addEventListener("input", () => {
  syncCookiesBadge();
  persistCookiesIfEnabled();
});

els.rememberCookies.addEventListener("change", persistCookiesIfEnabled);

els.clearCookiesBtn.addEventListener("click", () => {
  els.cookiesInput.value = "";
  els.cookiesFile.value = "";
  els.rememberCookies.checked = false;
  localStorage.removeItem(COOKIES_STORAGE_KEY);
  syncCookiesBadge();
  showToast("Cleared cookies");
});

els.clearHistoryBtn.addEventListener("click", () => {
  localStorage.removeItem(HISTORY_STORAGE_KEY);
  renderHistory();
});

els.urlsInput.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
    els.form.requestSubmit();
  }
});

els.form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const urls = parseUrls(els.urlsInput.value);
  if (!urls.length) {
    renderErrors([{ url: "Input required", error: "Paste at least one Instagram or YouTube URL." }]);
    return;
  }

  setLoading(true);
  renderErrors([]);
  els.resultsContainer.innerHTML = "";

  try {
    const res = await fetch("/api/extract", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        urls,
        cookies: els.cookiesInput.value.trim() || null,
      }),
    });

    const data = await res.json();
    renderErrors(data.errors || (res.ok ? [] : [{ url: "Extraction error", error: data.error || "Unknown error" }]));
    if (data.results && data.results.length) {
      renderResults(data.results);
      saveToHistory(data.results);
    }
  } catch (err) {
    renderErrors([{ url: "Network error", error: `Failed to reach /api/extract: ${err.message}` }]);
  } finally {
    setLoading(false);
  }
});

loadSavedState();
checkHealth();
