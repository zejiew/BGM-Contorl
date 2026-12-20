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
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.database import DatabaseManager
from app.models import ProbedVideoInfo
from app.services.ffmpeg_service import AUDIO_FORMAT_PROFILES, extract_audio, import_media_to_db
from app.services.ytdlp_service import (
    DownloadCancelledError,
    detect_platform,
    download_media,
    probe_url,
)
from app.ui.components.flow_layout import FlowLayout
from app.ui.theme import PALETTE, svg_icon

DEFAULT_QUALITIES: list[tuple[str, str]] = [
    ("preset:best", "最佳画质（自动合并最高清）"),
    ("preset:1080p", "1080P 高清视频"),
    ("preset:720p", "720P 标清视频"),
    ("preset:480p", "480P 流畅小体积"),
    ("preset:audio_mp3", "仅下载音频 · MP3 320kbps"),
    ("preset:audio_flac", "仅下载音频 · FLAC 真无损"),
    ("preset:audio_wav", "仅下载音频 · WAV 无损"),
]


class ProbeWorker(QThread):
    probed = Signal(object)  # ProbedVideoInfo
    failed = Signal(str)

    def __init__(self, url: str, browser: str, cookie_file: str) -> None:
        super().__init__()
        self.url = url
        self.browser = browser
        self.cookie_file = cookie_file

    def run(self) -> None:
        try:
            info = probe_url(
                self.url,
                cookies_from_browser=self.browser,
                cookie_file=self.cookie_file,
            )
            self.probed.emit(info)
        except Exception as exc:
            self.failed.emit(str(exc))


class DownloadWorker(QThread):
    progress = Signal(float, str, str, str)  # pct, speed, eta, status
    succeeded = Signal(dict)
    failed = Signal(str)

    def __init__(
        self,
        db: DatabaseManager,
        *,
        url: str,
        quality_spec: str,
        browser: str,
        cookie_file: str,
        category: str,
        tags: list[str],
        also_extract_audio: bool,
        extract_format_key: str,
    ) -> None:
        super().__init__()
        self.db = db
        self.url = url
        self.quality_spec = quality_spec
        self.browser = browser
        self.cookie_file = cookie_file
        self.category = category
        self.tags = tags
        self.also_extract_audio = also_extract_audio
        self.extract_format_key = extract_format_key
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            result = download_media(
                self.url,
                quality_spec=self.quality_spec,
                cookies_from_browser=self.browser,
                cookie_file=self.cookie_file,
                progress_cb=lambda pct, spd, eta, st: self.progress.emit(pct, spd, eta, st),
                cancel_event=self.cancel_event,
            )

            self.progress.emit(99.0, "--", "00:00", "正在生成封面并导入本地媒体库...")
            item = import_media_to_db(
                self.db,
                result["file_path"],
                title=result["title"],
                category=self.category,
                artist=result["artist"],
                source_url=result["source_url"],
                platform=result["platform"],
                thumbnail_path=result["thumbnail_path"],
                tag_names=self.tags,
            )

            extra_audio_path = ""
            if self.also_extract_audio and item.media_type == "video":
                self.progress.emit(99.5, "--", "00:00", "正在一键提取配套音频...")
                audio_path = extract_audio(
                    item.file_path,
                    format_key=self.extract_format_key,
                    custom_stem=item.title,
                    cancel_event=self.cancel_event,
                )
                extra_audio_path = str(audio_path)
                import_media_to_db(
                    self.db,
                    audio_path,
                    title=item.title,
                    category="氛围配乐" if self.category == "MV视频" else self.category,
                    artist=item.artist,
                    source_url=item.source_url,
                    platform=item.platform,
                    thumbnail_path=item.thumbnail_path,
                    tag_names=self.tags,
                )

            self.progress.emit(100.0, "--", "00:00", "下载并入库完成")
            self.succeeded.emit(
                {
                    "title": item.title,
                    "file_path": item.file_path,
                    "extra_audio_path": extra_audio_path,
                }
            )
        except DownloadCancelledError:
            self.failed.emit("已取消下载")
        except Exception as exc:
            self.failed.emit(str(exc))


class DownloadTaskCard(QFrame):
    cancel_clicked = Signal()

    def __init__(self, url: str, title_hint: str, quality_label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("class", "PanelCard")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(8)

        top = QHBoxLayout()
        plat = detect_platform(url)
        plat_lbl = QLabel(plat)
        plat_lbl.setStyleSheet(
            f"background-color: {PALETTE['bg_soft_pink']}; color: {PALETTE['accent_pressed']}; "
            f"border-radius: 8px; padding: 2px 9px; font-size: 11px; font-weight: 700;"
        )
        top.addWidget(plat_lbl)

        self.title_lbl = QLabel(title_hint or url)
        self.title_lbl.setStyleSheet("font-weight: 700; font-size: 13px;")
        top.addWidget(self.title_lbl, 1)

        qual_lbl = QLabel(quality_label)
        qual_lbl.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 11px;")
        top.addWidget(qual_lbl)

        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setProperty("class", "DangerGhostBtn")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.cancel_clicked.emit)
        top.addWidget(self.cancel_btn)
        lay.addLayout(top)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        self.pbar.setValue(0)
        lay.addWidget(self.pbar)

        bottom = QHBoxLayout()
        self.status_lbl = QLabel("准备中...")
        self.status_lbl.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 11px;")
        self.speed_lbl = QLabel("")
        self.speed_lbl.setStyleSheet(f"color: {PALETTE['text_muted']}; font-size: 11px;")
        bottom.addWidget(self.status_lbl, 1)
        bottom.addWidget(self.speed_lbl)
        lay.addLayout(bottom)

    def update_progress(self, pct: float, speed: str, eta: str, status: str) -> None:
        self.pbar.setValue(int(round(pct)))
        self.status_lbl.setText(status)
        if speed != "--":
            self.speed_lbl.setText(f"速度 {speed} · 剩余 {eta}")
        else:
            self.speed_lbl.setText("")

    def mark_done(self, title: str, extra_audio: str = "") -> None:
        self.title_lbl.setText(title)
        self.pbar.setValue(100)
        msg = "✓ 已保存到本地并加入媒体库"
        if extra_audio:
            msg += f"（同时提取音频：{Path(extra_audio).name}）"
        self.status_lbl.setText(msg)
        self.status_lbl.setStyleSheet(f"color: {PALETTE['success']}; font-size: 12px; font-weight: 600;")
        self.speed_lbl.setText("")
        self.cancel_btn.setVisible(False)

    def mark_failed(self, err: str) -> None:
        self.status_lbl.setText(f"✕ {err}")
        self.status_lbl.setStyleSheet(f"color: {PALETTE['danger']}; font-size: 12px;")
        self.speed_lbl.setText("")
        self.cancel_btn.setVisible(False)


class DownloaderView(QWidget):
    library_changed = Signal()
    status_message = Signal(str)

    def __init__(self, db: DatabaseManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db = db
        self._probed_info: ProbedVideoInfo | None = None
        self._cookie_file_path: str = ""
        self._tag_buttons: dict[str, QPushButton] = {}
        self._workers: list[QThread] = []
        self._build_ui()
        self.refresh_metadata()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 14)
        root.setSpacing(14)

        # Header
        title = QLabel("内置 yt-dlp 视频 / 音乐下载器")
        title.setProperty("class", "PageTitle")
        desc = QLabel("支持抖音、B站、YouTube、小红书等网站解析画质并下载到本地，自动入库展示")
        desc.setProperty("class", "PageDesc")
        root.addWidget(title)
        root.addWidget(desc)

        # Main Form Card
        card = QFrame()
        card.setProperty("class", "PanelCard")
        form = QVBoxLayout(card)
        form.setContentsMargins(20, 18, 20, 18)
        form.setSpacing(13)

        # URL row
        url_row = QHBoxLayout()
        url_row.setSpacing(10)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("粘贴抖音 / B站 / YouTube 视频链接（例如 https://www.bilibili.com/video/BV...）")
        self.url_edit.setClearButtonEnabled(True)
        url_row.addWidget(self.url_edit, 1)

        self.probe_btn = QPushButton("解析画质")
        self.probe_btn.setProperty("class", "SoftBtn")
        self.probe_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.probe_btn.clicked.connect(self._on_probe)
        url_row.addWidget(self.probe_btn)

        self.download_btn = QPushButton(" 立即下载")
        self.download_btn.setProperty("class", "PrimaryBtn")
        self.download_btn.setIcon(svg_icon("download", color="#FFFFFF", size=15))
        self.download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.download_btn.clicked.connect(self._on_download)
        url_row.addWidget(self.download_btn)
        form.addLayout(url_row)

        # Probed preview banner (hidden until probed)
        self.preview_banner = QFrame()
        self.preview_banner.setObjectName("ProbeBanner")
        self.preview_banner.setVisible(False)
        self.preview_banner.setStyleSheet(
            f"QFrame#ProbeBanner {{ background-color: #FFF7FA; border: 1px solid {PALETTE['border']}; border-radius: 12px; }}"
        )
        pb_lay = QHBoxLayout(self.preview_banner)
        pb_lay.setContentsMargins(14, 10, 14, 10)
        self.preview_title_lbl = QLabel("")
        self.preview_title_lbl.setStyleSheet("font-weight: 700; font-size: 13px;")
        self.preview_meta_lbl = QLabel("")
        self.preview_meta_lbl.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 12px;")
        pb_lay.addWidget(self.preview_title_lbl, 1)
        pb_lay.addWidget(self.preview_meta_lbl)
        form.addWidget(self.preview_banner)

        # Quality + Cookies + Category row
        opt_row = QHBoxLayout()
        opt_row.setSpacing(12)

        q_col = QVBoxLayout()
        q_col.setSpacing(4)
        q_col.addWidget(QLabel("选择下载画质 / 音频格式"))
        self.quality_combo = QComboBox()
        self._reset_default_qualities()
        q_col.addWidget(self.quality_combo)
        opt_row.addLayout(q_col, 2)

        c_col = QVBoxLayout()
        c_col.setSpacing(4)
        c_col.addWidget(QLabel("Cookies 来源（抖音 / B站高清推荐）"))
        cookie_inner = QHBoxLayout()
        cookie_inner.setSpacing(6)
        self.cookie_combo = QComboBox()
        self.cookie_combo.addItem("不使用 Cookies", "none")
        self.cookie_combo.addItem("从 Edge 浏览器读取", "edge")
        self.cookie_combo.addItem("从 Chrome 浏览器读取", "chrome")
        self.cookie_combo.addItem("从 Firefox 浏览器读取", "firefox")
        self.cookie_combo.addItem("使用本地 cookies.txt", "file")
        self.cookie_combo.currentIndexChanged.connect(self._on_cookie_mode_changed)
        cookie_inner.addWidget(self.cookie_combo, 1)

        self.cookie_file_btn = QPushButton("选文件")
        self.cookie_file_btn.setProperty("class", "GhostBtn")
        self.cookie_file_btn.setVisible(False)
        self.cookie_file_btn.clicked.connect(self._pick_cookie_file)
        cookie_inner.addWidget(self.cookie_file_btn)
        c_col.addLayout(cookie_inner)
        opt_row.addLayout(c_col, 2)

        cat_col = QVBoxLayout()
        cat_col.setSpacing(4)
        cat_col.addWidget(QLabel("入库分类"))
        self.cat_combo = QComboBox()
        cat_col.addWidget(self.cat_combo)
        opt_row.addLayout(cat_col, 1)

        form.addLayout(opt_row)

        # Auto-extract audio row
        ext_row = QHBoxLayout()
        ext_row.setSpacing(10)
        self.auto_extract_cb = QCheckBox("下载视频后，自动一键无损提取配乐并同步加入 BGM 库")
        ext_row.addWidget(self.auto_extract_cb)
        self.extract_fmt_combo = QComboBox()
        for k, prof in AUDIO_FORMAT_PROFILES.items():
            self.extract_fmt_combo.addItem(prof["label"], k)
        self.extract_fmt_combo.setMinimumWidth(210)
        ext_row.addWidget(self.extract_fmt_combo)
        ext_row.addStretch(1)
        form.addLayout(ext_row)

        # Pre-assign tags
        tag_lbl = QLabel("预设情绪 / 风格标签（下载完成后自动打标）")
        tag_lbl.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 12px;")
        form.addWidget(tag_lbl)

        self.tags_host = QWidget()
        self.tags_flow = FlowLayout(self.tags_host, margin=0, h_spacing=7, v_spacing=6)
        form.addWidget(self.tags_host)

        root.addWidget(card)

        # Task queue section
        q_header = QHBoxLayout()
        q_title = QLabel("下载任务列表")
        q_title.setProperty("class", "SectionTitle")
        q_header.addWidget(q_title)
        q_header.addStretch(1)
        hint = QLabel("下载文件保存在 ./library/videos 与 ./library/audio")
        hint.setStyleSheet(f"color: {PALETTE['text_muted']}; font-size: 11px;")
        q_header.addWidget(hint)
        root.addLayout(q_header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.tasks_host = QWidget()
        self.tasks_host.setStyleSheet("background: transparent;")
        self.tasks_layout = QVBoxLayout(self.tasks_host)
        self.tasks_layout.setContentsMargins(0, 0, 0, 0)
        self.tasks_layout.setSpacing(10)

        self.empty_tasks_lbl = QLabel("暂无下载任务，粘贴链接点击「解析画质」或「立即下载」开始吧 ✨")
        self.empty_tasks_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_tasks_lbl.setStyleSheet(
            f"color: {PALETTE['text_muted']}; padding: 36px; background: #FFFFFF; "
            f"border: 1px dashed {PALETTE['border_strong']}; border-radius: 14px;"
        )
        self.tasks_layout.addWidget(self.empty_tasks_lbl)
        self.tasks_layout.addStretch(1)

        scroll.setWidget(self.tasks_host)
        root.addWidget(scroll, 1)

    def refresh_metadata(self) -> None:
        prev = self.cat_combo.currentText()
        self.cat_combo.clear()
        self.cat_combo.addItems(self.db.list_categories())
        idx = self.cat_combo.findText(prev if prev else "MV视频")
        self.cat_combo.setCurrentIndex(idx if idx >= 0 else 0)

        checked_prev = {name for name, btn in self._tag_buttons.items() if btn.isChecked()}
        while self.tags_flow.count():
            item = self.tags_flow.takeAt(0)
            if item and item.widget():
                w = item.widget()
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._tag_buttons.clear()

        for t in self.db.list_tags():
            btn = QPushButton(f"#{t.name}")
            btn.setProperty("class", "TagPill")
            btn.setCheckable(True)
            btn.setChecked(t.name in checked_prev)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._tag_buttons[t.name] = btn
            self.tags_flow.addWidget(btn)

    def _reset_default_qualities(self) -> None:
        self.quality_combo.clear()
        for fid, label in DEFAULT_QUALITIES:
            self.quality_combo.addItem(label, fid)

    def _on_cookie_mode_changed(self) -> None:
        mode = self.cookie_combo.currentData()
        self.cookie_file_btn.setVisible(mode == "file")

    def _pick_cookie_file(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "选择 Netscape 格式 cookies.txt", "", "Text Files (*.txt);;All (*.*)")
        if fp:
            self._cookie_file_path = fp
            self.cookie_file_btn.setText(Path(fp).name[:12])

    def _cookie_args(self) -> tuple[str, str]:
        mode = str(self.cookie_combo.currentData() or "none")
        if mode == "file":
            return "", self._cookie_file_path
        if mode in ("edge", "chrome", "firefox"):
            return mode, ""
        return "", ""

    def load_url_and_probe(self, url: str, auto_probe: bool = True) -> None:
        self.url_edit.setText(url.strip())
        self.url_edit.setFocus()
        if auto_probe and url.strip():
            self._on_probe()

    def _on_probe(self) -> None:
        url = self.url_edit.text().strip()
        if not url:
            QMessageBox.information(self, "请输入链接", "请先粘贴抖音、B站或其他视频网站链接。")
            return
        browser, cfile = self._cookie_args()
        self.probe_btn.setEnabled(False)
        self.probe_btn.setText("解析中...")
        self.status_message.emit(f"正在解析 {detect_platform(url)} 链接画质信息...")

        worker = ProbeWorker(url, browser, cfile)
        worker.probed.connect(self._on_probed_ok)
        worker.failed.connect(self._on_probed_fail)
        worker.finished.connect(lambda: self._cleanup_worker(worker))
        self._workers.append(worker)
        worker.start()

    def _on_probed_ok(self, info: ProbedVideoInfo) -> None:
        self._probed_info = info
        self.probe_btn.setEnabled(True)
        self.probe_btn.setText("解析画质")

        self.quality_combo.clear()
        for opt in info.formats:
            self.quality_combo.addItem(opt.label, opt.format_id)

        mins, secs = divmod(max(0, int(info.duration)), 60)
        self.preview_title_lbl.setText(f"[{info.platform}] {info.title}")
        self.preview_meta_lbl.setText(f"UP/作者: {info.uploader or '未知'} · 时长 {mins:02d}:{secs:02d}")
        self.preview_banner.setVisible(True)
        self.status_message.emit(f"解析成功！共发现 {len(info.formats)} 个画质/音频选项")

    def _on_probed_fail(self, err: str) -> None:
        self.probe_btn.setEnabled(True)
        self.probe_btn.setText("解析画质")
        self.status_message.emit("画质解析失败")
        QMessageBox.warning(
            self,
            "解析失败",
            f"无法解析该视频画质：\n{err}\n\n提示：抖音或 B站高清视频有时需要切换上方的「Cookies 来源」（如 Edge/Chrome）。",
        )

    def _on_download(self) -> None:
        url = self.url_edit.text().strip()
        if not url:
            QMessageBox.information(self, "请输入链接", "请先粘贴视频链接。")
            return

        quality_spec = str(self.quality_combo.currentData() or "preset:best")
        quality_label = self.quality_combo.currentText()
        browser, cfile = self._cookie_args()
        category = self.cat_combo.currentText() or "MV视频"
        selected_tags = [name for name, btn in self._tag_buttons.items() if btn.isChecked()]
        title_hint = (
            self._probed_info.title
            if self._probed_info and self._probed_info.url == url
            else url
        )

        self.empty_tasks_lbl.setVisible(False)
        task_card = DownloadTaskCard(url, title_hint, quality_label)
        self.tasks_layout.insertWidget(0, task_card)

        worker = DownloadWorker(
            self.db,
            url=url,
            quality_spec=quality_spec,
            browser=browser,
            cookie_file=cfile,
            category=category,
            tags=selected_tags,
            also_extract_audio=self.auto_extract_cb.isChecked(),
            extract_format_key=str(self.extract_fmt_combo.currentData() or "mp3_320"),
        )
        task_card.cancel_clicked.connect(worker.cancel)
        worker.progress.connect(task_card.update_progress)
        worker.succeeded.connect(lambda res, tc=task_card: self._on_download_ok(tc, res))
        worker.failed.connect(lambda err, tc=task_card: self._on_download_fail(tc, err))
        worker.finished.connect(lambda: self._cleanup_worker(worker))
        self._workers.append(worker)
        worker.start()

        self.status_message.emit(f"已添加下载任务：{title_hint[:32]}")

    def _on_download_ok(self, card: DownloadTaskCard, res: dict[str, str]) -> None:
        card.mark_done(res.get("title", "下载完成"), res.get("extra_audio_path", ""))
        self.library_changed.emit()
        self.status_message.emit(f"下载完成并已入库：《{res.get('title', '')}》")

    def _on_download_fail(self, card: DownloadTaskCard, err: str) -> None:
        card.mark_failed(err)
        self.status_message.emit(f"下载失败：{err[:60]}")

    def _cleanup_worker(self, worker: QThread) -> None:
        if worker in self._workers:
            self._workers.remove(worker)
        worker.deleteLater()
