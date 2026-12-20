from __future__ import annotations

import hashlib
import threading
import urllib.request
from pathlib import Path
from typing import Callable

from app.config import AUDIO_DIR, THUMB_DIR, VIDEO_DIR, ensure_directories, find_ffmpeg
from app.models import ProbedVideoInfo, VideoFormatOption

DownloadProgressCallback = Callable[[float, str, str, str], None]


class DownloadCancelledError(Exception):
    pass


def detect_platform(url: str) -> str:
    lower = url.lower()
    if "douyin.com" in lower or "iesdouyin.com" in lower:
        return "抖音"
    if "bilibili.com" in lower or "b23.tv" in lower:
        return "B站"
    if "youtube.com" in lower or "youtu.be" in lower:
        return "YouTube"
    if "xiaohongshu.com" in lower or "xhslink.com" in lower:
        return "小红书"
    if "kuaishou.com" in lower:
        return "快手"
    if "music.163.com" in lower:
        return "网易云"
    if "soundcloud.com" in lower:
        return "SoundCloud"
    return "在线下载"


def _format_speed(speed: float | None) -> str:
    if not speed or speed <= 0:
        return "--"
    val = float(speed)
    for unit in ("B/s", "KB/s", "MB/s", "GB/s"):
        if val < 1024 or unit == "GB/s":
            return f"{val:.1f} {unit}"
        val /= 1024
    return "--"


def _format_eta(eta: float | int | None) -> str:
    if eta is None:
        return "--"
    sec = max(0, int(eta))
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def _format_size(size: int | float | None) -> str:
    if not size or size <= 0:
        return ""
    val = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024 or unit == "GB":
            return f"{val:.1f}{unit}"
        val /= 1024
    return ""


def _build_common_opts(
    cookies_from_browser: str = "",
    cookie_file: str = "",
) -> dict[str, object]:
    opts: dict[str, object] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "nocheckcertificate": True,
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            )
        },
    }
    ffmpeg = find_ffmpeg()
    if ffmpeg:
        opts["ffmpeg_location"] = str(Path(ffmpeg).parent)
    if cookie_file and Path(cookie_file).exists():
        opts["cookiefile"] = cookie_file
    elif cookies_from_browser and cookies_from_browser != "none":
        opts["cookiesfrombrowser"] = (cookies_from_browser,)
    return opts


def probe_url(
    url: str,
    *,
    cookies_from_browser: str = "",
    cookie_file: str = "",
) -> ProbedVideoInfo:
    import yt_dlp  # type: ignore

    opts = _build_common_opts(cookies_from_browser, cookie_file)
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url.strip(), download=False)
        if not info:
            raise RuntimeError("无法解析该链接的视频信息")
        if "entries" in info and info["entries"]:
            info = next((e for e in info["entries"] if e), info)

    raw_formats = info.get("formats") or []
    options: list[VideoFormatOption] = [
        VideoFormatOption(format_id="preset:best", label="最佳画质（自动合并最高清）"),
    ]

    # Collect distinct video heights with best bitrate/codec per resolution
    best_by_height: dict[int, dict[str, object]] = {}
    for f in raw_formats:
        vcodec = str(f.get("vcodec") or "none")
        height = int(f.get("height") or 0)
        if vcodec == "none" or height <= 0:
            continue
        tbr = float(f.get("tbr") or f.get("vbr") or 0.0)
        prev = best_by_height.get(height)
        if not prev or tbr > float(prev.get("tbr") or prev.get("vbr") or 0.0):
            best_by_height[height] = f

    for height in sorted(best_by_height.keys(), reverse=True):
        f = best_by_height[height]
        fid = str(f.get("format_id") or "")
        ext = str(f.get("ext") or "mp4")
        fps = int(f.get("fps") or 0)
        fps_str = f"{fps}fps" if fps >= 50 else ""
        size = int(f.get("filesize") or f.get("filesize_approx") or 0)
        size_str = f" · ~{_format_size(size)}" if size else ""
        vcodec = str(f.get("vcodec") or "").split(".")[0]
        acodec = str(f.get("acodec") or "none")
        codec_str = f" ({vcodec})" if vcodec and vcodec != "none" else ""
        label = f"{height}P {fps_str}{codec_str}{size_str}".replace("  ", " ").strip()
        options.append(
            VideoFormatOption(
                format_id=f"exact:{fid}" if acodec != "none" else f"exact:{fid}+bestaudio/best",
                label=label,
                ext=ext,
                height=height,
                filesize=size,
                vcodec=vcodec,
                acodec=acodec,
                is_audio_only=False,
            )
        )

    options.extend(
        [
            VideoFormatOption(
                format_id="preset:audio_mp3",
                label="仅下载音频 · MP3 320kbps",
                ext="mp3",
                is_audio_only=True,
            ),
            VideoFormatOption(
                format_id="preset:audio_flac",
                label="仅下载音频 · FLAC 无损",
                ext="flac",
                is_audio_only=True,
            ),
            VideoFormatOption(
                format_id="preset:audio_wav",
                label="仅下载音频 · WAV 无损",
                ext="wav",
                is_audio_only=True,
            ),
        ]
    )

    return ProbedVideoInfo(
        url=url.strip(),
        title=str(info.get("title") or "未命名媒体"),
        uploader=str(info.get("uploader") or info.get("channel") or ""),
        platform=detect_platform(url),
        duration=float(info.get("duration") or 0.0),
        thumbnail_url=str(info.get("thumbnail") or ""),
        formats=options,
    )


def _download_thumbnail_to_cache(thumb_url: str) -> str:
    if not thumb_url:
        return ""
    ensure_directories()
    key = hashlib.md5(thumb_url.encode("utf-8")).hexdigest()[:16]
    dest = THUMB_DIR / f"web_{key}.jpg"
    if dest.exists() and dest.stat().st_size > 0:
        return str(dest)
    try:
        req = urllib.request.Request(
            thumb_url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = resp.read()
        if data:
            dest.write_bytes(data)
            return str(dest)
    except Exception:
        pass
    return ""


def download_media(
    url: str,
    *,
    quality_spec: str = "preset:best",
    cookies_from_browser: str = "",
    cookie_file: str = "",
    progress_cb: DownloadProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, str]:
    """Download video/audio via yt-dlp and return metadata dict with local file_path."""
    import yt_dlp  # type: ignore

    ensure_directories()
    is_audio_mode = quality_spec in ("preset:audio_mp3", "preset:audio_flac", "preset:audio_wav")
    target_dir = AUDIO_DIR if is_audio_mode else VIDEO_DIR

    opts = _build_common_opts(cookies_from_browser, cookie_file)
    opts["outtmpl"] = str(target_dir / "%(title).120B [%(id)s].%(ext)s")
    opts["restrictfilenames"] = False
    opts["windowsfilenames"] = True

    if quality_spec == "preset:best":
        opts["format"] = "bestvideo+bestaudio/best"
        opts["merge_output_format"] = "mp4"
    elif quality_spec == "preset:1080p":
        opts["format"] = "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best"
        opts["merge_output_format"] = "mp4"
    elif quality_spec == "preset:720p":
        opts["format"] = "bestvideo[height<=720]+bestaudio/best[height<=720]/best"
        opts["merge_output_format"] = "mp4"
    elif quality_spec == "preset:480p":
        opts["format"] = "bestvideo[height<=480]+bestaudio/best[height<=480]/best"
        opts["merge_output_format"] = "mp4"
    elif quality_spec == "preset:audio_mp3":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"}
        ]
    elif quality_spec == "preset:audio_flac":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "flac", "preferredquality": "0"}
        ]
    elif quality_spec == "preset:audio_wav":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "wav", "preferredquality": "0"}
        ]
    elif quality_spec.startswith("exact:"):
        opts["format"] = quality_spec[len("exact:") :]
        opts["merge_output_format"] = "mp4"
    else:
        opts["format"] = "bestvideo+bestaudio/best"
        opts["merge_output_format"] = "mp4"

    final_files: list[str] = []

    def _progress_hook(d: dict[str, object]) -> None:
        if cancel_event and cancel_event.is_set():
            raise DownloadCancelledError("下载已取消")
        status = str(d.get("status") or "")
        if status == "downloading":
            total = float(d.get("total_bytes") or d.get("total_bytes_estimate") or 0.0)
            downloaded = float(d.get("downloaded_bytes") or 0.0)
            pct = (downloaded / total * 100.0) if total > 0 else 0.0
            speed = _format_speed(d.get("speed") if isinstance(d.get("speed"), (int, float)) else None)
            eta = _format_eta(d.get("eta") if isinstance(d.get("eta"), (int, float)) else None)
            if progress_cb:
                progress_cb(min(98.0, pct), speed, eta, f"下载中 {pct:.1f}%")
        elif status == "finished":
            fname = d.get("filename")
            if isinstance(fname, str):
                final_files.append(fname)
            if progress_cb:
                progress_cb(99.0, "--", "00:00", "合并 / 转码处理中...")

    def _postprocessor_hook(d: dict[str, object]) -> None:
        if cancel_event and cancel_event.is_set():
            raise DownloadCancelledError("下载已取消")
        if d.get("status") == "finished":
            info_dict = d.get("info_dict")
            if isinstance(info_dict, dict):
                fp = info_dict.get("filepath")
                if isinstance(fp, str):
                    final_files.append(fp)

    opts["progress_hooks"] = [_progress_hook]
    opts["postprocessor_hooks"] = [_postprocessor_hook]

    if progress_cb:
        progress_cb(0.0, "--", "--", "正在连接解析...")

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url.strip(), download=True)
        if not info:
            raise RuntimeError("下载未能返回媒体信息")
        if "entries" in info and info["entries"]:
            info = next((e for e in info["entries"] if e), info)

        # Resolve final file path cleanly
        resolved_path = ""
        req_downloads = info.get("requested_downloads") or []
        for rd in req_downloads:
            fp = rd.get("filepath")
            if fp and Path(fp).exists():
                resolved_path = str(Path(fp).resolve())
                break

        if not resolved_path:
            for fp in reversed(final_files):
                if Path(fp).exists():
                    resolved_path = str(Path(fp).resolve())
                    break

        if not resolved_path:
            prepared = Path(ydl.prepare_filename(info))
            if prepared.exists():
                resolved_path = str(prepared.resolve())
            else:
                for ext in (".mp4", ".mkv", ".mp3", ".flac", ".wav", ".m4a", ".webm"):
                    cand = prepared.with_suffix(ext)
                    if cand.exists():
                        resolved_path = str(cand.resolve())
                        break

    if not resolved_path or not Path(resolved_path).exists():
        raise RuntimeError("下载完成但未找到本地输出文件")

    thumb_local = _download_thumbnail_to_cache(str(info.get("thumbnail") or ""))

    if progress_cb:
        progress_cb(100.0, "--", "00:00", "下载完成")

    return {
        "file_path": resolved_path,
        "title": str(info.get("title") or Path(resolved_path).stem),
        "artist": str(info.get("uploader") or info.get("channel") or ""),
        "platform": detect_platform(url),
        "source_url": url.strip(),
        "thumbnail_path": thumb_local,
    }
