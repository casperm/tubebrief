# TubeBrief workspace

This repository publishes the **tubebrief** agent skill.

## Skill

- Canonical skill: [`skills/tubebrief/SKILL.md`](skills/tubebrief/SKILL.md)
- Use it whenever the user asks to transcribe, summarize, translate, or create a bilingual HTML digest of an audio file, podcast, local video, or YouTube link.

## Workspace rules

1. Keep temporary files in `./tmp/` (downloads, transcripts, frame captures, model caches).
2. Keep final deliverables in `./output/`.
3. Produce English + Traditional Chinese (`zh-Hant`) summaries, takeaways, chapters, quotes, glossary, and transcript in a self-contained HTML report.
4. When the source has video, capture highlight frames and embed them in the HTML lightbox.

## Showcase

Open [`examples/liinks-case-study.html`](examples/liinks-case-study.html) to see a finished report.
