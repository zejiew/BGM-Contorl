from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Tag:
    id: int
    name: str
    bg_color: str = "#FCE4EC"
    text_color: str = "#C2185B"
    usage_count: int = 0


@dataclass
class MediaItem:
    id: int
    title: str
    file_path: str
    media_type: str  # "audio" | "video"
    category: str = "未分类"
    artist: str = ""
    source_url: str = ""
    platform: str = "本地导入"
    duration: float = 0.0
    file_size: int = 0
    width: int = 0
    height: int = 0
    codec: str = ""
    bitrate: int = 0
    thumbnail_path: str = ""
    notes: str = ""
    created_at: str = ""
    tags: list[Tag] = field(default_factory=list)

    @property
    def duration_text(self) -> str:
        total = max(0, int(round(self.duration)))
        h, rem = divmod(total, 3600)
        m, s = divmod(rem, 60)
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"

    @property
    def size_text(self) -> str:
        size = float(self.file_size)
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024 or unit == "GB":
                return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
            size /= 1024
        return "0 B"

    @property
    def resolution_text(self) -> str:
        if self.media_type == "video" and self.width > 0 and self.height > 0:
            return f"{self.width}×{self.height}"
        if self.bitrate > 0:
            return f"{self.bitrate // 1000} kbps"
        return self.codec.upper() if self.codec else ("MV" if self.media_type == "video" else "BGM")


@dataclass
class VideoFormatOption:
    format_id: str
    label: str
    ext: str = ""
    height: int = 0
    filesize: int = 0
    vcodec: str = ""
    acodec: str = ""
    is_audio_only: bool = False


@dataclass
class ProbedVideoInfo:
    url: str
    title: str
    uploader: str = ""
    platform: str = ""
    duration: float = 0.0
    thumbnail_url: str = ""
    formats: list[VideoFormatOption] = field(default_factory=list)
