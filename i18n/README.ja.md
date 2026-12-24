# TubeBrief

**動画・ポッドキャスト・YouTube リンクを、英語と繁体字中国語のバイリンガル要約にします。**

[English](../README.md) · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

リポジトリは Grok Build が作成

TubeBrief はエージェントスキル（`tubebrief`）です。ローカルの音声／動画ファイル、または YouTube URL を入力すると、**英語 + 繁体字中国語（繁體中文）** のインタラクティブな HTML レポートを出力します。

レポートには、エグゼクティブサマリー、要点、章立て、引用、用語集、タイムスタンプ付き全文起こしに加え、音声シーク、検索、言語モード、ライト／ダークテーマ、拡大できる動画ハイライトフレームが含まれます。

![TubeBrief バイリンガルレポート](../examples/screenshots/01-hero-bilingual.jpg)

## TubeBrief を使う理由

- **1 つの要約、2 つの言語。** すべてのセクションが英語と繁体字中国語で並びます。
- **文章だけでなく、その瞬間の画面も残す。** 元動画からハイライトフレームを切り出し、ライトボックスで拡大できます。
- **複数 OS に対応。** Windows、Linux、macOS で動作し、文字起こしエンジンを自動選択します。
- **エージェント向け。** Cursor、Claude Code、Codex、Copilot、その他 Agent Skills 対応環境に導入できます。

## ショーケース

サンプル元動画: [I Quit My Job to Build This Micro-SaaS. Now It Makes $30K/Month (Liinks Case Study)](https://www.youtube.com/watch?v=RSlhgyAXsBI)

完成レポートをローカルで開く: [`examples/liinks-case-study.html`](../examples/liinks-case-study.html)

### エグゼクティブサマリー

![エグゼクティブサマリー](../examples/screenshots/02-executive-summary.jpg)

### 動画ハイライト

![ハイライト](../examples/screenshots/03-visual-highlights.jpg)

### フレームとタイムスタンプ付きの要点

![要点](../examples/screenshots/04-key-takeaways.jpg)

### 章立て

![章立て](../examples/screenshots/05-chapters.jpg)

### 引用・用語集・全文起こし

![引用](../examples/screenshots/06-quotes.jpg)

![用語集](../examples/screenshots/07-glossary.jpg)

![全文起こし](../examples/screenshots/08-transcript.jpg)

### ライトボックス、言語モード、検索、ダークテーマ

![ライトボックス](../examples/screenshots/09-lightbox.jpg)

![縦並びバイリンガル](../examples/screenshots/10-stacked-bilingual.jpg)

![繁体字中国語のみ](../examples/screenshots/11-zh-hant-only.jpg)

![英語のみ](../examples/screenshots/12-english-only.jpg)

![検索フィルタ](../examples/screenshots/13-search-filter.jpg)

![ダークテーマ](../examples/screenshots/14-dark-theme.jpg)

![ダークテーマの要点](../examples/screenshots/15-dark-takeaways.jpg)

## 処理の流れ

```text
YouTube URL またはローカル MP3 / M4A / WAV / MP4
                │
                ▼
     transcribe_media.py
     （字幕 / Whisper / OS 音声認識）
                │
                ▼
     バイリンガル要約 JSON
     （英語 + 繁體中文）
                │
                ▼
     capture_video_frames.py
     （動画がある場合はハイライトを切り出し）
                │
                ▼
     render_bilingual_html.py
                │
                ▼
     output/<slug>.html
```

1. メタデータを抽出し、ソースを文字起こしします。
2. 要約・要点・章・引用・用語・全文起こしを構造化したバイリンガル JSON にします。
3. 動画がある場合、ハイライトに対応するフレームを切り出します。
4. 1 つのインタラクティブ HTML にレンダリングします。

## インストール

1. リポジトリをクローンします。

```bash
git clone https://github.com/casperm/tubebrief.git
cd tubebrief
```

2. スキルフォルダ [`skills/tubebrief`](../skills/tubebrief) を、エージェントのスキルディレクトリへコピーまたはリンクします。よく使う場所:

| エージェント | プロジェクト内パス |
| :--- | :--- |
| Cursor / Codex | `.agents/skills/tubebrief/` |
| Claude Code | `.claude/skills/tubebrief/` |
| GitHub Copilot | `.github/skills/tubebrief/` |

```bash
mkdir -p .agents/skills
cp -R skills/tubebrief .agents/skills/
# またはリンクする場合:
# ln -s "$(pwd)/skills/tubebrief" .agents/skills/tubebrief
```

3. skills CLI でもインストールできます。

```bash
npx skills add casperm/tubebrief --skill tubebrief
```

## 使い方

1. YouTube URL またはローカルの動画／音声ファイルを要約するようエージェントに依頼します。例:

```text
この YouTube リンクをバイリンガル HTML 要約にしてください:
https://www.youtube.com/watch?v=RSlhgyAXsBI
```

2. スキルはソースを文字起こしし、英語 + 繁体字中国語の要約を作成して、`output/<slug>.html` のようなインタラクティブ HTML レポートを保存します。
3. その HTML を開くと、エグゼクティブサマリー、要点、章立て、引用、用語集、タイムスタンプ付き全文起こしを確認できます。言語モード、検索、動画がある場合のハイライトフレームにも対応しています。

## 必要な環境

- Python 3.10+
- `ffmpeg` / `ffprobe`
- YouTube URL を扱う場合は `yt-dlp`
- いずれかの文字起こしバックエンド: `faster-whisper`、`openai-whisper`、`whisper-cpp`、macOS 標準音声認識、Windows SAPI、YouTube 字幕、または OpenAI Whisper API

### クイックセットアップ

**macOS**

```bash
brew install ffmpeg yt-dlp
# 任意: より高精度なローカル文字起こし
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

利用可能なエンジンを確認:

```bash
python3 skills/tubebrief/scripts/transcribe_media.py --list-backends
```

## パイプラインを自分で実行する

```bash
python3 skills/tubebrief/scripts/transcribe_media.py \
  "https://www.youtube.com/watch?v=RSlhgyAXsBI" \
  --workdir "." \
  --slug "RSlhgyAXsBI" \
  --backend auto \
  --download-video
```

続けて、エージェント（または自分）が [`skills/tubebrief/references/bilingual_schema.json`](../skills/tubebrief/references/bilingual_schema.json) に従って `tmp/RSlhgyAXsBI_bilingual_data.json` を書き、フレーム切り出しとレンダリングを行います。

```bash
python3 skills/tubebrief/scripts/capture_video_frames.py \
  ./tmp/RSlhgyAXsBI_bilingual_data.json \
  --sections "summary,takeaways,chapters"

python3 skills/tubebrief/scripts/render_bilingual_html.py \
  ./tmp/RSlhgyAXsBI_bilingual_data.json \
  --output ./output/RSlhgyAXsBI.html \
  --image-mode embed
```

エージェント向けの詳細手順は [`skills/tubebrief/SKILL.md`](../skills/tubebrief/SKILL.md) にあります。

## リポジトリ構成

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

## 出力言語

生成レポートの言語は **英語 + 繁体字中国語（`zh-Hant`）** です。このリポジトリの多言語 README は読者向けであり、スキルの出力言語は変わりません。

## ライセンス

MIT。詳細は [LICENSE](../LICENSE) を参照してください。

サンプルレポートは公開 YouTube 動画のデモ要約です。元動画、商標、映像の権利は各権利者に帰属します。
