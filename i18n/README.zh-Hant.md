# TubeBrief

**把任何影片、Podcast 或 YouTube 連結，變成一份中英雙語簡報。**

[English](../README.md) · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

倉庫由 Grok Build 準備

TubeBrief 是一個代理技能（`tubebrief`）：輸入本機音訊／影片檔或 YouTube 連結，輸出一份可互動、可離線開啟的 HTML 報告，內容為 **英文 + 繁體中文**。

報告包含執行摘要、核心觀點、章節解析、金句、術語表、帶時間戳的完整逐字稿，以及音訊跳轉、搜尋、語言模式、淺色／深色主題，以及可放大檢視的影片重點畫面。

![TubeBrief 雙語報告首頁](../examples/screenshots/01-hero-bilingual.jpg)

## 為什麼用 TubeBrief

- **一份簡報，兩種語言。** 每個章節都並排呈現英文與繁體中文。
- **不只讀文字，也能看到畫面。** 從源影片擷取重點影格，點擊即可在燈箱中放大。
- **跨平台可用。** 支援 Windows、Linux、macOS，並自動選擇轉錄引擎。
- **為代理而生。** 可安裝到 Cursor、Claude Code、Codex、Copilot，或其他相容 Agent Skills 的環境。

## 效果展示

示例來源：[I Quit My Job to Build This Micro-SaaS. Now It Makes $30K/Month (Liinks Case Study)](https://www.youtube.com/watch?v=RSlhgyAXsBI)

在本機開啟完整報告：[`examples/liinks-case-study.html`](../examples/liinks-case-study.html)

### 執行摘要

![執行摘要](../examples/screenshots/02-executive-summary.jpg)

### 影片重點畫面

![重點畫面](../examples/screenshots/03-visual-highlights.jpg)

### 帶畫面與時間戳的核心觀點

![核心觀點](../examples/screenshots/04-key-takeaways.jpg)

### 章節解析

![章節解析](../examples/screenshots/05-chapters.jpg)

### 金句、術語表與逐字稿

![金句](../examples/screenshots/06-quotes.jpg)

![術語表](../examples/screenshots/07-glossary.jpg)

![逐字稿](../examples/screenshots/08-transcript.jpg)

### 燈箱、語言模式、搜尋與深色主題

![燈箱](../examples/screenshots/09-lightbox.jpg)

![上下雙語](../examples/screenshots/10-stacked-bilingual.jpg)

![僅繁體中文](../examples/screenshots/11-zh-hant-only.jpg)

![僅英文](../examples/screenshots/12-english-only.jpg)

![搜尋過濾](../examples/screenshots/13-search-filter.jpg)

![深色主題](../examples/screenshots/14-dark-theme.jpg)

![深色主題核心觀點](../examples/screenshots/15-dark-takeaways.jpg)

## 工作流程

```text
YouTube 連結或本機 MP3 / M4A / WAV / MP4
                │
                ▼
     transcribe_media.py
     （字幕 / Whisper / 系統語音）
                │
                ▼
     雙語摘要 JSON
     （英文 + 繁體中文）
                │
                ▼
     capture_video_frames.py
     （若有影片則擷取重點畫面）
                │
                ▼
     render_bilingual_html.py
                │
                ▼
     output/<slug>.html
```

1. 擷取中繼資料並轉錄來源內容。
2. 寫出結構化雙語資料：摘要、觀點、章節、金句、術語、逐字稿。
3. 若來源含影片，擷取與重點對應的畫面。
4. 渲染成一份可互動 HTML。

## 安裝

1. 複製本倉庫：

```bash
git clone https://github.com/casperm/tubebrief.git
cd tubebrief
```

2. 把技能目錄 [`skills/tubebrief`](../skills/tubebrief) 複製或連結到代理的技能目錄。常見位置：

| 代理 | 專案路徑 |
| :--- | :--- |
| Cursor / Codex | `.agents/skills/tubebrief/` |
| Claude Code | `.claude/skills/tubebrief/` |
| GitHub Copilot | `.github/skills/tubebrief/` |

```bash
mkdir -p .agents/skills
cp -R skills/tubebrief .agents/skills/
# 或使用連結：
# ln -s "$(pwd)/skills/tubebrief" .agents/skills/tubebrief
```

3. 也可使用 skills CLI 一鍵安裝：

```bash
npx skills add casperm/tubebrief --skill tubebrief
```

## 使用

1. 請代理總結一個 YouTube 連結或本機影片／音訊檔，例如：

```text
請把這個 YouTube 連結總結成中英雙語 HTML 簡報：
https://www.youtube.com/watch?v=RSlhgyAXsBI
```

2. 技能會轉錄來源內容，產生英文 + 繁體中文摘要，並儲存可互動 HTML 報告，例如 `output/<slug>.html`。
3. 開啟該 HTML 檔，即可查看執行摘要、核心觀點、章節、金句、術語表與帶時間戳的完整逐字稿；支援語言模式、搜尋，以及來源含影片時的重點畫面。

## 環境需求

- Python 3.10+
- `ffmpeg` / `ffprobe`
- 處理 YouTube 連結時需要 `yt-dlp`
- 至少一個轉錄後端：`faster-whisper`、`openai-whisper`、`whisper-cpp`、macOS 系統語音、Windows SAPI、YouTube 字幕，或 OpenAI Whisper API

### 快速安裝

**macOS**

```bash
brew install ffmpeg yt-dlp
# 可選：更高精度的本機轉錄
pip install faster-whisper
```

**Linux**

```bash
sudo apt update && sudo apt install -y ffmpeg
pip install faster-whisper yt-dlp
```

**Windows（PowerShell）**

```powershell
winget install Gyan.FFmpeg yt-dlp.yt-dlp
pip install faster-whisper
```

查看目前可用引擎：

```bash
python3 skills/tubebrief/scripts/transcribe_media.py --list-backends
```

## 自行執行流程

```bash
python3 skills/tubebrief/scripts/transcribe_media.py \
  "https://www.youtube.com/watch?v=RSlhgyAXsBI" \
  --workdir "." \
  --slug "RSlhgyAXsBI" \
  --backend auto \
  --download-video
```

隨後由代理（或你自己）依 [`skills/tubebrief/references/bilingual_schema.json`](../skills/tubebrief/references/bilingual_schema.json) 寫出 `tmp/RSlhgyAXsBI_bilingual_data.json`，再擷取畫面並渲染：

```bash
python3 skills/tubebrief/scripts/capture_video_frames.py \
  ./tmp/RSlhgyAXsBI_bilingual_data.json \
  --sections "summary,takeaways,chapters"

python3 skills/tubebrief/scripts/render_bilingual_html.py \
  ./tmp/RSlhgyAXsBI_bilingual_data.json \
  --output ./output/RSlhgyAXsBI.html \
  --image-mode embed
```

完整代理說明見 [`skills/tubebrief/SKILL.md`](../skills/tubebrief/SKILL.md)。

## 倉庫結構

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

## 輸出語言

產生的報告固定為 **英文 + 繁體中文（`zh-Hant`）**。本倉庫的多語言 README 只方便讀者閱讀，不會改變技能的輸出語言。

## 授權

MIT，詳見 [LICENSE](../LICENSE)。

示例報告是對公開 YouTube 影片的展示性摘要。原影片、商標與畫面著作權歸原權利人所有。
