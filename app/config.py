from __future__ import annotations

import shutil
import sys
from pathlib import Path

APP_NAME = "樱音 · 配乐管理器"
APP_SUBTITLE = "BGM & MV 本地工坊"
APP_SIGNATURE = "构建by星汐&zejiew"

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    RESOURCE_DIR = BASE_DIR

DATA_DIR = BASE_DIR / "data"
BROWSER_PROFILE_DIR = DATA_DIR / "browser_profile"
LIBRARY_DIR = BASE_DIR / "library"
VIDEO_DIR = LIBRARY_DIR / "videos"
AUDIO_DIR = LIBRARY_DIR / "audio"
THUMB_DIR = LIBRARY_DIR / "thumbnails"
DB_PATH = DATA_DIR / "library.db"


def get_resource_path(relative_path: str) -> Path:
    candidate = RESOURCE_DIR / relative_path
    if candidate.exists():
        return candidate
    return BASE_DIR / relative_path

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".flv", ".webm", ".m4v", ".ts"}
AUDIO_EXTENSIONS = {".mp3", ".flac", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".wma"}
MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS

DEFAULT_CATEGORIES = [
    "氛围配乐",
    "人声BGM",
    "纯音乐",
    "MV视频",
    "影视原声",
    "短视频素材",
    "未分类",
]

# (name, soft background hex, text hex)
DEFAULT_TAGS: list[tuple[str, str, str]] = [
    ("伤感", "#FCE4EC", "#C2185B"),
    ("EMO", "#F3E5F5", "#7B1FA2"),
    ("治愈", "#E8F5E9", "#2E7D32"),
    ("轻快", "#FFF3E0", "#EF6C00"),
    ("燃向", "#FFEBEE", "#C62828"),
    ("浪漫", "#FFF0F5", "#D81B60"),
    ("古风", "#FBE9E7", "#BF360C"),
    ("日系", "#E3F2FD", "#1565C0"),
    ("赛博", "#EDE7F6", "#4527A0"),
    ("悬疑", "#ECEFF1", "#455A64"),
    ("纯音乐", "#E0F2F1", "#00695C"),
    ("Lo-Fi", "#FFF8E1", "#F57F17"),
]

TAG_COLOR_PRESETS: list[tuple[str, str, str]] = [
    ("樱花粉", "#FCE4EC", "#C2185B"),
    ("蜜桃粉", "#FFE4EC", "#D81B60"),
    ("薰衣草", "#F3E5F5", "#7B1FA2"),
    ("奶油杏", "#FFF3E0", "#E65100"),
    ("薄荷绿", "#E8F5E9", "#2E7D32"),
    ("晴空蓝", "#E3F2FD", "#1565C0"),
    ("海盐青", "#E0F2F1", "#00695C"),
    ("柔雾灰", "#F2EEF0", "#5D4B54"),
]


def ensure_directories() -> None:
    for d in (DATA_DIR, BROWSER_PROFILE_DIR, LIBRARY_DIR, VIDEO_DIR, AUDIO_DIR, THUMB_DIR):
        d.mkdir(parents=True, exist_ok=True)


def find_ffmpeg() -> str | None:
    for folder in (BASE_DIR / "bin", RESOURCE_DIR / "bin", BASE_DIR):
        for name in ("ffmpeg.exe", "ffmpeg"):
            cand = folder / name
            if cand.exists():
                return str(cand)
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def find_ffprobe() -> str | None:
    for folder in (BASE_DIR / "bin", RESOURCE_DIR / "bin", BASE_DIR):
        for name in ("ffprobe.exe", "ffprobe"):
            cand = folder / name
            if cand.exists():
                return str(cand)
    path = shutil.which("ffprobe")
    if path:
        return path
    ffmpeg = find_ffmpeg()
    if ffmpeg:
        candidate = Path(ffmpeg).with_name("ffprobe.exe" if Path(ffmpeg).suffix.lower() == ".exe" else "ffprobe")
        if candidate.exists():
            return str(candidate)
    return None
