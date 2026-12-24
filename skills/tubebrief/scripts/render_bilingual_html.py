#!/usr/bin/env python3
"""
render_bilingual_html.py
Renders a self-contained, interactive bilingual (English & Traditional Chinese / 繁體中文)
HTML page from a structured bilingual summary/transcript JSON file.
All output files are saved inside ./output/ in the workspace directory.
"""

import argparse
import base64
import html
import json
import mimetypes
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))


def _get_image_dimensions_safe(path: Path) -> Tuple[int, int]:
    try:
        from capture_video_frames import get_image_dimensions

        return get_image_dimensions(path)
    except Exception:
        return 0, 0


def derive_slug(json_path: Path) -> str:
    stem = json_path.stem
    for suffix in ("_bilingual_data", "_bilingual"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    return stem or "media-item"


def esc(text: Any) -> str:
    if text is None:
        return ""
    return html.escape(str(text))


def resolve_image_src(
    image_path: str,
    json_path: Optional[Path],
    output_html_path: Path,
    image_mode: str = "embed",
    slug: str = "media-item",
    width_hint: int = 0,
    height_hint: int = 0,
) -> Tuple[str, int, int]:
    """
    Resolve a highlight image path into either a base64 data URI ('embed' mode)
    or a relative path under ./output/<slug>_frames/ ('linked' mode).
    Remote http(s) URLs and data: URIs are preserved as-is.
    Returns (src, width, height). Returns ("", 0, 0) if missing/unresolvable.
    """
    raw = str(image_path or "").strip()
    if not raw:
        return "", 0, 0
    if raw.startswith("data:") or raw.startswith("http://") or raw.startswith("https://"):
        return raw, int(width_hint or 0), int(height_hint or 0)

    candidates: List[Path] = []
    p = Path(raw)
    if p.is_absolute():
        candidates.append(p)
    else:
        if json_path is not None:
            candidates.append(json_path.parent / p)
            candidates.append(json_path.parent.parent / p)
        candidates.append(output_html_path.parent / p)
        candidates.append(Path.cwd() / p)

    local_file: Optional[Path] = None
    for cand in candidates:
        try:
            resolved = cand.resolve()
            if resolved.is_file() and resolved.stat().st_size > 0:
                local_file = resolved
                break
        except Exception:
            continue

    if local_file is None:
        return "", 0, 0

    w = int(width_hint or 0)
    h = int(height_hint or 0)
    if w <= 0 or h <= 0:
        dw, dh = _get_image_dimensions_safe(local_file)
        if dw > 0 and dh > 0:
            w, h = dw, dh

    if image_mode == "linked":
        dest_dir = output_html_path.parent / f"{slug}_frames"
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_file = dest_dir / local_file.name
        if local_file != dest_file.resolve():
            shutil.copy2(local_file, dest_file)
        return f"{slug}_frames/{local_file.name}", w, h

    # Default 'embed': self-contained base64 data URI
    mime_type, _ = mimetypes.guess_type(local_file.name)
    if not mime_type:
        suffix = local_file.suffix.lower()
        if suffix in (".jpg", ".jpeg"):
            mime_type = "image/jpeg"
        elif suffix == ".png":
            mime_type = "image/png"
        elif suffix == ".webp":
            mime_type = "image/webp"
        else:
            mime_type = "application/octet-stream"
    encoded = base64.b64encode(local_file.read_bytes()).decode("ascii")
    return f"data:{mime_type};base64,{encoded}", w, h


def build_html(
    data: Dict[str, Any],
    output_html_path: Path,
    json_path: Optional[Path] = None,
    image_mode: str = "embed",
    slug: str = "",
) -> str:
    resolved_slug = slug or (derive_slug(json_path) if json_path else derive_slug(output_html_path))
    lightbox_items: List[Dict[str, Any]] = []

    def register_frame(
        raw_img_path: str,
        title_en: str,
        title_zh: str,
        caption_en: str,
        caption_zh: str,
        ts_sec: Optional[float],
        ts_fmt: str,
        width_hint: int = 0,
        height_hint: int = 0,
    ) -> Optional[Tuple[int, str, int, int]]:
        src, w, h = resolve_image_src(
            raw_img_path,
            json_path=json_path,
            output_html_path=output_html_path,
            image_mode=image_mode,
            slug=resolved_slug,
            width_hint=width_hint,
            height_hint=height_hint,
        )
        if not src:
            return None
        lb_idx = len(lightbox_items)
        lightbox_items.append(
            {
                "src": src,
                "title_en": title_en,
                "title_zh": title_zh,
                "caption_en": caption_en,
                "caption_zh": caption_zh,
                "ts": ts_sec,
                "ts_fmt": ts_fmt,
            }
        )
        return lb_idx, src, w, h

    def render_highlight_figure(
        lb_idx: int,
        src: str,
        w: int,
        h: int,
        alt_text: str,
        ts_fmt: str,
        caption_en: str,
        caption_zh: str,
        is_hero: bool = False,
        extra_class: str = "",
    ) -> str:
        dim_attrs = f' width="{w}" height="{h}"' if (w > 0 and h > 0) else ""
        # Per optimize-image-priority: hero LCP image uses fetchpriority="high" with no loading="lazy";
        # below-the-fold images use loading="lazy" alone (never combined with fetchpriority="low").
        loading_attrs = 'fetchpriority="high"' if is_hero else 'loading="lazy" decoding="async"'
        badge_html = (
            f'<span class="frame-ts-badge" aria-hidden="true">🎬 {esc(ts_fmt)}</span>'
            if ts_fmt
            else ""
        )
        figcaption_html = ""
        if caption_en or caption_zh:
            figcaption_html = f"""
          <figcaption class="frame-caption">
            {f'<span class="lang-en-inline" lang="en">{esc(caption_en)}</span>' if caption_en else ''}
            {f'<span class="lang-zh-inline" lang="zh-Hant">{esc(caption_zh)}</span>' if caption_zh else ''}
          </figcaption>"""
        cls = f"highlight-figure {extra_class}".strip()
        return f"""
        <figure class="{cls}">
          <button type="button" class="frame-trigger" data-lightbox-index="{lb_idx}" aria-label="Enlarge video frame: {esc(alt_text)}">
            <img src="{esc(src)}" alt="{esc(alt_text)}"{dim_attrs} {loading_attrs}>
            {badge_html}
            <span class="frame-zoom-pill" aria-hidden="true">⤢ Zoom</span>
          </button>{figcaption_html}
        </figure>"""

    meta = data.get("meta", {})
    title_en = esc(meta.get("title_en", "Media Transcript & Summary"))
    title_zh = esc(meta.get("title_zh", "媒體語音轉錄與雙語深度摘要"))
    subtitle_en = esc(meta.get("subtitle_en", ""))
    subtitle_zh = esc(meta.get("subtitle_zh", ""))
    duration_fmt = esc(meta.get("duration_formatted", ""))
    show_en = esc(meta.get("show_en", ""))
    show_zh = esc(meta.get("show_zh", ""))
    speakers = meta.get("speakers", [])
    audio_rel_path = str(meta.get("audio_rel_path", "")).replace("\\", "/")
    source_url = meta.get("source_url", "")
    hero_thumb_path = str(meta.get("thumbnail_path", "")).strip()

    hero_cover_html = ""
    if hero_thumb_path:
        reg = register_frame(
            raw_img_path=hero_thumb_path,
            title_en=str(meta.get("title_en", "")),
            title_zh=str(meta.get("title_zh", "")),
            caption_en=str(meta.get("subtitle_en", "")),
            caption_zh=str(meta.get("subtitle_zh", "")),
            ts_sec=0.0,
            ts_fmt="",
        )
        if reg is not None:
            lb_idx, src, w, h = reg
            hero_cover_html = render_highlight_figure(
                lb_idx=lb_idx,
                src=src,
                w=w,
                h=h,
                alt_text=str(meta.get("title_en") or meta.get("title_zh") or "Video cover"),
                ts_fmt="",
                caption_en="",
                caption_zh="",
                is_hero=True,
                extra_class="hero-cover-figure",
            )

    exec_summary = data.get("executive_summary", {})
    tldr_en = esc(exec_summary.get("tldr_en", ""))
    tldr_zh = esc(exec_summary.get("tldr_zh", ""))
    paragraphs_en = exec_summary.get("paragraphs_en", [])
    paragraphs_zh = exec_summary.get("paragraphs_zh", [])
    summary_highlights = exec_summary.get("highlights", []) or []

    takeaways = data.get("key_takeaways", [])
    chapters = data.get("chapters", [])
    quotes = data.get("quotes", [])
    glossary = data.get("glossary", [])
    transcript_blocks = data.get("transcript", [])

    # Speakers HTML
    speakers_html = ""
    for sp in speakers:
        sp_name = esc(sp.get("name", ""))
        sp_role_en = esc(sp.get("role_en", ""))
        sp_role_zh = esc(sp.get("role_zh", ""))
        speakers_html += f"""
        <div class="speaker-pill">
          <span class="speaker-dot"></span>
          <div>
            <strong>{sp_name}</strong>
            <span class="lang-en-inline">{sp_role_en}</span>
            <span class="lang-zh-inline">{sp_role_zh}</span>
          </div>
        </div>
        """

    # Executive Summary Paragraphs
    exec_pairs_html = ""
    max_p = max(len(paragraphs_en), len(paragraphs_zh))
    for i in range(max_p):
        p_en = esc(paragraphs_en[i]) if i < len(paragraphs_en) else ""
        p_zh = esc(paragraphs_zh[i]) if i < len(paragraphs_zh) else ""
        exec_pairs_html += f"""
        <div class="bilingual-pair searchable-item">
          <div class="col-en" lang="en"><p>{p_en}</p></div>
          <div class="col-zh" lang="zh-Hant"><p>{p_zh}</p></div>
        </div>
        """

    # Executive Summary Visual Highlights Grid
    summary_highlights_html = ""
    highlight_cards_html = ""
    for hl in summary_highlights:
        if not isinstance(hl, dict):
            continue
        hl_img = str(hl.get("image_path", "")).strip()
        if not hl_img:
            continue
        hl_title_en = str(hl.get("title_en", ""))
        hl_title_zh = str(hl.get("title_zh", ""))
        hl_cap_en = str(hl.get("caption_en", ""))
        hl_cap_zh = str(hl.get("caption_zh", ""))
        raw_hl_ts = hl.get("image_timestamp_seconds")
        if raw_hl_ts is None:
            raw_hl_ts = hl.get("timestamp_seconds")
        hl_ts = float(raw_hl_ts) if raw_hl_ts is not None else None
        hl_ts_fmt = str(hl.get("image_timestamp_formatted") or hl.get("timestamp_formatted") or "")
        reg = register_frame(
            raw_img_path=hl_img,
            title_en=hl_title_en,
            title_zh=hl_title_zh,
            caption_en=hl_cap_en,
            caption_zh=hl_cap_zh,
            ts_sec=hl_ts,
            ts_fmt=hl_ts_fmt,
            width_hint=int(hl.get("image_width") or 0),
            height_hint=int(hl.get("image_height") or 0),
        )
        if reg is None:
            continue
        lb_idx, src, w, h = reg
        fig_html = render_highlight_figure(
            lb_idx=lb_idx,
            src=src,
            w=w,
            h=h,
            alt_text=hl_title_en or hl_title_zh or "Summary highlight frame",
            ts_fmt=hl_ts_fmt,
            caption_en=hl_cap_en,
            caption_zh=hl_cap_zh,
            is_hero=False,
        )
        ts_seek_btn = (
            f'<button type="button" class="ts-badge" onclick="seekAudio({hl_ts})" title="Jump to {esc(hl_ts_fmt)}">▶ {esc(hl_ts_fmt)}</button>'
            if (hl_ts is not None and hl_ts_fmt)
            else ""
        )
        highlight_cards_html += f"""
        <article class="visual-highlight-card searchable-item">
          {fig_html}
          <div class="visual-highlight-meta">
            <div class="visual-highlight-title">
              {f'<strong class="lang-en-inline" lang="en">{esc(hl_title_en)}</strong>' if hl_title_en else ''}
              {f'<strong class="lang-zh-inline" lang="zh-Hant">{esc(hl_title_zh)}</strong>' if hl_title_zh else ''}
            </div>
            {ts_seek_btn}
          </div>
        </article>
        """
    if highlight_cards_html:
        summary_highlights_html = f"""
        <div class="visual-highlights-section">
          <div class="visual-highlights-heading">
            <span class="lang-en-inline">Visual Highlights</span>
            <span class="lang-zh-inline">重點畫面截圖</span>
          </div>
          <div class="visual-highlights-grid">
            {highlight_cards_html}
          </div>
        </div>
        """

    # Key Takeaways HTML
    takeaways_html = ""
    for idx, item in enumerate(takeaways, 1):
        cat_en = esc(item.get("category_en", f"Insight {idx}"))
        cat_zh = esc(item.get("category_zh", f"重點 {idx}"))
        head_raw_en = str(item.get("title_en", ""))
        head_raw_zh = str(item.get("title_zh", ""))
        head_en = esc(head_raw_en)
        head_zh = esc(head_raw_zh)
        body_en = esc(item.get("detail_en", ""))
        body_zh = esc(item.get("detail_zh", ""))
        ts = float(item.get("timestamp_seconds", 0))
        ts_fmt = esc(item.get("timestamp_formatted", ""))
        ts_btn = (
            f'<button type="button" class="ts-badge" onclick="seekAudio({ts})" title="Jump to {ts_fmt}">▶ {ts_fmt}</button>'
            if ts_fmt
            else ""
        )
        img_html = ""
        item_img = str(item.get("image_path", "")).strip()
        if item_img:
            raw_img_ts = item.get("image_timestamp_seconds")
            img_ts = float(raw_img_ts) if raw_img_ts is not None else ts
            img_ts_fmt = str(item.get("image_timestamp_formatted") or item.get("timestamp_formatted") or "")
            cap_en = str(item.get("image_caption_en", ""))
            cap_zh = str(item.get("image_caption_zh", ""))
            reg = register_frame(
                raw_img_path=item_img,
                title_en=head_raw_en,
                title_zh=head_raw_zh,
                caption_en=cap_en,
                caption_zh=cap_zh,
                ts_sec=img_ts,
                ts_fmt=img_ts_fmt,
                width_hint=int(item.get("image_width") or 0),
                height_hint=int(item.get("image_height") or 0),
            )
            if reg is not None:
                lb_idx, src, w, h = reg
                img_html = render_highlight_figure(
                    lb_idx=lb_idx,
                    src=src,
                    w=w,
                    h=h,
                    alt_text=head_raw_en or head_raw_zh or f"Takeaway {idx} frame",
                    ts_fmt=img_ts_fmt,
                    caption_en=cap_en,
                    caption_zh=cap_zh,
                    is_hero=False,
                )
        takeaways_html += f"""
        <article class="card takeaway-card searchable-item">
          <div class="card-header">
            <span class="step-num">{idx:02d}</span>
            <span class="badge">
              <span class="lang-en-inline">{cat_en}</span>
              <span class="lang-zh-inline">{cat_zh}</span>
            </span>
            {ts_btn}
          </div>
          {img_html}
          <div class="bilingual-pair">
            <div class="col-en" lang="en">
              <h3>{head_en}</h3>
              <p>{body_en}</p>
            </div>
            <div class="col-zh" lang="zh-Hant">
              <h3>{head_zh}</h3>
              <p>{body_zh}</p>
            </div>
          </div>
        </article>
        """

    # Chapters HTML
    chapters_html = ""
    toc_links_html = ""
    for idx, ch in enumerate(chapters, 1):
        ch_id = f"chapter-{idx}"
        start_s = float(ch.get("start_seconds", 0))
        time_range = esc(ch.get("time_range", ""))
        ch_title_raw_en = str(ch.get("title_en", ""))
        ch_title_raw_zh = str(ch.get("title_zh", ""))
        ch_title_en = esc(ch_title_raw_en)
        ch_title_zh = esc(ch_title_raw_zh)
        ch_sum_en = esc(ch.get("summary_en", ""))
        ch_sum_zh = esc(ch.get("summary_zh", ""))
        bullets_en = ch.get("bullets_en", [])
        bullets_zh = ch.get("bullets_zh", [])

        bullets_en_html = "".join(f"<li>{esc(b)}</li>" for b in bullets_en)
        bullets_zh_html = "".join(f"<li>{esc(b)}</li>" for b in bullets_zh)

        ch_img_html = ""
        ch_card_cls = "card chapter-card searchable-item"
        ch_img = str(ch.get("image_path", "")).strip()
        if ch_img:
            raw_img_ts = ch.get("image_timestamp_seconds")
            img_ts = float(raw_img_ts) if raw_img_ts is not None else start_s
            img_ts_fmt = str(ch.get("image_timestamp_formatted") or ch.get("time_range") or "")
            cap_en = str(ch.get("image_caption_en", ""))
            cap_zh = str(ch.get("image_caption_zh", ""))
            reg = register_frame(
                raw_img_path=ch_img,
                title_en=ch_title_raw_en,
                title_zh=ch_title_raw_zh,
                caption_en=cap_en,
                caption_zh=cap_zh,
                ts_sec=img_ts,
                ts_fmt=img_ts_fmt,
                width_hint=int(ch.get("image_width") or 0),
                height_hint=int(ch.get("image_height") or 0),
            )
            if reg is not None:
                lb_idx, src, w, h = reg
                ch_img_html = render_highlight_figure(
                    lb_idx=lb_idx,
                    src=src,
                    w=w,
                    h=h,
                    alt_text=ch_title_raw_en or ch_title_raw_zh or f"Chapter {idx} frame",
                    ts_fmt=img_ts_fmt,
                    caption_en=cap_en,
                    caption_zh=cap_zh,
                    is_hero=False,
                )
                ch_card_cls = "card chapter-card has-frame searchable-item"

        toc_links_html += f"""
        <a href="#{ch_id}" class="toc-chip" onclick="seekAudio({start_s})">
          <span class="toc-time">{time_range}</span>
          <span class="lang-en-inline">{ch_title_en}</span>
          <span class="lang-zh-inline">{ch_title_zh}</span>
        </a>
        """

        chapters_html += f"""
        <article id="{ch_id}" class="{ch_card_cls}" data-start="{start_s}">
          <div class="chapter-header">
            <div class="chapter-meta">
              <span class="chapter-index">CH {idx:02d}</span>
              <button type="button" class="ts-badge" onclick="seekAudio({start_s})">▶ {time_range}</button>
            </div>
          </div>
          {ch_img_html}
          <div class="bilingual-pair">
            <div class="col-en" lang="en">
              <h3>{ch_title_en}</h3>
              <p class="chapter-summary">{ch_sum_en}</p>
              <ul class="chapter-bullets">{bullets_en_html}</ul>
            </div>
            <div class="col-zh" lang="zh-Hant">
              <h3>{ch_title_zh}</h3>
              <p class="chapter-summary">{ch_sum_zh}</p>
              <ul class="chapter-bullets">{bullets_zh_html}</ul>
            </div>
          </div>
        </article>
        """

    # Quotes HTML
    quotes_html = ""
    for q in quotes:
        q_speaker_raw = str(q.get("speaker", ""))
        q_speaker = esc(q_speaker_raw)
        q_ts = float(q.get("timestamp_seconds", 0))
        q_ts_fmt = esc(q.get("timestamp_formatted", ""))
        q_en_raw = str(q.get("quote_en", ""))
        q_zh_raw = str(q.get("quote_zh", ""))
        q_en = esc(q_en_raw)
        q_zh = esc(q_zh_raw)
        q_ctx_en = esc(q.get("context_en", ""))
        q_ctx_zh = esc(q.get("context_zh", ""))
        q_img_html = ""
        q_img = str(q.get("image_path", "")).strip()
        if q_img:
            raw_img_ts = q.get("image_timestamp_seconds")
            img_ts = float(raw_img_ts) if raw_img_ts is not None else q_ts
            img_ts_fmt = str(q.get("image_timestamp_formatted") or q.get("timestamp_formatted") or "")
            cap_en = str(q.get("image_caption_en", ""))
            cap_zh = str(q.get("image_caption_zh", ""))
            reg = register_frame(
                raw_img_path=q_img,
                title_en=f"{q_speaker_raw}: {q_en_raw[:80]}" if q_speaker_raw else q_en_raw[:80],
                title_zh=f"{q_speaker_raw}：{q_zh_raw[:40]}" if q_speaker_raw else q_zh_raw[:40],
                caption_en=cap_en,
                caption_zh=cap_zh,
                ts_sec=img_ts,
                ts_fmt=img_ts_fmt,
                width_hint=int(q.get("image_width") or 0),
                height_hint=int(q.get("image_height") or 0),
            )
            if reg is not None:
                lb_idx, src, w, h = reg
                q_img_html = render_highlight_figure(
                    lb_idx=lb_idx,
                    src=src,
                    w=w,
                    h=h,
                    alt_text=f"Quote frame by {q_speaker_raw}" if q_speaker_raw else "Quote frame",
                    ts_fmt=img_ts_fmt,
                    caption_en=cap_en,
                    caption_zh=cap_zh,
                    is_hero=False,
                )
        quotes_html += f"""
        <blockquote class="card quote-card searchable-item">
          <div class="quote-top">
            <strong>{q_speaker}</strong>
            <button type="button" class="ts-badge" onclick="seekAudio({q_ts})">▶ {q_ts_fmt}</button>
          </div>
          {q_img_html}
          <div class="bilingual-pair">
            <div class="col-en" lang="en">
              <p class="quote-text">“{q_en}”</p>
              <footer class="quote-ctx">{q_ctx_en}</footer>
            </div>
            <div class="col-zh" lang="zh-Hant">
              <p class="quote-text">「{q_zh}」</p>
              <footer class="quote-ctx">{q_ctx_zh}</footer>
            </div>
          </div>
        </blockquote>
        """

    # Glossary HTML
    glossary_html = ""
    for g in glossary:
        term_en = esc(g.get("term_en", ""))
        term_zh = esc(g.get("term_zh", ""))
        def_en = esc(g.get("definition_en", ""))
        def_zh = esc(g.get("definition_zh", ""))
        glossary_html += f"""
        <div class="card glossary-card searchable-item">
          <div class="bilingual-pair">
            <div class="col-en" lang="en">
              <h4>{term_en}</h4>
              <p>{def_en}</p>
            </div>
            <div class="col-zh" lang="zh-Hant">
              <h4>{term_zh}</h4>
              <p>{def_zh}</p>
            </div>
          </div>
        </div>
        """

    # Full Transcript HTML
    transcript_html = ""
    for idx, seg in enumerate(transcript_blocks, 1):
        start_s = float(seg.get("start", 0.0))
        end_s = float(seg.get("end", start_s + 30.0))
        start_fmt = esc(seg.get("start_formatted", "00:00"))
        end_fmt = esc(seg.get("end_formatted", ""))
        speaker = esc(seg.get("speaker", ""))
        topic_en = esc(seg.get("topic_en", ""))
        topic_zh = esc(seg.get("topic_zh", ""))
        text_en = esc(seg.get("text_en", ""))
        text_zh = esc(seg.get("text_zh", ""))

        speaker_badge = f'<span class="speaker-tag">{speaker}</span>' if speaker else ""
        topic_badge = (
            f'<span class="topic-tag"><span class="lang-en-inline">{topic_en}</span><span class="lang-zh-inline">{topic_zh}</span></span>'
            if (topic_en or topic_zh)
            else ""
        )

        transcript_html += f"""
        <div class="transcript-row searchable-item" id="seg-{idx}" data-start="{start_s}" data-end="{end_s}">
          <div class="transcript-meta">
            <button type="button" class="ts-badge" onclick="seekAudio({start_s})" title="Play from {start_fmt}">
              ▶ {start_fmt}{f' – {end_fmt}' if end_fmt else ''}
            </button>
            {speaker_badge}
            {topic_badge}
          </div>
          <div class="bilingual-pair">
            <div class="col-en" lang="en">
              <p>{text_en}</p>
            </div>
            <div class="col-zh" lang="zh-Hant">
              <p>{text_zh}</p>
            </div>
          </div>
        </div>
        """

    audio_player_section = ""
    if audio_rel_path:
        audio_player_section = f"""
        <div class="audio-bar">
          <div class="audio-bar-inner">
            <div class="audio-label">
              <span class="pulse-dot"></span>
              <span class="lang-en-inline">Episode Audio Player</span>
              <span class="lang-zh-inline">音訊播放器 (點擊時間軸即可跳轉)</span>
            </div>
            <audio id="media-player" controls preload="metadata" src="{esc(audio_rel_path)}"></audio>
            <div class="speed-controls" role="group" aria-label="Playback Speed">
              <button type="button" class="speed-btn active" onclick="setSpeed(1.0, this)">1x</button>
              <button type="button" class="speed-btn" onclick="setSpeed(1.25, this)">1.25x</button>
              <button type="button" class="speed-btn" onclick="setSpeed(1.5, this)">1.5x</button>
              <button type="button" class="speed-btn" onclick="setSpeed(2.0, this)">2x</button>
            </div>
          </div>
        </div>
        """

    source_link_html = ""
    if source_url:
        source_link_html = f'<a href="{esc(source_url)}" target="_blank" rel="noopener" class="meta-chip">🔗 Source Link</a>'

    lightbox_html = ""
    lightbox_script_html = ""
    if lightbox_items:
        lb_json = json.dumps(lightbox_items, ensure_ascii=False).replace("</", "<\\/")
        lightbox_html = """
  <dialog id="frame-lightbox" class="frame-lightbox" closedby="any" aria-labelledby="lightbox-title">
    <div class="lightbox-surface">
      <div class="lightbox-header">
        <div class="lightbox-title-group">
          <span id="lightbox-counter" class="lightbox-counter">1 / 1</span>
          <h3 id="lightbox-title" class="lightbox-title"></h3>
        </div>
        <div class="lightbox-actions">
          <button type="button" id="lightbox-jump-btn" class="ts-badge" hidden>▶ 00:00</button>
          <button type="button" id="lightbox-close-btn" class="lightbox-close" aria-label="Close frame viewer">✕</button>
        </div>
      </div>
      <div class="lightbox-stage">
        <button type="button" id="lightbox-prev-btn" class="lightbox-nav prev" aria-label="Previous frame">‹</button>
        <img id="lightbox-img" src="" alt="">
        <button type="button" id="lightbox-next-btn" class="lightbox-nav next" aria-label="Next frame">›</button>
      </div>
      <div id="lightbox-caption" class="lightbox-caption"></div>
    </div>
  </dialog>
        """
        lightbox_script_html = f"""
    // Accessible video frame lightbox dialog
    const LIGHTBOX_ITEMS = {lb_json};
    const lightbox = document.getElementById('frame-lightbox');
    if (lightbox && LIGHTBOX_ITEMS.length > 0) {{
      const lbImg = document.getElementById('lightbox-img');
      const lbTitle = document.getElementById('lightbox-title');
      const lbCaption = document.getElementById('lightbox-caption');
      const lbCounter = document.getElementById('lightbox-counter');
      const lbJumpBtn = document.getElementById('lightbox-jump-btn');
      const lbCloseBtn = document.getElementById('lightbox-close-btn');
      const lbPrevBtn = document.getElementById('lightbox-prev-btn');
      const lbNextBtn = document.getElementById('lightbox-next-btn');
      let lbIndex = 0;

      function renderLightbox(index) {{
        lbIndex = (index + LIGHTBOX_ITEMS.length) % LIGHTBOX_ITEMS.length;
        const item = LIGHTBOX_ITEMS[lbIndex];
        lbImg.src = item.src;
        lbImg.alt = item.title_en || item.title_zh || 'Video highlight frame';
        lbCounter.textContent = `${{lbIndex + 1}} / ${{LIGHTBOX_ITEMS.length}}`;
        lbTitle.innerHTML = '';
        if (item.title_en) {{
          const s = document.createElement('span');
          s.className = 'lang-en-inline';
          s.lang = 'en';
          s.textContent = item.title_en;
          lbTitle.appendChild(s);
        }}
        if (item.title_zh) {{
          const s = document.createElement('span');
          s.className = 'lang-zh-inline';
          s.lang = 'zh-Hant';
          s.textContent = item.title_zh;
          lbTitle.appendChild(s);
        }}
        lbCaption.innerHTML = '';
        if (item.caption_en) {{
          const p = document.createElement('p');
          p.className = 'lang-en-inline';
          p.lang = 'en';
          p.textContent = item.caption_en;
          lbCaption.appendChild(p);
        }}
        if (item.caption_zh) {{
          const p = document.createElement('p');
          p.className = 'lang-zh-inline';
          p.lang = 'zh-Hant';
          p.textContent = item.caption_zh;
          lbCaption.appendChild(p);
        }}
        lbCaption.hidden = !(item.caption_en || item.caption_zh);

        if (item.ts !== null && item.ts !== undefined && item.ts_fmt) {{
          lbJumpBtn.hidden = false;
          lbJumpBtn.textContent = `▶ Jump to ${{item.ts_fmt}}`;
          lbJumpBtn.onclick = () => {{
            lightbox.close();
            seekAudio(Number(item.ts));
          }};
        }} else {{
          lbJumpBtn.hidden = true;
          lbJumpBtn.onclick = null;
        }}
        const hasMulti = LIGHTBOX_ITEMS.length > 1;
        lbPrevBtn.hidden = !hasMulti;
        lbNextBtn.hidden = !hasMulti;
      }}

      document.querySelectorAll('.frame-trigger[data-lightbox-index]').forEach(btn => {{
        btn.addEventListener('click', () => {{
          const idx = parseInt(btn.dataset.lightboxIndex || '0', 10);
          renderLightbox(idx);
          lightbox.showModal();
        }});
      }});

      lbCloseBtn.addEventListener('click', () => lightbox.close());
      lbPrevBtn.addEventListener('click', () => renderLightbox(lbIndex - 1));
      lbNextBtn.addEventListener('click', () => renderLightbox(lbIndex + 1));

      document.addEventListener('keydown', (event) => {{
        if (!lightbox.open) return;
        if (event.key === 'ArrowLeft') {{
          event.preventDefault();
          renderLightbox(lbIndex - 1);
        }} else if (event.key === 'ArrowRight') {{
          event.preventDefault();
          renderLightbox(lbIndex + 1);
        }}
      }});

      // Fallback for browsers without closedby support (light-dismiss-a-dialog)
      if (!('closedBy' in HTMLDialogElement.prototype)) {{
        lightbox.addEventListener('click', (event) => {{
          if (event.target !== lightbox) return;
          const rect = lightbox.getBoundingClientRect();
          const isDialogContent = (
            rect.top <= event.clientY &&
            event.clientY <= rect.top + rect.height &&
            rect.left <= event.clientX &&
            event.clientX <= rect.left + rect.width
          );
          if (isDialogContent) return;
          lightbox.close();
        }});
      }}
    }}
        """

    return f"""<!DOCTYPE html>
<html lang="en" data-lang-mode="bilingual-side" data-theme="auto">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <!-- MANDATORY: Declare support for both light and dark themes -->
  <meta name="color-scheme" content="light dark">
  <title>{title_en} | {title_zh}</title>
  <style>
    /* Modern CSS Architecture following modern-web-guidance */
    :root {{
      color-scheme: light dark;
      --bg-canvas: light-dark(#f8fafc, #0b0f19);
      --bg-surface: light-dark(#ffffff, #111827);
      --bg-elevated: light-dark(#f1f5f9, #1e293b);
      --bg-accent-subtle: light-dark(#eff6ff, #172554);
      --bg-zh-subtle: light-dark(#f0fdf4, #052e16);
      --text-primary: light-dark(#0f172a, #f8fafc);
      --text-secondary: light-dark(#475569, #94a3b8);
      --text-muted: light-dark(#64748b, #64748b);
      --border-subtle: light-dark(#e2e8f0, #1e293b);
      --border-strong: light-dark(#cbd5e1, #334155);
      --accent-primary: light-dark(#2563eb, #60a5fa);
      --accent-secondary: light-dark(#059669, #34d399);
      --accent-warn: light-dark(#d97706, #fbbf24);
      --shadow-card: light-dark(
        0 1px 3px rgba(15, 23, 42, 0.06),
        0 2px 8px rgba(0, 0, 0, 0.35)
      );
      --radius-md: 12px;
      --radius-lg: 16px;
      --color-scrollbar-track: light-dark(#f1f5f9, #0f172a);
      --color-scrollbar-thumb: light-dark(#94a3b8, #475569);
      scrollbar-width: thin;
      scrollbar-color: var(--color-scrollbar-thumb) var(--color-scrollbar-track);
      accent-color: var(--accent-primary);
    }}

    html[data-theme="light"] {{ color-scheme: light; }}
    html[data-theme="dark"] {{ color-scheme: dark; }}

    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }}

    body {{
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Roboto, "PingFang TC", "Microsoft JhengHei", "Noto Sans TC", sans-serif;
      background-color: var(--bg-canvas);
      color: var(--text-primary);
      line-height: 1.68;
      -webkit-font-smoothing: antialiased;
      padding-bottom: 6rem;
    }}

    /* Scroll Progress Indicator (CSS Scroll-Driven Animation + Fallback) */
    #scroll-progress {{
      position: fixed;
      top: 0;
      left: 0;
      width: 100%;
      height: 4px;
      background: linear-gradient(90deg, var(--accent-primary), var(--accent-secondary));
      transform-origin: 0 50%;
      transform: scaleX(0);
      z-index: 1000;
    }}

    @media (prefers-reduced-motion: no-preference) {{
      @supports (animation-timeline: scroll()) {{
        @keyframes grow-progress {{
          from {{ transform: scaleX(0); }}
          to {{ transform: scaleX(1); }}
        }}
        #scroll-progress {{
          animation: grow-progress auto linear;
          animation-timeline: scroll();
        }}
      }}
    }}

    /* Top Control Bar */
    .sticky-nav {{
      position: sticky;
      top: 0;
      z-index: 900;
      background: color-mix(in srgb, var(--bg-surface) 88%, transparent);
      backdrop-filter: blur(12px);
      -webkit-backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border-subtle);
      padding: 0.75rem 1.5rem;
    }}

    .nav-inner {{
      max-width: 1280px;
      margin: 0 auto;
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
      align-items: center;
      justify-content: space-between;
    }}

    .nav-links {{
      display: flex;
      gap: 0.4rem;
      flex-wrap: wrap;
    }}

    .nav-links a {{
      text-decoration: none;
      color: var(--text-secondary);
      font-size: 0.85rem;
      font-weight: 600;
      padding: 0.4rem 0.75rem;
      border-radius: 999px;
      transition: background 0.15s, color 0.15s;
    }}

    .nav-links a:hover {{
      background: var(--bg-elevated);
      color: var(--text-primary);
    }}

    .controls-group {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.5rem;
      align-items: center;
    }}

    .search-box {{
      position: relative;
      display: flex;
      align-items: center;
    }}

    .search-input {{
      background: var(--bg-elevated);
      border: 1px solid var(--border-strong);
      color: var(--text-primary);
      padding: 0.42rem 0.85rem;
      border-radius: 999px;
      font-size: 0.85rem;
      min-width: 220px;
      outline: none;
    }}

    .search-input:focus-visible {{
      border-color: var(--accent-primary);
      box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent-primary) 30%, transparent);
    }}

    .seg-control {{
      display: inline-flex;
      background: var(--bg-elevated);
      padding: 0.2rem;
      border-radius: 999px;
      border: 1px solid var(--border-subtle);
    }}

    .seg-btn {{
      border: none;
      background: transparent;
      color: var(--text-secondary);
      font-size: 0.78rem;
      font-weight: 600;
      padding: 0.32rem 0.7rem;
      border-radius: 999px;
      cursor: pointer;
      min-height: 28px;
    }}

    .seg-btn.active {{
      background: var(--bg-surface);
      color: var(--text-primary);
      box-shadow: var(--shadow-card);
    }}

    /* Main Container */
    .container {{
      max-width: 1280px;
      margin: 0 auto;
      padding: 2rem 1.5rem;
    }}

    /* Hero Header */
    .hero {{
      background: var(--bg-surface);
      border: 1px solid var(--border-subtle);
      border-radius: var(--radius-lg);
      padding: 2.25rem;
      box-shadow: var(--shadow-card);
      margin-bottom: 2rem;
    }}

    .hero-eyebrow {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.6rem;
      align-items: center;
      margin-bottom: 1rem;
    }}

    .meta-chip {{
      display: inline-flex;
      align-items: center;
      gap: 0.35rem;
      font-size: 0.8rem;
      font-weight: 600;
      padding: 0.28rem 0.75rem;
      border-radius: 999px;
      background: var(--bg-elevated);
      color: var(--text-secondary);
      text-decoration: none;
    }}

    .hero h1 {{
      font-size: clamp(1.5rem, 2.6vw, 2.25rem);
      line-height: 1.25;
      margin-bottom: 0.5rem;
      letter-spacing: -0.02em;
    }}

    .hero .title-zh {{
      font-size: clamp(1.25rem, 2.1vw, 1.75rem);
      color: var(--accent-primary);
      font-weight: 700;
      margin-bottom: 1rem;
    }}

    .hero-sub {{
      color: var(--text-secondary);
      font-size: 0.98rem;
      margin-bottom: 1.25rem;
    }}

    .speakers-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
      margin-top: 1.25rem;
      padding-top: 1.25rem;
      border-top: 1px solid var(--border-subtle);
    }}

    .speaker-pill {{
      display: flex;
      align-items: center;
      gap: 0.6rem;
      background: var(--bg-elevated);
      padding: 0.5rem 0.9rem;
      border-radius: var(--radius-md);
      font-size: 0.85rem;
    }}

    .speaker-dot {{
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: var(--accent-primary);
      flex-shrink: 0;
    }}

    .speaker-pill strong {{
      display: block;
      color: var(--text-primary);
    }}

    /* TOC Chips */
    .toc-bar {{
      margin-top: 1.25rem;
      display: flex;
      flex-wrap: wrap;
      gap: 0.5rem;
    }}

    .toc-chip {{
      display: inline-flex;
      align-items: center;
      gap: 0.45rem;
      font-size: 0.8rem;
      padding: 0.35rem 0.75rem;
      border-radius: 8px;
      background: var(--bg-elevated);
      color: var(--text-primary);
      text-decoration: none;
      border: 1px solid var(--border-subtle);
      transition: border-color 0.15s, transform 0.15s;
    }}

    .toc-chip:hover {{
      border-color: var(--accent-primary);
      transform: translateY(-1px);
    }}

    .toc-time {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-weight: 700;
      color: var(--accent-primary);
    }}

    /* Section Headings */
    .section-block {{
      margin-bottom: 2.75rem;
    }}

    .section-header {{
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 0.5rem;
      margin-bottom: 1.25rem;
      padding-bottom: 0.6rem;
      border-bottom: 2px solid var(--border-subtle);
    }}

    .section-header h2 {{
      font-size: 1.4rem;
      display: flex;
      align-items: center;
      gap: 0.6rem;
    }}

    .section-header .sec-zh {{
      color: var(--accent-primary);
      font-weight: 700;
    }}

    /* Bilingual Layout Modes */
    .bilingual-pair {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 1.5rem;
      align-items: start;
    }}

    html[data-lang-mode="bilingual-stack"] .bilingual-pair {{
      grid-template-columns: 1fr;
      gap: 0.85rem;
    }}

    html[data-lang-mode="en-only"] .bilingual-pair {{
      grid-template-columns: 1fr;
    }}
    html[data-lang-mode="en-only"] .col-zh,
    html[data-lang-mode="en-only"] .lang-zh-inline {{
      display: none !important;
    }}

    html[data-lang-mode="zh-only"] .bilingual-pair {{
      grid-template-columns: 1fr;
    }}
    html[data-lang-mode="zh-only"] .col-en,
    html[data-lang-mode="zh-only"] .lang-en-inline {{
      display: none !important;
    }}

    @media (max-width: 860px) {{
      .bilingual-pair {{
        grid-template-columns: 1fr;
      }}
    }}

    .col-en {{
      padding-right: 0.5rem;
    }}

    .col-zh {{
      border-left: 3px solid var(--accent-secondary);
      padding-left: 1rem;
      font-size: 0.98rem;
    }}

    html[data-lang-mode="zh-only"] .col-zh {{
      border-left: none;
      padding-left: 0;
    }}

    .lang-zh-inline {{
      color: var(--text-secondary);
      margin-left: 0.35rem;
    }}

    /* TLDR Box */
    .tldr-box {{
      background: var(--bg-accent-subtle);
      border: 1px solid color-mix(in srgb, var(--accent-primary) 30%, transparent);
      border-radius: var(--radius-md);
      padding: 1.25rem 1.5rem;
      margin-bottom: 1.5rem;
    }}

    .tldr-label {{
      font-size: 0.75rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--accent-primary);
      margin-bottom: 0.5rem;
      display: block;
    }}

    /* Cards & Grids */
    .card {{
      background: var(--bg-surface);
      border: 1px solid var(--border-subtle);
      border-radius: var(--radius-md);
      padding: 1.5rem;
      box-shadow: var(--shadow-card);
      margin-bottom: 1rem;
    }}

    .takeaways-grid {{
      display: grid;
      grid-template-columns: 1fr;
      gap: 1rem;
    }}

    .card-header {{
      display: flex;
      align-items: center;
      gap: 0.65rem;
      margin-bottom: 0.85rem;
    }}

    .step-num {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.85rem;
      font-weight: 800;
      background: var(--accent-primary);
      color: #fff;
      padding: 0.15rem 0.55rem;
      border-radius: 6px;
    }}

    .badge {{
      font-size: 0.78rem;
      font-weight: 600;
      padding: 0.2rem 0.65rem;
      border-radius: 999px;
      background: var(--bg-elevated);
      color: var(--text-secondary);
    }}

    .ts-badge {{
      margin-left: auto;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.78rem;
      font-weight: 700;
      color: var(--accent-primary);
      background: var(--bg-accent-subtle);
      border: 1px solid color-mix(in srgb, var(--accent-primary) 28%, transparent);
      padding: 0.25rem 0.65rem;
      border-radius: 6px;
      cursor: pointer;
      transition: background 0.15s, transform 0.1s;
    }}

    .ts-badge:hover {{
      background: var(--accent-primary);
      color: #fff;
      transform: scale(1.03);
    }}

    .card h3 {{
      font-size: 1.12rem;
      margin-bottom: 0.5rem;
    }}

    /* Chapter Cards with content-visibility optimization */
    .chapter-card {{
      content-visibility: auto;
      contain-intrinsic-block-size: auto 220px;
    }}

    .chapter-card.has-frame {{
      contain-intrinsic-block-size: auto 480px;
    }}

    /* Highlight Video Frames */
    .highlight-figure {{
      margin: 0 0 1.15rem 0;
    }}

    .hero-cover-figure {{
      margin: 0 0 1.5rem 0;
    }}

    .frame-trigger {{
      position: relative;
      display: block;
      width: 100%;
      padding: 0;
      border: 1px solid var(--border-subtle);
      border-radius: var(--radius-md);
      background: light-dark(#0f172a, #020617);
      overflow: hidden;
      cursor: zoom-in;
      line-height: 0;
      transition: border-color 0.15s, box-shadow 0.15s;
    }}

    .frame-trigger:hover {{
      border-color: var(--accent-primary);
      box-shadow: 0 4px 16px rgba(0, 0, 0, 0.22);
    }}

    .frame-trigger:focus-visible {{
      outline: 2px solid var(--accent-primary);
      outline-offset: 2px;
    }}

    .frame-trigger img {{
      display: block;
      width: 100%;
      aspect-ratio: 16 / 9;
      max-height: 380px;
      object-fit: contain;
      background: light-dark(#0f172a, #020617);
    }}

    .frame-ts-badge {{
      position: absolute;
      left: 0.65rem;
      bottom: 0.65rem;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.74rem;
      font-weight: 700;
      line-height: 1.2;
      color: #f8fafc;
      background: rgba(15, 23, 42, 0.78);
      backdrop-filter: blur(4px);
      -webkit-backdrop-filter: blur(4px);
      padding: 0.24rem 0.55rem;
      border-radius: 6px;
      border: 1px solid rgba(255, 255, 255, 0.16);
    }}

    .frame-zoom-pill {{
      position: absolute;
      right: 0.65rem;
      bottom: 0.65rem;
      font-size: 0.74rem;
      font-weight: 600;
      line-height: 1.2;
      color: #f8fafc;
      background: rgba(15, 23, 42, 0.78);
      backdrop-filter: blur(4px);
      -webkit-backdrop-filter: blur(4px);
      padding: 0.24rem 0.6rem;
      border-radius: 999px;
      border: 1px solid rgba(255, 255, 255, 0.16);
      opacity: 0;
      transition: opacity 0.15s;
    }}

    .frame-trigger:hover .frame-zoom-pill,
    .frame-trigger:focus-visible .frame-zoom-pill {{
      opacity: 1;
    }}

    .frame-caption {{
      margin-top: 0.45rem;
      font-size: 0.84rem;
      line-height: 1.45;
      color: var(--text-secondary);
      padding: 0 0.15rem;
    }}

    /* Executive Summary Visual Highlights Grid */
    .visual-highlights-section {{
      margin-top: 1.5rem;
      padding-top: 1.25rem;
      border-top: 1px solid var(--border-subtle);
    }}

    .visual-highlights-heading {{
      font-size: 0.86rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--text-secondary);
      margin-bottom: 0.9rem;
    }}

    .visual-highlights-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 1rem;
    }}

    .visual-highlight-card {{
      background: var(--bg-elevated);
      border: 1px solid var(--border-subtle);
      border-radius: var(--radius-md);
      padding: 0.75rem;
    }}

    .visual-highlight-card .highlight-figure {{
      margin-bottom: 0.65rem;
    }}

    .visual-highlight-card .frame-trigger img {{
      max-height: 220px;
    }}

    .visual-highlight-meta {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 0.5rem;
      flex-wrap: wrap;
    }}

    .visual-highlight-title {{
      font-size: 0.9rem;
      line-height: 1.35;
      flex: 1;
      min-width: 140px;
    }}

    /* Modal Lightbox Dialog (prevent-page-scroll-under-modal-dialog) */
    dialog.frame-lightbox {{
      width: min(1160px, calc(100vw - 2rem));
      max-height: calc(100vh - 2rem);
      margin: auto;
      padding: 0;
      border: 1px solid var(--border-strong);
      border-radius: var(--radius-lg);
      background: var(--bg-surface);
      color: var(--text-primary);
      box-shadow: 0 24px 64px rgba(0, 0, 0, 0.5);
    }}

    dialog.frame-lightbox:modal {{
      overscroll-behavior: contain;
    }}

    dialog.frame-lightbox::backdrop {{
      overflow: hidden;
      overscroll-behavior: contain;
      background: rgba(2, 6, 23, 0.82);
      backdrop-filter: blur(4px);
      -webkit-backdrop-filter: blur(4px);
    }}

    .lightbox-surface {{
      display: flex;
      flex-direction: column;
      max-height: calc(100vh - 2rem);
    }}

    .lightbox-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
      padding: 0.9rem 1.25rem;
      border-bottom: 1px solid var(--border-subtle);
      flex-wrap: wrap;
    }}

    .lightbox-title-group {{
      display: flex;
      align-items: center;
      gap: 0.65rem;
      flex: 1;
      min-width: 180px;
    }}

    .lightbox-counter {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.78rem;
      font-weight: 700;
      padding: 0.2rem 0.55rem;
      border-radius: 999px;
      background: var(--bg-elevated);
      color: var(--text-secondary);
      white-space: nowrap;
    }}

    .lightbox-title {{
      font-size: 1rem;
      line-height: 1.3;
    }}

    .lightbox-actions {{
      display: flex;
      align-items: center;
      gap: 0.6rem;
    }}

    .lightbox-close {{
      width: 34px;
      height: 34px;
      border-radius: 50%;
      border: 1px solid var(--border-strong);
      background: var(--bg-elevated);
      color: var(--text-primary);
      font-size: 1rem;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }}

    .lightbox-close:hover {{
      background: var(--accent-primary);
      border-color: var(--accent-primary);
      color: #fff;
    }}

    .lightbox-stage {{
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
      background: #020617;
      padding: 0.75rem;
      min-height: 220px;
      flex: 1;
      overflow: hidden;
    }}

    .lightbox-stage img {{
      max-width: 100%;
      max-height: calc(100vh - 13rem);
      width: auto;
      height: auto;
      object-fit: contain;
      border-radius: 6px;
    }}

    .lightbox-nav {{
      position: absolute;
      top: 50%;
      transform: translateY(-50%);
      width: 42px;
      height: 42px;
      border-radius: 50%;
      border: 1px solid rgba(255, 255, 255, 0.28);
      background: rgba(15, 23, 42, 0.78);
      color: #f8fafc;
      font-size: 1.5rem;
      line-height: 1;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      transition: background 0.15s;
    }}

    .lightbox-nav:hover {{
      background: var(--accent-primary);
    }}

    .lightbox-nav.prev {{ left: 0.85rem; }}
    .lightbox-nav.next {{ right: 0.85rem; }}

    .lightbox-caption {{
      padding: 0.85rem 1.25rem;
      border-top: 1px solid var(--border-subtle);
      font-size: 0.9rem;
      color: var(--text-secondary);
      display: flex;
      flex-direction: column;
      gap: 0.25rem;
    }}

    .chapter-header {{
      margin-bottom: 0.85rem;
    }}

    .chapter-meta {{
      display: flex;
      align-items: center;
      gap: 0.65rem;
    }}

    .chapter-index {{
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.8rem;
      font-weight: 800;
      color: var(--accent-secondary);
      background: var(--bg-zh-subtle);
      padding: 0.2rem 0.6rem;
      border-radius: 6px;
    }}

    .chapter-summary {{
      margin-bottom: 0.75rem;
      color: var(--text-primary);
    }}

    .chapter-bullets {{
      padding-left: 1.25rem;
      color: var(--text-secondary);
      font-size: 0.93rem;
    }}

    .chapter-bullets li {{
      margin-bottom: 0.35rem;
    }}

    /* Quotes & Glossary */
    .two-col-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
      gap: 1rem;
    }}

    .quote-top {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 0.75rem;
    }}

    .quote-text {{
      font-size: 1.02rem;
      font-style: italic;
      margin-bottom: 0.5rem;
    }}

    .quote-ctx {{
      font-size: 0.84rem;
      color: var(--text-secondary);
    }}

    .glossary-card h4 {{
      font-size: 1rem;
      color: var(--accent-primary);
      margin-bottom: 0.35rem;
    }}

    /* Full Transcript Rows with content-visibility optimization */
    .transcript-container {{
      background: var(--bg-surface);
      border: 1px solid var(--border-subtle);
      border-radius: var(--radius-lg);
      overflow: hidden;
      box-shadow: var(--shadow-card);
    }}

    .transcript-row {{
      padding: 1.25rem 1.5rem;
      border-bottom: 1px solid var(--border-subtle);
      content-visibility: auto;
      contain-intrinsic-block-size: auto 110px;
      transition: background 0.2s;
    }}

    .transcript-row:last-child {{
      border-bottom: none;
    }}

    .transcript-row.playing {{
      background: var(--bg-accent-subtle);
      border-left: 4px solid var(--accent-primary);
    }}

    .transcript-meta {{
      display: flex;
      align-items: center;
      gap: 0.6rem;
      margin-bottom: 0.65rem;
      flex-wrap: wrap;
    }}

    .transcript-meta .ts-badge {{
      margin-left: 0;
    }}

    .speaker-tag {{
      font-size: 0.78rem;
      font-weight: 700;
      padding: 0.18rem 0.6rem;
      border-radius: 6px;
      background: var(--bg-elevated);
      color: var(--text-primary);
    }}

    .topic-tag {{
      font-size: 0.76rem;
      color: var(--text-secondary);
      background: var(--bg-canvas);
      padding: 0.15rem 0.55rem;
      border-radius: 999px;
      border: 1px solid var(--border-subtle);
    }}

    /* Bottom Sticky Audio Bar */
    .audio-bar {{
      position: fixed;
      bottom: 0;
      left: 0;
      right: 0;
      z-index: 950;
      background: color-mix(in srgb, var(--bg-surface) 94%, transparent);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      border-top: 1px solid var(--border-strong);
      padding: 0.65rem 1.5rem;
      box-shadow: 0 -4px 20px rgba(0, 0, 0, 0.12);
    }}

    .audio-bar-inner {{
      max-width: 1280px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      gap: 1rem;
      flex-wrap: wrap;
    }}

    .audio-label {{
      display: flex;
      align-items: center;
      gap: 0.5rem;
      font-size: 0.84rem;
      font-weight: 600;
    }}

    .pulse-dot {{
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--accent-secondary);
    }}

    #media-player {{
      flex: 1;
      min-width: 240px;
      height: 36px;
    }}

    .speed-controls {{
      display: flex;
      gap: 0.25rem;
    }}

    .speed-btn {{
      border: 1px solid var(--border-strong);
      background: var(--bg-elevated);
      color: var(--text-secondary);
      font-size: 0.75rem;
      font-weight: 700;
      padding: 0.28rem 0.55rem;
      border-radius: 6px;
      cursor: pointer;
    }}

    .speed-btn.active {{
      background: var(--accent-primary);
      color: #fff;
      border-color: var(--accent-primary);
    }}

    .hidden-by-search {{
      display: none !important;
    }}
  </style>
</head>
<body>
  <div id="scroll-progress" aria-hidden="true"></div>

  <header class="sticky-nav">
    <div class="nav-inner">
      <nav class="nav-links" aria-label="Section Navigation">
        <a href="#summary">Summary · 執行摘要</a>
        <a href="#takeaways">Takeaways · 核心重點</a>
        <a href="#chapters">Chapters · 章節解析</a>
        <a href="#quotes">Quotes · 金句</a>
        <a href="#glossary">Glossary · 術語表</a>
        <a href="#transcript">Transcript · 雙語逐字稿</a>
      </nav>

      <div class="controls-group">
        <div class="search-box">
          <input
            type="search"
            id="search-input"
            class="search-input"
            placeholder="Search EN / 搜尋繁體中文..."
            aria-label="Search summary and transcript"
          >
        </div>

        <div class="seg-control" role="group" aria-label="Language Mode">
          <button type="button" class="seg-btn active" onclick="setLangMode('bilingual-side', this)">並排雙語</button>
          <button type="button" class="seg-btn" onclick="setLangMode('bilingual-stack', this)">上下雙語</button>
          <button type="button" class="seg-btn" onclick="setLangMode('en-only', this)">EN Only</button>
          <button type="button" class="seg-btn" onclick="setLangMode('zh-only', this)">僅繁中</button>
        </div>

        <div class="seg-control" role="group" aria-label="Theme Mode">
          <button type="button" class="seg-btn active" onclick="setTheme('auto', this)">Auto</button>
          <button type="button" class="seg-btn" onclick="setTheme('light', this)">☀️</button>
          <button type="button" class="seg-btn" onclick="setTheme('dark', this)">🌙</button>
        </div>
      </div>
    </div>
  </header>

  <main class="container">
    <!-- Hero Overview -->
    <section class="hero">
      <div class="hero-eyebrow">
        <span class="meta-chip">🎙️ {show_en} / {show_zh}</span>
        <span class="meta-chip">⏱️ {duration_fmt}</span>
        <span class="meta-chip">🌐 English + 繁體中文</span>
        {source_link_html}
      </div>
      {hero_cover_html}
      <h1 lang="en">{title_en}</h1>
      <div class="title-zh" lang="zh-Hant">{title_zh}</div>
      <p class="hero-sub">
        <span class="lang-en-inline">{subtitle_en}</span>
        <span class="lang-zh-inline">{subtitle_zh}</span>
      </p>

      <div class="speakers-row">
        {speakers_html}
      </div>

      <div class="toc-bar" aria-label="Quick Chapter Jump">
        {toc_links_html}
      </div>
    </section>

    <!-- 1. Executive Summary -->
    <section id="summary" class="section-block">
      <div class="section-header">
        <h2>
          <span>1. Executive Summary</span>
          <span class="sec-zh">執行摘要與核心總結</span>
        </h2>
      </div>
      <div class="card">
        <div class="tldr-box searchable-item">
          <span class="tldr-label">TL;DR · 一句話核心摘要</span>
          <div class="bilingual-pair">
            <div class="col-en" lang="en"><strong>{tldr_en}</strong></div>
            <div class="col-zh" lang="zh-Hant"><strong>{tldr_zh}</strong></div>
          </div>
        </div>
        {exec_pairs_html}
        {summary_highlights_html}
      </div>
    </section>

    <!-- 2. Key Takeaways -->
    <section id="takeaways" class="section-block">
      <div class="section-header">
        <h2>
          <span>2. Key Takeaways & Strategic Insights</span>
          <span class="sec-zh">核心觀點與深度洞察</span>
        </h2>
      </div>
      <div class="takeaways-grid">
        {takeaways_html}
      </div>
    </section>

    <!-- 3. Thematic Chapter Breakdown -->
    <section id="chapters" class="section-block">
      <div class="section-header">
        <h2>
          <span>3. Chronological Chapter Breakdown</span>
          <span class="sec-zh">時間軸章節深度解析</span>
        </h2>
      </div>
      {chapters_html}
    </section>

    <!-- 4. Notable Quotes -->
    <section id="quotes" class="section-block">
      <div class="section-header">
        <h2>
          <span>4. Notable Quotes</span>
          <span class="sec-zh">關鍵原話與精選金句</span>
        </h2>
      </div>
      <div class="two-col-grid">
        {quotes_html}
      </div>
    </section>

    <!-- 5. Technical Glossary -->
    <section id="glossary" class="section-block">
      <div class="section-header">
        <h2>
          <span>5. Key Concepts & Technical Glossary</span>
          <span class="sec-zh">關鍵技術與產業術語對照</span>
        </h2>
      </div>
      <div class="two-col-grid">
        {glossary_html}
      </div>
    </section>

    <!-- 6. Full Timestamped Bilingual Transcript -->
    <section id="transcript" class="section-block">
      <div class="section-header">
        <h2>
          <span>6. Full Timestamped Bilingual Transcript</span>
          <span class="sec-zh">完整時間軸中英雙語逐字稿</span>
        </h2>
      </div>
      <div class="transcript-container">
        {transcript_html}
      </div>
    </section>
  </main>

  {audio_player_section}

  {lightbox_html}

  <script>
    // Language display mode switcher
    function setLangMode(mode, btn) {{
      document.documentElement.setAttribute('data-lang-mode', mode);
      if (btn && btn.parentElement) {{
        btn.parentElement.querySelectorAll('.seg-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
      }}
    }}

    // Theme mode switcher
    function setTheme(theme, btn) {{
      document.documentElement.setAttribute('data-theme', theme);
      if (btn && btn.parentElement) {{
        btn.parentElement.querySelectorAll('.seg-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
      }}
    }}

    // Audio player seek & speed controls
    const player = document.getElementById('media-player');
    function seekAudio(seconds) {{
      if (!player) return;
      player.currentTime = seconds;
      player.play().catch(() => {{}});
    }}

    function setSpeed(rate, btn) {{
      if (!player) return;
      player.playbackRate = rate;
      if (btn && btn.parentElement) {{
        btn.parentElement.querySelectorAll('.speed-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
      }}
    }}

    // Sync active transcript row with audio playback
    if (player) {{
      const rows = Array.from(document.querySelectorAll('.transcript-row'));
      player.addEventListener('timeupdate', () => {{
        const t = player.currentTime;
        for (const row of rows) {{
          const s = parseFloat(row.dataset.start || '0');
          const e = parseFloat(row.dataset.end || '0');
          if (t >= s && t < e) {{
            row.classList.add('playing');
          }} else {{
            row.classList.remove('playing');
          }}
        }}
      }});
    }}

    // Live Search Filter across English & Traditional Chinese
    const searchInput = document.getElementById('search-input');
    if (searchInput) {{
      const items = Array.from(document.querySelectorAll('.searchable-item'));
      searchInput.addEventListener('input', () => {{
        const q = searchInput.value.trim().toLowerCase();
        for (const el of items) {{
          if (!q || el.textContent.toLowerCase().includes(q)) {{
            el.classList.remove('hidden-by-search');
          }} else {{
            el.classList.add('hidden-by-search');
          }}
        }}
      }});
    }}

    // Scroll-driven animation fallback for browsers without animation-timeline: scroll()
    if (!CSS.supports('animation-timeline', 'scroll()')) {{
      const progress = document.getElementById('scroll-progress');
      window.addEventListener('scroll', () => {{
        const scrollable = document.documentElement.scrollHeight - window.innerHeight;
        const scrolled = window.scrollY;
        const pct = scrollable > 0 ? (scrolled / scrollable) : 0;
        if (progress) progress.style.transform = `scaleX(${{pct}})`;
      }}, {{ passive: true }});
    }}
{lightbox_script_html}
  </script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render a bilingual (English + Traditional Chinese) HTML page from structured JSON."
    )
    parser.add_argument("input_json", help="Path to bilingual data JSON (normally in ./tmp/)")
    parser.add_argument(
        "--output",
        default="",
        help="Path to output HTML file (default: ./output/<slug>.html)",
    )
    parser.add_argument(
        "--image-mode",
        choices=["embed", "linked"],
        default="embed",
        help="How to include highlight video frames: 'embed' as base64 data URIs (default) or 'linked' in ./output/<slug>_frames/",
    )
    parser.add_argument(
        "--capture-frames",
        action="store_true",
        help="Run capture_video_frames.py on input_json before rendering the HTML",
    )
    parser.add_argument(
        "--source",
        default="",
        help="Optional local video path or YouTube URL passed through when --capture-frames is set",
    )
    args = parser.parse_args()

    in_path = Path(args.input_json).resolve()
    slug = derive_slug(in_path)

    if args.capture_frames:
        from capture_video_frames import capture_frames_for_json

        capture_frames_for_json(
            input_json=in_path,
            source=args.source,
            slug=slug,
        )

    data = json.loads(in_path.read_text(encoding="utf-8"))

    if args.output:
        out_path = Path(args.output).resolve()
    else:
        out_dir = in_path.parent.parent / "output"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{slug}.html"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_content = build_html(
        data,
        out_path,
        json_path=in_path,
        image_mode=args.image_mode,
        slug=slug,
    )
    out_path.write_text(html_content, encoding="utf-8")
    print(f"[render_bilingual_html] Generated {out_path} ({len(html_content):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
