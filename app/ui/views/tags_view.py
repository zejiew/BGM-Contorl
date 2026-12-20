from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.config import TAG_COLOR_PRESETS
from app.database import DatabaseManager
from app.ui.components.flow_layout import FlowLayout
from app.ui.theme import PALETTE


class TagsView(QWidget):
    metadata_changed = Signal()
    status_message = Signal(str)

    def __init__(self, db: DatabaseManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db = db
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 14)
        root.setSpacing(14)

        title = QLabel("BGM 分类与情绪标签管理")
        title.setProperty("class", "PageTitle")
        desc = QLabel("自由定制你的配乐分类与情绪风格标签（如 伤感、EMO、治愈、燃向、踩点等）")
        desc.setProperty("class", "PageDesc")
        root.addWidget(title)
        root.addWidget(desc)

        split = QHBoxLayout()
        split.setSpacing(18)

        # Left Panel: Categories
        cat_card = QFrame()
        cat_card.setProperty("class", "PanelCard")
        cat_lay = QVBoxLayout(cat_card)
        cat_lay.setContentsMargins(18, 16, 18, 16)
        cat_lay.setSpacing(12)

        c_title = QLabel("BGM 分类目录")
        c_title.setProperty("class", "SectionTitle")
        cat_lay.addWidget(c_title)

        c_add_row = QHBoxLayout()
        self.cat_edit = QLineEdit()
        self.cat_edit.setPlaceholderText("输入新分类名称（如：Vlog 常用）")
        self.cat_edit.returnPressed.connect(self._on_add_category)
        c_add_btn = QPushButton("新增分类")
        c_add_btn.setProperty("class", "PrimaryBtn")
        c_add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        c_add_btn.clicked.connect(self._on_add_category)
        c_add_row.addWidget(self.cat_edit, 1)
        c_add_row.addWidget(c_add_btn)
        cat_lay.addLayout(c_add_row)

        cat_scroll = QScrollArea()
        cat_scroll.setWidgetResizable(True)
        self.cat_list_host = QWidget()
        self.cat_list_host.setStyleSheet("background: transparent;")
        self.cat_list_layout = QVBoxLayout(self.cat_list_host)
        self.cat_list_layout.setContentsMargins(0, 0, 0, 0)
        self.cat_list_layout.setSpacing(8)
        cat_scroll.setWidget(self.cat_list_host)
        cat_lay.addWidget(cat_scroll, 1)

        split.addWidget(cat_card, 1)

        # Right Panel: Tags
        tag_card = QFrame()
        tag_card.setProperty("class", "PanelCard")
        tag_lay = QVBoxLayout(tag_card)
        tag_lay.setContentsMargins(18, 16, 18, 16)
        tag_lay.setSpacing(12)

        t_title = QLabel("情绪 / 风格标签墙")
        t_title.setProperty("class", "SectionTitle")
        tag_lay.addWidget(t_title)

        t_add_row = QHBoxLayout()
        self.tag_edit = QLineEdit()
        self.tag_edit.setPlaceholderText("输入标签名（如：伤感、EMO、深夜）")
        self.tag_edit.returnPressed.connect(self._on_add_tag)

        self.color_combo = QComboBox()
        for label, bg, fg in TAG_COLOR_PRESETS:
            self.color_combo.addItem(label, (bg, fg))

        t_add_btn = QPushButton("新增标签")
        t_add_btn.setProperty("class", "PrimaryBtn")
        t_add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        t_add_btn.clicked.connect(self._on_add_tag)

        t_add_row.addWidget(self.tag_edit, 1)
        t_add_row.addWidget(self.color_combo)
        t_add_row.addWidget(t_add_btn)
        tag_lay.addLayout(t_add_row)

        tag_scroll = QScrollArea()
        tag_scroll.setWidgetResizable(True)
        self.tag_wall_host = QWidget()
        self.tag_wall_host.setStyleSheet("background: transparent;")
        self.tag_wall_flow = FlowLayout(self.tag_wall_host, margin=4, h_spacing=10, v_spacing=10)
        tag_scroll.setWidget(self.tag_wall_host)
        tag_lay.addWidget(tag_scroll, 1)

        split.addWidget(tag_card, 1)
        root.addLayout(split, 1)

    def refresh(self) -> None:
        # Rebuild categories
        while self.cat_list_layout.count():
            item = self.cat_list_layout.takeAt(0)
            if item and item.widget():
                w = item.widget()
                w.hide()
                w.setParent(None)
                w.deleteLater()

        counts = self.db.get_category_counts()
        for cat in self.db.list_categories():
            row_frame = QFrame()
            row_frame.setObjectName("CatRow")
            row_frame.setStyleSheet(
                f"QFrame#CatRow {{ background: #FFFBFD; border: 1px solid {PALETTE['border']}; border-radius: 10px; }}"
            )
            r_lay = QHBoxLayout(row_frame)
            r_lay.setContentsMargins(12, 8, 12, 8)
            name_lbl = QLabel(cat)
            name_lbl.setStyleSheet("font-weight: 600; font-size: 13px; border: none; background: transparent;")
            cnt_lbl = QLabel(f"{counts.get(cat, 0)} 项")
            cnt_lbl.setStyleSheet(
                f"background: {PALETTE['bg_soft_pink']}; color: {PALETTE['accent_pressed']}; "
                f"border-radius: 8px; padding: 2px 8px; font-size: 11px; font-weight: 600; border: none;"
            )
            r_lay.addWidget(name_lbl)
            r_lay.addStretch(1)
            r_lay.addWidget(cnt_lbl)

            if cat != "未分类":
                del_btn = QPushButton("删除")
                del_btn.setProperty("class", "DangerGhostBtn")
                del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                del_btn.clicked.connect(lambda _=False, c=cat: self._on_delete_category(c))
                r_lay.addWidget(del_btn)
            self.cat_list_layout.addWidget(row_frame)
        self.cat_list_layout.addStretch(1)

        # Rebuild tags
        while self.tag_wall_flow.count():
            item = self.tag_wall_flow.takeAt(0)
            if item and item.widget():
                w = item.widget()
                w.hide()
                w.setParent(None)
                w.deleteLater()

        for tag in self.db.list_tags():
            pill = QFrame()
            pill.setObjectName("TagChipFrame")
            pill.setStyleSheet(
                f"QFrame#TagChipFrame {{ background-color: {tag.bg_color}; border: 1px solid {PALETTE['border']}; border-radius: 14px; }}"
            )
            p_lay = QHBoxLayout(pill)
            p_lay.setContentsMargins(12, 6, 8, 6)
            p_lay.setSpacing(6)

            lbl = QLabel(f"#{tag.name}  ({tag.usage_count})")
            lbl.setStyleSheet(f"color: {tag.text_color}; font-weight: 600; font-size: 12px; border: none;")
            p_lay.addWidget(lbl)

            x_btn = QPushButton("×")
            x_btn.setFixedSize(20, 20)
            x_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            x_btn.setStyleSheet(
                f"QPushButton {{ background: transparent; border: none; color: {tag.text_color}; "
                f"font-weight: 700; font-size: 14px; border-radius: 10px; }}"
                f"QPushButton:hover {{ background: rgba(0, 0, 0, 0.08); }}"
            )
            x_btn.clicked.connect(lambda _=False, tid=tag.id, tname=tag.name: self._on_delete_tag(tid, tname))
            p_lay.addWidget(x_btn)

            self.tag_wall_flow.addWidget(pill)

    def _on_add_category(self) -> None:
        name = self.cat_edit.text().strip()
        if not name:
            return
        if self.db.add_category(name):
            self.cat_edit.clear()
            self.refresh()
            self.metadata_changed.emit()
            self.status_message.emit(f"已新增分类「{name}」")
        else:
            QMessageBox.information(self, "提示", f"分类「{name}」已存在。")

    def _on_delete_category(self, name: str) -> None:
        res = QMessageBox.question(
            self,
            "删除分类",
            f"确定删除分类「{name}」吗？\n该分类下的媒体将自动归入「未分类」。",
        )
        if res == QMessageBox.StandardButton.Yes:
            self.db.delete_category(name)
            self.refresh()
            self.metadata_changed.emit()
            self.status_message.emit(f"已删除分类「{name}」")

    def _on_add_tag(self) -> None:
        name = self.tag_edit.text().strip().lstrip("#")
        if not name:
            return
        bg, fg = self.color_combo.currentData()
        self.db.add_tag(name, bg_color=bg, text_color=fg)
        self.tag_edit.clear()
        self.refresh()
        self.metadata_changed.emit()
        self.status_message.emit(f"已添加标签 #{name}")

    def _on_delete_tag(self, tag_id: int, tag_name: str) -> None:
        res = QMessageBox.question(self, "删除标签", f"确定删除标签 #{tag_name} 吗？")
        if res == QMessageBox.StandardButton.Yes:
            self.db.delete_tag(tag_id)
            self.refresh()
            self.metadata_changed.emit()
            self.status_message.emit(f"已删除标签 #{tag_name}")
