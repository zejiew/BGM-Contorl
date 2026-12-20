from __future__ import annotations

import urllib.parse

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import BROWSER_PROFILE_DIR, ensure_directories
from app.ui.theme import PALETTE, svg_icon

QUICK_SITES: list[tuple[str, str]] = [
    ("B站音乐", "https://www.bilibili.com/v/music/"),
    ("抖音", "https://www.douyin.com/"),
    ("网易云音乐", "https://music.163.com/"),
    ("QQ音乐", "https://y.qq.com/"),
    ("YouTube", "https://www.youtube.com/"),
    ("爱给网配乐", "https://www.aigei.com/music/"),
    ("必应搜歌", "https://cn.bing.com/"),
]

SEARCH_ENGINES: list[tuple[str, str]] = [
    ("B站搜配乐", "https://search.bilibili.com/all?keyword={q}"),
    ("抖音搜音乐", "https://www.douyin.com/search/{q}"),
    ("网易云搜歌", "https://music.163.com/#/search/m/?s={q}"),
    ("必应搜索", "https://cn.bing.com/search?q={q}"),
]

CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


class SakuraWebView(QWebEngineView):
    """QWebEngineView that opens popup/target=_blank links in a new tab."""

    new_tab_requested = Signal(object)  # QWebEngineView

    def __init__(self, profile: QWebEngineProfile, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._profile = profile
        page = QWebEnginePage(profile, self)
        self.setPage(page)

    def createWindow(self, window_type: QWebEnginePage.WebWindowType) -> QWebEngineView:  # noqa: N802
        new_view = SakuraWebView(self._profile)
        self.new_tab_requested.emit(new_view)
        return new_view


class BrowserView(QWidget):
    """Built-in Chromium browser for searching music/MV and sending URLs to yt-dlp."""

    send_url_to_downloader = Signal(str)
    status_message = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._profile: QWebEngineProfile | None = None
        self._initialized_home = False
        self._build_ui()

    def _ensure_profile(self) -> QWebEngineProfile:
        if self._profile is not None:
            return self._profile
        ensure_directories()
        profile = QWebEngineProfile("SakuraChromeProfile", self)
        profile.setPersistentStoragePath(str(BROWSER_PROFILE_DIR))
        profile.setCachePath(str(BROWSER_PROFILE_DIR / "cache"))
        profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies)
        profile.setHttpUserAgent(CHROME_UA)

        settings = profile.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)

        self._profile = profile
        return profile

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 10)
        root.setSpacing(10)

        # Header + Toolbar Card
        toolbar_card = QFrame()
        toolbar_card.setProperty("class", "PanelCard")
        tb_outer = QVBoxLayout(toolbar_card)
        tb_outer.setContentsMargins(14, 12, 14, 10)
        tb_outer.setSpacing(9)

        # Row 1: Navigation + Search Engine + URL/Search bar + Send to Downloader
        nav_row = QHBoxLayout()
        nav_row.setSpacing(7)

        self.back_btn = self._make_icon_btn("back", "后退")
        self.back_btn.clicked.connect(self._go_back)
        nav_row.addWidget(self.back_btn)

        self.fwd_btn = self._make_icon_btn("forward", "前进")
        self.fwd_btn.clicked.connect(self._go_forward)
        nav_row.addWidget(self.fwd_btn)

        self.reload_btn = self._make_icon_btn("reload", "刷新页面")
        self.reload_btn.clicked.connect(self._reload)
        nav_row.addWidget(self.reload_btn)

        self.home_btn = self._make_icon_btn("home", "回到音乐导航首页")
        self.home_btn.clicked.connect(self._go_home)
        nav_row.addWidget(self.home_btn)

        self.engine_combo = QComboBox()
        self.engine_combo.setFixedWidth(116)
        for name, tmpl in SEARCH_ENGINES:
            self.engine_combo.addItem(name, tmpl)
        nav_row.addWidget(self.engine_combo)

        self.url_edit = QLineEdit()
        self.url_edit.addAction(
            svg_icon("search", color=PALETTE["text_muted"], size=15),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self.url_edit.setPlaceholderText("输入歌名 / 关键词搜索配乐（如：伤感钢琴 BGM），或直接输入网址回车...")
        self.url_edit.setClearButtonEnabled(True)
        self.url_edit.returnPressed.connect(self._on_navigate_or_search)
        nav_row.addWidget(self.url_edit, 1)

        go_btn = QPushButton("搜索 / 前往")
        go_btn.setProperty("class", "SoftBtn")
        go_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        go_btn.clicked.connect(self._on_navigate_or_search)
        nav_row.addWidget(go_btn)

        self.send_dl_btn = QPushButton(" 下载当前页")
        self.send_dl_btn.setProperty("class", "PrimaryBtn")
        self.send_dl_btn.setIcon(svg_icon("download", color="#FFFFFF", size=14))
        self.send_dl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_dl_btn.setToolTip("将当前浏览页链接一键发送到内置 yt-dlp 下载器并解析画质")
        self.send_dl_btn.clicked.connect(self._on_send_current_url)
        nav_row.addWidget(self.send_dl_btn)

        tb_outer.addLayout(nav_row)

        # Row 2: Quick Music Site Pills + New Tab
        quick_row = QHBoxLayout()
        quick_row.setSpacing(6)
        hint_lbl = QLabel("内置 Chrome · 快捷搜歌：")
        hint_lbl.setStyleSheet(f"color: {PALETTE['text_secondary']}; font-size: 11px; font-weight: 600;")
        quick_row.addWidget(hint_lbl)

        for label, site_url in QUICK_SITES:
            pill = QPushButton(label)
            pill.setProperty("class", "TagPill")
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            pill.clicked.connect(lambda _=False, u=site_url: self.open_url_in_current_tab(u))
            quick_row.addWidget(pill)

        quick_row.addStretch(1)

        new_tab_btn = QPushButton(" 新建标签页")
        new_tab_btn.setProperty("class", "GhostBtn")
        new_tab_btn.setIcon(svg_icon("plus", color=PALETTE["accent_pressed"], size=13))
        new_tab_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_tab_btn.clicked.connect(lambda: self.add_new_tab(QUICK_SITES[0][1]))
        quick_row.addWidget(new_tab_btn)

        tb_outer.addLayout(quick_row)
        root.addWidget(toolbar_card)

        # Thin loading progress bar
        self.load_bar = QProgressBar()
        self.load_bar.setRange(0, 100)
        self.load_bar.setValue(0)
        self.load_bar.setTextVisible(False)
        self.load_bar.setFixedHeight(4)
        self.load_bar.setVisible(False)
        root.addWidget(self.load_bar)

        # Multi-tab Chromium viewport
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabCloseRequested.connect(self._close_tab)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        root.addWidget(self.tabs, 1)

    def _make_icon_btn(self, icon_name: str, tooltip: str) -> QPushButton:
        btn = QPushButton()
        btn.setProperty("class", "GhostBtn")
        btn.setIcon(svg_icon(icon_name, color=PALETTE["text_primary"], size=15))
        btn.setFixedSize(34, 34)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def ensure_loaded(self) -> None:
        if not self._initialized_home:
            self._initialized_home = True
            self.add_new_tab(QUICK_SITES[0][1], title="B站音乐")

    def add_new_tab(self, url: str | None = None, title: str = "新标签页", existing_view: SakuraWebView | None = None) -> SakuraWebView:
        profile = self._ensure_profile()
        view = existing_view or SakuraWebView(profile)
        view.new_tab_requested.connect(self._on_popup_view)
        view.urlChanged.connect(lambda qurl, v=view: self._on_view_url_changed(v, qurl))
        view.titleChanged.connect(lambda t, v=view: self._on_view_title_changed(v, t))
        view.loadStarted.connect(lambda v=view: self._on_load_started(v))
        view.loadProgress.connect(lambda p, v=view: self._on_load_progress(v, p))
        view.loadFinished.connect(lambda ok, v=view: self._on_load_finished(v, ok))

        idx = self.tabs.addTab(view, title)
        self.tabs.setCurrentIndex(idx)
        if url:
            view.setUrl(QUrl(url))
        return view

    def _on_popup_view(self, new_view: SakuraWebView) -> None:
        self.add_new_tab(url=None, title="加载中...", existing_view=new_view)

    def _current_view(self) -> SakuraWebView | None:
        w = self.tabs.currentWidget()
        return w if isinstance(w, SakuraWebView) else None

    def open_url_in_current_tab(self, url: str) -> None:
        view = self._current_view()
        if view is None:
            self.add_new_tab(url)
        else:
            view.setUrl(QUrl(url))

    def _on_navigate_or_search(self) -> None:
        raw = self.url_edit.text().strip()
        if not raw:
            return
        if raw.startswith(("http://", "https://")):
            target = raw
        elif "." in raw and " " not in raw and not any("\u4e00" <= ch <= "\u9fff" for ch in raw):
            target = f"https://{raw}"
        else:
            tmpl = str(self.engine_combo.currentData() or SEARCH_ENGINES[0][1])
            target = tmpl.format(q=urllib.parse.quote(raw))
        self.open_url_in_current_tab(target)

    def _go_back(self) -> None:
        v = self._current_view()
        if v:
            v.back()

    def _go_forward(self) -> None:
        v = self._current_view()
        if v:
            v.forward()

    def _reload(self) -> None:
        v = self._current_view()
        if v:
            v.reload()

    def _go_home(self) -> None:
        self.open_url_in_current_tab(QUICK_SITES[0][1])

    def _close_tab(self, index: int) -> None:
        if self.tabs.count() <= 1:
            self._go_home()
            return
        widget = self.tabs.widget(index)
        self.tabs.removeTab(index)
        if widget:
            widget.deleteLater()

    def _on_tab_changed(self, _index: int) -> None:
        v = self._current_view()
        if v:
            self.url_edit.setText(v.url().toString())

    def _on_view_url_changed(self, view: SakuraWebView, qurl: QUrl) -> None:
        if view is self._current_view():
            self.url_edit.setText(qurl.toString())

    def _on_view_title_changed(self, view: SakuraWebView, title: str) -> None:
        idx = self.tabs.indexOf(view)
        if idx >= 0:
            short = (title[:16] + "…") if len(title) > 16 else (title or "新标签页")
            self.tabs.setTabText(idx, short)
            self.tabs.setTabToolTip(idx, title)

    def _on_load_started(self, view: SakuraWebView) -> None:
        if view is self._current_view():
            self.load_bar.setValue(10)
            self.load_bar.setVisible(True)

    def _on_load_progress(self, view: SakuraWebView, progress: int) -> None:
        if view is self._current_view():
            self.load_bar.setValue(progress)

    def _on_load_finished(self, view: SakuraWebView, _ok: bool) -> None:
        if view is self._current_view():
            self.load_bar.setVisible(False)

    def _on_send_current_url(self) -> None:
        v = self._current_view()
        url = (v.url().toString() if v else self.url_edit.text()).strip()
        if not url or not url.startswith(("http://", "https://")):
            self.status_message.emit("当前页面没有可发送的有效网页链接")
            return
        self.send_url_to_downloader.emit(url)
