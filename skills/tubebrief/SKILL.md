---
name: tubebrief
description: >-
  Cross-platform (Windows, Linux, macOS) skill that transcribes and summarizes
  local audio/video files (MP3, M4A, WAV, MP4) or YouTube URLs into an
  interactive bilingual (English and Traditional Chinese / 繁體中文) HTML report.
  Use this skill whenever the user asks to transcribe, summarize, translate, or
  create a bilingual HTML digest of an audio file, podcast, or YouTube link.
---

# Cross-Platform Audio & YouTube Bilingual Transcriber & Summarizer (`tubebrief`)

This skill converts any local audio/video file (`.mp3`, `.m4a`, `.wav`, `.mp4`) or YouTube URL on **Windows, Linux, or macOS** into a rich, interactive, self-contained HTML report featuring both **English (EN)** and **Traditional Chinese (繁體中文, `zh-Hant`)**, including captured video frames related to summary highlights (with an interactive lightbox viewer) whenever the source has video.

## Core Workspace Rules

1. **All Temporary Files in `./tmp/`**:
   - Store all downloaded media, intermediate JSON transcripts, compiled helper binaries, audio chunks, and local Whisper model caches (`TMPDIR`, `TEMP`, `TMP`, `XDG_CACHE_HOME`, `HF_HOME`, `TORCH_HOME`) strictly inside `./tmp/` within the workspace folder.
   - Never write temporary files to `/tmp`, `%TEMP%`, or outside the workspace directory.
2. **All Final Outputs in `./output/`**:
   - Save the final rendered bilingual HTML report (and any exported markdown/JSON summaries) inside `./output/` within the workspace folder.

---

## Cross-Platform Transcription Backends (`--backend`)

[transcribe_media.py](./scripts/transcribe_media.py) automatically detects the host OS (`Windows`, `Linux`, `Darwin`) and available engines via `--backend auto` (or you can inspect available backends with `--list-backends`):

| Backend Flag | Supported OS | How It Works |
| :--- | :--- | :--- |
| `auto` *(default)* | **Windows, Linux, macOS** | Uses `youtube-subs` first when YouTube `.vtt` captions exist, then tries `faster-whisper` → `openai-whisper` → `whisper-cpp` → native OS speech (`apple-speech` on macOS, `windows-sapi` on Windows) → `openai-api`. |
| `faster-whisper` | **Windows, Linux, macOS** | CTranslate2 Whisper engine (`pip install faster-whisper`). Automatically uses CUDA on NVIDIA GPUs or `int8` on CPU. Caches weights in `./tmp/models/faster-whisper/`. |
| `openai-whisper` | **Windows, Linux, macOS** | PyTorch Whisper package or CLI (`pip install openai-whisper`). Caches weights in `./tmp/models/whisper/`. |
| `whisper-cpp` | **Windows, Linux, macOS** | Uses `whisper-cli` / `whisper-cpp` binary with GGML models in `./tmp/models/ggml-*.bin` (or `WHISPER_CPP_MODEL`). |
| `apple-speech` | **macOS** | Zero-dependency native on-device `Speech.framework` (`SFSpeechRecognizer`) via [apple_speech_transcribe.m](./scripts/apple_speech_transcribe.m). |
| `windows-sapi` | **Windows 10/11** | Zero-dependency native offline `.NET System.Speech.Recognition` via [windows_speech_transcribe.ps1](./scripts/windows_speech_transcribe.ps1). |
| `youtube-subs` | **Windows, Linux, macOS** | Fast pure-Python WebVTT caption parser & deduplicator for YouTube videos downloaded with `yt-dlp`. |
| `openai-api` | **Windows, Linux, macOS** | Zero-dependency Python `urllib` client for `/v1/audio/transcriptions` (`whisper-1`) when `OPENAI_API_KEY` is set; auto-chunks large files via `ffmpeg` in `./tmp/`. |

### Quick OS Setup (If No ASR Backend Is Installed)
- **Windows (PowerShell)**:
  ```powershell
  winget install Gyan.FFmpeg yt-dlp.yt-dlp
  pip install faster-whisper
  ```
  *(Note: Windows 10/11 also works out-of-the-box without `pip` via `--backend windows-sapi` once `ffmpeg` is installed.)*
- **Linux (Ubuntu/Debian/Fedora)**:
  ```bash
  sudo apt update && sudo apt install -y ffmpeg
  pip install faster-whisper yt-dlp
  ```
- **macOS**:
  ```bash
  brew install ffmpeg yt-dlp
  # Works out-of-the-box via Xcode clang + apple-speech, or optionally:
  pip install faster-whisper
  ```

---

## Step-by-Step Workflow

### Step 1: Extract Metadata & Transcribe Audio / YouTube Link

Check detected OS and backends (optional):
```bash
python .agents/skills/tubebrief/scripts/transcribe_media.py --list-backends
```

Run [transcribe_media.py](./scripts/transcribe_media.py) on either a local media file or a YouTube URL:

**macOS / Linux (`bash` / `zsh`)**:
```bash
python3 .agents/skills/tubebrief/scripts/transcribe_media.py \
  "<path-to-mp3-or-youtube-url>" \
  --workdir "." \
  --slug "<short-slug>" \
  --backend auto \
  --locale "en-US" \
  --window 180 \
  --context "Term1,Term2,SpeakerName"
```

**Windows (`PowerShell`)**:
```powershell
python .agents/skills/tubebrief/scripts/transcribe_media.py `
  "<path-to-mp3-or-youtube-url>" `
  --workdir "." `
  --slug "<short-slug>" `
  --backend auto `
  --locale "en-US" `
  --window 180 `
  --context "Term1,Term2,SpeakerName"
```

* **Optional video download for YouTube**: Pass `--download-video` to download a compact ≤720p video into `./tmp/<video_id>_video.mp4` upfront so highlight frames are extracted locally instead of stream-seeking.
* **Outputs created in `./tmp/`**:
  * `./tmp/<slug>_metadata.json` (includes `has_video`, optional `video_path`, `video_width`, `video_height`, and `thumbnail_url` for YouTube)
  * `./tmp/<slug>_transcript.json` (contains `backend`, `duration_seconds`, `duration_formatted`, `segments[]` with `start`, `end`, `start_formatted`, `end_formatted`, `text`, and `full_text`).

### Step 2: Generate Bilingual (English + Traditional Chinese 繁體中文) Summary & Transcript Payload

Read `./tmp/<slug>_transcript.json` and construct `./tmp/<slug>_bilingual_data.json` following the schema in [bilingual_schema.json](./references/bilingual_schema.json):

1. **`meta`**:
   - `title_en`, `title_zh` (Traditional Chinese 繁體中文)
   - `subtitle_en`, `subtitle_zh`
   - `show_en`, `show_zh`, `duration_formatted`
   - `audio_rel_path` (always use forward slashes, e.g., `../<filename>.mp3` or `../tmp/<video_id>.mp3` relative to `./output/<slug>.html`)
   - Optional: `video_path`, `thumbnail_path`
   - `speakers`: array of `{ "name", "role_en", "role_zh" }`
2. **`executive_summary`**:
   - `tldr_en`, `tldr_zh`
   - `paragraphs_en[]`, `paragraphs_zh[]` (aligned paragraph-by-paragraph)
   - Optional: `highlights[]` array of visual highlights (`title_en`, `title_zh`, `caption_en`, `caption_zh`, `timestamp_seconds`, `timestamp_formatted`, `image_timestamp_seconds`, `image_path`)
3. **`key_takeaways[]`**:
   - Array of core insights with `category_en`, `category_zh`, `title_en`, `title_zh`, `detail_en`, `detail_zh`, `timestamp_seconds`, `timestamp_formatted`.
   - Optional image fields: `image_path`, `image_timestamp_seconds`, `image_timestamp_formatted`, `image_caption_en`, `image_caption_zh`, `image_width`, `image_height`.
4. **`chapters[]`**:
   - Chronological thematic breakdown covering the full duration (`start_seconds`, `time_range`, `title_en`, `title_zh`, `summary_en`, `summary_zh`, `bullets_en[]`, `bullets_zh[]`).
   - Optional image fields: `image_path`, `image_timestamp_seconds`, `image_timestamp_formatted`, `image_caption_en`, `image_caption_zh`, `image_width`, `image_height`.
5. **`quotes[]`**:
   - Notable verbatim or cleaned quotes with `speaker`, `timestamp_seconds`, `timestamp_formatted`, `quote_en`, `quote_zh`, `context_en`, `context_zh`.
   - Optional image fields: `image_path`, `image_timestamp_seconds`, `image_timestamp_formatted`, `image_caption_en`, `image_caption_zh`, `image_width`, `image_height`.
6. **`glossary[]`**:
   - Key technical/domain terms mentioned in the audio (`term_en`, `term_zh`, `definition_en`, `definition_zh`).
7. **`transcript[]`**:
   - Full chronological timestamped transcript blocks (`start`, `end`, `start_formatted`, `end_formatted`, `speaker`, `topic_en`, `topic_zh`, `text_en` (cleaned, readable English transcript), and `text_zh` (accurate, natural Traditional Chinese 繁體中文 translation)).

### Step 3: Capture Video Frames for Summary Highlights

When the source is a local video file (e.g., `.mp4`, `.mkv`, `.webm`, `.mov`) or a YouTube URL, run [capture_video_frames.py](./scripts/capture_video_frames.py) to extract representative JPEG frames for your summary highlights into `./tmp/<slug>_frames/` and attach them to `./tmp/<slug>_bilingual_data.json`. Audio-only sources are automatically detected and skipped cleanly.

**macOS / Linux (`bash` / `zsh`)**:
```bash
python3 .agents/skills/tubebrief/scripts/capture_video_frames.py \
  ./tmp/<slug>_bilingual_data.json \
  --sections "summary,takeaways,chapters" \
  --max-width 960 \
  --quality 4
```

**Windows (`PowerShell`)**:
```powershell
python .agents/skills/tubebrief/scripts/capture_video_frames.py `
  ./tmp/<slug>_bilingual_data.json `
  --sections "summary,takeaways,chapters" `
  --max-width 960 `
  --quality 4
```

* **Smart frame selection**: Uses `ffmpeg`'s `thumbnail` filter over a short window (default `4s`) after each item's timestamp to skip black, fade, or transition frames; if `t == 0`, jumps ahead slightly to skip intro black frames.
* **YouTube fast path + fallback**: Reuses `./tmp/<video_id>_video.*` if already downloaded, otherwise tries stream-URL seeking via `yt-dlp -g`. If stream seeking fails, it automatically falls back to downloading a compact ≤720p video into `./tmp/`. Pass `--download-video` to force local download.
* **Review & refine**: Optionally inspect the extracted JPEGs in `./tmp/<slug>_frames/`. If a slide or visual moment appears slightly earlier or later, set `image_timestamp_seconds` on that item in `./tmp/<slug>_bilingual_data.json` (and optional `image_caption_en` / `image_caption_zh`), then re-run with `--force`.
* **Optional quotes**: Include `quotes` in `--sections` (e.g., `--sections "summary,takeaways,chapters,quotes"`) to capture frames for notable quotes too.

### Step 4: Render Interactive Bilingual HTML Page

Run [render_bilingual_html.py](./scripts/render_bilingual_html.py) to compile `./tmp/<slug>_bilingual_data.json` into `./output/<slug>.html`:

```bash
python .agents/skills/tubebrief/scripts/render_bilingual_html.py \
  ./tmp/<slug>_bilingual_data.json \
  --output ./output/<slug>.html \
  --image-mode embed
```

* `--image-mode embed` *(default)*: Base64-encodes local highlight frames directly into the HTML so `./output/<slug>.html` stays 100% self-contained.
* `--image-mode linked`: Copies frames to `./output/<slug>_frames/` and references them via relative paths (smaller HTML file for very long videos).
* `--capture-frames` *(optional)*: Runs `capture_video_frames.py` automatically before rendering (accepts `--source "<video-or-youtube-url>"`).

### Step 5: Validation Checklist

Verify the generated `./output/<slug>.html`:
- Confirm `./output/<slug>.html` exists and is non-empty.
- Confirm all temporary files (including `./tmp/<slug>_frames/` and any cached videos) reside strictly inside `./tmp/` and final deliverables reside in `./output/`.
- Ensure Traditional Chinese (`zh-Hant`) terminology is natural and accurate (no Simplified Chinese characters).
- Verify that highlight frames (when the source has video) render crisply without cropping text, include captions/timestamps, and open in the interactive modal lightbox (`Esc`, close button, backdrop click, and arrow keys).
- Verify that audio timestamps (`seekAudio(...)`), language toggle buttons (`並排雙語` / `上下雙語` / `EN Only` / `僅繁中`), search filtering, and light/dark theme controls work properly.
