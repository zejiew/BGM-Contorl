from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import APP_NAME, APP_SIGNATURE, APP_SUBTITLE, LIBRARY_DIR, ensure_directories
from app.database import DatabaseManager
from app.models import MediaItem
from app.ui.components.player_bar import PlayerBar
from app.ui.theme import PALETTE, app_icon, app_logo_pixmap, svg_icon
from app.ui.views.browser_view import BrowserView
from app.ui.views.converter_view import ConverterView
from app.ui.views.downloader_view import DownloaderView
from app.ui.views.library_view import LibraryView
from app.ui.views.tags_view import TagsView


def _fmt_size(size: int) -> str:
    val = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024 or unit == "GB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024
    return "0 B"


class MainWindow(QMainWindow):
    def __init__(self, db: DatabaseManager | None = None) -> None:
        super().__init__()
        ensure_directories()
        self.db = db or DatabaseManager()

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1260, 820)
        self.setMinimumSize(1020, 680)

        self._nav_buttons: dict[str, QPushButton] = {}
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._hide_toast)

        self._build_ui()
        self._connect_signals()
        self._refresh_stats()
        self._switch_nav("all")

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)

        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Body: Sidebar + Content Stack
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        body.addWidget(self._build_sidebar())

        content_col = QVBoxLayout()
        content_col.setContentsMargins(0, 0, 0, 0)
        content_col.setSpacing(0)

        # Subtle notification banner (hidden by default)
        self.toast_bar = QFrame()
        self.toast_bar.setVisible(False)
        self.toast_bar.setStyleSheet(
            f"background-color: {PALETTE['bg_soft_pink']}; "
            f"border-bottom: 1px solid {PALETTE['border']};"
        )
        t_lay = QHBoxLayout(self.toast_bar)
        t_lay.setContentsMargins(24, 7, 24, 7)
        self.toast_lbl = QLabel("")
        self.toast_lbl.setStyleSheet(f"color: {PALETTE['accent_pressed']}; font-size: 12px; font-weight: 600;")
        t_lay.addWidget(self.toast_lbl)
        t_lay.addStretch(1)
        content_col.addWidget(self.toast_bar)

        self.stack = QStackedWidget()
        self.library_view = LibraryView(self.db)
        self.browser_view = BrowserView()
        self.downloader_view = DownloaderView(self.db)
        self.converter_view = ConverterView(self.db)
        self.tags_view = TagsView(self.db)

        self.stack.addWidget(self.library_view)     # 0
        self.stack.addWidget(self.browser_view)     # 1
        self.stack.addWidget(self.downloader_view)  # 2
        self.stack.addWidget(self.converter_view)   # 3
        self.stack.addWidget(self.tags_view)        # 4
        content_col.addWidget(self.stack, 1)

        body.addLayout(content_col, 1)
        outer.addLayout(body, 1)

        # Persistent Bottom Player Bar
        self.player_bar = PlayerBar()
        outer.addWidget(self.player_bar)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(228)

        lay = QVBoxLayout(sidebar)
        lay.setContentsMargins(16, 22, 16, 18)
        lay.setSpacing(6)

        # Brand Header
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo = QLabel()
        logo.setFixedSize(40, 40)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet(
            f"background-color: #FFFFFF; border: 1.5px solid {PALETTE['border_strong']}; border-radius: 12px;"
        )
        logo.setPixmap(app_logo_pixmap(36))
        brand_row.addWidget(logo)

        brand_text = QVBoxLayout()
        brand_text.setSpacing(1)
        t_lbl = QLabel("樱音配乐")
        t_lbl.setObjectName("BrandTitle")
        s_lbl = QLabel(APP_SUBTITLE)
        s_lbl.setObjectName("BrandSubtitle")
        brand_text.addWidget(t_lbl)
        brand_text.addWidget(s_lbl)
        brand_row.addLayout(brand_text)
        brand_row.addStretch(1)
        lay.addLayout(brand_row)

        lay.addSpacing(14)

        sec1 = QLabel("媒体库")
        sec1.setStyleSheet(f"color: {PALETTE['text_muted']}; font-size: 11px; font-weight: 700; padding-left: 10px;")
        lay.addWidget(sec1)

        self._add_nav_btn(lay, "all", "全部媒体库", "library")
        self._add_nav_btn(lay, "audio", "BGM 配乐库", "music")
        self._add_nav_btn(lay, "video", "MV 视频库", "video")

        lay.addSpacing(12)

        sec2 = QLabel("工具箱")
        sec2.setStyleSheet(f"color: {PALETTE['text_muted']}; font-size: 11px; font-weight: 700; padding-left: 10px;")
        lay.addWidget(sec2)

        self._add_nav_btn(lay, "browser", "音乐浏览器", "globe")
        self._add_nav_btn(lay, "downloader", "视频下载器", "download")
        self._add_nav_btn(lay, "converter", "转码与压缩", "tools")
        self._add_nav_btn(lay, "tags", "标签与分类", "tag")

        lay.addStretch(1)

        # Stats summary card
        stats_card = QFrame()
        stats_card.setObjectName("SidebarStats")
        s_lay = QVBoxLayout(stats_card)
        s_lay.setContentsMargins(14, 12, 14, 12)
        s_lay.setSpacing(6)

        st_title = QLabel("本地媒体库统计")
        st_title.setStyleSheet("font-size: 12px; font-weight: 700;")
        s_lay.addWidget(st_title)

        self.stats_counts_lbl = QLabel("BGM 0 首 · MV 0 个")
        self.stats_counts_lbl.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 11px;")
        s_lay.addWidget(self.stats_counts_lbl)

        self.stats_size_lbl = QLabel("占用空间：0 B")
        self.stats_size_lbl.setStyleSheet(f"color: {PALETTE['text_muted']}; font-size: 11px;")
        s_lay.addWidget(self.stats_size_lbl)

        open_lib_btn = QPushButton("打开本地存储目录")
        open_lib_btn.setProperty("class", "SoftBtn")
        open_lib_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_lib_btn.clicked.connect(self._open_library_dir)
        s_lay.addWidget(open_lib_btn)

        lay.addWidget(stats_card)

        sig_lbl = QLabel(APP_SIGNATURE)
        sig_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sig_lbl.setStyleSheet(
            f"color: {PALETTE['text_muted']}; font-size: 11px; padding-top: 6px; letter-spacing: 0.4px;"
        )
        lay.addWidget(sig_lbl)
        return sidebar

    def _add_nav_btn(self, layout: QVBoxLayout, key: str, label: str, icon_name: str) -> None:
        btn = QPushButton(f"  {label}")
        btn.setProperty("class", "NavButton")
        btn.setProperty("icon_name", icon_name)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setIcon(svg_icon(icon_name, color=PALETTE["text_secondary"], size=17))
        btn.clicked.connect(lambda _=False, k=key: self._switch_nav(k))
        self._nav_buttons[key] = btn
        layout.addWidget(btn)

    def _connect_signals(self) -> None:
        self.library_view.play_requested.connect(self._on_play_requested)
        self.library_view.send_to_compress.connect(self._on_send_to_compress)
        self.library_view.send_to_extract.connect(self._on_send_to_extract)
        self.library_view.open_downloader.connect(lambda: self._switch_nav("downloader"))
        self.library_view.library_changed.connect(self._on_any_data_changed)
        self.library_view.status_message.connect(self.show_toast)

        self.browser_view.send_url_to_downloader.connect(self._on_browser_send_url)
        self.browser_view.status_message.connect(self.show_toast)

        self.downloader_view.library_changed.connect(self._on_any_data_changed)
        self.downloader_view.status_message.connect(self.show_toast)

        self.converter_view.library_changed.connect(self._on_any_data_changed)
        self.converter_view.status_message.connect(self.show_toast)

        self.tags_view.metadata_changed.connect(self._on_any_data_changed)
        self.tags_view.status_message.connect(self.show_toast)

    def _switch_nav(self, key: str) -> None:
        for k, btn in self._nav_buttons.items():
            active = k == key
            btn.setProperty("active", "true" if active else "false")
            icon_name = str(btn.property("icon_name") or "music")
            color = PALETTE["accent_pressed"] if active else PALETTE["text_secondary"]
            btn.setIcon(svg_icon(icon_name, color=color, size=17))
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        if key == "all":
            self.library_view.set_mode(None)
            self.stack.setCurrentWidget(self.library_view)
        elif key == "audio":
            self.library_view.set_mode("audio")
            self.stack.setCurrentWidget(self.library_view)
        elif key == "video":
            self.library_view.set_mode("video")
            self.stack.setCurrentWidget(self.library_view)
        elif key == "browser":
            self.browser_view.ensure_loaded()
            self.stack.setCurrentWidget(self.browser_view)
        elif key == "downloader":
            self.downloader_view.refresh_metadata()
            self.stack.setCurrentWidget(self.downloader_view)
        elif key == "converter":
            self.converter_view.refresh_metadata()
            self.stack.setCurrentWidget(self.converter_view)
        elif key == "tags":
            self.tags_view.refresh()
            self.stack.setCurrentWidget(self.tags_view)

    def _on_browser_send_url(self, url: str) -> None:
        self._switch_nav("downloader")
        self.downloader_view.load_url_and_probe(url, auto_probe=True)
        self.show_toast("已将内置浏览器链接发送至下载器并开始解析画质")

    def _on_play_requested(self, item: MediaItem, playlist: list[MediaItem]) -> None:
        self.player_bar.play_item(item, playlist)

    def _on_send_to_compress(self, item: MediaItem) -> None:
        self.converter_view.load_for_compress(item)
        self._switch_nav("converter")

    def _on_send_to_extract(self, item: MediaItem) -> None:
        self.converter_view.load_for_extract(item)
        self._switch_nav("converter")

    def _on_any_data_changed(self) -> None:
        self.library_view.refresh()
        self.downloader_view.refresh_metadata()
        self.converter_view.refresh_metadata()
        self.tags_view.refresh()
        self._refresh_stats()

    def _refresh_stats(self) -> None:
        stats = self.db.get_stats()
        self.stats_counts_lbl.setText(f"BGM {stats['audio']} 首 · MV {stats['video']} 个")
        self.stats_size_lbl.setText(f"占用空间：{_fmt_size(stats['total_size'])}")

    def _open_library_dir(self) -> None:
        ensure_directories()
        if Path(LIBRARY_DIR).exists():
            os.startfile(str(LIBRARY_DIR))  # type: ignore[attr-defined]

    def show_toast(self, message: str, duration_ms: int = 4500) -> None:
        self.toast_lbl.setText(f"🌸  {message}")
        self.toast_bar.setVisible(True)
        self._toast_timer.start(duration_ms)

    def _hide_toast(self) -> None:
        self.toast_bar.setVisible(False)
