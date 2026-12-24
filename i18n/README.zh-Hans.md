# TubeBrief

**把任何视频、播客或 YouTube 链接，变成一份中英双语简报。**

[English](../README.md) · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

仓库由 Grok Build 准备

TubeBrief 是一个智能体技能（`tubebrief`）：输入本地音频/视频文件或 YouTube 链接，输出一份可交互、可离线打开的 HTML 报告，内容为 **英文 + 繁体中文（繁體中文）**。

报告包含执行摘要、核心观点、章节解析、金句、术语表、带时间戳的完整逐字稿，以及音频跳转、搜索、语言模式、浅色/深色主题，以及可放大查看的视频重点画面。

![TubeBrief 双语报告首页](../examples/screenshots/01-hero-bilingual.jpg)

## 为什么用 TubeBrief

- **一份简报，两种语言。** 每个章节都并排呈现英文与繁体中文。
- **不只读文字，也能看到画面。** 从源视频截取重点帧，点击即可在灯箱中放大。
- **跨平台可用。** 支持 Windows、Linux、macOS，并自动选择转写引擎。
- **为智能体而生。** 可安装到 Cursor、Claude Code、Codex、Copilot，或其他兼容 Agent Skills 的环境。

## 效果展示

示例来源：[I Quit My Job to Build This Micro-SaaS. Now It Makes $30K/Month (Liinks Case Study)](https://www.youtube.com/watch?v=RSlhgyAXsBI)

在本地打开完整报告：[`examples/liinks-case-study.html`](../examples/liinks-case-study.html)

### 执行摘要

![执行摘要](../examples/screenshots/02-executive-summary.jpg)

### 视频重点画面

![重点画面](../examples/screenshots/03-visual-highlights.jpg)

### 带画面与时间戳的核心观点

![核心观点](../examples/screenshots/04-key-takeaways.jpg)

### 章节解析

![章节解析](../examples/screenshots/05-chapters.jpg)

### 金句、术语表与逐字稿

![金句](../examples/screenshots/06-quotes.jpg)

![术语表](../examples/screenshots/07-glossary.jpg)

![逐字稿](../examples/screenshots/08-transcript.jpg)

### 灯箱、语言模式、搜索与深色主题

![灯箱](../examples/screenshots/09-lightbox.jpg)

![上下双语](../examples/screenshots/10-stacked-bilingual.jpg)

![仅繁体中文](../examples/screenshots/11-zh-hant-only.jpg)

![仅英文](../examples/screenshots/12-english-only.jpg)

![搜索过滤](../examples/screenshots/13-search-filter.jpg)

![深色主题](../examples/screenshots/14-dark-theme.jpg)

![深色主题核心观点](../examples/screenshots/15-dark-takeaways.jpg)

## 工作流程

```text
YouTube 链接或本地 MP3 / M4A / WAV / MP4
                │
                ▼
     transcribe_media.py
     （字幕 / Whisper / 系统语音）
                │
                ▼
     双语摘要 JSON
     （英文 + 繁體中文）
                │
                ▼
     capture_video_frames.py
     （若有视频则截取重点画面）
                │
                ▼
     render_bilingual_html.py
                │
                ▼
     output/<slug>.html
```

1. 提取元数据并转写源内容。
2. 写出结构化双语数据：摘要、观点、章节、金句、术语、逐字稿。
3. 若源内容含视频，截取与重点对应的画面。
4. 渲染成一份可交互 HTML。

## 安装

1. 克隆本仓库：

```bash
git clone https://github.com/casperm/tubebrief.git
cd tubebrief
```

2. 把技能目录 [`skills/tubebrief`](../skills/tubebrief) 复制或链接到智能体的技能目录。常见位置：

| 智能体 | 项目路径 |
| :--- | :--- |
| Cursor / Codex | `.agents/skills/tubebrief/` |
| Claude Code | `.claude/skills/tubebrief/` |
| GitHub Copilot | `.github/skills/tubebrief/` |

```bash
mkdir -p .agents/skills
cp -R skills/tubebrief .agents/skills/
# 或使用链接：
# ln -s "$(pwd)/skills/tubebrief" .agents/skills/tubebrief
```

3. 也可使用 skills CLI 一键安装：

```bash
npx skills add casperm/tubebrief --skill tubebrief
```

## 使用

1. 让智能体总结一个 YouTube 链接或本地视频/音频文件，例如：

```text
请把这个 YouTube 链接总结成中英双语 HTML 简报：
https://www.youtube.com/watch?v=RSlhgyAXsBI
```

2. 技能会转写源内容，生成英文 + 繁体中文摘要，并保存可交互 HTML 报告，例如 `output/<slug>.html`。
3. 打开该 HTML 文件，即可查看执行摘要、核心观点、章节、金句、术语表和带时间戳的完整逐字稿；支持语言模式、搜索，以及源内容含视频时的重点画面。

## 环境要求

- Python 3.10+
- `ffmpeg` / `ffprobe`
- 处理 YouTube 链接时需要 `yt-dlp`
- 至少一个转写后端：`faster-whisper`、`openai-whisper`、`whisper-cpp`、macOS 系统语音、Windows SAPI、YouTube 字幕，或 OpenAI Whisper API

### 快速安装

**macOS**

```bash
brew install ffmpeg yt-dlp
# 可选：更高精度的本地转写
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

查看当前可用引擎：

```bash
python3 skills/tubebrief/scripts/transcribe_media.py --list-backends
```

## 自行运行流水线

```bash
python3 skills/tubebrief/scripts/transcribe_media.py \
  "https://www.youtube.com/watch?v=RSlhgyAXsBI" \
  --workdir "." \
  --slug "RSlhgyAXsBI" \
  --backend auto \
  --download-video
```

随后由智能体（或你自己）按 [`skills/tubebrief/references/bilingual_schema.json`](../skills/tubebrief/references/bilingual_schema.json) 写出 `tmp/RSlhgyAXsBI_bilingual_data.json`，再截帧并渲染：

```bash
python3 skills/tubebrief/scripts/capture_video_frames.py \
  ./tmp/RSlhgyAXsBI_bilingual_data.json \
  --sections "summary,takeaways,chapters"

python3 skills/tubebrief/scripts/render_bilingual_html.py \
  ./tmp/RSlhgyAXsBI_bilingual_data.json \
  --output ./output/RSlhgyAXsBI.html \
  --image-mode embed
```

完整智能体说明见 [`skills/tubebrief/SKILL.md`](../skills/tubebrief/SKILL.md)。

## 仓库结构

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

## 输出语言

生成的报告固定为 **英文 + 繁体中文（`zh-Hant`）**。本仓库的多语言 README 只方便读者阅读，不会改变技能的输出语言。

## 许可证

MIT，详见 [LICENSE](../LICENSE)。

示例报告是对公开 YouTube 视频的演示性摘要。原视频、商标与画面版权归原权利人所有。
