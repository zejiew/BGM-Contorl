from __future__ import annotations

import hashlib
import json
import os
import subprocess
import threading
from pathlib import Path
from typing import Callable

from app.config import (
    AUDIO_DIR,
    AUDIO_EXTENSIONS,
    THUMB_DIR,
    VIDEO_DIR,
    VIDEO_EXTENSIONS,
    ensure_directories,
    find_ffmpeg,
    find_ffprobe,
)
from app.database import DatabaseManager
from app.models import MediaItem

ProgressCallback = Callable[[float, str], None]

AUDIO_FORMAT_PROFILES: dict[str, dict[str, str]] = {
    "mp3_320": {
        "label": "MP3 · 320kbps 极高音质",
        "ext": ".mp3",
        "codec": "libmp3lame",
        "bitrate": "320k",
    },
    "flac": {
        "label": "FLAC · 真无损压缩",
        "ext": ".flac",
        "codec": "flac",
        "bitrate": "",
    },
    "wav": {
        "label": "WAV · 无损 PCM",
        "ext": ".wav",
        "codec": "pcm_s16le",
        "bitrate": "",
    },
    "m4a": {
        "label": "M4A · AAC 256kbps",
        "ext": ".m4a",
        "codec": "aac",
        "bitrate": "256k",
    },
    "ogg": {
        "label": "OGG · Vorbis 高音质",
        "ext": ".ogg",
        "codec": "libvorbis",
        "bitrate": "256k",
    },
    "copy": {
        "label": "原音轨直出 · 零损流复制",
        "ext": ".m4a",
        "codec": "copy",
        "bitrate": "",
    },
}


def _subprocess_creationflags() -> int:
    if os.name == "nt":
        return subprocess.CREATE_NO_WINDOW
    return 0


def probe_media(file_path: str | Path) -> dict[str, object]:
    path = Path(file_path)
    ext = path.suffix.lower()
    media_type = "video" if ext in VIDEO_EXTENSIONS else "audio"
    file_size = path.stat().st_size if path.exists() else 0

    meta: dict[str, object] = {
        "media_type": media_type,
        "duration": 0.0,
        "file_size": file_size,
        "width": 0,
        "height": 0,
        "codec": ext.lstrip("."),
        "audio_codec": "",
        "bitrate": 0,
        "title": path.stem,
        "artist": "",
    }

    ffprobe = find_ffprobe()
    if not ffprobe or not path.exists():
        return meta

    cmd = [
        ffprobe,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=_subprocess_creationflags(),
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return meta
        info = json.loads(proc.stdout)
    except Exception:
        return meta

    fmt = info.get("format") or {}
    streams = info.get("streams") or []

    try:
        meta["duration"] = float(fmt.get("duration") or 0.0)
    except (TypeError, ValueError):
        pass

    try:
        meta["bitrate"] = int(fmt.get("bit_rate") or 0)
    except (TypeError, ValueError):
        pass

    tags = fmt.get("tags") or {}
    lower_tags = {str(k).lower(): str(v) for k, v in tags.items() if v}
    if lower_tags.get("title"):
        meta["title"] = lower_tags["title"]
    if lower_tags.get("artist"):
        meta["artist"] = lower_tags["artist"]

    has_real_video = False
    for st in streams:
        ctype = st.get("codec_type")
        if ctype == "video":
            disp = st.get("disposition") or {}
            if disp.get("attached_pic"):
                continue
            has_real_video = True
            meta["width"] = int(st.get("width") or 0)
            meta["height"] = int(st.get("height") or 0)
            if st.get("codec_name"):
                meta["codec"] = str(st["codec_name"])
        elif ctype == "audio":
            if st.get("codec_name"):
                meta["audio_codec"] = str(st["codec_name"])
                if not has_real_video:
                    meta["codec"] = str(st["codec_name"])
            if not meta["bitrate"] and st.get("bit_rate"):
                try:
                    meta["bitrate"] = int(st["bit_rate"])
                except (TypeError, ValueError):
                    pass

    if ext in AUDIO_EXTENSIONS:
        meta["media_type"] = "audio"
    elif has_real_video:
        meta["media_type"] = "video"
    else:
        meta["media_type"] = "audio"

    return meta


def generate_thumbnail(file_path: str | Path, media_type: str, duration: float = 0.0) -> str:
    ensure_directories()
    path = Path(file_path)
    ffmpeg = find_ffmpeg()
    if not ffmpeg or not path.exists():
        return ""

    key = hashlib.md5(f"{path.resolve()}_{path.stat().st_mtime_ns}".encode("utf-8")).hexdigest()[:16]
    thumb_path = THUMB_DIR / f"{key}.jpg"
    if thumb_path.exists() and thumb_path.stat().st_size > 0:
        return str(thumb_path)

    if media_type == "video":
        seek_sec = min(max(duration * 0.18, 0.5), 10.0) if duration > 1.0 else 0.0
        cmd = [
            ffmpeg,
            "-y",
            "-ss",
            f"{seek_sec:.2f}",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-vf",
            "scale=480:-2:flags=lanczos",
            "-q:v",
            "3",
            str(thumb_path),
        ]
    else:
        # Try extracting embedded cover art from audio file
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(path),
            "-an",
            "-map",
            "0:v:0",
            "-frames:v",
            "1",
            "-vf",
            "scale=400:-2:flags=lanczos",
            "-q:v",
            "3",
            str(thumb_path),
        ]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            timeout=15,
            creationflags=_subprocess_creationflags(),
        )
        if proc.returncode == 0 and thumb_path.exists() and thumb_path.stat().st_size > 0:
            return str(thumb_path)
        if thumb_path.exists():
            thumb_path.unlink(missing_ok=True)
    except Exception:
        thumb_path.unlink(missing_ok=True)
    return ""


def _unique_output_path(directory: Path, stem: str, ext: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    safe_stem = "".join(c if c not in r'\/:*?"<>|' else "_" for c in stem).strip() or "output"
    candidate = directory / f"{safe_stem}{ext}"
    idx = 1
    while candidate.exists():
        candidate = directory / f"{safe_stem}_{idx}{ext}"
        idx += 1
    return candidate


def _run_ffmpeg_with_progress(
    cmd: list[str],
    total_duration: float,
    progress_cb: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> None:
    full_cmd = [cmd[0], "-hide_banner", "-loglevel", "error", "-progress", "pipe:1", "-nostats", *cmd[1:]]
    proc = subprocess.Popen(
        full_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=_subprocess_creationflags(),
    )

    try:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            if cancel_event and cancel_event.is_set():
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise RuntimeError("任务已取消")

            line = raw_line.strip()
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                val = line.split("=", 1)[1]
                try:
                    # FFmpeg reports microseconds for out_time_us and out_time_ms
                    elapsed_sec = int(val) / 1_000_000.0
                    if total_duration > 0 and progress_cb:
                        pct = min(99.0, max(0.0, (elapsed_sec / total_duration) * 100.0))
                        progress_cb(pct, f"处理中 {pct:.1f}%")
                except ValueError:
                    pass
            elif line == "progress=end" and progress_cb:
                progress_cb(100.0, "处理完成")

        _, stderr = proc.communicate()
        if proc.returncode != 0:
            err_msg = (stderr or "").strip() or f"FFmpeg 退出码 {proc.returncode}"
            raise RuntimeError(err_msg)
    finally:
        if proc.poll() is None:
            proc.kill()


def extract_audio(
    input_path: str | Path,
    *,
    format_key: str = "mp3_320",
    output_dir: Path | None = None,
    custom_stem: str | None = None,
    progress_cb: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> Path:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("未检测到 FFmpeg，请先安装 FFmpeg 或将其加入环境变量。")

    src = Path(input_path)
    if not src.exists():
        raise FileNotFoundError(f"源文件不存在：{src}")

    ensure_directories()
    meta = probe_media(src)
    duration = float(meta.get("duration") or 0.0)
    profile = AUDIO_FORMAT_PROFILES.get(format_key, AUDIO_FORMAT_PROFILES["mp3_320"])

    out_dir = output_dir or AUDIO_DIR
    stem = custom_stem or src.stem
    ext = profile["ext"]

    if format_key == "copy":
        acodec = str(meta.get("audio_codec") or "").lower()
        codec_ext_map = {
            "aac": ".m4a",
            "mp3": ".mp3",
            "opus": ".opus",
            "vorbis": ".ogg",
            "flac": ".flac",
            "pcm_s16le": ".wav",
        }
        ext = codec_ext_map.get(acodec, ".m4a")

    out_path = _unique_output_path(out_dir, stem, ext)

    cmd = [ffmpeg, "-y", "-i", str(src), "-vn"]
    if format_key == "mp3_320":
        cmd += ["-c:a", "libmp3lame", "-b:a", "320k", "-q:a", "0", "-id3v2_version", "3"]
    elif format_key == "flac":
        cmd += ["-c:a", "flac", "-compression_level", "5"]
    elif format_key == "wav":
        cmd += ["-c:a", "pcm_s16le"]
    elif format_key == "m4a":
        cmd += ["-c:a", "aac", "-b:a", "256k"]
    elif format_key == "ogg":
        cmd += ["-c:a", "libvorbis", "-q:a", "7"]
    elif format_key == "copy":
        cmd += ["-c:a", "copy"]
    else:
        cmd += ["-c:a", "libmp3lame", "-b:a", "320k"]

    cmd.append(str(out_path))
    if progress_cb:
        progress_cb(1.0, "正在提取音频...")

    try:
        _run_ffmpeg_with_progress(cmd, duration, progress_cb, cancel_event)
    except Exception:
        out_path.unlink(missing_ok=True)
        raise

    return out_path


def compress_video(
    input_path: str | Path,
    *,
    crf: int = 24,
    max_height: int = 0,
    video_codec: str = "libx264",
    audio_bitrate: str = "192k",
    preset: str = "medium",
    output_dir: Path | None = None,
    progress_cb: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> Path:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("未检测到 FFmpeg，请先安装 FFmpeg 或将其加入环境变量。")

    src = Path(input_path)
    if not src.exists():
        raise FileNotFoundError(f"源文件不存在：{src}")

    ensure_directories()
    meta = probe_media(src)
    duration = float(meta.get("duration") or 0.0)
    src_height = int(meta.get("height") or 0)

    out_dir = output_dir or VIDEO_DIR
    suffix_tag = f"_compressed_{max_height}p" if max_height > 0 else f"_compressed_crf{crf}"
    out_path = _unique_output_path(out_dir, f"{src.stem}{suffix_tag}", ".mp4")

    cmd = [ffmpeg, "-y", "-i", str(src)]

    # Video filters: only downscale if source exceeds target height, keeping dimensions even
    if max_height > 0 and (src_height == 0 or src_height > max_height):
        cmd += ["-vf", f"scale=-2:'min({max_height},ih)'"]
    else:
        cmd += ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2"]

    cmd += [
        "-c:v",
        video_codec,
        "-crf",
        str(crf),
        "-preset",
        preset,
        "-pix_fmt",
        "yuv420p",
    ]
    if video_codec == "libx265":
        cmd += ["-tag:v", "hvc1"]

    if audio_bitrate == "copy":
        cmd += ["-c:a", "copy"]
    else:
        cmd += ["-c:a", "aac", "-b:a", audio_bitrate]

    cmd += ["-movflags", "+faststart", str(out_path)]

    if progress_cb:
        progress_cb(1.0, "正在压缩视频...")

    try:
        _run_ffmpeg_with_progress(cmd, duration, progress_cb, cancel_event)
    except Exception:
        out_path.unlink(missing_ok=True)
        raise

    return out_path


def import_media_to_db(
    db: DatabaseManager,
    file_path: str | Path,
    *,
    title: str | None = None,
    category: str | None = None,
    artist: str = "",
    source_url: str = "",
    platform: str = "本地导入",
    thumbnail_path: str = "",
    tag_names: list[str] | None = None,
    notes: str = "",
) -> MediaItem:
    path = Path(file_path).resolve()
    meta = probe_media(path)
    media_type = str(meta["media_type"])
    duration = float(meta["duration"])

    thumb = thumbnail_path
    if not thumb or not Path(thumb).exists():
        thumb = generate_thumbnail(path, media_type, duration)

    final_category = category or ("MV视频" if media_type == "video" else "氛围配乐")
    final_title = (title or str(meta["title"]) or path.stem).strip()
    final_artist = artist or str(meta.get("artist") or "")

    return db.upsert_media(
        title=final_title,
        file_path=str(path),
        media_type=media_type,
        category=final_category,
        artist=final_artist,
        source_url=source_url,
        platform=platform,
        duration=duration,
        file_size=int(meta["file_size"]),
        width=int(meta["width"]),
        height=int(meta["height"]),
        codec=str(meta["codec"]),
        bitrate=int(meta["bitrate"]),
        thumbnail_path=thumb,
        notes=notes,
        tag_names=tag_names,
    )
