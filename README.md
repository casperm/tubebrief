# TubeBrief

**Turn any video, podcast, or YouTube link into a bilingual brief.**

[English](README.md) · [简体中文](i18n/README.zh-Hans.md) · [繁體中文](i18n/README.zh-Hant.md) · [日本語](i18n/README.ja.md) · [한국어](i18n/README.ko.md)

Repository prepared by Grok Build

TubeBrief is an agent skill (`tubebrief`) that takes a local audio/video file or a YouTube URL and produces a self-contained, interactive HTML report in **English + Traditional Chinese (繁體中文)**.

The report includes an executive summary, key takeaways, chapter breakdown, quotes, glossary, full timestamped transcript, clickable audio seek, search, language modes, light/dark theme, and video highlight frames with a lightbox.

![TubeBrief bilingual report hero](examples/screenshots/01-hero-bilingual.jpg)

## Why TubeBrief

- **One brief, two languages.** Every section is written in English and Traditional Chinese, side by side.
- **Watch the moment, not just the words.** Highlight frames are captured from the source video and open in a lightbox.
- **Works across machines.** Windows, Linux, and macOS, with automatic transcription backend selection.
- **Agent-native.** Drop the skill into Cursor, Claude Code, Codex, Copilot, or any Agent Skills-compatible harness.

## Showcase

Sample source: [I Quit My Job to Build This Micro-SaaS. Now It Makes $30K/Month (Liinks Case Study)](https://www.youtube.com/watch?v=RSlhgyAXsBI)

Open the finished report locally: [`examples/liinks-case-study.html`](examples/liinks-case-study.html)

### Executive summary

![Executive summary](examples/screenshots/02-executive-summary.jpg)

### Visual highlights from the video

![Visual highlights](examples/screenshots/03-visual-highlights.jpg)

### Key takeaways with frames and timestamps

![Key takeaways](examples/screenshots/04-key-takeaways.jpg)

### Chapter breakdown

![Chapters](examples/screenshots/05-chapters.jpg)

### Quotes, glossary, and transcript

![Quotes](examples/screenshots/06-quotes.jpg)

![Glossary](examples/screenshots/07-glossary.jpg)

![Transcript](examples/screenshots/08-transcript.jpg)

### Lightbox, language modes, search, and dark theme

![Lightbox](examples/screenshots/09-lightbox.jpg)

![Stacked bilingual](examples/screenshots/10-stacked-bilingual.jpg)

![Traditional Chinese only](examples/screenshots/11-zh-hant-only.jpg)

![English only](examples/screenshots/12-english-only.jpg)

![Search filter](examples/screenshots/13-search-filter.jpg)

![Dark theme](examples/screenshots/14-dark-theme.jpg)

![Dark takeaways](examples/screenshots/15-dark-takeaways.jpg)

## How it works

```text
YouTube URL or local MP3 / M4A / WAV / MP4
                │
                ▼
     transcribe_media.py
     (subs / Whisper / OS speech)
                │
                ▼
     bilingual summary JSON
     (EN + 繁體中文)
                │
                ▼
     capture_video_frames.py
     (highlight JPEGs, if video)
                │
                ▼
     render_bilingual_html.py
                │
                ▼
     output/<slug>.html
```

1. Extract metadata and transcribe the source.
2. Write a structured bilingual payload: summary, takeaways, chapters, quotes, glossary, transcript.
3. Capture representative frames for highlights when the source has video.
4. Render one interactive HTML file.

## Installation

1. Clone the repository:

```bash
git clone https://github.com/casperm/tubebrief.git
cd tubebrief
```

2. Copy or link the skill folder [`skills/tubebrief`](skills/tubebrief) into your agent's skills directory. Common locations:

| Agent | Project path |
| :--- | :--- |
| Cursor / Codex | `.agents/skills/tubebrief/` |
| Claude Code | `.claude/skills/tubebrief/` |
| GitHub Copilot | `.github/skills/tubebrief/` |

```bash
mkdir -p .agents/skills
cp -R skills/tubebrief .agents/skills/
# or link it:
# ln -s "$(pwd)/skills/tubebrief" .agents/skills/tubebrief
```

3. Optional one-liner with the skills CLI:

```bash
npx skills add casperm/tubebrief --skill tubebrief
```

## Usage

1. Ask your agent to summarize a YouTube URL or local video/audio file, for example:

```text
Summarize this YouTube link into a bilingual HTML brief:
https://www.youtube.com/watch?v=RSlhgyAXsBI
```

2. The skill transcribes the source, writes an English + Traditional Chinese digest, and saves an interactive HTML report such as `output/<slug>.html`.
3. Open that HTML file to read the executive summary, key takeaways, chapters, quotes, glossary, and full timestamped transcript, with language modes, search, and video highlight frames when the source has video.

## Requirements

- Python 3.10+
- `ffmpeg` / `ffprobe`
- `yt-dlp` for YouTube URLs
- One transcription backend: `faster-whisper`, `openai-whisper`, `whisper-cpp`, native macOS Speech, native Windows SAPI, YouTube captions, or OpenAI Whisper API

### Quick setup

**macOS**

```bash
brew install ffmpeg yt-dlp
# Optional, higher-accuracy local ASR:
pip install faster-whisper
```

**Linux**

```bash
sudo apt update && sudo apt install -y ffmpeg
pip install faster-whisper yt-dlp
```

**Windows (PowerShell)**

```powershell
winget install Gyan.FFmpeg yt-dlp.yt-dlp
pip install faster-whisper
```

Check detected engines:

```bash
python3 skills/tubebrief/scripts/transcribe_media.py --list-backends
```

## Run the pipeline yourself

```bash
python3 skills/tubebrief/scripts/transcribe_media.py \
  "https://www.youtube.com/watch?v=RSlhgyAXsBI" \
  --workdir "." \
  --slug "RSlhgyAXsBI" \
  --backend auto \
  --download-video
```

Then have the agent (or you) write `tmp/RSlhgyAXsBI_bilingual_data.json` using [`skills/tubebrief/references/bilingual_schema.json`](skills/tubebrief/references/bilingual_schema.json), capture frames, and render:

```bash
python3 skills/tubebrief/scripts/capture_video_frames.py \
  ./tmp/RSlhgyAXsBI_bilingual_data.json \
  --sections "summary,takeaways,chapters"

python3 skills/tubebrief/scripts/render_bilingual_html.py \
  ./tmp/RSlhgyAXsBI_bilingual_data.json \
  --output ./output/RSlhgyAXsBI.html \
  --image-mode embed
```

Full agent instructions live in [`skills/tubebrief/SKILL.md`](skills/tubebrief/SKILL.md).

## Repository layout

```text
tubebrief/
├── README.md
├── i18n/
│   ├── README.zh-Hans.md
│   ├── README.zh-Hant.md
│   ├── README.ja.md
│   └── README.ko.md
├── AGENTS.md
├── LICENSE
├── skills/
│   └── tubebrief/
│       ├── SKILL.md
│       ├── scripts/
│       └── references/
└── examples/
    ├── liinks-case-study.html
    └── screenshots/
```

## Output language

The generated report is **English + Traditional Chinese (`zh-Hant`)**. README translations are for readers of this repository; they do not change the skill's output language.

## License

MIT. See [LICENSE](LICENSE).

The sample report is a demonstration digest of a public YouTube video. Original video, trademarks, and footage remain the property of their owners.
