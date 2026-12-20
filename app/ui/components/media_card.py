from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.models import MediaItem, Tag
from app.ui.components.flow_layout import FlowLayout
from app.ui.theme import PALETTE, make_placeholder_cover, rounded_pixmap, svg_icon


class MediaCard(QFrame):
    play_requested = Signal(object)       # MediaItem
    extract_requested = Signal(object)    # MediaItem
    compress_requested = Signal(object)   # MediaItem
    edit_requested = Signal(object)       # MediaItem
    open_folder_requested = Signal(object)
    delete_requested = Signal(object)

    def __init__(self, item: MediaItem, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.item = item
        self.setProperty("class", "MediaCard")
        self.setFixedWidth(296)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        # Cover thumbnail container
        cover_w, cover_h = 272, 146
        cover_container = QWidget()
        cover_container.setFixedSize(cover_w, cover_h)

        cover_lbl = QLabel(cover_container)
        cover_lbl.setGeometry(0, 0, cover_w, cover_h)
        cover_lbl.setCursor(Qt.CursorShape.PointingHandCursor)

        pm = None
        if self.item.thumbnail_path and Path(self.item.thumbnail_path).exists():
            raw = QPixmap(self.item.thumbnail_path)
            if not raw.isNull():
                pm = rounded_pixmap(raw, cover_w, cover_h, radius=11)
        if pm is None:
            pm = make_placeholder_cover(self.item.media_type, cover_w, cover_h)
        cover_lbl.setPixmap(pm)

        # Top-left type badge (BGM / MV)
        badge_text = "MV 视频" if self.item.media_type == "video" else "BGM 配乐"
        badge_bg = "rgba(240, 110, 156, 0.90)" if self.item.media_type == "video" else "rgba(255, 255, 255, 0.92)"
        badge_fg = "#FFFFFF" if self.item.media_type == "video" else PALETTE["accent_pressed"]
        type_badge = QLabel(badge_text, cover_container)
        type_badge.setStyleSheet(
            f"background-color: {badge_bg}; color: {badge_fg}; border-radius: 9px; "
            f"padding: 2px 8px; font-size: 11px; font-weight: 700;"
        )
        type_badge.adjustSize()
        type_badge.move(8, 8)

        # Top-right platform pill
        if self.item.platform:
            plat_badge = QLabel(self.item.platform, cover_container)
            plat_badge.setStyleSheet(
                "background-color: rgba(56, 42, 49, 0.62); color: #FFFFFF; "
                "border-radius: 8px; padding: 2px 7px; font-size: 10px;"
            )
            plat_badge.adjustSize()
            plat_badge.move(cover_w - plat_badge.width() - 8, 8)

        # Bottom-right duration badge
        dur_badge = QLabel(self.item.duration_text, cover_container)
        dur_badge.setStyleSheet(
            "background-color: rgba(56, 42, 49, 0.72); color: #FFFFFF; "
            "border-radius: 7px; padding: 2px 7px; font-size: 11px; font-weight: 600;"
        )
        dur_badge.adjustSize()
        dur_badge.move(cover_w - dur_badge.width() - 8, cover_h - dur_badge.height() - 8)

        # Floating play button bottom-left
        play_overlay = QPushButton(cover_container)
        play_overlay.setIcon(svg_icon("play", color="#FFFFFF", size=14))
        play_overlay.setFixedSize(34, 34)
        play_overlay.setCursor(Qt.CursorShape.PointingHandCursor)
        play_overlay.setToolTip("播放 / 预览")
        play_overlay.setStyleSheet(
            f"QPushButton {{ background-color: rgba(240, 110, 156, 0.92); border: 2px solid #FFFFFF; "
            f"border-radius: 17px; padding-left: 2px; }}"
            f"QPushButton:hover {{ background-color: {PALETTE['accent_hover']}; }}"
        )
        play_overlay.move(10, cover_h - 44)
        play_overlay.clicked.connect(lambda: self.play_requested.emit(self.item))

        root.addWidget(cover_container)

        # Title
        title_lbl = QLabel(self.item.title)
        title_lbl.setWordWrap(False)
        title_lbl.setToolTip(self.item.title)
        title_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #382A31;")
        # Elide long title nicely
        fm = title_lbl.fontMetrics()
        title_lbl.setText(fm.elidedText(self.item.title, Qt.TextElideMode.ElideRight, 268))
        root.addWidget(title_lbl)

        # Sub-meta row: Category + Resolution/Bitrate + Size
        meta_row = QHBoxLayout()
        meta_row.setSpacing(6)
        cat_lbl = QLabel(self.item.category)
        cat_lbl.setStyleSheet(
            f"background-color: {PALETTE['bg_soft_pink']}; color: {PALETTE['accent_pressed']}; "
            f"border-radius: 7px; padding: 2px 7px; font-size: 11px; font-weight: 600;"
        )
        meta_row.addWidget(cat_lbl)

        info_text = f"{self.item.resolution_text} · {self.item.size_text}"
        info_lbl = QLabel(info_text)
        info_lbl.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 11px;")
        meta_row.addWidget(info_lbl)
        meta_row.addStretch(1)
        root.addLayout(meta_row)

        # Tags flow row
        tags_holder = QWidget()
        tags_layout = FlowLayout(tags_holder, margin=0, h_spacing=5, v_spacing=4)
        if self.item.tags:
            for tag in self.item.tags[:6]:
                chip = QLabel(f"#{tag.name}")
                chip.setStyleSheet(
                    f"background-color: {tag.bg_color}; color: {tag.text_color}; "
                    f"border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 500;"
                )
                tags_layout.addWidget(chip)
        else:
            empty_chip = QLabel("未打标签")
            empty_chip.setStyleSheet(
                f"background-color: #F7F3F5; color: {PALETTE['text_muted']}; "
                f"border-radius: 9px; padding: 2px 8px; font-size: 11px;"
            )
            tags_layout.addWidget(empty_chip)
        root.addWidget(tags_holder)

        # Action buttons row
        btn_row = QHBoxLayout()
        btn_row.setSpacing(5)

        if self.item.media_type == "video":
            btn_mp3 = QPushButton("转音频")
            btn_mp3.setProperty("class", "IconActionBtn")
            btn_mp3.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_mp3.setToolTip("一键转 MP3 / FLAC / WAV 无损音频")
            btn_mp3.clicked.connect(lambda: self.extract_requested.emit(self.item))
            btn_row.addWidget(btn_mp3)

            btn_comp = QPushButton("压缩")
            btn_comp.setProperty("class", "IconActionBtn")
            btn_comp.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_comp.setToolTip("发送到视频压缩工具")
            btn_comp.clicked.connect(lambda: self.compress_requested.emit(self.item))
            btn_row.addWidget(btn_comp)
        else:
            btn_play = QPushButton("试听")
            btn_play.setProperty("class", "IconActionBtn")
            btn_play.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_play.clicked.connect(lambda: self.play_requested.emit(self.item))
            btn_row.addWidget(btn_play)

        btn_tag = QPushButton("标签")
        btn_tag.setProperty("class", "IconActionBtn")
        btn_tag.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_tag.setToolTip("编辑分类、标签与名称")
        btn_tag.clicked.connect(lambda: self.edit_requested.emit(self.item))
        btn_row.addWidget(btn_tag)

        btn_row.addStretch(1)

        btn_dir = QPushButton()
        btn_dir.setProperty("class", "IconActionBtn")
        btn_dir.setIcon(svg_icon("folder", color=PALETTE["text_secondary"], size=14))
        btn_dir.setFixedSize(28, 26)
        btn_dir.setToolTip("在资源管理器中打开")
        btn_dir.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_dir.clicked.connect(lambda: self.open_folder_requested.emit(self.item))
        btn_row.addWidget(btn_dir)

        btn_del = QPushButton()
        btn_del.setProperty("class", "DangerGhostBtn")
        btn_del.setIcon(svg_icon("trash", color=PALETTE["danger"], size=14))
        btn_del.setFixedSize(28, 26)
        btn_del.setToolTip("移除 / 删除")
        btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_del.clicked.connect(lambda: self.delete_requested.emit(self.item))
        btn_row.addWidget(btn_del)

        root.addLayout(btn_row)


class EditMediaDialog(QDialog):
    """Dialog to edit title, category, artist, notes, and emotion/style tags."""

    def __init__(
        self,
        item: MediaItem,
        categories: list[str],
        all_tags: list[Tag],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.item = item
        self.categories = categories
        self.all_tags = all_tags
        self._tag_buttons: dict[str, QPushButton] = {}
        self.setWindowTitle("编辑配乐信息与标签")
        self.setMinimumWidth(460)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        header = QLabel("编辑配乐 / 标签")
        header.setStyleSheet("font-size: 17px; font-weight: 700;")
        layout.addWidget(header)

        layout.addWidget(QLabel("标题名称"))
        self.title_edit = QLineEdit(self.item.title)
        layout.addWidget(self.title_edit)

        row_meta = QHBoxLayout()
        col_cat = QVBoxLayout()
        col_cat.addWidget(QLabel("BGM / 媒体分类"))
        self.cat_combo = QComboBox()
        self.cat_combo.setEditable(True)
        self.cat_combo.addItems(self.categories)
        idx = self.cat_combo.findText(self.item.category)
        if idx >= 0:
            self.cat_combo.setCurrentIndex(idx)
        else:
            self.cat_combo.setEditText(self.item.category)
        col_cat.addWidget(self.cat_combo)
        row_meta.addLayout(col_cat, 1)

        col_artist = QVBoxLayout()
        col_artist.addWidget(QLabel("作者 / 来源 UP 主"))
        self.artist_edit = QLineEdit(self.item.artist)
        col_artist.addWidget(self.artist_edit)
        row_meta.addLayout(col_artist, 1)
        layout.addLayout(row_meta)

        layout.addWidget(QLabel("情绪 / 风格标签（点击勾选，如 伤感、EMO、治愈）"))
        self.tags_container = QWidget()
        self.tags_flow = FlowLayout(self.tags_container, margin=0, h_spacing=7, v_spacing=7)
        selected_names = {t.name for t in self.item.tags}
        for tag in self.all_tags:
            self._add_tag_pill(tag.name, checked=tag.name in selected_names)
        layout.addWidget(self.tags_container)

        # Quick add custom tag inline
        add_tag_row = QHBoxLayout()
        self.new_tag_edit = QLineEdit()
        self.new_tag_edit.setPlaceholderText("输入新标签名（如：深夜、纯钢琴、踩点）后回车添加")
        self.new_tag_edit.returnPressed.connect(self._on_add_inline_tag)
        add_tag_btn = QPushButton("添加标签")
        add_tag_btn.setProperty("class", "SoftBtn")
        add_tag_btn.clicked.connect(self._on_add_inline_tag)
        add_tag_row.addWidget(self.new_tag_edit, 1)
        add_tag_row.addWidget(add_tag_btn)
        layout.addLayout(add_tag_row)

        layout.addWidget(QLabel("备注"))
        self.notes_edit = QPlainTextEdit(self.item.notes)
        self.notes_edit.setFixedHeight(68)
        self.notes_edit.setPlaceholderText("记录使用场景、高潮时间点等...")
        layout.addWidget(self.notes_edit)

        # Footer buttons
        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel_btn = QPushButton("取消")
        cancel_btn.setProperty("class", "GhostBtn")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("保存修改")
        save_btn.setProperty("class", "PrimaryBtn")
        save_btn.clicked.connect(self.accept)
        footer.addWidget(cancel_btn)
        footer.addWidget(save_btn)
        layout.addLayout(footer)

    def _add_tag_pill(self, name: str, checked: bool = False) -> None:
        if name in self._tag_buttons:
            self._tag_buttons[name].setChecked(True)
            return
        btn = QPushButton(f"#{name}")
        btn.setProperty("class", "TagPill")
        btn.setCheckable(True)
        btn.setChecked(checked)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._tag_buttons[name] = btn
        self.tags_flow.addWidget(btn)

    def _on_add_inline_tag(self) -> None:
        name = self.new_tag_edit.text().strip().lstrip("#")
        if not name:
            return
        self._add_tag_pill(name, checked=True)
        self.new_tag_edit.clear()

    def result_values(self) -> dict[str, object]:
        return {
            "title": self.title_edit.text().strip() or self.item.title,
            "category": self.cat_combo.currentText().strip() or "未分类",
            "artist": self.artist_edit.text().strip(),
            "notes": self.notes_edit.toPlainText().strip(),
            "tags": [name for name, btn in self._tag_buttons.items() if btn.isChecked()],
        }
