# TubeBrief

**영상, 팟캐스트, YouTube 링크를 영어·번체 중국어 이중 언어 브리프로 만듭니다.**

[English](../README.md) · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

저장소는 Grok Build가 준비

TubeBrief는 에이전트 스킬(`tubebrief`)입니다. 로컬 오디오/비디오 파일 또는 YouTube URL을 넣으면 **영어 + 번체 중국어(繁體中文)** 로 된 상호작용형 HTML 보고서를 만듭니다.

보고서에는 핵심 요약, 주요 인사이트, 챕터 구성, 인용문, 용어집, 타임스탬프가 있는 전체 대본과 함께 오디오 이동, 검색, 언어 모드, 라이트/다크 테마, 확대해서 볼 수 있는 영상 하이라이트 프레임이 들어 있습니다.

![TubeBrief 이중 언어 보고서](../examples/screenshots/01-hero-bilingual.jpg)

## TubeBrief를 쓰는 이유

- **하나의 브리프, 두 가지 언어.** 모든 섹션이 영어와 번체 중국어로 나란히 정리됩니다.
- **글만이 아니라 그 장면까지.** 원본 영상에서 하이라이트 프레임을 추출하고 라이트박스로 확대할 수 있습니다.
- **여러 OS에서 동작.** Windows, Linux, macOS를 지원하며 전사 엔진을 자동으로 고릅니다.
- **에이전트용으로 설계.** Cursor, Claude Code, Codex, Copilot 및 Agent Skills 호환 환경에 설치할 수 있습니다.

## 쇼케이스

샘플 원본: [I Quit My Job to Build This Micro-SaaS. Now It Makes $30K/Month (Liinks Case Study)](https://www.youtube.com/watch?v=RSlhgyAXsBI)

완성된 보고서를 로컬에서 열기: [`examples/liinks-case-study.html`](../examples/liinks-case-study.html)

### 핵심 요약

![핵심 요약](../examples/screenshots/02-executive-summary.jpg)

### 영상 하이라이트

![하이라이트](../examples/screenshots/03-visual-highlights.jpg)

### 프레임과 타임스탬프가 있는 주요 인사이트

![주요 인사이트](../examples/screenshots/04-key-takeaways.jpg)

### 챕터 구성

![챕터](../examples/screenshots/05-chapters.jpg)

### 인용문, 용어집, 전체 대본

![인용문](../examples/screenshots/06-quotes.jpg)

![용어집](../examples/screenshots/07-glossary.jpg)

![전체 대본](../examples/screenshots/08-transcript.jpg)

### 라이트박스, 언어 모드, 검색, 다크 테마

![라이트박스](../examples/screenshots/09-lightbox.jpg)

![세로 이중 언어](../examples/screenshots/10-stacked-bilingual.jpg)

![번체 중국어만](../examples/screenshots/11-zh-hant-only.jpg)

![영어만](../examples/screenshots/12-english-only.jpg)

![검색 필터](../examples/screenshots/13-search-filter.jpg)

![다크 테마](../examples/screenshots/14-dark-theme.jpg)

![다크 테마 인사이트](../examples/screenshots/15-dark-takeaways.jpg)

## 동작 방식

```text
YouTube URL 또는 로컬 MP3 / M4A / WAV / MP4
                │
                ▼
     transcribe_media.py
     (자막 / Whisper / OS 음성 인식)
                │
                ▼
     이중 언어 요약 JSON
     (영어 + 繁體中文)
                │
                ▼
     capture_video_frames.py
     (영상이 있으면 하이라이트 추출)
                │
                ▼
     render_bilingual_html.py
                │
                ▼
     output/<slug>.html
```

1. 메타데이터를 추출하고 원본을 전사합니다.
2. 요약, 인사이트, 챕터, 인용, 용어, 대본을 구조화한 이중 언어 JSON을 작성합니다.
3. 원본에 영상이 있으면 하이라이트에 맞는 프레임을 추출합니다.
4. 하나의 상호작용형 HTML로 렌더링합니다.

## 설치

1. 저장소를 클론합니다.

```bash
git clone https://github.com/casperm/tubebrief.git
cd tubebrief
```

2. 스킬 폴더 [`skills/tubebrief`](../skills/tubebrief)를 에이전트 스킬 디렉터리에 복사하거나 링크합니다. 자주 쓰는 위치:

| 에이전트 | 프로젝트 경로 |
| :--- | :--- |
| Cursor / Codex | `.agents/skills/tubebrief/` |
| Claude Code | `.claude/skills/tubebrief/` |
| GitHub Copilot | `.github/skills/tubebrief/` |

```bash
mkdir -p .agents/skills
cp -R skills/tubebrief .agents/skills/
# 또는 링크:
# ln -s "$(pwd)/skills/tubebrief" .agents/skills/tubebrief
```

3. skills CLI로도 설치할 수 있습니다.

```bash
npx skills add casperm/tubebrief --skill tubebrief
```

## 사용법

1. YouTube URL 또는 로컬 영상/오디오 파일을 요약해 달라고 에이전트에 요청합니다. 예:

```text
이 YouTube 링크를 이중 언어 HTML 브리프로 요약해 주세요:
https://www.youtube.com/watch?v=RSlhgyAXsBI
```

2. 스킬이 원본을 전사하고, 영어 + 번체 중국어 요약을 만든 뒤 `output/<slug>.html` 같은 상호작용형 HTML 보고서를 저장합니다.
3. 그 HTML 파일을 열면 핵심 요약, 주요 인사이트, 챕터, 인용문, 용어집, 타임스탬프가 있는 전체 대본을 볼 수 있습니다. 언어 모드, 검색, 원본에 영상이 있을 때의 하이라이트 프레임도 지원합니다.

## 필요 환경

- Python 3.10+
- `ffmpeg` / `ffprobe`
- YouTube URL을 다룰 때는 `yt-dlp`
- 전사 백엔드 하나 이상: `faster-whisper`, `openai-whisper`, `whisper-cpp`, macOS 기본 음성 인식, Windows SAPI, YouTube 자막, 또는 OpenAI Whisper API

### 빠른 설치

**macOS**

```bash
brew install ffmpeg yt-dlp
# 선택 사항: 더 정확한 로컬 전사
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

사용 가능한 엔진 확인:

```bash
python3 skills/tubebrief/scripts/transcribe_media.py --list-backends
```

## 파이프라인을 직접 실행하기

```bash
python3 skills/tubebrief/scripts/transcribe_media.py \
  "https://www.youtube.com/watch?v=RSlhgyAXsBI" \
  --workdir "." \
  --slug "RSlhgyAXsBI" \
  --backend auto \
  --download-video
```

이후 에이전트(또는 직접)가 [`skills/tubebrief/references/bilingual_schema.json`](../skills/tubebrief/references/bilingual_schema.json)에 맞춰 `tmp/RSlhgyAXsBI_bilingual_data.json`을 작성하고, 프레임을 추출한 뒤 렌더링합니다.

```bash
python3 skills/tubebrief/scripts/capture_video_frames.py \
  ./tmp/RSlhgyAXsBI_bilingual_data.json \
  --sections "summary,takeaways,chapters"

python3 skills/tubebrief/scripts/render_bilingual_html.py \
  ./tmp/RSlhgyAXsBI_bilingual_data.json \
  --output ./output/RSlhgyAXsBI.html \
  --image-mode embed
```

에이전트용 전체 안내는 [`skills/tubebrief/SKILL.md`](../skills/tubebrief/SKILL.md)에 있습니다.

## 저장소 구조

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

## 출력 언어

생성되는 보고서 언어는 **영어 + 번체 중국어(`zh-Hant`)** 입니다. 이 저장소의 다국어 README는 독자를 위한 것이며, 스킬의 출력 언어는 바뀌지 않습니다.

## 라이선스

MIT. 자세한 내용은 [LICENSE](../LICENSE)를 참고하세요.

샘플 보고서는 공개 YouTube 영상을 바탕으로 한 데모 요약입니다. 원본 영상, 상표, 화면의 권리는 각 권리자에게 있습니다.
