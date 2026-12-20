from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from app.models import MediaItem
from app.ui.theme import PALETTE, make_placeholder_cover, rounded_pixmap, svg_icon


def _fmt_ms(ms: int) -> str:
    sec = max(0, ms // 1000)
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


class VideoPreviewDialog(QDialog):
    """Floating clean white-pink MV video preview window."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("MV 视频预览")
        self.resize(820, 500)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.video_widget = QVideoWidget()
        self.video_widget.setStyleSheet("background-color: #1F171B; border-radius: 12px;")
        layout.addWidget(self.video_widget, 1)

        bottom = QHBoxLayout()
        self.info_label = QLabel("正在预览视频")
        self.info_label.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 12px;")
        bottom.addWidget(self.info_label, 1)

        self.sys_btn = QPushButton("用系统播放器打开")
        self.sys_btn.setProperty("class", "SoftBtn")
        bottom.addWidget(self.sys_btn)
        layout.addLayout(bottom)


class PlayerBar(QFrame):
    """Bottom persistent audio & video player bar."""

    item_changed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PlayerBar")
        self.setFixedHeight(78)

        self._playlist: list[MediaItem] = []
        self._current_index: int = -1
        self._current_item: MediaItem | None = None
        self._is_seeking = False
        self._loop_single = False

        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(0.75)
        self.player.setAudioOutput(self.audio_output)

        self.video_dialog = VideoPreviewDialog(self)
        self.video_dialog.sys_btn.clicked.connect(self._open_in_system_player)
        self.player.setVideoOutput(self.video_dialog.video_widget)

        self._build_ui()
        self._connect_player_signals()

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(18, 10, 18, 10)
        root.setSpacing(16)

        # Left: Cover + Title/Meta
        left = QHBoxLayout()
        left.setSpacing(12)
        self.cover_lbl = QLabel()
        self.cover_lbl.setFixedSize(48, 48)
        self.cover_lbl.setPixmap(make_placeholder_cover("audio", 48, 48))
        left.addWidget(self.cover_lbl)

        meta_col = QVBoxLayout()
        meta_col.setSpacing(2)
        self.title_lbl = QLabel("未在播放")
        self.title_lbl.setFixedWidth(210)
        self.title_lbl.setStyleSheet("font-size: 13px; font-weight: 700;")
        self.sub_lbl = QLabel("选择任意 BGM 或 MV 开始试听")
        self.sub_lbl.setFixedWidth(210)
        self.sub_lbl.setStyleSheet(f"font-size: 11px; color: {PALETTE['text_secondary']};")
        meta_col.addWidget(self.title_lbl)
        meta_col.addWidget(self.sub_lbl)
        left.addLayout(meta_col)
        root.addLayout(left)

        # Center: Transport controls + progress slider
        center = QVBoxLayout()
        center.setSpacing(4)

        controls = QHBoxLayout()
        controls.setSpacing(12)
        controls.addStretch(1)

        self.loop_btn = QPushButton()
        self.loop_btn.setCheckable(True)
        self.loop_btn.setFixedSize(30, 30)
        self.loop_btn.setToolTip("单曲循环")
        self.loop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.loop_btn.setIcon(svg_icon("repeat", color=PALETTE["text_muted"], size=16))
        self.loop_btn.setStyleSheet("border: none; background: transparent; border-radius: 15px;")
        self.loop_btn.toggled.connect(self._on_loop_toggled)
        controls.addWidget(self.loop_btn)

        self.prev_btn = QPushButton()
        self.prev_btn.setFixedSize(32, 32)
        self.prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_btn.setIcon(svg_icon("prev", color=PALETTE["text_primary"], size=16))
        self.prev_btn.setStyleSheet("border: none; background: transparent;")
        self.prev_btn.clicked.connect(self.play_previous)
        controls.addWidget(self.prev_btn)

        self.play_btn = QPushButton()
        self.play_btn.setFixedSize(38, 38)
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.setIcon(svg_icon("play", color="#FFFFFF", size=16))
        self.play_btn.setStyleSheet(
            f"QPushButton {{ background-color: {PALETTE['accent']}; border-radius: 19px; border: none; }}"
            f"QPushButton:hover {{ background-color: {PALETTE['accent_hover']}; }}"
        )
        self.play_btn.clicked.connect(self.toggle_play)
        controls.addWidget(self.play_btn)

        self.next_btn = QPushButton()
        self.next_btn.setFixedSize(32, 32)
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.setIcon(svg_icon("next", color=PALETTE["text_primary"], size=16))
        self.next_btn.setStyleSheet("border: none; background: transparent;")
        self.next_btn.clicked.connect(self.play_next)
        controls.addWidget(self.next_btn)

        self.video_btn = QPushButton("视频窗")
        self.video_btn.setProperty("class", "SoftBtn")
        self.video_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.video_btn.setVisible(False)
        self.video_btn.clicked.connect(self._show_video_window)
        controls.addWidget(self.video_btn)

        controls.addStretch(1)
        center.addLayout(controls)

        seek_row = QHBoxLayout()
        seek_row.setSpacing(8)
        self.cur_time_lbl = QLabel("00:00")
        self.cur_time_lbl.setStyleSheet(f"font-size: 11px; color: {PALETTE['text_secondary']};")
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 0)
        self.seek_slider.sliderPressed.connect(self._on_seek_pressed)
        self.seek_slider.sliderReleased.connect(self._on_seek_released)
        self.total_time_lbl = QLabel("00:00")
        self.total_time_lbl.setStyleSheet(f"font-size: 11px; color: {PALETTE['text_secondary']};")
        seek_row.addWidget(self.cur_time_lbl)
        seek_row.addWidget(self.seek_slider, 1)
        seek_row.addWidget(self.total_time_lbl)
        center.addLayout(seek_row)

        root.addLayout(center, 1)

        # Right: Volume
        right = QHBoxLayout()
        right.setSpacing(8)
        vol_icon = QLabel()
        vol_icon.setPixmap(svg_icon("volume", color=PALETTE["text_secondary"], size=18).pixmap(18, 18))
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(75)
        self.vol_slider.setFixedWidth(96)
        self.vol_slider.valueChanged.connect(lambda v: self.audio_output.setVolume(v / 100.0))
        right.addWidget(vol_icon)
        right.addWidget(self.vol_slider)
        root.addLayout(right)

    def _connect_player_signals(self) -> None:
        self.player.playbackStateChanged.connect(self._on_state_changed)
        self.player.positionChanged.connect(self._on_position_changed)
        self.player.durationChanged.connect(self._on_duration_changed)
        self.player.mediaStatusChanged.connect(self._on_media_status_changed)
        self.player.errorOccurred.connect(self._on_error)

    def set_playlist(self, items: list[MediaItem]) -> None:
        self._playlist = list(items)
        if self._current_item:
            for i, it in enumerate(self._playlist):
                if it.id == self._current_item.id:
                    self._current_index = i
                    return
            self._current_index = -1

    def play_item(self, item: MediaItem, playlist: list[MediaItem] | None = None) -> None:
        if playlist is not None:
            self._playlist = list(playlist)
        path = Path(item.file_path)
        if not path.exists():
            QMessageBox.warning(self, "文件不存在", f"找不到本地文件：\n{item.file_path}")
            return

        self._current_item = item
        self._current_index = next((i for i, x in enumerate(self._playlist) if x.id == item.id), -1)

        fm = self.title_lbl.fontMetrics()
        self.title_lbl.setText(fm.elidedText(item.title, Qt.TextElideMode.ElideRight, 206))
        sub = f"{item.category} · {'MV视频' if item.media_type == 'video' else 'BGM配乐'}"
        self.sub_lbl.setText(fm.elidedText(sub, Qt.TextElideMode.ElideRight, 206))

        pm = None
        if item.thumbnail_path and Path(item.thumbnail_path).exists():
            raw = QPixmap(item.thumbnail_path)
            if not raw.isNull():
                pm = rounded_pixmap(raw, 48, 48, radius=9)
        self.cover_lbl.setPixmap(pm or make_placeholder_cover(item.media_type, 48, 48))

        is_video = item.media_type == "video"
        self.video_btn.setVisible(is_video)
        if is_video:
            self.video_dialog.setWindowTitle(f"MV 预览 · {item.title}")
            self.video_dialog.info_label.setText(f"{item.title}  ({item.resolution_text})")
            self.video_dialog.show()
            self.video_dialog.raise_()
        else:
            if self.video_dialog.isVisible():
                self.video_dialog.hide()

        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.play()
        self.item_changed.emit(item)

    def toggle_play(self) -> None:
        if not self._current_item:
            if self._playlist:
                self.play_item(self._playlist[0])
            return
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def play_previous(self) -> None:
        if not self._playlist:
            return
        idx = (self._current_index - 1) % len(self._playlist) if self._current_index >= 0 else 0
        self.play_item(self._playlist[idx])

    def play_next(self) -> None:
        if not self._playlist:
            return
        idx = (self._current_index + 1) % len(self._playlist) if self._current_index >= 0 else 0
        self.play_item(self._playlist[idx])

    def _on_loop_toggled(self, checked: bool) -> None:
        self._loop_single = checked
        color = PALETTE["accent"] if checked else PALETTE["text_muted"]
        self.loop_btn.setIcon(svg_icon("repeat", color=color, size=16))

    def _on_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.play_btn.setIcon(svg_icon("pause", color="#FFFFFF", size=16))
        else:
            self.play_btn.setIcon(svg_icon("play", color="#FFFFFF", size=16))

    def _on_position_changed(self, pos: int) -> None:
        if not self._is_seeking:
            self.seek_slider.setValue(pos)
            self.cur_time_lbl.setText(_fmt_ms(pos))

    def _on_duration_changed(self, dur: int) -> None:
        self.seek_slider.setRange(0, max(0, dur))
        self.total_time_lbl.setText(_fmt_ms(dur))

    def _on_seek_pressed(self) -> None:
        self._is_seeking = True

    def _on_seek_released(self) -> None:
        self._is_seeking = False
        self.player.setPosition(self.seek_slider.value())

    def _on_media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            if self._loop_single:
                self.player.setPosition(0)
                self.player.play()
            elif len(self._playlist) > 1:
                self.play_next()

    def _on_error(self, _error: QMediaPlayer.Error, error_string: str) -> None:
        if error_string:
            self.sub_lbl.setText(f"播放提示：{error_string[:28]}")

    def _show_video_window(self) -> None:
        self.video_dialog.show()
        self.video_dialog.raise_()

    def _open_in_system_player(self) -> None:
        if self._current_item and Path(self._current_item.file_path).exists():
            os.startfile(self._current_item.file_path)  # type: ignore[attr-defined]
