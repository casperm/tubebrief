#!/usr/bin/env python3
"""
transcribe_media.py
Cross-platform (Windows, Linux, macOS) transcription & metadata extraction pipeline
for local audio/video files (MP3, M4A, WAV, MP4) and YouTube URLs.
Keeps all temporary files, downloaded media, and model caches inside ./tmp/
and all final deliverables inside ./output/ within the workspace folder.
"""

import argparse
import importlib.util
import json
import mimetypes
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def slugify(value: str) -> str:
    value = re.sub(r"[^\w\s-]", "-", value.strip())
    value = re.sub(r"[-\s]+", "-", value).strip("-")
    return value[:80] or "media-item"


def format_timestamp(seconds: float) -> str:
    seconds = max(0, int(seconds))
    hrs = seconds // 3600
    mins = (seconds % 3600) // 60
    secs = seconds % 60
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def parse_vtt_timestamp(ts: str) -> float:
    ts = ts.strip().replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return float(parts[0])


def is_youtube_url(source: str) -> bool:
    return bool(
        re.match(
            r"^https?://(www\.|m\.)?(youtube\.com|youtu\.be)/",
            source.strip(),
            re.IGNORECASE,
        )
    )


def ensure_workspace_dirs(workdir: Path) -> Tuple[Path, Path]:
    tmp_dir = workdir / "tmp"
    out_dir = workdir / "output"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    return tmp_dir, out_dir


def build_isolated_env(tmp_dir: Path) -> Dict[str, str]:
    """
    Redirect all OS temporary and ML model cache directories (Windows, Linux, macOS)
    strictly into ./tmp/ inside the workspace.
    """
    cache_dir = tmp_dir / "cache"
    hf_dir = cache_dir / "huggingface"
    torch_dir = cache_dir / "torch"
    cache_dir.mkdir(parents=True, exist_ok=True)
    hf_dir.mkdir(parents=True, exist_ok=True)
    torch_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    tmp_str = str(tmp_dir.resolve())
    # macOS / Linux / Windows temp env vars
    env["TMPDIR"] = tmp_str
    env["TEMP"] = tmp_str
    env["TMP"] = tmp_str
    # Cross-platform ML & XDG cache vars
    env["XDG_CACHE_HOME"] = str(cache_dir.resolve())
    env["HF_HOME"] = str(hf_dir.resolve())
    env["TORCH_HOME"] = str(torch_dir.resolve())
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def find_binary(names: List[str]) -> Optional[str]:
    """
    Locate an executable across Windows, Linux, and macOS standard installation paths.
    """
    for name in names:
        found = shutil.which(name)
        if found:
            return found

    extra_dirs: List[Path] = []
    if sys.platform == "darwin":
        extra_dirs.extend([Path("/opt/homebrew/bin"), Path("/usr/local/bin")])
    elif sys.platform.startswith("linux"):
        extra_dirs.extend(
            [
                Path("/usr/local/bin"),
                Path("/usr/bin"),
                Path.home() / ".local" / "bin",
                Path("/snap/bin"),
            ]
        )
    elif sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA", "")
        user_prof = os.environ.get("USERPROFILE", "")
        prog_data = os.environ.get("ProgramData", r"C:\ProgramData")
        if local_app:
            extra_dirs.append(Path(local_app) / "Microsoft" / "WinGet" / "Links")
        if user_prof:
            extra_dirs.append(Path(user_prof) / "scoop" / "shims")
        if prog_data:
            extra_dirs.append(Path(prog_data) / "chocolatey" / "bin")
        extra_dirs.append(Path(r"C:\ffmpeg\bin"))

    exts = [".exe", ".cmd", ".bat", ""] if sys.platform == "win32" else [""]
    for d in extra_dirs:
        if not d.exists():
            continue
        for name in names:
            for ext in exts:
                candidate = d / f"{name}{ext}"
                if candidate.is_file():
                    return str(candidate)
    return None


def probe_local_media(media_path: Path, tmp_dir: Path) -> Dict[str, Any]:
    ffprobe_bin = find_binary(["ffprobe"])
    if not ffprobe_bin:
        return {
            "source_type": "local_file",
            "source_path": str(media_path.resolve()),
            "title": media_path.stem.replace("-", " ").replace("_", " "),
            "duration_seconds": 0.0,
            "duration_formatted": "00:00",
            "note": "ffprobe not found on PATH; duration will be populated by transcription engine.",
        }

    cmd = [
        ffprobe_bin,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(media_path),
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
        fmt = info.get("format", {})
        tags = fmt.get("tags", {}) or {}
        duration = float(fmt.get("duration", 0.0))
        title = (
            tags.get("title")
            or tags.get("TITLE")
            or media_path.stem.replace("-", " ").replace("_", " ")
        )
        streams = info.get("streams", []) or []
        has_video = False
        video_width = 0
        video_height = 0
        for st in streams:
            if st.get("codec_type") != "video":
                continue
            disp = st.get("disposition", {}) or {}
            if int(disp.get("attached_pic", 0) or 0) == 1:
                continue
            has_video = True
            video_width = int(st.get("width") or 0)
            video_height = int(st.get("height") or 0)
            break

        meta: Dict[str, Any] = {
            "source_type": "local_file",
            "source_path": str(media_path.resolve()),
            "title": title,
            "duration_seconds": round(duration, 2),
            "duration_formatted": format_timestamp(duration),
            "format_name": fmt.get("format_name", media_path.suffix.lstrip(".")),
            "bit_rate": fmt.get("bit_rate"),
            "tags": tags,
            "has_video": has_video,
        }
        if has_video:
            meta["video_path"] = str(media_path.resolve())
            if video_width > 0:
                meta["video_width"] = video_width
            if video_height > 0:
                meta["video_height"] = video_height
        return meta
    except Exception as exc:
        return {
            "source_type": "local_file",
            "source_path": str(media_path.resolve()),
            "title": media_path.stem,
            "duration_seconds": 0.0,
            "duration_formatted": "00:00",
            "error": str(exc),
        }


def download_youtube_media(
    url: str, tmp_dir: Path, slug: str, download_video: bool = False
) -> Tuple[Path, Dict[str, Any], List[Path]]:
    yt_dlp = find_binary(["yt-dlp"])
    if not yt_dlp:
        raise RuntimeError(
            "yt-dlp is required for YouTube links but was not found. "
            "Install via: pip install yt-dlp | winget install yt-dlp.yt-dlp | brew install yt-dlp"
        )

    env = build_isolated_env(tmp_dir)

    meta_cmd = [
        yt_dlp,
        "--dump-single-json",
        "--no-warnings",
        "--no-playlist",
        url,
    ]
    meta_res = subprocess.run(
        meta_cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=True,
    )
    yt_info = json.loads(meta_res.stdout)

    video_id = yt_info.get("id") or slug
    title = yt_info.get("title") or slug
    duration = float(yt_info.get("duration") or 0.0)
    out_template = str(tmp_dir / f"{video_id}.%(ext)s")

    dl_cmd = [
        yt_dlp,
        "--no-playlist",
        "--paths",
        f"temp:{tmp_dir}",
        "--paths",
        f"home:{tmp_dir}",
        "-x",
        "--audio-format",
        "mp3",
        "--audio-quality",
        "128K",
        "--write-subs",
        "--write-auto-subs",
        "--sub-langs",
        "en.*,zh.*",
        "--convert-subs",
        "vtt",
        "-o",
        out_template,
        url,
    ]
    subprocess.run(dl_cmd, env=env, check=True)

    audio_path = tmp_dir / f"{video_id}.mp3"
    if not audio_path.exists():
        matches = list(tmp_dir.glob(f"{video_id}.*"))
        audio_matches = [
            m
            for m in matches
            if m.suffix.lower() in {".mp3", ".m4a", ".wav", ".opus", ".webm", ".mp4"}
        ]
        if not audio_matches:
            raise FileNotFoundError(f"Failed to locate downloaded audio in {tmp_dir}")
        audio_path = audio_matches[0]

    vtt_files = sorted(tmp_dir.glob(f"{video_id}*.vtt"))

    video_path: Optional[Path] = None
    if download_video:
        video_template = str(tmp_dir / f"{video_id}_video.%(ext)s")
        vid_cmd = [
            yt_dlp,
            "--no-playlist",
            "--no-warnings",
            "--paths",
            f"temp:{tmp_dir}",
            "--paths",
            f"home:{tmp_dir}",
            "-f",
            (
                "bestvideo[height<=720][ext=mp4]/"
                "best[height<=720][ext=mp4]/"
                "bestvideo[height<=720]/"
                "best[height<=720]/"
                "bestvideo/best"
            ),
            "-o",
            video_template,
            url,
        ]
        subprocess.run(vid_cmd, env=env, check=True)
        for cand in sorted(tmp_dir.glob(f"{video_id}_video.*")):
            if cand.is_file() and cand.suffix.lower() in {
                ".mp4",
                ".mkv",
                ".webm",
                ".mov",
                ".m4v",
                ".avi",
                ".flv",
                ".ts",
                ".ogv",
            }:
                video_path = cand
                break

    metadata: Dict[str, Any] = {
        "source_type": "youtube",
        "source_url": url,
        "video_id": video_id,
        "source_path": str(audio_path.resolve()),
        "title": title,
        "uploader": yt_info.get("uploader") or yt_info.get("channel"),
        "upload_date": yt_info.get("upload_date"),
        "duration_seconds": round(duration, 2),
        "duration_formatted": format_timestamp(duration),
        "description": yt_info.get("description", ""),
        "chapters": yt_info.get("chapters") or [],
        "subtitles_downloaded": [str(v.name) for v in vtt_files],
        "has_video": True,
        "thumbnail_url": yt_info.get("thumbnail"),
    }
    if video_path is not None:
        metadata["video_path"] = str(video_path.resolve())
    return audio_path, metadata, vtt_files


def convert_to_wav_16k(audio_path: Path, tmp_dir: Path, slug: str) -> Path:
    """
    Convert any input audio/video file to 16kHz 16-bit mono WAV inside ./tmp/
    for engines that require WAV input (Windows SAPI, whisper.cpp).
    """
    if audio_path.suffix.lower() == ".wav":
        return audio_path
    ffmpeg_bin = find_binary(["ffmpeg"])
    if not ffmpeg_bin:
        raise RuntimeError(
            "ffmpeg is required to convert audio to WAV for this backend. "
            "Install via: winget install Gyan.FFmpeg | apt install ffmpeg | brew install ffmpeg"
        )
    wav_path = tmp_dir / f"{slug}_16k.wav"
    if wav_path.exists() and wav_path.stat().st_mtime >= audio_path.stat().st_mtime:
        return wav_path

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(audio_path),
        "-ar",
        "16000",
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        str(wav_path),
    ]
    subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=build_isolated_env(tmp_dir),
        check=True,
    )
    return wav_path


def group_raw_segments(
    raw_segments: List[Dict[str, Any]], window_sec: int = 45
) -> Tuple[List[Dict[str, Any]], float, str]:
    """
    Normalize and optionally merge short phrase segments into clean ~window_sec blocks.
    """
    if not raw_segments:
        return [], 0.0, ""

    grouped: List[Dict[str, Any]] = []
    cur_start: Optional[float] = None
    cur_end: float = 0.0
    cur_texts: List[str] = []
    max_end: float = 0.0
    idx = 1

    # Use a sensible display grouping window (cap at 60s for fine-grained timestamps)
    target_window = min(max(window_sec, 15), 60)

    for item in raw_segments:
        txt = str(item.get("text", "")).strip()
        if not txt:
            continue
        s = float(item.get("start", 0.0))
        e = float(item.get("end", s))
        max_end = max(max_end, e)

        if cur_start is None:
            cur_start = s
        cur_end = e
        cur_texts.append(txt)

        if (cur_end - cur_start) >= target_window:
            joined = " ".join(cur_texts).strip()
            grouped.append(
                {
                    "index": idx,
                    "start": round(cur_start, 2),
                    "end": round(cur_end, 2),
                    "start_formatted": format_timestamp(cur_start),
                    "end_formatted": format_timestamp(cur_end),
                    "text": joined,
                }
            )
            idx += 1
            cur_start = None
            cur_texts = []

    if cur_texts and cur_start is not None:
        joined = " ".join(cur_texts).strip()
        grouped.append(
            {
                "index": idx,
                "start": round(cur_start, 2),
                "end": round(cur_end, 2),
                "start_formatted": format_timestamp(cur_start),
                "end_formatted": format_timestamp(cur_end),
                "text": joined,
            }
        )

    full_text = " ".join(seg["text"] for seg in grouped)
    return grouped, round(max_end, 2), full_text


# ---------------------------------------------------------------------------
# Backend 1: YouTube VTT Subtitle Parser (Windows / Linux / macOS)
# ---------------------------------------------------------------------------
def run_youtube_vtt_transcription(
    vtt_files: List[Path],
    audio_path: Path,
    output_json: Path,
    locale: str = "en-US",
    window_sec: int = 45,
) -> Dict[str, Any]:
    if not vtt_files:
        raise RuntimeError("No .vtt subtitle files available for youtube-subs backend.")

    # Prefer English VTT if locale starts with en, otherwise first available
    chosen_vtt = vtt_files[0]
    lang_prefix = locale.split("-")[0].lower()
    for f in vtt_files:
        if f".{lang_prefix}" in f.name.lower():
            chosen_vtt = f
            break

    content = chosen_vtt.read_text(encoding="utf-8", errors="replace")
    lines = content.splitlines()
    cue_re = re.compile(
        r"(\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})\s*-->\s*(\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3})"
    )
    tag_re = re.compile(r"<[^>]+>")

    raw_cues: List[Dict[str, Any]] = []
    i = 0
    last_line = ""
    while i < len(lines):
        m = cue_re.search(lines[i])
        if m:
            start_s = parse_vtt_timestamp(m.group(1))
            end_s = parse_vtt_timestamp(m.group(2))
            i += 1
            text_lines: List[str] = []
            while i < len(lines) and lines[i].strip() != "":
                cleaned = tag_re.sub("", lines[i]).strip()
                if cleaned and cleaned != last_line:
                    text_lines.append(cleaned)
                    last_line = cleaned
                i += 1
            if text_lines:
                raw_cues.append(
                    {"start": start_s, "end": end_s, "text": " ".join(text_lines)}
                )
        else:
            i += 1

    segments, duration_s, full_text = group_raw_segments(raw_cues, window_sec=window_sec)
    payload = {
        "locale": locale,
        "backend": "youtube-subs",
        "subtitle_source": str(chosen_vtt.name),
        "audio_path": str(audio_path.resolve()),
        "duration_seconds": duration_s,
        "duration_formatted": format_timestamp(duration_s),
        "segment_count": len(segments),
        "segments": segments,
        "full_text": full_text,
    }
    output_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


# ---------------------------------------------------------------------------
# Backend 2: faster-whisper (Windows / Linux / macOS — CPU / CUDA)
# ---------------------------------------------------------------------------
def run_faster_whisper_transcription(
    audio_path: Path,
    output_json: Path,
    tmp_dir: Path,
    locale: str = "en-US",
    window_sec: int = 45,
    context_terms: str = "",
    model_name: str = "base",
) -> Dict[str, Any]:
    from faster_whisper import WhisperModel  # type: ignore

    models_dir = tmp_dir / "models" / "faster-whisper"
    models_dir.mkdir(parents=True, exist_ok=True)

    lang_code = locale.split("-")[0].lower() if locale else None
    # Try CUDA first on Windows/Linux if available, fallback to CPU int8
    try:
        model = WhisperModel(
            model_name,
            device="auto",
            compute_type="int8",
            download_root=str(models_dir),
        )
    except Exception:
        model = WhisperModel(
            model_name,
            device="cpu",
            compute_type="int8",
            download_root=str(models_dir),
        )

    prompt = (
        f"Key terms and names: {context_terms}" if context_terms.strip() else None
    )
    seg_iter, info = model.transcribe(
        str(audio_path),
        language=lang_code,
        initial_prompt=prompt,
        vad_filter=True,
    )

    raw_segments: List[Dict[str, Any]] = []
    for seg in seg_iter:
        raw_segments.append(
            {"start": float(seg.start), "end": float(seg.end), "text": seg.text.strip()}
        )

    segments, max_end, full_text = group_raw_segments(raw_segments, window_sec=window_sec)
    total_dur = round(float(getattr(info, "duration", max_end) or max_end), 2)
    payload = {
        "locale": locale,
        "backend": f"faster-whisper ({model_name})",
        "audio_path": str(audio_path.resolve()),
        "duration_seconds": total_dur,
        "duration_formatted": format_timestamp(total_dur),
        "segment_count": len(segments),
        "segments": segments,
        "full_text": full_text,
    }
    output_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


# ---------------------------------------------------------------------------
# Backend 3: openai-whisper Python module or CLI (Windows / Linux / macOS)
# ---------------------------------------------------------------------------
def run_openai_whisper_transcription(
    audio_path: Path,
    output_json: Path,
    tmp_dir: Path,
    locale: str = "en-US",
    window_sec: int = 45,
    context_terms: str = "",
    model_name: str = "base",
) -> Dict[str, Any]:
    models_dir = tmp_dir / "models" / "whisper"
    models_dir.mkdir(parents=True, exist_ok=True)
    lang_code = locale.split("-")[0].lower() if locale else "en"
    prompt = f"Key terms: {context_terms}" if context_terms.strip() else None

    if importlib.util.find_spec("whisper") is not None:
        import whisper  # type: ignore

        model = whisper.load_model(model_name, download_root=str(models_dir))
        kwargs: Dict[str, Any] = {"language": lang_code}
        if prompt:
            kwargs["initial_prompt"] = prompt
        result = model.transcribe(str(audio_path), **kwargs)
        raw_segments = [
            {
                "start": float(s.get("start", 0.0)),
                "end": float(s.get("end", 0.0)),
                "text": str(s.get("text", "")).strip(),
            }
            for s in result.get("segments", [])
        ]
    else:
        whisper_cli = find_binary(["whisper"])
        if not whisper_cli:
            raise RuntimeError(
                "Neither Python 'whisper' package nor 'whisper' CLI was found. "
                "Install via: pip install openai-whisper (or pip install faster-whisper)"
            )
        cmd = [
            whisper_cli,
            str(audio_path),
            "--model",
            model_name,
            "--model_dir",
            str(models_dir),
            "--output_dir",
            str(tmp_dir),
            "--output_format",
            "json",
            "--language",
            lang_code,
        ]
        if prompt:
            cmd.extend(["--initial_prompt", prompt])
        subprocess.run(
            cmd,
            env=build_isolated_env(tmp_dir),
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        cli_json = tmp_dir / f"{audio_path.stem}.json"
        data = json.loads(cli_json.read_text(encoding="utf-8"))
        raw_segments = [
            {
                "start": float(s.get("start", 0.0)),
                "end": float(s.get("end", 0.0)),
                "text": str(s.get("text", "")).strip(),
            }
            for s in data.get("segments", [])
        ]

    segments, max_end, full_text = group_raw_segments(raw_segments, window_sec=window_sec)
    payload = {
        "locale": locale,
        "backend": f"openai-whisper ({model_name})",
        "audio_path": str(audio_path.resolve()),
        "duration_seconds": max_end,
        "duration_formatted": format_timestamp(max_end),
        "segment_count": len(segments),
        "segments": segments,
        "full_text": full_text,
    }
    output_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


# ---------------------------------------------------------------------------
# Backend 4: whisper.cpp CLI (Windows / Linux / macOS)
# ---------------------------------------------------------------------------
def run_whisper_cpp_transcription(
    audio_path: Path,
    output_json: Path,
    tmp_dir: Path,
    slug: str,
    locale: str = "en-US",
    window_sec: int = 45,
    context_terms: str = "",
) -> Dict[str, Any]:
    whisper_cpp = find_binary(["whisper-cli", "whisper-cpp"])
    if not whisper_cpp:
        raise RuntimeError("whisper-cli / whisper-cpp executable not found on PATH.")

    model_candidates = list((tmp_dir / "models").glob("ggml-*.bin"))
    env_model = os.environ.get("WHISPER_CPP_MODEL", "")
    if env_model and Path(env_model).exists():
        model_path = Path(env_model)
    elif model_candidates:
        model_path = model_candidates[0]
    else:
        raise RuntimeError(
            "whisper.cpp requires a GGML model in ./tmp/models/ggml-*.bin or WHISPER_CPP_MODEL env var."
        )

    wav_path = convert_to_wav_16k(audio_path, tmp_dir, slug)
    out_prefix = tmp_dir / f"{slug}_wcpp"
    lang_code = locale.split("-")[0].lower() if locale else "en"

    cmd = [
        whisper_cpp,
        "-m",
        str(model_path),
        "-f",
        str(wav_path),
        "-l",
        lang_code,
        "-oj",
        "-of",
        str(out_prefix),
    ]
    if context_terms.strip():
        cmd.extend(["--prompt", context_terms.strip()])

    subprocess.run(
        cmd,
        env=build_isolated_env(tmp_dir),
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    wcpp_json = Path(f"{out_prefix}.json")
    data = json.loads(wcpp_json.read_text(encoding="utf-8"))

    raw_segments: List[Dict[str, Any]] = []
    for item in data.get("transcription", []):
        offsets = item.get("offsets", {})
        s = float(offsets.get("from", 0.0)) / 1000.0
        e = float(offsets.get("to", 0.0)) / 1000.0
        raw_segments.append({"start": s, "end": e, "text": str(item.get("text", "")).strip()})

    segments, max_end, full_text = group_raw_segments(raw_segments, window_sec=window_sec)
    payload = {
        "locale": locale,
        "backend": "whisper-cpp",
        "audio_path": str(audio_path.resolve()),
        "duration_seconds": max_end,
        "duration_formatted": format_timestamp(max_end),
        "segment_count": len(segments),
        "segments": segments,
        "full_text": full_text,
    }
    output_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


# ---------------------------------------------------------------------------
# Backend 5: Native macOS Speech.framework (macOS only)
# ---------------------------------------------------------------------------
def compile_apple_speech_binary(script_dir: Path, tmp_dir: Path) -> Path:
    if sys.platform != "darwin":
        raise RuntimeError("apple-speech backend is only available on macOS (darwin).")
    src_path = script_dir / "apple_speech_transcribe.m"
    bin_path = tmp_dir / "apple_speech_transcribe"
    if bin_path.exists() and bin_path.stat().st_mtime >= src_path.stat().st_mtime:
        return bin_path

    env = build_isolated_env(tmp_dir)
    clang_cache = tmp_dir / "clang_module_cache"
    clang_cache.mkdir(parents=True, exist_ok=True)

    cmd = [
        "clang",
        "-O2",
        "-fobjc-arc",
        f"-fmodules-cache-path={clang_cache}",
        "-framework",
        "Foundation",
        "-framework",
        "AVFoundation",
        "-framework",
        "Speech",
        str(src_path),
        "-o",
        str(bin_path),
    ]
    subprocess.run(cmd, env=env, check=True)
    return bin_path


def run_apple_speech_transcription(
    audio_path: Path,
    output_json: Path,
    script_dir: Path,
    tmp_dir: Path,
    locale: str = "en-US",
    window_sec: int = 180,
    context_terms: str = "",
) -> Dict[str, Any]:
    bin_path = compile_apple_speech_binary(script_dir, tmp_dir)
    cmd = [
        str(bin_path),
        str(audio_path),
        "--locale",
        locale,
        "--window",
        str(window_sec),
        "--output",
        str(output_json),
    ]
    if context_terms:
        cmd.extend(["--context", context_terms])

    subprocess.run(cmd, env=build_isolated_env(tmp_dir), check=True)
    data = json.loads(output_json.read_text(encoding="utf-8"))
    data["backend"] = "apple-speech"
    return data


# ---------------------------------------------------------------------------
# Backend 6: Native Windows System.Speech SAPI (Windows 10/11 only)
# ---------------------------------------------------------------------------
def run_windows_sapi_transcription(
    audio_path: Path,
    output_json: Path,
    script_dir: Path,
    tmp_dir: Path,
    slug: str,
    locale: str = "en-US",
    window_sec: int = 45,
    context_terms: str = "",
) -> Dict[str, Any]:
    if sys.platform != "win32":
        raise RuntimeError("windows-sapi backend is only available on Windows (win32).")

    ps_bin = find_binary(["powershell", "powershell.exe", "pwsh", "pwsh.exe"])
    if not ps_bin:
        raise RuntimeError("PowerShell executable not found on Windows.")

    wav_path = convert_to_wav_16k(audio_path, tmp_dir, slug)
    ps_script = script_dir / "windows_speech_transcribe.ps1"

    cmd = [
        ps_bin,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(ps_script),
        "-WavPath",
        str(wav_path),
        "-OutputJson",
        str(output_json),
        "-Locale",
        locale,
        "-WindowSec",
        str(min(max(window_sec, 15), 60)),
        "-ContextTerms",
        context_terms,
    ]
    subprocess.run(
        cmd,
        env=build_isolated_env(tmp_dir),
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return json.loads(output_json.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Backend 7: OpenAI Audio Transcriptions API (Windows / Linux / macOS)
# ---------------------------------------------------------------------------
def run_openai_api_transcription(
    audio_path: Path,
    output_json: Path,
    tmp_dir: Path,
    slug: str,
    locale: str = "en-US",
    window_sec: int = 45,
    context_terms: str = "",
) -> Dict[str, Any]:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY environment variable is not set for openai-api backend.")

    api_base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    lang_code = locale.split("-")[0].lower() if locale else "en"

    # Split audio into <=10 minute MP3 chunks inside ./tmp/chunks/ to stay well under 25MB API limit
    chunks_dir = tmp_dir / f"{slug}_chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = find_binary(["ffmpeg"])
    chunk_files: List[Tuple[Path, float]] = []

    if ffmpeg_bin and audio_path.stat().st_size > 20 * 1024 * 1024:
        chunk_sec = 600
        pattern = chunks_dir / "chunk_%03d.mp3"
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(audio_path),
            "-f",
            "segment",
            "-segment_time",
            str(chunk_sec),
            "-c:a",
            "libmp3lame",
            "-b:a",
            "64k",
            str(pattern),
        ]
        subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=build_isolated_env(tmp_dir),
            check=True,
        )
        for idx, cf in enumerate(sorted(chunks_dir.glob("chunk_*.mp3"))):
            chunk_files.append((cf, float(idx * chunk_sec)))
    else:
        chunk_files.append((audio_path, 0.0))

    raw_segments: List[Dict[str, Any]] = []
    for cf, offset_sec in chunk_files:
        boundary = f"----TranscribeBoundary{uuid.uuid4().hex}"
        body_parts: List[bytes] = []

        def add_field(name: str, val: str) -> None:
            body_parts.append(f"--{boundary}\r\n".encode("utf-8"))
            body_parts.append(
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n{val}\r\n'.encode("utf-8")
            )

        add_field("model", "whisper-1")
        add_field("response_format", "verbose_json")
        add_field("language", lang_code)
        if context_terms.strip():
            add_field("prompt", context_terms.strip())

        mime_type = mimetypes.guess_type(cf.name)[0] or "audio/mpeg"
        body_parts.append(f"--{boundary}\r\n".encode("utf-8"))
        body_parts.append(
            f'Content-Disposition: form-data; name="file"; filename="{cf.name}"\r\n'
            f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8")
        )
        body_parts.append(cf.read_bytes())
        body_parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
        body_bytes = b"".join(body_parts)

        req = urllib.request.Request(
            f"{api_base}/audio/transcriptions",
            data=body_bytes,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=300) as resp:
            resp_data = json.loads(resp.read().decode("utf-8"))

        for s in resp_data.get("segments", []):
            raw_segments.append(
                {
                    "start": offset_sec + float(s.get("start", 0.0)),
                    "end": offset_sec + float(s.get("end", 0.0)),
                    "text": str(s.get("text", "")).strip(),
                }
            )

    segments, max_end, full_text = group_raw_segments(raw_segments, window_sec=window_sec)
    payload = {
        "locale": locale,
        "backend": "openai-api (whisper-1)",
        "audio_path": str(audio_path.resolve()),
        "duration_seconds": max_end,
        "duration_formatted": format_timestamp(max_end),
        "segment_count": len(segments),
        "segments": segments,
        "full_text": full_text,
    }
    output_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


# ---------------------------------------------------------------------------
# Backend Discovery & Dispatcher
# ---------------------------------------------------------------------------
def detect_available_backends() -> Dict[str, bool]:
    return {
        "faster-whisper": importlib.util.find_spec("faster_whisper") is not None,
        "openai-whisper": (
            importlib.util.find_spec("whisper") is not None
            or find_binary(["whisper"]) is not None
        ),
        "whisper-cpp": find_binary(["whisper-cli", "whisper-cpp"]) is not None,
        "apple-speech": sys.platform == "darwin" and find_binary(["clang"]) is not None,
        "windows-sapi": (
            sys.platform == "win32"
            and find_binary(["powershell", "powershell.exe", "pwsh", "pwsh.exe"]) is not None
            and find_binary(["ffmpeg"]) is not None
        ),
        "openai-api": bool(os.environ.get("OPENAI_API_KEY", "").strip()),
        "youtube-subs": find_binary(["yt-dlp"]) is not None,
    }


def dispatch_transcription(
    backend: str,
    audio_path: Path,
    output_json: Path,
    script_dir: Path,
    tmp_dir: Path,
    slug: str,
    locale: str,
    window_sec: int,
    context_terms: str,
    model_name: str,
    vtt_files: List[Path],
    use_youtube_subs: bool,
) -> Dict[str, Any]:
    avail = detect_available_backends()

    if backend == "auto":
        # 1. If YouTube subtitles were downloaded and allowed, use fast cross-platform VTT parser
        if use_youtube_subs and vtt_files:
            print("[transcribe_media] Using YouTube VTT captions (youtube-subs)...", file=sys.stderr)
            return run_youtube_vtt_transcription(
                vtt_files=vtt_files,
                audio_path=audio_path,
                output_json=output_json,
                locale=locale,
                window_sec=window_sec,
            )

        # 2. Try cross-platform & native OS audio ASR backends in priority order
        priority: List[str] = ["faster-whisper", "openai-whisper", "whisper-cpp"]
        if sys.platform == "darwin":
            priority.append("apple-speech")
        elif sys.platform == "win32":
            priority.append("windows-sapi")
        priority.append("openai-api")

        last_err: Optional[Exception] = None
        for cand in priority:
            if not avail.get(cand):
                continue
            try:
                print(f"[transcribe_media] Running backend: {cand}...", file=sys.stderr)
                return dispatch_transcription(
                    backend=cand,
                    audio_path=audio_path,
                    output_json=output_json,
                    script_dir=script_dir,
                    tmp_dir=tmp_dir,
                    slug=slug,
                    locale=locale,
                    window_sec=window_sec,
                    context_terms=context_terms,
                    model_name=model_name,
                    vtt_files=vtt_files,
                    use_youtube_subs=False,
                )
            except Exception as exc:
                last_err = exc
                print(
                    f"[transcribe_media] Backend '{cand}' failed ({exc}), trying next...",
                    file=sys.stderr,
                )

        os_name = platform.system()
        raise RuntimeError(
            f"No working transcription backend found on {os_name} ({sys.platform}). "
            f"Install cross-platform faster-whisper via `pip install faster-whisper` "
            f"(or `pip install openai-whisper`), or set `OPENAI_API_KEY`. "
            f"Last error: {last_err}"
        )

    if backend == "youtube-subs":
        return run_youtube_vtt_transcription(
            vtt_files=vtt_files,
            audio_path=audio_path,
            output_json=output_json,
            locale=locale,
            window_sec=window_sec,
        )
    if backend == "faster-whisper":
        return run_faster_whisper_transcription(
            audio_path=audio_path,
            output_json=output_json,
            tmp_dir=tmp_dir,
            locale=locale,
            window_sec=window_sec,
            context_terms=context_terms,
            model_name=model_name,
        )
    if backend == "openai-whisper":
        return run_openai_whisper_transcription(
            audio_path=audio_path,
            output_json=output_json,
            tmp_dir=tmp_dir,
            locale=locale,
            window_sec=window_sec,
            context_terms=context_terms,
            model_name=model_name,
        )
    if backend == "whisper-cpp":
        return run_whisper_cpp_transcription(
            audio_path=audio_path,
            output_json=output_json,
            tmp_dir=tmp_dir,
            slug=slug,
            locale=locale,
            window_sec=window_sec,
            context_terms=context_terms,
        )
    if backend == "apple-speech":
        return run_apple_speech_transcription(
            audio_path=audio_path,
            output_json=output_json,
            script_dir=script_dir,
            tmp_dir=tmp_dir,
            locale=locale,
            window_sec=window_sec,
            context_terms=context_terms,
        )
    if backend == "windows-sapi":
        return run_windows_sapi_transcription(
            audio_path=audio_path,
            output_json=output_json,
            script_dir=script_dir,
            tmp_dir=tmp_dir,
            slug=slug,
            locale=locale,
            window_sec=window_sec,
            context_terms=context_terms,
        )
    if backend == "openai-api":
        return run_openai_api_transcription(
            audio_path=audio_path,
            output_json=output_json,
            tmp_dir=tmp_dir,
            slug=slug,
            locale=locale,
            window_sec=window_sec,
            context_terms=context_terms,
        )

    raise ValueError(f"Unknown backend: {backend}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Cross-platform (Windows, Linux, macOS) media transcriber & metadata extractor. "
            "Saves all intermediate files inside ./tmp/."
        )
    )
    parser.add_argument(
        "source",
        nargs="?",
        default="",
        help="Path to local audio/video file or YouTube URL",
    )
    parser.add_argument(
        "--workdir",
        default=str(Path.cwd()),
        help="Workspace directory containing ./tmp and ./output (default: current directory)",
    )
    parser.add_argument("--slug", default="", help="Custom file slug for tmp/output artifacts")
    parser.add_argument(
        "--backend",
        choices=[
            "auto",
            "faster-whisper",
            "openai-whisper",
            "whisper-cpp",
            "apple-speech",
            "windows-sapi",
            "youtube-subs",
            "openai-api",
        ],
        default="auto",
        help="Transcription engine to use (default: auto)",
    )
    parser.add_argument(
        "--model",
        default="base",
        help="Whisper model size when using faster-whisper or openai-whisper (default: base)",
    )
    parser.add_argument(
        "--no-youtube-subs",
        action="store_true",
        help="Force full audio ASR even when YouTube subtitles are available",
    )
    parser.add_argument(
        "--download-video",
        action="store_true",
        help="For YouTube URLs, also download a compact <=720p video into ./tmp/ for local highlight frame capture",
    )
    parser.add_argument("--locale", default="en-US", help="Speech recognition locale (default: en-US)")
    parser.add_argument("--window", type=int, default=180, help="Window size in seconds (default: 180)")
    parser.add_argument(
        "--context",
        default="",
        help="Comma-separated contextual terms/names to boost recognition accuracy",
    )
    parser.add_argument(
        "--list-backends",
        action="store_true",
        help="Print detected OS and available transcription backends, then exit",
    )
    args = parser.parse_args()

    if args.list_backends:
        avail = detect_available_backends()
        info = {
            "os": platform.system(),
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "ffmpeg": find_binary(["ffmpeg"]),
            "ffprobe": find_binary(["ffprobe"]),
            "yt_dlp": find_binary(["yt-dlp"]),
            "backends": avail,
        }
        print(json.dumps(info, indent=2))
        return 0

    if not args.source:
        parser.error("the following arguments are required: source (or pass --list-backends)")

    workdir = Path(args.workdir).resolve()
    tmp_dir, _ = ensure_workspace_dirs(workdir)
    script_dir = Path(__file__).resolve().parent

    vtt_files: List[Path] = []
    if is_youtube_url(args.source):
        slug = args.slug or slugify(args.source.split("/")[-1].split("=")[-1])
        audio_path, metadata, vtt_files = download_youtube_media(
            args.source, tmp_dir, slug, download_video=args.download_video
        )
        if not args.slug and metadata.get("title"):
            slug = slugify(metadata["title"])
    else:
        audio_path = Path(args.source).resolve()
        if not audio_path.exists():
            print(f"Error: source file not found: {audio_path}", file=sys.stderr)
            return 1
        slug = args.slug or slugify(audio_path.stem)
        metadata = probe_local_media(audio_path, tmp_dir)

    meta_json_path = tmp_dir / f"{slug}_metadata.json"
    transcript_json_path = tmp_dir / f"{slug}_transcript.json"

    meta_json_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[transcribe_media] Saved metadata to {meta_json_path}", file=sys.stderr)

    transcript_data = dispatch_transcription(
        backend=args.backend,
        audio_path=audio_path,
        output_json=transcript_json_path,
        script_dir=script_dir,
        tmp_dir=tmp_dir,
        slug=slug,
        locale=args.locale,
        window_sec=args.window,
        context_terms=args.context,
        model_name=args.model,
        vtt_files=vtt_files,
        use_youtube_subs=not args.no_youtube_subs,
    )
    if metadata.get("duration_seconds", 0.0) == 0.0 and transcript_data.get("duration_seconds"):
        metadata["duration_seconds"] = transcript_data["duration_seconds"]
        metadata["duration_formatted"] = transcript_data.get("duration_formatted", "00:00")
        meta_json_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")

    transcript_data["metadata"] = metadata
    transcript_json_path.write_text(
        json.dumps(transcript_data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[transcribe_media] Complete! Transcript saved to {transcript_json_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
