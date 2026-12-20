from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtSvg import QSvgRenderer

# Color tokens: White + Soft Sakura Pink (简洁大方)
PALETTE = {
    "bg_main": "#FFFDFD",
    "bg_white": "#FFFFFF",
    "bg_sidebar": "#FFF5F8",
    "bg_soft_pink": "#FFEBF2",
    "bg_soft_pink_hover": "#FFDCE8",
    "border": "#F5DCE5",
    "border_strong": "#F1B9CC",
    "accent": "#F06E9C",
    "accent_hover": "#E3598A",
    "accent_pressed": "#CF4777",
    "text_primary": "#382A31",
    "text_secondary": "#85707B",
    "text_muted": "#B09CA6",
    "danger": "#E05A6D",
    "success": "#3D9A6E",
}

SVG_ICONS: dict[str, str] = {
    "sakura": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 3c2 2.5 2 5.5 0 7-2-1.5-2-4.5 0-7z"/>'
        '<path d="M20.5 9.5c-2.5 1.8-5.5 1.6-7-.4 1.6-1.8 4.6-2 7 .4z"/>'
        '<path d="M17.5 19.5c-2.6-1.2-4.2-3.8-3.4-6 2.2.4 4.2 2.9 3.4 6z"/>'
        '<path d="M6.5 19.5c-.8-3.1 1.2-5.6 3.4-6 .8 2.2-.8 4.8-3.4 6z"/>'
        '<path d="M3.5 9.5c2.4-2.4 5.4-2.2 7-.4-1.5 2-4.5 2.2-7 .4z"/>'
        '<circle cx="12" cy="12" r="1.6" fill="{color}"/>'
        "</svg>"
    ),
    "library": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="3" y="4" width="7" height="7" rx="2"/>'
        '<rect x="14" y="4" width="7" height="7" rx="2"/>'
        '<rect x="3" y="14" width="7" height="7" rx="2"/>'
        '<rect x="14" y="14" width="7" height="7" rx="2"/>'
        "</svg>"
    ),
    "music": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M9 18V5l12-2v13"/>'
        '<circle cx="6" cy="18" r="3"/>'
        '<circle cx="18" cy="16" r="3"/>'
        "</svg>"
    ),
    "video": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="2" y="5" width="15" height="14" rx="2.5"/>'
        '<path d="M17 9.5l5-3v11l-5-3z"/>'
        "</svg>"
    ),
    "download": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 3v12"/>'
        '<path d="M7 10l5 5 5-5"/>'
        '<path d="M4 19h16"/>'
        "</svg>"
    ),
    "tools": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M4 21v-7"/><path d="M4 10V3"/><path d="M12 21v-9"/>'
        '<path d="M12 8V3"/><path d="M20 21v-5"/><path d="M20 12V3"/>'
        '<circle cx="4" cy="12" r="2"/><circle cx="12" cy="10" r="2"/><circle cx="20" cy="14" r="2"/>'
        "</svg>"
    ),
    "tag": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/>'
        '<circle cx="7" cy="7" r="1.4" fill="{color}"/>'
        "</svg>"
    ),
    "play": (
        '<svg viewBox="0 0 24 24" fill="{color}" stroke="{color}" stroke-width="1.5" '
        'stroke-linejoin="round"><polygon points="6 4 20 12 6 20 6 4"/></svg>'
    ),
    "pause": (
        '<svg viewBox="0 0 24 24" fill="{color}" stroke="none">'
        '<rect x="6" y="4" width="4.5" height="16" rx="1.5"/>'
        '<rect x="13.5" y="4" width="4.5" height="16" rx="1.5"/>'
        "</svg>"
    ),
    "prev": (
        '<svg viewBox="0 0 24 24" fill="{color}" stroke="{color}" stroke-width="1.6" stroke-linecap="round">'
        '<polygon points="18 5 9 12 18 19 18 5"/>'
        '<line x1="6" y1="5" x2="6" y2="19" stroke-width="2.2"/>'
        "</svg>"
    ),
    "next": (
        '<svg viewBox="0 0 24 24" fill="{color}" stroke="{color}" stroke-width="1.6" stroke-linecap="round">'
        '<polygon points="6 5 15 12 6 19 6 5"/>'
        '<line x1="18" y1="5" x2="18" y2="19" stroke-width="2.2"/>'
        "</svg>"
    ),
    "volume": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/>'
        '<path d="M15.5 8.5a5 5 0 0 1 0 7"/>'
        '<path d="M19 5.5a9.5 9.5 0 0 1 0 13"/>'
        "</svg>"
    ),
    "folder": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'
        "</svg>"
    ),
    "trash": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="3 6 5 6 21 6"/>'
        '<path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>'
        '<path d="M10 11v6"/><path d="M14 11v6"/>'
        '<path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>'
        "</svg>"
    ),
    "plus": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" '
        'stroke-linecap="round"><line x1="12" y1="5" x2="12" y2="19"/>'
        '<line x1="5" y1="12" x2="19" y2="12"/></svg>'
    ),
    "search": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        'stroke-linecap="round"><circle cx="11" cy="11" r="7"/>'
        '<line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>'
    ),
    "compress": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="4 14 10 14 10 20"/>'
        '<polyline points="20 10 14 10 14 4"/>'
        '<line x1="14" y1="10" x2="21" y2="3"/>'
        '<line x1="3" y1="21" x2="10" y2="14"/>'
        "</svg>"
    ),
    "repeat": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="17 1 21 5 17 9"/>'
        '<path d="M3 11V9a4 4 0 0 1 4-4h14"/>'
        '<polyline points="7 23 3 19 7 15"/>'
        '<path d="M21 13v2a4 4 0 0 1-4 4H3"/>'
        "</svg>"
    ),
    "globe": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="12" cy="12" r="9.5"/>'
        '<line x1="2.5" y1="12" x2="21.5" y2="12"/>'
        '<path d="M12 2.5a14.5 14.5 0 0 1 0 19 14.5 14.5 0 0 1 0-19z"/>'
        "</svg>"
    ),
    "back": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.1" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="15 18 9 12 15 6"/></svg>'
    ),
    "forward": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.1" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="9 18 15 12 9 6"/></svg>'
    ),
    "reload": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="23 4 23 10 17 10"/>'
        '<path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>'
    ),
    "home": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M3 10.5L12 3l9 7.5"/>'
        '<path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"/></svg>'
    ),
}


def svg_pixmap(name: str, color: str = PALETTE["accent"], size: int = 20) -> QPixmap:
    svg_template = SVG_ICONS.get(name, SVG_ICONS["music"])
    svg_data = svg_template.format(color=color).encode("utf-8")
    renderer = QSvgRenderer(QByteArray(svg_data))
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pm


def svg_icon(name: str, color: str = PALETTE["accent"], size: int = 20) -> QIcon:
    return QIcon(svg_pixmap(name, color=color, size=size))


def app_icon() -> QIcon:
    from app.config import get_resource_path

    for rel in ("assets/app_icon.ico", "assets/app_icon.png"):
        p = get_resource_path(rel)
        if p.exists():
            icon = QIcon(str(p))
            if not icon.isNull():
                return icon
    return svg_icon("sakura", color=PALETTE["accent"], size=32)


def app_logo_pixmap(size: int = 36) -> QPixmap:
    from app.config import get_resource_path

    for rel in ("assets/app_icon.png", "assets/app_icon.ico"):
        p = get_resource_path(rel)
        if p.exists():
            pm = QPixmap(str(p))
            if not pm.isNull():
                return rounded_pixmap(pm, size, size, radius=10)
    return svg_pixmap("sakura", color=PALETTE["accent"], size=size)


def make_placeholder_cover(media_type: str, width: int = 320, height: int = 180) -> QPixmap:
    pm = QPixmap(width, height)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    grad = QLinearGradient(0, 0, width, height)
    if media_type == "video":
        grad.setColorAt(0.0, QColor("#FFE3EE"))
        grad.setColorAt(1.0, QColor("#F8C5DA"))
    else:
        grad.setColorAt(0.0, QColor("#FFF0F6"))
        grad.setColorAt(1.0, QColor("#FFD6E7"))

    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, width, height), 10, 10)
    painter.fillPath(path, grad)

    # Subtle decorative rings
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(255, 255, 255, 95))
    painter.drawEllipse(width - 70, -20, 90, 90)
    painter.drawEllipse(-24, height - 64, 84, 84)

    icon_name = "video" if media_type == "video" else "music"
    icon_pm = svg_pixmap(icon_name, color="#E46B98", size=44)
    painter.drawPixmap((width - 44) // 2, (height - 44) // 2, icon_pm)
    painter.end()
    return pm


def rounded_pixmap(source: QPixmap, width: int, height: int, radius: int = 10) -> QPixmap:
    scaled = source.scaled(
        width,
        height,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = max(0, (scaled.width() - width) // 2)
    y = max(0, (scaled.height() - height) // 2)
    cropped = scaled.copy(x, y, width, height)

    out = QPixmap(width, height)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, width, height), radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, cropped)
    painter.end()
    return out


APP_STYLESHEET = f"""
QMainWindow, QDialog {{
    background-color: {PALETTE["bg_main"]};
    color: {PALETTE["text_primary"]};
    font-family: "Microsoft YaHei UI", "PingFang SC", "Segoe UI", sans-serif;
    font-size: 13px;
}}

QWidget {{
    color: {PALETTE["text_primary"]};
    font-family: "Microsoft YaHei UI", "PingFang SC", "Segoe UI", sans-serif;
}}

/* Sidebar */
QFrame#Sidebar {{
    background-color: {PALETTE["bg_sidebar"]};
    border-right: 1px solid {PALETTE["border"]};
}}

QLabel#BrandTitle {{
    font-size: 17px;
    font-weight: 700;
    color: {PALETTE["text_primary"]};
}}

QLabel#BrandSubtitle {{
    font-size: 11px;
    color: {PALETTE["text_secondary"]};
}}

QPushButton.NavButton {{
    text-align: left;
    padding: 11px 14px;
    border-radius: 12px;
    border: none;
    background-color: transparent;
    color: {PALETTE["text_secondary"]};
    font-size: 13px;
    font-weight: 500;
}}

QPushButton.NavButton:hover {{
    background-color: #FFEFF5;
    color: {PALETTE["text_primary"]};
}}

QPushButton.NavButton[active="true"] {{
    background-color: {PALETTE["bg_soft_pink"]};
    color: {PALETTE["accent_pressed"]};
    font-weight: 700;
}}

QFrame#SidebarStats {{
    background-color: #FFFFFF;
    border: 1px solid {PALETTE["border"]};
    border-radius: 14px;
}}

/* Section headers */
QLabel.PageTitle {{
    font-size: 21px;
    font-weight: 700;
    color: {PALETTE["text_primary"]};
}}

QLabel.PageDesc {{
    font-size: 12px;
    color: {PALETTE["text_secondary"]};
}}

QLabel.SectionTitle {{
    font-size: 15px;
    font-weight: 700;
    color: {PALETTE["text_primary"]};
}}

/* Cards & Panels */
QFrame.PanelCard {{
    background-color: #FFFFFF;
    border: 1px solid {PALETTE["border"]};
    border-radius: 16px;
}}

QFrame.MediaCard {{
    background-color: #FFFFFF;
    border: 1px solid {PALETTE["border"]};
    border-radius: 16px;
}}

QFrame.MediaCard:hover {{
    border: 1px solid {PALETTE["border_strong"]};
    background-color: #FFFBFD;
}}

/* Buttons */
QPushButton.PrimaryBtn {{
    background-color: {PALETTE["accent"]};
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 8px 18px;
    font-weight: 600;
    font-size: 13px;
}}

QPushButton.PrimaryBtn:hover {{
    background-color: {PALETTE["accent_hover"]};
}}

QPushButton.PrimaryBtn:pressed {{
    background-color: {PALETTE["accent_pressed"]};
}}

QPushButton.PrimaryBtn:disabled {{
    background-color: #F4C3D4;
    color: #FFF7FA;
}}

QPushButton.SoftBtn {{
    background-color: {PALETTE["bg_soft_pink"]};
    color: {PALETTE["accent_pressed"]};
    border: 1px solid #FAD0DF;
    border-radius: 10px;
    padding: 7px 14px;
    font-weight: 600;
    font-size: 12px;
}}

QPushButton.SoftBtn:hover {{
    background-color: {PALETTE["bg_soft_pink_hover"]};
}}

QPushButton.GhostBtn {{
    background-color: #FFFFFF;
    color: {PALETTE["text_secondary"]};
    border: 1px solid {PALETTE["border"]};
    border-radius: 9px;
    padding: 6px 12px;
    font-size: 12px;
}}

QPushButton.GhostBtn:hover {{
    background-color: #FFF5F8;
    border-color: {PALETTE["border_strong"]};
    color: {PALETTE["accent_pressed"]};
}}

QPushButton.IconActionBtn {{
    background-color: #FFF7FA;
    color: {PALETTE["text_secondary"]};
    border: 1px solid #F6E0E8;
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 11px;
    font-weight: 500;
}}

QPushButton.IconActionBtn:hover {{
    background-color: {PALETTE["bg_soft_pink"]};
    border-color: {PALETTE["border_strong"]};
    color: {PALETTE["accent_pressed"]};
}}

QPushButton.DangerGhostBtn {{
    background-color: #FFFFFF;
    color: {PALETTE["danger"]};
    border: 1px solid #F8D4DA;
    border-radius: 8px;
    padding: 5px 9px;
    font-size: 11px;
}}

QPushButton.DangerGhostBtn:hover {{
    background-color: #FFF0F2;
    border-color: {PALETTE["danger"]};
}}

QPushButton.TagPill {{
    background-color: #FFFFFF;
    color: {PALETTE["text_secondary"]};
    border: 1px solid {PALETTE["border"]};
    border-radius: 13px;
    padding: 4px 12px;
    font-size: 12px;
}}

QPushButton.TagPill:hover {{
    background-color: #FFF3F7;
    border-color: {PALETTE["border_strong"]};
    color: {PALETTE["accent_pressed"]};
}}

QPushButton.TagPill:checked {{
    background-color: {PALETTE["accent"]};
    color: #FFFFFF;
    border-color: {PALETTE["accent"]};
    font-weight: 600;
}}

/* Inputs */
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextEdit {{
    background-color: #FFFFFF;
    border: 1px solid {PALETTE["border"]};
    border-radius: 10px;
    padding: 7px 11px;
    color: {PALETTE["text_primary"]};
    selection-background-color: #FAD0DF;
    selection-color: {PALETTE["text_primary"]};
}}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border: 1.5px solid {PALETTE["accent"]};
    background-color: #FFFDFE;
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QComboBox QAbstractItemView {{
    background-color: #FFFFFF;
    border: 1px solid {PALETTE["border"]};
    border-radius: 10px;
    selection-background-color: {PALETTE["bg_soft_pink"]};
    selection-color: {PALETTE["accent_pressed"]};
    outline: none;
    padding: 4px;
}}

QCheckBox {{
    spacing: 7px;
    color: {PALETTE["text_primary"]};
}}

QCheckBox::indicator {{
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1.5px solid #E8BDD0;
    background-color: #FFFFFF;
}}

QCheckBox::indicator:checked {{
    background-color: {PALETTE["accent"]};
    border-color: {PALETTE["accent"]};
}}

/* Progress bar */
QProgressBar {{
    background-color: #FBEBF1;
    border: none;
    border-radius: 6px;
    height: 10px;
    text-align: center;
    font-size: 11px;
    color: {PALETTE["text_secondary"]};
}}

QProgressBar::chunk {{
    background-color: {PALETTE["accent"]};
    border-radius: 6px;
}}

/* Sliders */
QSlider::groove:horizontal {{
    border: none;
    height: 5px;
    background: #F6DDE6;
    border-radius: 3px;
}}

QSlider::sub-page:horizontal {{
    background: {PALETTE["accent"]};
    border-radius: 3px;
}}

QSlider::handle:horizontal {{
    background: #FFFFFF;
    border: 2px solid {PALETTE["accent"]};
    width: 12px;
    height: 12px;
    margin: -5px 0;
    border-radius: 8px;
}}

QSlider::handle:horizontal:hover {{
    background: {PALETTE["bg_soft_pink"]};
}}

/* TabWidget */
QTabWidget::pane {{
    border: 1px solid {PALETTE["border"]};
    border-radius: 16px;
    background-color: #FFFFFF;
    top: -1px;
}}

QTabBar::tab {{
    background-color: #FFF5F8;
    color: {PALETTE["text_secondary"]};
    border: 1px solid {PALETTE["border"]};
    border-bottom: none;
    border-top-left-radius: 12px;
    border-top-right-radius: 12px;
    padding: 9px 20px;
    margin-right: 6px;
    font-weight: 600;
}}

QTabBar::tab:selected {{
    background-color: #FFFFFF;
    color: {PALETTE["accent_pressed"]};
    border-color: {PALETTE["border_strong"]};
}}

QTabBar::close-button {{
    subcontrol-position: right;
    margin: 2px;
    border-radius: 6px;
}}

QTabBar::close-button:hover {{
    background-color: {PALETTE["bg_soft_pink"]};
}}

/* ScrollAreas & Scrollbars */
QScrollArea {{
    border: none;
    background: transparent;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 2px 4px 2px;
}}

QScrollBar::handle:vertical {{
    background: #EED0DB;
    border-radius: 4px;
    min-height: 28px;
}}

QScrollBar::handle:vertical:hover {{
    background: #E5AEC3;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
}}

QScrollBar::handle:horizontal {{
    background: #EED0DB;
    border-radius: 4px;
    min-width: 28px;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

/* Player Bar */
QFrame#PlayerBar {{
    background-color: #FFFFFF;
    border-top: 1px solid {PALETTE["border"]};
}}

QListWidget {{
    background-color: #FFFFFF;
    border: 1px solid {PALETTE["border"]};
    border-radius: 12px;
    padding: 6px;
    outline: none;
}}

QListWidget::item {{
    padding: 8px 10px;
    border-radius: 8px;
}}

QListWidget::item:selected {{
    background-color: {PALETTE["bg_soft_pink"]};
    color: {PALETTE["accent_pressed"]};
}}
"""
