from __future__ import annotations

import os
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.config import AUDIO_EXTENSIONS, MEDIA_EXTENSIONS, VIDEO_EXTENSIONS
from app.database import DatabaseManager
from app.models import MediaItem
from app.services.ffmpeg_service import AUDIO_FORMAT_PROFILES, extract_audio, import_media_to_db
from app.ui.components.flow_layout import FlowLayout
from app.ui.components.media_card import EditMediaDialog, MediaCard
from app.ui.theme import PALETTE, svg_icon


class ImportWorker(QThread):
    progress = Signal(int, int, str)
    finished_all = Signal(int)

    def __init__(self, db: DatabaseManager, file_paths: list[str]) -> None:
        super().__init__()
        self.db = db
        self.file_paths = file_paths

    def run(self) -> None:
        total = len(self.file_paths)
        imported = 0
        for idx, fp in enumerate(self.file_paths, start=1):
            try:
                import_media_to_db(self.db, fp)
                imported += 1
            except Exception:
                pass
            self.progress.emit(idx, total, Path(fp).name)
        self.finished_all.emit(imported)


class QuickExtractWorker(QThread):
    finished_ok = Signal(object, str)  # MediaItem, out_path
    failed = Signal(str)

    def __init__(self, db: DatabaseManager, item: MediaItem, format_key: str) -> None:
        super().__init__()
        self.db = db
        self.item = item
        self.format_key = format_key

    def run(self) -> None:
        try:
            out_path = extract_audio(
                self.item.file_path,
                format_key=self.format_key,
                custom_stem=self.item.title,
            )
            tag_names = [t.name for t in self.item.tags]
            new_item = import_media_to_db(
                self.db,
                out_path,
                title=self.item.title,
                category="氛围配乐" if self.item.category == "MV视频" else self.item.category,
                artist=self.item.artist,
                source_url=self.item.source_url,
                platform=self.item.platform,
                thumbnail_path=self.item.thumbnail_path,
                tag_names=tag_names,
            )
            self.finished_ok.emit(new_item, str(out_path))
        except Exception as exc:
            self.failed.emit(str(exc))


class LibraryView(QWidget):
    play_requested = Signal(object, list)   # MediaItem, playlist
    send_to_compress = Signal(object)       # MediaItem
    send_to_extract = Signal(object)        # MediaItem
    open_downloader = Signal()
    library_changed = Signal()
    status_message = Signal(str)

    def __init__(self, db: DatabaseManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db = db
        self._media_type_filter: str | None = None  # None | "audio" | "video"
        self._selected_tag: str = "全部"
        self._current_items: list[MediaItem] = []
        self._workers: list[QThread] = []
        self._tag_pills: dict[str, QPushButton] = {}
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 14)
        root.setSpacing(14)

        # Header Row
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(3)
        self.title_lbl = QLabel("全部媒体库")
        self.title_lbl.setProperty("class", "PageTitle")
        self.desc_lbl = QLabel("统一管理本地 BGM 配乐与 MV 视频，支持一键转音频与情绪标签筛选")
        self.desc_lbl.setProperty("class", "PageDesc")
        title_col.addWidget(self.title_lbl)
        title_col.addWidget(self.desc_lbl)
        header.addLayout(title_col, 1)

        self.import_files_btn = QPushButton(" 导入本地文件")
        self.import_files_btn.setProperty("class", "PrimaryBtn")
        self.import_files_btn.setIcon(svg_icon("plus", color="#FFFFFF", size=15))
        self.import_files_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.import_files_btn.clicked.connect(self._on_import_files)
        header.addWidget(self.import_files_btn)

        self.scan_dir_btn = QPushButton(" 扫描文件夹")
        self.scan_dir_btn.setProperty("class", "SoftBtn")
        self.scan_dir_btn.setIcon(svg_icon("folder", color=PALETTE["accent_pressed"], size=15))
        self.scan_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scan_dir_btn.clicked.connect(self._on_scan_folder)
        header.addWidget(self.scan_dir_btn)

        root.addLayout(header)

        # Search + Category + Tags filter card
        filter_panel = QFrame()
        filter_panel.setProperty("class", "PanelCard")
        fp_layout = QVBoxLayout(filter_panel)
        fp_layout.setContentsMargins(16, 14, 16, 14)
        fp_layout.setSpacing(10)

        top_filter = QHBoxLayout()
        top_filter.setSpacing(10)

        self.search_edit = QLineEdit()
        self.search_edit.addAction(
            svg_icon("search", color=PALETTE["text_muted"], size=15),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self.search_edit.setPlaceholderText("搜索配乐标题、UP主、分类或情绪标签（如：伤感、EMO、治愈）...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._reload_grid)
        top_filter.addWidget(self.search_edit, 1)

        self.cat_combo = QComboBox()
        self.cat_combo.setMinimumWidth(148)
        self.cat_combo.currentTextChanged.connect(self._reload_grid)
        top_filter.addWidget(self.cat_combo)

        self.count_badge = QLabel("共 0 项")
        self.count_badge.setStyleSheet(
            f"background-color: {PALETTE['bg_soft_pink']}; color: {PALETTE['accent_pressed']}; "
            f"border-radius: 10px; padding: 6px 12px; font-weight: 700; font-size: 12px;"
        )
        top_filter.addWidget(self.count_badge)
        fp_layout.addLayout(top_filter)

        # Tag pills row
        self.tag_strip = QWidget()
        self.tag_flow = FlowLayout(self.tag_strip, margin=0, h_spacing=7, v_spacing=6)
        fp_layout.addWidget(self.tag_strip)

        root.addWidget(filter_panel)

        # Scrollable cards area
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.grid_host = QWidget()
        self.grid_host.setStyleSheet("background: transparent;")
        self.grid_flow = FlowLayout(self.grid_host, margin=2, h_spacing=16, v_spacing=16)
        self.scroll.setWidget(self.grid_host)

        root.addWidget(self.scroll, 1)

    def set_mode(self, media_type: str | None) -> None:
        self._media_type_filter = media_type
        if media_type == "audio":
            self.title_lbl.setText("BGM 配乐库")
            self.desc_lbl.setText("纯音频配乐合集，支持情绪标签筛选与无缝试听")
        elif media_type == "video":
            self.title_lbl.setText("MV 视频库")
            self.desc_lbl.setText("本地 MV 与视频素材库，支持一键无损转音频与体积压缩")
        else:
            self.title_lbl.setText("全部媒体库")
            self.desc_lbl.setText("统一管理本地 BGM 配乐与 MV 视频，支持一键转音频与情绪标签筛选")
        self.refresh()

    def refresh(self) -> None:
        # Refresh categories dropdown preserving selection
        prev_cat = self.cat_combo.currentText() or "全部分类"
        self.cat_combo.blockSignals(True)
        self.cat_combo.clear()
        self.cat_combo.addItem("全部分类")
        self.cat_combo.addItems(self.db.list_categories())
        idx = self.cat_combo.findText(prev_cat)
        self.cat_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.cat_combo.blockSignals(False)

        # Refresh tag pills
        self._clear_layout(self.tag_flow)
        self._tag_pills.clear()
        tags = self.db.list_tags()
        valid_tag_names = {"全部"} | {t.name for t in tags}
        if self._selected_tag not in valid_tag_names:
            self._selected_tag = "全部"

        self._add_filter_pill("全部", "全部")
        for t in tags:
            label = f"#{t.name}" if t.usage_count == 0 else f"#{t.name} ({t.usage_count})"
            self._add_filter_pill(t.name, label)

        self._reload_grid()

    def _add_filter_pill(self, tag_key: str, text: str) -> None:
        btn = QPushButton(text)
        btn.setProperty("class", "TagPill")
        btn.setCheckable(True)
        btn.setChecked(self._selected_tag == tag_key)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda _=False, k=tag_key: self._select_tag(k))
        self._tag_pills[tag_key] = btn
        self.tag_flow.addWidget(btn)

    def _select_tag(self, tag_key: str) -> None:
        self._selected_tag = tag_key
        for k, b in self._tag_pills.items():
            b.setChecked(k == tag_key)
        self._reload_grid()

    def _reload_grid(self) -> None:
        self._clear_layout(self.grid_flow)
        items = self.db.list_media(
            media_type=self._media_type_filter,
            category=self.cat_combo.currentText(),
            tag_name=self._selected_tag,
            search=self.search_edit.text(),
        )
        self._current_items = items
        self.count_badge.setText(f"共 {len(items)} 项")

        if not items:
            empty = self._build_empty_state()
            self.grid_flow.addWidget(empty)
            return

        for item in items:
            card = MediaCard(item)
            card.play_requested.connect(self._on_play)
            card.extract_requested.connect(self._on_quick_extract_menu)
            card.compress_requested.connect(lambda it: self.send_to_compress.emit(it))
            card.edit_requested.connect(self._on_edit_item)
            card.open_folder_requested.connect(self._on_open_folder)
            card.delete_requested.connect(self._on_delete_item)
            self.grid_flow.addWidget(card)

    def _build_empty_state(self) -> QFrame:
        box = QFrame()
        box.setProperty("class", "PanelCard")
        box.setMinimumWidth(520)
        box.setMinimumHeight(230)
        lay = QVBoxLayout(box)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(10)

        icon_lbl = QLabel()
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl.setPixmap(svg_icon("sakura", color=PALETTE["accent"], size=46).pixmap(46, 46))
        lay.addWidget(icon_lbl)

        msg = QLabel("这里还没有符合条件的配乐或 MV")
        msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        msg.setStyleSheet("font-size: 16px; font-weight: 700;")
        lay.addWidget(msg)

        sub = QLabel("你可以导入本地音频/视频，或直接使用内置 yt-dlp 下载抖音、B站视频")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 12px;")
        lay.addWidget(sub)

        btn_row = QHBoxLayout()
        btn_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        btn_row.setSpacing(10)
        dl_btn = QPushButton("前往视频下载器")
        dl_btn.setProperty("class", "PrimaryBtn")
        dl_btn.setStyleSheet(
            f"QPushButton {{ background-color: {PALETTE['accent']}; color: #FFFFFF; border: none; "
            f"border-radius: 10px; padding: 8px 18px; font-weight: 600; font-size: 13px; }}"
            f"QPushButton:hover {{ background-color: {PALETTE['accent_hover']}; }}"
        )
        dl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        dl_btn.clicked.connect(self.open_downloader.emit)
        imp_btn = QPushButton("导入本地文件")
        imp_btn.setProperty("class", "SoftBtn")
        imp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        imp_btn.clicked.connect(self._on_import_files)
        btn_row.addWidget(dl_btn)
        btn_row.addWidget(imp_btn)
        lay.addLayout(btn_row)
        return box

    def _on_play(self, item: MediaItem) -> None:
        self.play_requested.emit(item, self._current_items)

    def _on_quick_extract_menu(self, item: MediaItem) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu {{ background: #FFFFFF; border: 1px solid {PALETTE['border']}; border-radius: 10px; padding: 5px; }}"
            f"QMenu::item {{ padding: 7px 16px; border-radius: 7px; }}"
            f"QMenu::item:selected {{ background: {PALETTE['bg_soft_pink']}; color: {PALETTE['accent_pressed']}; }}"
        )
        for key in ("mp3_320", "flac", "wav", "copy"):
            profile = AUDIO_FORMAT_PROFILES[key]
            act = menu.addAction(f"一键转为 {profile['label']}")
            act.triggered.connect(lambda _=False, it=item, fk=key: self._start_quick_extract(it, fk))
        menu.addSeparator()
        open_tool = menu.addAction("在「转码与压缩」中自定义...")
        open_tool.triggered.connect(lambda: self.send_to_extract.emit(item))
        menu.exec(self.cursor().pos())

    def _start_quick_extract(self, item: MediaItem, format_key: str) -> None:
        label = AUDIO_FORMAT_PROFILES[format_key]["label"]
        self.status_message.emit(f"正在将《{item.title}》转换为 {label}...")
        worker = QuickExtractWorker(self.db, item, format_key)
        worker.finished_ok.connect(self._on_quick_extract_done)
        worker.failed.connect(lambda err: QMessageBox.warning(self, "转换失败", err))
        worker.finished.connect(lambda: self._cleanup_worker(worker))
        self._workers.append(worker)
        worker.start()

    def _on_quick_extract_done(self, new_item: MediaItem, out_path: str) -> None:
        self.refresh()
        self.library_changed.emit()
        self.status_message.emit(f"音频转换完成并已入库：{Path(out_path).name}")

    def _on_edit_item(self, item: MediaItem) -> None:
        dlg = EditMediaDialog(item, self.db.list_categories(), self.db.list_tags(), self)
        if dlg.exec():
            vals = dlg.result_values()
            self.db.update_media_metadata(
                item.id,
                title=str(vals["title"]),
                category=str(vals["category"]),
                artist=str(vals["artist"]),
                notes=str(vals["notes"]),
                tag_names=list(vals["tags"]),  # type: ignore[arg-type]
            )
            self.refresh()
            self.library_changed.emit()
            self.status_message.emit(f"已更新《{vals['title']}》的分类与标签")

    def _on_open_folder(self, item: MediaItem) -> None:
        path = Path(item.file_path)
        if not path.exists():
            QMessageBox.warning(self, "文件不存在", f"本地文件已被移动或删除：\n{item.file_path}")
            return
        if os.name == "nt":
            subprocess.Popen(["explorer", "/select,", str(path)])
        else:
            os.startfile(str(path.parent))  # type: ignore[attr-defined]

    def _on_delete_item(self, item: MediaItem) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("移除媒体")
        box.setText(f"确定要移除《{item.title}》吗？")
        box.setInformativeText("你可以仅从媒体库移除记录，或同时删除本地文件。")
        btn_db_only = box.addButton("仅从库中移除", QMessageBox.ButtonRole.AcceptRole)
        btn_del_file = box.addButton("同时删除本地文件", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()

        clicked = box.clickedButton()
        if clicked == btn_db_only:
            self.db.delete_media(item.id)
        elif clicked == btn_del_file:
            Path(item.file_path).unlink(missing_ok=True)
            self.db.delete_media(item.id)
        else:
            return

        self.refresh()
        self.library_changed.emit()
        self.status_message.emit(f"已移除《{item.title}》")

    def _on_import_files(self) -> None:
        ext_list = " ".join(f"*{e}" for e in sorted(MEDIA_EXTENSIONS))
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "选择本地 BGM 或 MV 文件",
            "",
            f"音视频文件 ({ext_list});;所有文件 (*.*)",
        )
        if not files:
            return
        self._start_import_worker(files)

    def _on_scan_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择要扫描的配乐/视频目录")
        if not folder:
            return
        found: list[str] = []
        for p in Path(folder).rglob("*"):
            if p.is_file() and p.suffix.lower() in (VIDEO_EXTENSIONS | AUDIO_EXTENSIONS):
                found.append(str(p))
        if not found:
            QMessageBox.information(self, "扫描完成", "该目录下未找到支持的音频或视频文件。")
            return
        self._start_import_worker(found)

    def _start_import_worker(self, files: list[str]) -> None:
        self.status_message.emit(f"正在导入 {len(files)} 个本地媒体文件...")
        worker = ImportWorker(self.db, files)
        worker.progress.connect(lambda i, t, name: self.status_message.emit(f"导入中 ({i}/{t})：{name}"))
        worker.finished_all.connect(self._on_import_finished)
        worker.finished.connect(lambda: self._cleanup_worker(worker))
        self._workers.append(worker)
        worker.start()

    def _on_import_finished(self, count: int) -> None:
        self.refresh()
        self.library_changed.emit()
        self.status_message.emit(f"成功导入 {count} 个媒体文件到本地库")

    def _cleanup_worker(self, worker: QThread) -> None:
        if worker in self._workers:
            self._workers.remove(worker)
        worker.deleteLater()

    @staticmethod
    def _clear_layout(layout: FlowLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item and item.widget():
                w = item.widget()
                w.hide()
                w.setParent(None)
                w.deleteLater()
