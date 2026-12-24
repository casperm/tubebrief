#!/usr/bin/env python3
"""
capture_video_frames.py
Cross-platform (Windows, Linux, macOS) video frame extractor that captures frames
related to summary highlights (executive summary highlights, key takeaways,
chapters, and quotes) from local video files or YouTube URLs.
All temporary files, cached videos, and extracted frames are stored inside ./tmp/.
"""

import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from transcribe_media import (  # noqa: E402
    build_isolated_env,
    ensure_workspace_dirs,
    find_binary,
    format_timestamp,
    is_youtube_url,
    slugify,
)

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".flv", ".ts", ".ogv"}
YT_STREAM_FORMAT = (
    "bestvideo[height<=720][ext=mp4]/"
    "best[height<=720][ext=mp4]/"
    "bestvideo[height<=720]/"
    "best[height<=720]/"
    "bestvideo/best"
)


def derive_slug(input_json: Path, explicit_slug: str = "") -> str:
    if explicit_slug.strip():
        return slugify(explicit_slug.strip())
    stem = input_json.stem
    for suffix in ("_bilingual_data", "_bilingual"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    return slugify(stem)


def infer_workdir(input_json: Path, explicit_workdir: str = "") -> Path:
    if explicit_workdir.strip():
        return Path(explicit_workdir).resolve()
    resolved = input_json.resolve()
    if resolved.parent.name == "tmp":
        return resolved.parent.parent
    return Path.cwd().resolve()


def get_image_dimensions(path: Path) -> Tuple[int, int]:
    """
    Pure-Python image dimension reader supporting JPEG (SOF markers),
    PNG (IHDR), and WebP (VP8 / VP8L / VP8X). Returns (0, 0) on failure.
    """
    try:
        with path.open("rb") as f:
            header = f.read(32)
            if len(header) < 12:
                return 0, 0

            # PNG: 8-byte signature + IHDR chunk
            if header[:8] == b"\x89PNG\r\n\x1a\n" and header[12:16] == b"IHDR":
                w, h = struct.unpack(">II", header[16:24])
                return int(w), int(h)

            # WebP: RIFF....WEBP
            if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
                chunk_type = header[12:16]
                if chunk_type == b"VP8X" and len(header) >= 30:
                    w = int.from_bytes(header[24:27], "little") + 1
                    h = int.from_bytes(header[27:30], "little") + 1
                    return w, h
                if chunk_type == b"VP8L" and len(header) >= 25:
                    b0, b1, b2, b3 = header[21], header[22], header[23], header[24]
                    w = 1 + (((b1 & 0x3F) << 8) | b0)
                    h = 1 + (((b3 & 0x0F) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6))
                    return w, h
                if chunk_type == b"VP8 " and len(header) >= 30:
                    if header[23:26] == b"\x9d\x01\x2a":
                        w = struct.unpack("<H", header[26:28])[0] & 0x3FFF
                        h = struct.unpack("<H", header[28:30])[0] & 0x3FFF
                        return int(w), int(h)
                return 0, 0

            # JPEG: 0xFFD8 followed by markers until SOF0..SOF15 (excluding DHT/JPG/DAC)
            if header[:2] == b"\xff\xd8":
                f.seek(2)
                sof_markers = {
                    0xC0,
                    0xC1,
                    0xC2,
                    0xC3,
                    0xC5,
                    0xC6,
                    0xC7,
                    0xC9,
                    0xCA,
                    0xCB,
                    0xCD,
                    0xCE,
                    0xCF,
                }
                while True:
                    b = f.read(1)
                    if not b:
                        break
                    if b != b"\xff":
                        continue
                    while b == b"\xff":
                        b = f.read(1)
                        if not b:
                            return 0, 0
                    marker = b[0]
                    if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7) or marker == 0x01:
                        continue
                    len_bytes = f.read(2)
                    if len(len_bytes) < 2:
                        break
                    seg_len = struct.unpack(">H", len_bytes)[0]
                    if seg_len < 2:
                        break
                    if marker in sof_markers:
                        sof_data = f.read(5)
                        if len(sof_data) < 5:
                            break
                        h, w = struct.unpack(">HH", sof_data[1:5])
                        return int(w), int(h)
                    f.seek(seg_len - 2, 1)
    except Exception:
        return 0, 0
    return 0, 0


def probe_video_info(video_path: Path, tmp_dir: Path) -> Dict[str, Any]:
    """
    Use ffprobe to inspect whether a local media file contains a real video stream
    (ignoring embedded album art / attached_pic streams).
    """
    result: Dict[str, Any] = {"has_video": False, "duration": 0.0, "width": 0, "height": 0}
    ffprobe_bin = find_binary(["ffprobe"])
    if not ffprobe_bin:
        return result

    cmd = [
        ffprobe_bin,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=build_isolated_env(tmp_dir),
            check=True,
        )
        info = json.loads(res.stdout)
        fmt = info.get("format", {}) or {}
        try:
            result["duration"] = float(fmt.get("duration") or 0.0)
        except (TypeError, ValueError):
            result["duration"] = 0.0

        for stream in info.get("streams", []) or []:
            if stream.get("codec_type") != "video":
                continue
            disp = stream.get("disposition", {}) or {}
            if int(disp.get("attached_pic", 0) or 0) == 1:
                continue
            result["has_video"] = True
            result["width"] = int(stream.get("width") or 0)
            result["height"] = int(stream.get("height") or 0)
            if result["duration"] <= 0.0:
                try:
                    result["duration"] = float(stream.get("duration") or 0.0)
                except (TypeError, ValueError):
                    pass
            break
    except Exception:
        return result
    return result


def find_cached_youtube_video(tmp_dir: Path, video_id: str) -> Optional[Path]:
    if not video_id:
        return None
    for cand in sorted(tmp_dir.glob(f"{video_id}_video.*")):
        if cand.is_file() and cand.suffix.lower() in VIDEO_EXTENSIONS and cand.stat().st_size > 0:
            return cand
    return None


def resolve_youtube_stream_url(url: str, tmp_dir: Path) -> Optional[str]:
    yt_dlp = find_binary(["yt-dlp"])
    if not yt_dlp:
        return None
    cmd = [
        yt_dlp,
        "--no-warnings",
        "--no-playlist",
        "-f",
        YT_STREAM_FORMAT,
        "-g",
        url,
    ]
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=build_isolated_env(tmp_dir),
            check=True,
        )
        lines = [ln.strip() for ln in res.stdout.splitlines() if ln.strip().startswith("http")]
        return lines[0] if lines else None
    except Exception as exc:
        print(
            f"[capture_video_frames] Could not resolve direct YouTube stream URL ({exc}).",
            file=sys.stderr,
        )
        return None


def download_youtube_video(url: str, tmp_dir: Path, video_id: str) -> Optional[Path]:
    yt_dlp = find_binary(["yt-dlp"])
    if not yt_dlp:
        print("[capture_video_frames] yt-dlp not found; cannot download YouTube video.", file=sys.stderr)
        return None

    cached = find_cached_youtube_video(tmp_dir, video_id)
    if cached:
        return cached

    out_template = str(tmp_dir / f"{video_id}_video.%(ext)s")
    cmd = [
        yt_dlp,
        "--no-playlist",
        "--no-warnings",
        "--paths",
        f"temp:{tmp_dir}",
        "--paths",
        f"home:{tmp_dir}",
        "-f",
        YT_STREAM_FORMAT,
        "-o",
        out_template,
        url,
    ]
    print(f"[capture_video_frames] Downloading compact <=720p video to {tmp_dir}...", file=sys.stderr)
    try:
        subprocess.run(
            cmd,
            env=build_isolated_env(tmp_dir),
            check=True,
        )
    except Exception as exc:
        print(f"[capture_video_frames] Video download failed ({exc}).", file=sys.stderr)
        return None

    return find_cached_youtube_video(tmp_dir, video_id)


def update_metadata_video_path(meta_path: Optional[Path], video_path: Path, video_info: Dict[str, Any]) -> None:
    if not meta_path or not meta_path.is_file():
        return
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["video_path"] = str(video_path.resolve())
        meta["has_video"] = True
        if video_info.get("width"):
            meta["video_width"] = video_info["width"]
        if video_info.get("height"):
            meta["video_height"] = video_info["height"]
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:
        print(f"[capture_video_frames] Warning: failed to update metadata file {meta_path}: {exc}", file=sys.stderr)


def load_adjacent_metadata(input_json: Path, tmp_dir: Path, slug: str) -> Tuple[Dict[str, Any], Optional[Path]]:
    candidates = [
        input_json.parent / f"{slug}_metadata.json",
        tmp_dir / f"{slug}_metadata.json",
    ]
    for cand in candidates:
        if cand.is_file():
            try:
                return json.loads(cand.read_text(encoding="utf-8")), cand
            except Exception:
                continue
    return {}, None


def resolve_local_candidate(raw_path: str, input_json: Path, workdir: Path, output_dir: Path) -> Optional[Path]:
    if not raw_path or raw_path.startswith(("http://", "https://", "data:")):
        return None
    p = Path(raw_path)
    if p.is_absolute():
        return p if p.is_file() else None
    for base in (workdir, input_json.parent, output_dir):
        cand = (base / p).resolve()
        if cand.is_file():
            return cand
    return None


def resolve_media_source(
    explicit_source: str,
    data: Dict[str, Any],
    metadata: Dict[str, Any],
    input_json: Path,
    workdir: Path,
    output_dir: Path,
) -> Tuple[Optional[str], Optional[Path], str]:
    """
    Returns (youtube_url, local_path, video_id).
    Prefers an existing local video file; falls back to YouTube URL if available.
    """
    meta = data.get("meta", {}) or {}
    video_id = str(metadata.get("video_id") or "")

    # 1. Explicit CLI --source
    if explicit_source.strip():
        src = explicit_source.strip()
        if is_youtube_url(src):
            return src, None, video_id
        lp = resolve_local_candidate(src, input_json, workdir, output_dir)
        if lp:
            return None, lp, video_id
        p = Path(src)
        return None, p if p.exists() else None, video_id

    # 2. Local candidates in priority order
    local_candidates = [
        str(meta.get("video_path") or ""),
        str(metadata.get("video_path") or ""),
        str(metadata.get("source_path") or ""),
        str(meta.get("audio_rel_path") or ""),
    ]
    for raw in local_candidates:
        if not raw:
            continue
        lp = resolve_local_candidate(raw, input_json, workdir, output_dir)
        if lp and lp.suffix.lower() in VIDEO_EXTENSIONS:
            return None, lp, video_id

    # 3. YouTube URL fallback
    for url_cand in (str(metadata.get("source_url") or ""), str(meta.get("source_url") or "")):
        if url_cand and is_youtube_url(url_cand):
            return url_cand, None, video_id

    # 4. Return first existing non-video local file so caller logs a clear audio-only skip
    for raw in local_candidates:
        if not raw:
            continue
        lp = resolve_local_candidate(raw, input_json, workdir, output_dir)
        if lp:
            return None, lp, video_id

    return None, None, video_id


def extract_frame_ffmpeg(
    ffmpeg_bin: str,
    src: str,
    seek_t: float,
    win: float,
    max_width: int,
    quality: int,
    out_jpg: Path,
    tmp_dir: Path,
) -> bool:
    """
    Extract a single representative JPEG frame using ffmpeg's thumbnail filter
    (to skip black/fade/transition frames), with direct single-frame fallback.
    """
    env = build_isolated_env(tmp_dir)
    n_frames = max(2, min(8, int(win * 2)))
    vf_primary = f"fps=2,thumbnail=n={n_frames},scale='min({max_width},iw)':-2"
    primary_cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{seek_t:.2f}",
        "-i",
        src,
        "-t",
        f"{win:.2f}",
        "-vf",
        vf_primary,
        "-frames:v",
        "1",
        "-q:v",
        str(quality),
        str(out_jpg),
    ]
    try:
        res = subprocess.run(
            primary_cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        if res.returncode == 0 and out_jpg.is_file() and out_jpg.stat().st_size > 0:
            return True
    except Exception:
        pass

    # Fallback: single direct frame grab
    vf_fallback = f"scale='min({max_width},iw)':-2"
    fallback_cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{seek_t:.2f}",
        "-i",
        src,
        "-frames:v",
        "1",
        "-vf",
        vf_fallback,
        "-q:v",
        str(quality),
        str(out_jpg),
    ]
    try:
        res = subprocess.run(
            fallback_cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        return res.returncode == 0 and out_jpg.is_file() and out_jpg.stat().st_size > 0
    except Exception:
        return False


def collect_target_items(data: Dict[str, Any], sections: List[str]) -> List[Tuple[str, int, Dict[str, Any]]]:
    targets: List[Tuple[str, int, Dict[str, Any]]] = []
    for sec in sections:
        if sec == "summary":
            exec_sum = data.get("executive_summary", {}) or {}
            highlights = exec_sum.get("highlights", []) or []
            for idx, item in enumerate(highlights, 1):
                if isinstance(item, dict):
                    targets.append(("summary", idx, item))
        elif sec == "takeaways":
            for idx, item in enumerate(data.get("key_takeaways", []) or [], 1):
                if isinstance(item, dict):
                    targets.append(("takeaways", idx, item))
        elif sec == "chapters":
            for idx, item in enumerate(data.get("chapters", []) or [], 1):
                if isinstance(item, dict):
                    targets.append(("chapters", idx, item))
        elif sec == "quotes":
            for idx, item in enumerate(data.get("quotes", []) or [], 1):
                if isinstance(item, dict):
                    targets.append(("quotes", idx, item))
    return targets


def compute_capture_timestamp(
    section: str,
    item: Dict[str, Any],
    default_offset: float,
    default_window: float,
    duration: float,
) -> Optional[Tuple[float, float]]:
    """
    Returns (seek_seconds, window_seconds) or None if the item has no usable timestamp.
    """
    if item.get("image_timestamp_seconds") is not None:
        try:
            ts = float(item["image_timestamp_seconds"])
            win = min(default_window, 1.5)
        except (TypeError, ValueError):
            return None
    else:
        raw_ts = item.get("start_seconds") if section == "chapters" else item.get("timestamp_seconds")
        if raw_ts is None:
            return None
        try:
            base_ts = float(raw_ts)
        except (TypeError, ValueError):
            return None
        if base_ts == 0.0 and duration > 10.0:
            ts = max(default_offset, 3.0)
        else:
            ts = base_ts + default_offset
        win = default_window

    ts = max(0.0, ts)
    if duration > 0.0:
        ts = min(ts, max(0.0, duration - 0.5))
    return ts, max(0.5, win)


def capture_frames_for_json(
    input_json: Path,
    source: str = "",
    workdir: Optional[Path] = None,
    slug: str = "",
    sections: Optional[List[str]] = None,
    max_width: int = 960,
    quality: int = 4,
    offset: float = 2.0,
    window: float = 4.0,
    download_video: bool = False,
    force: bool = False,
) -> Dict[str, Any]:
    input_json = input_json.resolve()
    if not input_json.is_file():
        raise FileNotFoundError(f"Input JSON not found: {input_json}")

    ws_dir = workdir.resolve() if workdir else infer_workdir(input_json)
    tmp_dir, out_dir = ensure_workspace_dirs(ws_dir)
    resolved_slug = derive_slug(input_json, slug)
    selected_sections = [s.strip().lower() for s in (sections or ["summary", "takeaways", "chapters"]) if s.strip()]

    data = json.loads(input_json.read_text(encoding="utf-8"))
    metadata, meta_path = load_adjacent_metadata(input_json, tmp_dir, resolved_slug)

    yt_url, local_path, video_id = resolve_media_source(
        explicit_source=source,
        data=data,
        metadata=metadata,
        input_json=input_json,
        workdir=ws_dir,
        output_dir=out_dir,
    )

    if not yt_url and not local_path:
        print(
            "[capture_video_frames] No video source or YouTube URL found; skipping frame capture.",
            file=sys.stderr,
        )
        return {"captured": 0, "skipped": 0, "failed": 0, "reason": "no_source"}

    ffmpeg_bin = find_binary(["ffmpeg"])
    if not ffmpeg_bin:
        raise RuntimeError(
            "ffmpeg is required to capture video frames but was not found. "
            "Install via: winget install Gyan.FFmpeg | apt install ffmpeg | brew install ffmpeg"
        )

    duration = float(metadata.get("duration_seconds") or 0.0)
    active_src: Optional[str] = None
    is_remote_stream = False
    cached_video_path: Optional[Path] = None

    if local_path is not None:
        vinfo = probe_video_info(local_path, tmp_dir)
        if not vinfo["has_video"]:
            print(
                f"[capture_video_frames] Source '{local_path.name}' is audio-only (no video stream); skipping.",
                file=sys.stderr,
            )
            return {"captured": 0, "skipped": 0, "failed": 0, "reason": "audio_only"}
        active_src = str(local_path)
        if vinfo["duration"] > 0:
            duration = vinfo["duration"]
        update_metadata_video_path(meta_path, local_path, vinfo)
    elif yt_url is not None:
        if not video_id:
            video_id = slugify(yt_url.split("/")[-1].split("=")[-1])
        cached = find_cached_youtube_video(tmp_dir, video_id)
        if cached:
            vinfo = probe_video_info(cached, tmp_dir)
            if vinfo["has_video"]:
                cached_video_path = cached
                active_src = str(cached)
                if vinfo["duration"] > 0:
                    duration = vinfo["duration"]
                print(f"[capture_video_frames] Reusing cached video: {cached}", file=sys.stderr)

        if not active_src:
            if download_video:
                dl_path = download_youtube_video(yt_url, tmp_dir, video_id)
                if not dl_path:
                    return {"captured": 0, "skipped": 0, "failed": 0, "reason": "download_failed"}
                vinfo = probe_video_info(dl_path, tmp_dir)
                if vinfo["duration"] > 0:
                    duration = vinfo["duration"]
                cached_video_path = dl_path
                active_src = str(dl_path)
                update_metadata_video_path(meta_path, dl_path, vinfo)
            else:
                stream_url = resolve_youtube_stream_url(yt_url, tmp_dir)
                if stream_url:
                    active_src = stream_url
                    is_remote_stream = True
                else:
                    dl_path = download_youtube_video(yt_url, tmp_dir, video_id)
                    if not dl_path:
                        return {"captured": 0, "skipped": 0, "failed": 0, "reason": "stream_and_download_failed"}
                    vinfo = probe_video_info(dl_path, tmp_dir)
                    if vinfo["duration"] > 0:
                        duration = vinfo["duration"]
                    cached_video_path = dl_path
                    active_src = str(dl_path)
                    update_metadata_video_path(meta_path, dl_path, vinfo)

    targets = collect_target_items(data, selected_sections)
    if not targets:
        print(
            f"[capture_video_frames] No target items with timestamps in sections: {selected_sections}.",
            file=sys.stderr,
        )
        return {"captured": 0, "skipped": 0, "failed": 0, "reason": "no_targets"}

    frames_dir = tmp_dir / f"{resolved_slug}_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    captured = 0
    skipped = 0
    failed = 0
    modified = False
    fallback_attempted = False

    for section, idx, item in targets:
        ts_info = compute_capture_timestamp(section, item, offset, window, duration)
        if ts_info is None:
            skipped += 1
            continue
        seek_t, win = ts_info
        filename = f"{section}_{idx:02d}_{int(seek_t):04d}s.jpg"
        out_jpg = frames_dir / filename
        rel_path = f"./tmp/{resolved_slug}_frames/{filename}"

        if out_jpg.is_file() and out_jpg.stat().st_size > 0 and not force:
            w, h = get_image_dimensions(out_jpg)
            item["image_path"] = rel_path
            item["image_timestamp_seconds"] = round(seek_t, 1)
            item["image_timestamp_formatted"] = format_timestamp(seek_t)
            if w > 0 and h > 0:
                item["image_width"] = w
                item["image_height"] = h
            modified = True
            skipped += 1
            continue

        ok = extract_frame_ffmpeg(
            ffmpeg_bin=ffmpeg_bin,
            src=active_src or "",
            seek_t=seek_t,
            win=win,
            max_width=max_width,
            quality=quality,
            out_jpg=out_jpg,
            tmp_dir=tmp_dir,
        )

        # Automatic fallback: if remote YouTube stream seeking fails, download compact <=720p video locally
        if not ok and is_remote_stream and yt_url and not fallback_attempted:
            fallback_attempted = True
            print(
                "[capture_video_frames] Stream seek failed; falling back to local <=720p video download...",
                file=sys.stderr,
            )
            dl_path = download_youtube_video(yt_url, tmp_dir, video_id)
            if dl_path:
                vinfo = probe_video_info(dl_path, tmp_dir)
                if vinfo["duration"] > 0:
                    duration = vinfo["duration"]
                cached_video_path = dl_path
                active_src = str(dl_path)
                is_remote_stream = False
                update_metadata_video_path(meta_path, dl_path, vinfo)
                ok = extract_frame_ffmpeg(
                    ffmpeg_bin=ffmpeg_bin,
                    src=active_src,
                    seek_t=seek_t,
                    win=win,
                    max_width=max_width,
                    quality=quality,
                    out_jpg=out_jpg,
                    tmp_dir=tmp_dir,
                )

        if ok and out_jpg.is_file() and out_jpg.stat().st_size > 0:
            w, h = get_image_dimensions(out_jpg)
            item["image_path"] = rel_path
            item["image_timestamp_seconds"] = round(seek_t, 1)
            item["image_timestamp_formatted"] = format_timestamp(seek_t)
            if w > 0 and h > 0:
                item["image_width"] = w
                item["image_height"] = h
            modified = True
            captured += 1
        else:
            if out_jpg.exists() and out_jpg.stat().st_size == 0:
                out_jpg.unlink(missing_ok=True)
            failed += 1
            print(
                f"[capture_video_frames] Failed to capture frame for {section} #{idx} at {format_timestamp(seek_t)}.",
                file=sys.stderr,
            )

    if modified:
        if cached_video_path:
            data.setdefault("meta", {})["video_path"] = str(cached_video_path.resolve())
        input_json.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    print(
        f"[capture_video_frames] Done: captured={captured}, skipped={skipped}, failed={failed}, frames_dir={frames_dir}",
        file=sys.stderr,
    )
    return {
        "captured": captured,
        "skipped": skipped,
        "failed": failed,
        "frames_dir": str(frames_dir),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Capture video frames related to summary highlights from a local video or YouTube URL "
            "and attach them to ./tmp/<slug>_bilingual_data.json."
        )
    )
    parser.add_argument("input_json", help="Path to ./tmp/<slug>_bilingual_data.json")
    parser.add_argument(
        "--source",
        default="",
        help="Optional local video path or YouTube URL (auto-discovered from metadata/JSON if omitted)",
    )
    parser.add_argument(
        "--workdir",
        default="",
        help="Workspace root containing ./tmp and ./output (default: inferred from input_json or cwd)",
    )
    parser.add_argument("--slug", default="", help="Optional slug override for ./tmp/<slug>_frames/")
    parser.add_argument(
        "--sections",
        default="summary,takeaways,chapters",
        help="Comma-separated sections to capture: summary,takeaways,chapters,quotes (default: summary,takeaways,chapters)",
    )
    parser.add_argument("--max-width", type=int, default=960, help="Max frame width in pixels (default: 960)")
    parser.add_argument(
        "--quality",
        type=int,
        default=4,
        help="JPEG quality (-q:v, 2-31, lower is better; default: 4)",
    )
    parser.add_argument(
        "--offset",
        type=float,
        default=2.0,
        help="Default seconds offset after spoken timestamp when image_timestamp_seconds is unset (default: 2.0)",
    )
    parser.add_argument(
        "--window",
        type=float,
        default=4.0,
        help="Seconds window for ffmpeg thumbnail filter to skip black/fade frames (default: 4.0)",
    )
    parser.add_argument(
        "--download-video",
        action="store_true",
        help="Force downloading a compact <=720p YouTube video into ./tmp/ instead of stream seeking",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-capture frames even if the target JPEG already exists",
    )
    args = parser.parse_args()

    sections = [s.strip().lower() for s in args.sections.split(",") if s.strip()]
    workdir = Path(args.workdir).resolve() if args.workdir else None
    capture_frames_for_json(
        input_json=Path(args.input_json),
        source=args.source,
        workdir=workdir,
        slug=args.slug,
        sections=sections,
        max_width=args.max_width,
        quality=max(2, min(31, args.quality)),
        offset=max(0.0, args.offset),
        window=max(0.5, args.window),
        download_video=args.download_video,
        force=args.force,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
