from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import VIDEO_EXTENSIONS
from app.database import DatabaseManager
from app.models import MediaItem
from app.services.ffmpeg_service import (
    AUDIO_FORMAT_PROFILES,
    compress_video,
    extract_audio,
    import_media_to_db,
)
from app.ui.theme import PALETTE, svg_icon


def _fmt_mb(size_bytes: int) -> str:
    return f"{size_bytes / (1024 * 1024):.2f} MB"


class BatchAudioWorker(QThread):
    progress = Signal(int, int, float, str)  # idx, total, pct, message
    completed = Signal(list)
    failed = Signal(str)

    def __init__(
        self,
        db: DatabaseManager,
        files: list[str],
        format_key: str,
        auto_import: bool,
        category: str,
    ) -> None:
        super().__init__()
        self.db = db
        self.files = files
        self.format_key = format_key
        self.auto_import = auto_import
        self.category = category
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        outputs: list[str] = []
        total = len(self.files)
        try:
            for idx, fp in enumerate(self.files, start=1):
                if self.cancel_event.is_set():
                    raise RuntimeError("转换已取消")
                name = Path(fp).name
                out_path = extract_audio(
                    fp,
                    format_key=self.format_key,
                    progress_cb=lambda pct, st, i=idx, n=name: self.progress.emit(i, total, pct, f"{n} · {st}"),
                    cancel_event=self.cancel_event,
                )
                outputs.append(str(out_path))
                if self.auto_import:
                    import_media_to_db(
                        self.db,
                        out_path,
                        category=self.category,
                        platform="音频提取",
                    )
            self.completed.emit(outputs)
        except Exception as exc:
            self.failed.emit(str(exc))


class BatchCompressWorker(QThread):
    progress = Signal(int, int, float, str)
    completed = Signal(list)  # list of (src, dst, src_size, dst_size)
    failed = Signal(str)

    def __init__(
        self,
        db: DatabaseManager,
        files: list[str],
        *,
        crf: int,
        max_height: int,
        video_codec: str,
        audio_bitrate: str,
        auto_import: bool,
        category: str,
    ) -> None:
        super().__init__()
        self.db = db
        self.files = files
        self.crf = crf
        self.max_height = max_height
        self.video_codec = video_codec
        self.audio_bitrate = audio_bitrate
        self.auto_import = auto_import
        self.category = category
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        results: list[tuple[str, str, int, int]] = []
        total = len(self.files)
        try:
            for idx, fp in enumerate(self.files, start=1):
                if self.cancel_event.is_set():
                    raise RuntimeError("压缩已取消")
                src = Path(fp)
                src_size = src.stat().st_size if src.exists() else 0
                out_path = compress_video(
                    src,
                    crf=self.crf,
                    max_height=self.max_height,
                    video_codec=self.video_codec,
                    audio_bitrate=self.audio_bitrate,
                    progress_cb=lambda pct, st, i=idx, n=src.name: self.progress.emit(
                        i, total, pct, f"{n} · {st}"
                    ),
                    cancel_event=self.cancel_event,
                )
                dst_size = out_path.stat().st_size if out_path.exists() else 0
                results.append((str(src), str(out_path), src_size, dst_size))
                if self.auto_import:
                    import_media_to_db(
                        self.db,
                        out_path,
                        category=self.category,
                        platform="视频压缩",
                    )
            self.completed.emit(results)
        except Exception as exc:
            self.failed.emit(str(exc))


class ConverterView(QWidget):
    library_changed = Signal()
    status_message = Signal(str)

    def __init__(self, db: DatabaseManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db = db
        self._audio_worker: BatchAudioWorker | None = None
        self._comp_worker: BatchCompressWorker | None = None
        self._build_ui()
        self.refresh_metadata()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 14)
        root.setSpacing(14)

        title = QLabel("转码与压缩工坊")
        title.setProperty("class", "PageTitle")
        desc = QLabel("一键将视频无损转为 MP3 / FLAC / WAV 等音频格式，或高效压缩视频体积")
        desc.setProperty("class", "PageDesc")
        root.addWidget(title)
        root.addWidget(desc)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_audio_tab(), "  一键视频转音频（无损 / MP3）  ")
        self.tabs.addTab(self._build_compress_tab(), "  视频压缩瘦身  ")
        root.addWidget(self.tabs, 1)

    # ---------- Tab 1: Video -> Audio ----------
    def _build_audio_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(14)

        top_btns = QHBoxLayout()
        lbl = QLabel("待转换文件列表（支持批量视频转 MP3 / FLAC / WAV）")
        lbl.setProperty("class", "SectionTitle")
        top_btns.addWidget(lbl)
        top_btns.addStretch(1)

        add_disk = QPushButton("添加本地视频")
        add_disk.setProperty("class", "SoftBtn")
        add_disk.setCursor(Qt.CursorShape.PointingHandCursor)
        add_disk.clicked.connect(lambda: self._add_files_from_disk(self.audio_list))
        top_btns.addWidget(add_disk)

        add_lib = QPushButton("从 MV 库导入全部")
        add_lib.setProperty("class", "GhostBtn")
        add_lib.setCursor(Qt.CursorShape.PointingHandCursor)
        add_lib.clicked.connect(lambda: self._add_videos_from_library(self.audio_list))
        top_btns.addWidget(add_lib)

        clear_btn = QPushButton("清空列表")
        clear_btn.setProperty("class", "DangerGhostBtn")
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        clear_btn.clicked.connect(self.audio_list.clear if hasattr(self, "audio_list") else lambda: None)
        top_btns.addWidget(clear_btn)
        lay.addLayout(top_btns)

        self.audio_list = QListWidget()
        self.audio_list.setMinimumHeight(140)
        clear_btn.clicked.disconnect()
        clear_btn.clicked.connect(self.audio_list.clear)
        lay.addWidget(self.audio_list, 1)

        # Options card
        opt_box = QFrame()
        opt_box.setObjectName("SubCard")
        opt_box.setStyleSheet(
            f"QFrame#SubCard {{ background: #FFF9FB; border: 1px solid {PALETTE['border']}; border-radius: 12px; }}"
        )
        opt_lay = QHBoxLayout(opt_box)
        opt_lay.setContentsMargins(16, 14, 16, 14)
        opt_lay.setSpacing(16)

        fmt_col = QVBoxLayout()
        fmt_col.addWidget(QLabel("输出音频格式"))
        self.audio_fmt_combo = QComboBox()
        for k, prof in AUDIO_FORMAT_PROFILES.items():
            self.audio_fmt_combo.addItem(prof["label"], k)
        fmt_col.addWidget(self.audio_fmt_combo)
        opt_lay.addLayout(fmt_col, 2)

        cat_col = QVBoxLayout()
        cat_col.addWidget(QLabel("入库分类"))
        self.audio_cat_combo = QComboBox()
        cat_col.addWidget(self.audio_cat_combo)
        opt_lay.addLayout(cat_col, 1)

        self.audio_auto_import = QCheckBox("转换后自动加入 BGM 配乐库")
        self.audio_auto_import.setChecked(True)
        opt_lay.addWidget(self.audio_auto_import)
        lay.addWidget(opt_box)

        # Progress & actions
        self.audio_pbar = QProgressBar()
        self.audio_pbar.setRange(0, 100)
        lay.addWidget(self.audio_pbar)

        act_row = QHBoxLayout()
        self.audio_status = QLabel("就绪：选择视频后即可一键转为高音质 MP3 / 真无损 FLAC / WAV")
        self.audio_status.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 12px;")
        act_row.addWidget(self.audio_status, 1)

        self.audio_cancel_btn = QPushButton("取消")
        self.audio_cancel_btn.setProperty("class", "DangerGhostBtn")
        self.audio_cancel_btn.setVisible(False)
        self.audio_cancel_btn.clicked.connect(self._cancel_audio)
        act_row.addWidget(self.audio_cancel_btn)

        self.audio_start_btn = QPushButton(" 一键开始转换")
        self.audio_start_btn.setProperty("class", "PrimaryBtn")
        self.audio_start_btn.setIcon(svg_icon("music", color="#FFFFFF", size=15))
        self.audio_start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.audio_start_btn.clicked.connect(self._start_audio_batch)
        act_row.addWidget(self.audio_start_btn)
        lay.addLayout(act_row)

        return page

    # ---------- Tab 2: Video Compression ----------
    def _build_compress_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(14)

        top_btns = QHBoxLayout()
        lbl = QLabel("待压缩视频列表")
        lbl.setProperty("class", "SectionTitle")
        top_btns.addWidget(lbl)
        top_btns.addStretch(1)

        add_disk = QPushButton("添加本地视频")
        add_disk.setProperty("class", "SoftBtn")
        add_disk.setCursor(Qt.CursorShape.PointingHandCursor)
        add_disk.clicked.connect(lambda: self._add_files_from_disk(self.comp_list))
        top_btns.addWidget(add_disk)

        add_lib = QPushButton("从 MV 库导入全部")
        add_lib.setProperty("class", "GhostBtn")
        add_lib.setCursor(Qt.CursorShape.PointingHandCursor)
        add_lib.clicked.connect(lambda: self._add_videos_from_library(self.comp_list))
        top_btns.addWidget(add_lib)

        clear_btn = QPushButton("清空列表")
        clear_btn.setProperty("class", "DangerGhostBtn")
        clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        top_btns.addWidget(clear_btn)
        lay.addLayout(top_btns)

        self.comp_list = QListWidget()
        self.comp_list.setMinimumHeight(120)
        clear_btn.clicked.connect(self.comp_list.clear)
        lay.addWidget(self.comp_list, 1)

        # Compression Settings Card
        cfg = QFrame()
        cfg.setObjectName("SubCard")
        cfg.setStyleSheet(
            f"QFrame#SubCard {{ background: #FFF9FB; border: 1px solid {PALETTE['border']}; border-radius: 12px; }}"
        )
        cfg_lay = QVBoxLayout(cfg)
        cfg_lay.setContentsMargins(16, 14, 16, 14)
        cfg_lay.setSpacing(12)

        row1 = QHBoxLayout()
        row1.setSpacing(14)

        preset_col = QVBoxLayout()
        preset_col.addWidget(QLabel("压缩档位预设"))
        self.preset_combo = QComboBox()
        self.preset_combo.addItem("轻度压缩（画质几乎无损 · CRF 20）", 20)
        self.preset_combo.addItem("均衡推荐（画质与体积兼顾 · CRF 24）", 24)
        self.preset_combo.addItem("高压缩率（节省大量空间 · CRF 28）", 28)
        self.preset_combo.setCurrentIndex(1)
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        preset_col.addWidget(self.preset_combo)
        row1.addLayout(preset_col, 2)

        res_col = QVBoxLayout()
        res_col.addWidget(QLabel("目标分辨率"))
        self.res_combo = QComboBox()
        self.res_combo.addItem("保持原分辨率", 0)
        self.res_combo.addItem("限制最高 1080P", 1080)
        self.res_combo.addItem("限制最高 720P", 720)
        self.res_combo.addItem("限制最高 480P", 480)
        res_col.addWidget(self.res_combo)
        row1.addLayout(res_col, 1)

        enc_col = QVBoxLayout()
        enc_col.addWidget(QLabel("视频编码器"))
        self.codec_combo = QComboBox()
        self.codec_combo.addItem("H.264（兼容性最好）", "libx264")
        self.codec_combo.addItem("H.265 / HEVC（体积更小）", "libx265")
        enc_col.addWidget(self.codec_combo)
        row1.addLayout(enc_col, 1)

        ab_col = QVBoxLayout()
        ab_col.addWidget(QLabel("音频处理"))
        self.ab_combo = QComboBox()
        self.ab_combo.addItem("保持原音轨不压缩", "copy")
        self.ab_combo.addItem("AAC 192kbps", "192k")
        self.ab_combo.addItem("AAC 128kbps", "128k")
        ab_col.addWidget(self.ab_combo)
        row1.addLayout(ab_col, 1)

        cfg_lay.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(12)
        self.crf_lbl = QLabel("精细画质参数 (CRF 24 · 越小画质越高)")
        self.crf_lbl.setMinimumWidth(240)
        self.crf_slider = QSlider(Qt.Orientation.Horizontal)
        self.crf_slider.setRange(16, 34)
        self.crf_slider.setValue(24)
        self.crf_slider.valueChanged.connect(
            lambda v: self.crf_lbl.setText(f"精细画质参数 (CRF {v} · 越小画质越高)")
        )
        row2.addWidget(self.crf_lbl)
        row2.addWidget(self.crf_slider, 1)

        self.comp_auto_import = QCheckBox("压缩后加入 MV 媒体库")
        self.comp_auto_import.setChecked(True)
        row2.addWidget(self.comp_auto_import)
        cfg_lay.addLayout(row2)

        lay.addWidget(cfg)

        self.comp_pbar = QProgressBar()
        self.comp_pbar.setRange(0, 100)
        lay.addWidget(self.comp_pbar)

        act_row = QHBoxLayout()
        self.comp_status = QLabel("就绪：添加视频后点击「开始压缩」")
        self.comp_status.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 12px;")
        act_row.addWidget(self.comp_status, 1)

        self.comp_cancel_btn = QPushButton("取消")
        self.comp_cancel_btn.setProperty("class", "DangerGhostBtn")
        self.comp_cancel_btn.setVisible(False)
        self.comp_cancel_btn.clicked.connect(self._cancel_compress)
        act_row.addWidget(self.comp_cancel_btn)

        self.comp_start_btn = QPushButton(" 开始压缩视频")
        self.comp_start_btn.setProperty("class", "PrimaryBtn")
        self.comp_start_btn.setIcon(svg_icon("compress", color="#FFFFFF", size=15))
        self.comp_start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.comp_start_btn.clicked.connect(self._start_compress_batch)
        act_row.addWidget(self.comp_start_btn)
        lay.addLayout(act_row)

        return page

    # ---------- Public helpers ----------
    def refresh_metadata(self) -> None:
        prev = self.audio_cat_combo.currentText()
        self.audio_cat_combo.clear()
        self.audio_cat_combo.addItems(self.db.list_categories())
        idx = self.audio_cat_combo.findText(prev if prev else "氛围配乐")
        self.audio_cat_combo.setCurrentIndex(idx if idx >= 0 else 0)

    def load_for_extract(self, item: MediaItem) -> None:
        self.tabs.setCurrentIndex(0)
        self._append_unique_path(self.audio_list, item.file_path)

    def load_for_compress(self, item: MediaItem) -> None:
        self.tabs.setCurrentIndex(1)
        self._append_unique_path(self.comp_list, item.file_path)

    # ---------- List Helpers ----------
    def _add_files_from_disk(self, target_list: QListWidget) -> None:
        exts = " ".join(f"*{e}" for e in sorted(VIDEO_EXTENSIONS))
        files, _ = QFileDialog.getOpenFileNames(self, "选择视频文件", "", f"视频文件 ({exts});;所有文件 (*.*)")
        for fp in files:
            self._append_unique_path(target_list, fp)

    def _add_videos_from_library(self, target_list: QListWidget) -> None:
        videos = self.db.list_media(media_type="video")
        if not videos:
            QMessageBox.information(self, "提示", "当前 MV 视频库为空。")
            return
        for v in videos:
            if Path(v.file_path).exists():
                self._append_unique_path(target_list, v.file_path)

    @staticmethod
    def _append_unique_path(target_list: QListWidget, file_path: str) -> None:
        norm = str(Path(file_path).resolve())
        for i in range(target_list.count()):
            if target_list.item(i).data(Qt.ItemDataRole.UserRole) == norm:
                return
        p = Path(norm)
        size_mb = p.stat().st_size / (1024 * 1024) if p.exists() else 0.0
        item = QListWidgetItem(f"{p.name}   ({size_mb:.1f} MB)   —   {p.parent}")
        item.setData(Qt.ItemDataRole.UserRole, norm)
        target_list.addItem(item)

    @staticmethod
    def _collect_paths(target_list: QListWidget) -> list[str]:
        return [
            str(target_list.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(target_list.count())
        ]

    # ---------- Audio Batch ----------
    def _start_audio_batch(self) -> None:
        files = self._collect_paths(self.audio_list)
        if not files:
            QMessageBox.information(self, "提示", "请先添加至少一个视频文件。")
            return
        if self._audio_worker and self._audio_worker.isRunning():
            return

        fmt_key = str(self.audio_fmt_combo.currentData() or "mp3_320")
        self.audio_start_btn.setEnabled(False)
        self.audio_cancel_btn.setVisible(True)
        self.audio_pbar.setValue(0)

        self._audio_worker = BatchAudioWorker(
            self.db,
            files,
            format_key=fmt_key,
            auto_import=self.audio_auto_import.isChecked(),
            category=self.audio_cat_combo.currentText() or "氛围配乐",
        )
        self._audio_worker.progress.connect(self._on_audio_progress)
        self._audio_worker.completed.connect(self._on_audio_done)
        self._audio_worker.failed.connect(self._on_audio_fail)
        self._audio_worker.start()

    def _on_audio_progress(self, idx: int, total: int, pct: float, msg: str) -> None:
        overall = ((idx - 1) + pct / 100.0) / max(1, total) * 100.0
        self.audio_pbar.setValue(int(round(overall)))
        self.audio_status.setText(f"[{idx}/{total}] {msg}")

    def _on_audio_done(self, outputs: list[str]) -> None:
        self.audio_start_btn.setEnabled(True)
        self.audio_cancel_btn.setVisible(False)
        self.audio_pbar.setValue(100)
        self.audio_status.setText(f"✓ 全部转换完成！共生成 {len(outputs)} 个音频文件")
        self.library_changed.emit()
        self.status_message.emit(f"已完成 {len(outputs)} 个视频转音频任务")

    def _on_audio_fail(self, err: str) -> None:
        self.audio_start_btn.setEnabled(True)
        self.audio_cancel_btn.setVisible(False)
        self.audio_status.setText(f"✕ {err}")

    def _cancel_audio(self) -> None:
        if self._audio_worker:
            self._audio_worker.cancel()

    # ---------- Compress Batch ----------
    def _on_preset_changed(self) -> None:
        val = self.preset_combo.currentData()
        if isinstance(val, int):
            self.crf_slider.setValue(val)

    def _start_compress_batch(self) -> None:
        files = self._collect_paths(self.comp_list)
        if not files:
            QMessageBox.information(self, "提示", "请先添加至少一个视频文件。")
            return
        if self._comp_worker and self._comp_worker.isRunning():
            return

        self.comp_start_btn.setEnabled(False)
        self.comp_cancel_btn.setVisible(True)
        self.comp_pbar.setValue(0)

        self._comp_worker = BatchCompressWorker(
            self.db,
            files,
            crf=self.crf_slider.value(),
            max_height=int(self.res_combo.currentData() or 0),
            video_codec=str(self.codec_combo.currentData() or "libx264"),
            audio_bitrate=str(self.ab_combo.currentData() or "192k"),
            auto_import=self.comp_auto_import.isChecked(),
            category="MV视频",
        )
        self._comp_worker.progress.connect(self._on_comp_progress)
        self._comp_worker.completed.connect(self._on_comp_done)
        self._comp_worker.failed.connect(self._on_comp_fail)
        self._comp_worker.start()

    def _on_comp_progress(self, idx: int, total: int, pct: float, msg: str) -> None:
        overall = ((idx - 1) + pct / 100.0) / max(1, total) * 100.0
        self.comp_pbar.setValue(int(round(overall)))
        self.comp_status.setText(f"[{idx}/{total}] {msg}")

    def _on_comp_done(self, results: list[tuple[str, str, int, int]]) -> None:
        self.comp_start_btn.setEnabled(True)
        self.comp_cancel_btn.setVisible(False)
        self.comp_pbar.setValue(100)
        tot_src = sum(r[2] for r in results)
        tot_dst = sum(r[3] for r in results)
        saved_pct = ((tot_src - tot_dst) / tot_src * 100.0) if tot_src > 0 else 0.0
        summary = f"✓ 压缩完成！{_fmt_mb(tot_src)} → {_fmt_mb(tot_dst)}（体积变化 {saved_pct:+.1f}%）"
        self.comp_status.setText(summary)
        self.library_changed.emit()
        self.status_message.emit(summary)

    def _on_comp_fail(self, err: str) -> None:
        self.comp_start_btn.setEnabled(True)
        self.comp_cancel_btn.setVisible(False)
        self.comp_status.setText(f"✕ {err}")

    def _cancel_compress(self) -> None:
        if self._comp_worker:
            self._comp_worker.cancel()
