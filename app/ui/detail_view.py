"""作品详情页：完整介绍、使用软件、标签、全部公开图片。"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..config import IMAGE_CACHE_DIR
from ..image_loader import ImageLoader
from ..models import fmt_count, fmt_date, sanitize_description_html
from .dialogs import ImageViewerDialog
from .widgets import AutoHeightTextBrowser, Avatar, DetailImageWidget, FlowLayout, Spinner


class DetailView(QWidget):
    back_requested = Signal()
    open_external = Signal(str)
    gallery_requested = Signal(dict)

    def __init__(self, image_loader: ImageLoader, parent=None) -> None:
        super().__init__(parent)
        self._image_loader = image_loader
        self.current_project: Optional[dict] = None
        self.current_hash_id: Optional[str] = None
        self._image_widgets: dict[str, DetailImageWidget] = {}
        self._image_pixmaps: dict[str, QPixmap] = {}
        self._missing: set[str] = set()
        self._gallery_requested = False
        self._build_ui()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        top = QFrame(self)
        top.setObjectName("DetailTopBar")
        top.setFixedHeight(60)
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(22, 0, 22, 0)
        top_layout.setSpacing(12)
        self.back_btn = QPushButton("← 返回作品列表", top)
        self.back_btn.setObjectName("GhostButton")
        self.back_btn.setCursor(Qt.PointingHandCursor)
        self.back_btn.clicked.connect(self.back_requested.emit)
        top_layout.addWidget(self.back_btn)
        self.top_title = QLabel("作品详情", top)
        self.top_title.setStyleSheet("font-size: 14px; font-weight: 600; color: #c9d0da; background: transparent;")
        top_layout.addWidget(self.top_title)
        top_layout.addStretch(1)
        self.top_open_btn = QPushButton("打开 ArtStation 原页面 ↗", top)
        self.top_open_btn.setObjectName("PrimaryButton")
        self.top_open_btn.setCursor(Qt.PointingHandCursor)
        self.top_open_btn.clicked.connect(self._open_external)
        top_layout.addWidget(self.top_open_btn)
        root.addWidget(top)

        self.scroll = QScrollArea(self)
        self.scroll.setObjectName("DetailScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        root.addWidget(self.scroll, 1)

        content = QWidget()
        content_layout = QHBoxLayout(content)
        content_layout.setContentsMargins(24, 26, 24, 40)
        content_layout.setSpacing(0)
        content_layout.addStretch(1)

        self.inner = QWidget()
        self.inner.setMaximumWidth(1120)
        self.inner.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        inner_layout = QVBoxLayout(self.inner)
        inner_layout.setContentsMargins(0, 0, 0, 0)
        inner_layout.setSpacing(16)
        content_layout.addWidget(self.inner, 10)
        content_layout.addStretch(1)
        self.scroll.setWidget(content)

        # ---- 标题与作者
        self.title_label = QLabel("", self.inner)
        self.title_label.setObjectName("DetailTitle")
        self.title_label.setWordWrap(True)
        self.title_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        inner_layout.addWidget(self.title_label)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(9)
        self.avatar = Avatar("?", 34, self.inner)
        meta_row.addWidget(self.avatar)
        self.author_label = QLabel("", self.inner)
        self.author_label.setObjectName("DetailAuthor")
        meta_row.addWidget(self.author_label)
        self.username_label = QLabel("", self.inner)
        self.username_label.setObjectName("Muted")
        meta_row.addWidget(self.username_label)
        meta_row.addStretch(1)
        inner_layout.addLayout(meta_row)

        stats_row = QHBoxLayout()
        stats_row.setSpacing(8)
        self.likes_pill = QLabel("", self.inner)
        self.likes_pill.setObjectName("StatPillAccent")
        self.views_pill = QLabel("", self.inner)
        self.views_pill.setObjectName("StatPill")
        self.date_pill = QLabel("", self.inner)
        self.date_pill.setObjectName("StatPill")
        stats_row.addWidget(self.likes_pill)
        stats_row.addWidget(self.views_pill)
        stats_row.addWidget(self.date_pill)
        stats_row.addStretch(1)
        inner_layout.addLayout(stats_row)

        # ---- 作品介绍
        desc_panel = QFrame(self.inner)
        desc_panel.setObjectName("Panel")
        desc_layout = QVBoxLayout(desc_panel)
        desc_layout.setContentsMargins(20, 16, 20, 18)
        desc_layout.setSpacing(10)
        desc_header = QHBoxLayout()
        desc_title = QLabel("作品介绍", desc_panel)
        desc_title.setObjectName("SectionTitle")
        desc_header.addWidget(desc_title)
        desc_header.addStretch(1)
        desc_note = QLabel("作者原文 · 完整展示", desc_panel)
        desc_note.setObjectName("Muted")
        desc_header.addWidget(desc_note)
        desc_layout.addLayout(desc_header)
        self.description_browser = AutoHeightTextBrowser(desc_panel)
        desc_layout.addWidget(self.description_browser)
        self.description_missing = QLabel("未知（作者未填写作品介绍）", desc_panel)
        self.description_missing.setObjectName("Muted")
        self.description_missing.setWordWrap(True)
        desc_layout.addWidget(self.description_missing)
        inner_layout.addWidget(desc_panel)

        # ---- 使用软件与标签
        meta_panel = QFrame(self.inner)
        meta_panel.setObjectName("Panel")
        meta_layout = QVBoxLayout(meta_panel)
        meta_layout.setContentsMargins(20, 16, 20, 18)
        meta_layout.setSpacing(13)

        sw_row = QHBoxLayout()
        sw_row.setSpacing(12)
        sw_title = QLabel("使用软件", meta_panel)
        sw_title.setObjectName("BodyText")
        sw_title.setFixedWidth(68)
        sw_title.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        sw_row.addWidget(sw_title)
        sw_body = QVBoxLayout()
        sw_body.setSpacing(0)
        self.software_chips = QWidget(meta_panel)
        self.software_flow = FlowLayout(self.software_chips, 0, 8, 8)
        self.software_empty = QLabel("未知（作者未填写）", meta_panel)
        self.software_empty.setObjectName("Muted")
        sw_body.addWidget(self.software_chips)
        sw_body.addWidget(self.software_empty)
        sw_row.addLayout(sw_body, 1)
        meta_layout.addLayout(sw_row)

        tag_row = QHBoxLayout()
        tag_row.setSpacing(12)
        tag_title = QLabel("标签", meta_panel)
        tag_title.setObjectName("BodyText")
        tag_title.setFixedWidth(68)
        tag_title.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        tag_row.addWidget(tag_title)
        tag_body = QVBoxLayout()
        tag_body.setSpacing(0)
        self.tag_chips = QWidget(meta_panel)
        self.tag_flow = FlowLayout(self.tag_chips, 0, 8, 8)
        self.tag_empty = QLabel("未知（作者未填写）", meta_panel)
        self.tag_empty.setObjectName("Muted")
        tag_body.addWidget(self.tag_chips)
        tag_body.addWidget(self.tag_empty)
        tag_row.addLayout(tag_body, 1)
        meta_layout.addLayout(tag_row)
        inner_layout.addWidget(meta_panel)

        # ---- 图片画廊
        gallery_header = QHBoxLayout()
        gallery_header.setSpacing(10)
        gallery_title = QLabel("作品图片", self.inner)
        gallery_title.setObjectName("SectionTitle")
        gallery_header.addWidget(gallery_title)
        self.gallery_count_label = QLabel("", self.inner)
        self.gallery_count_label.setObjectName("Muted")
        gallery_header.addWidget(self.gallery_count_label)
        gallery_header.addStretch(1)
        self.gallery_spinner = Spinner(self.inner, 14)
        gallery_header.addWidget(self.gallery_spinner)
        self.gallery_status_label = QLabel("", self.inner)
        self.gallery_status_label.setObjectName("Muted")
        gallery_header.addWidget(self.gallery_status_label)
        self.retry_gallery_btn = QPushButton("重试加载图片", self.inner)
        self.retry_gallery_btn.setObjectName("LinkButton")
        self.retry_gallery_btn.setCursor(Qt.PointingHandCursor)
        self.retry_gallery_btn.clicked.connect(self.retry_gallery)
        self.retry_gallery_btn.hide()
        gallery_header.addWidget(self.retry_gallery_btn)
        inner_layout.addLayout(gallery_header)

        self.gallery_container = QWidget(self.inner)
        self.gallery_layout = QVBoxLayout(self.gallery_container)
        self.gallery_layout.setContentsMargins(0, 0, 0, 0)
        self.gallery_layout.setSpacing(14)
        inner_layout.addWidget(self.gallery_container)

        self.gallery_empty = QLabel("未知（该作品没有公开图片）", self.inner)
        self.gallery_empty.setObjectName("Muted")
        self.gallery_empty.hide()
        inner_layout.addWidget(self.gallery_empty)

        inner_layout.addSpacing(4)
        footer_row = QHBoxLayout()
        footer_row.addStretch(1)
        self.bottom_open_btn = QPushButton("打开 ArtStation 原页面 ↗", self.inner)
        self.bottom_open_btn.setObjectName("PrimaryButton")
        self.bottom_open_btn.setCursor(Qt.PointingHandCursor)
        self.bottom_open_btn.clicked.connect(self._open_external)
        footer_row.addWidget(self.bottom_open_btn)
        footer_row.addStretch(1)
        inner_layout.addLayout(footer_row)

    # ------------------------------------------------------------------ 数据填充
    def show_project(self, project: dict) -> None:
        self.current_project = dict(project)
        self.current_hash_id = str(project.get("hash_id") or "")
        self._gallery_requested = False
        self._missing.clear()
        self._image_widgets.clear()
        self._image_pixmaps.clear()

        title = str(project.get("title") or "未知")
        self.title_label.setText(title)
        self.top_title.setText(self._elide(title, 42))
        self.top_title.setToolTip(title)

        author = str(project.get("author_name") or "未知")
        username = str(project.get("author_username") or "")
        self.avatar.set_name(author)
        self.author_label.setText(author)
        self.username_label.setText(f"@{username}" if username else "")

        likes = project.get("likes_count")
        views = project.get("views_count")
        published = project.get("published_at")
        self.likes_pill.setText(f"♥  点赞  {fmt_count(likes)}")
        self.views_pill.setText(f"浏览  {fmt_count(views)}")
        self.date_pill.setText(f"发布  {fmt_date(published)}")
        if likes is None:
            self.likes_pill.setObjectName("StatPill")
            self._repolish(self.likes_pill)
        else:
            self.likes_pill.setObjectName("StatPillAccent")
            self._repolish(self.likes_pill)

        self._fill_description(project.get("description_html") or "")
        self._fill_chips(project.get("software") or [], self.software_flow, "SoftwareChip", self.software_chips, self.software_empty)
        self._fill_chips(project.get("tags") or [], self.tag_flow, "TagChip", self.tag_chips, self.tag_empty)
        self._build_gallery(project)

        QTimer.singleShot(0, self._scroll_top)

    @staticmethod
    def _elide(text: str, max_len: int) -> str:
        return text if len(text) <= max_len else text[: max_len - 1] + "…"

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()

    def _fill_description(self, raw_html: str) -> None:
        cleaned = sanitize_description_html(raw_html)
        text_only = re.sub(r"<[^>]+>", "", cleaned).strip()
        has_link = "<a " in cleaned
        if cleaned and (text_only or has_link):
            wrapped = f"<div style='color:#d7dbe2;'>{cleaned}</div>"
            self.description_browser.set_html(wrapped)
            self.description_browser.show()
            self.description_missing.hide()
        else:
            self.description_browser.hide()
            self.description_browser.setHtml("")
            self.description_missing.show()

    @staticmethod
    def _clear_flow(flow: FlowLayout) -> None:
        while flow.count():
            item = flow.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _fill_chips(self, names: list, flow: FlowLayout, object_name: str, container: QWidget, empty_label: QLabel) -> None:
        self._clear_flow(flow)
        cleaned = [str(n).strip() for n in names if str(n).strip()]
        if not cleaned:
            container.hide()
            empty_label.show()
            return
        empty_label.hide()
        container.show()
        for name in cleaned:
            chip = QLabel(name, container)
            chip.setObjectName(object_name)
            chip.setToolTip(name)
            flow.addWidget(chip)

    def _clear_gallery(self) -> None:
        while self.gallery_layout.count():
            item = self.gallery_layout.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.gallery_empty.hide()
        self.retry_gallery_btn.hide()
        self.gallery_status_label.setText("")
        self.gallery_spinner.stop()

    def _build_gallery(self, project: dict) -> None:
        self._clear_gallery()
        assets = [a for a in (project.get("assets") or []) if isinstance(a, dict) and a.get("url")]
        self.gallery_count_label.setText(f"共 {len(assets)} 张公开图片" if assets else "暂无公开图片")
        if not assets:
            self.gallery_empty.show()
            return
        pending: list[str] = []
        for idx, asset in enumerate(assets):
            url = str(asset["url"])
            widget = DetailImageWidget(idx, len(assets), asset, self.gallery_container)
            self._image_widgets[url] = widget
            widget.image.clicked.connect(lambda u=url: self._open_viewer(u))
            self.gallery_layout.addWidget(widget)
            cached = self._image_loader.load_cached(url)
            if cached is not None:
                widget.image.set_pixmap(cached)
                self._image_pixmaps[url] = cached
            else:
                widget.image.set_placeholder("正在加载图片…", "将从该作品的公开页面加载")
                pending.append(url)
        if pending:
            self._missing = set(pending)
            self.gallery_status_label.setObjectName("Muted")
            self._repolish(self.gallery_status_label)
            self.gallery_status_label.setText(f"正在加载 {len(pending)} 张图片…")
            self.gallery_spinner.start()
            self.request_gallery()
        else:
            self.gallery_status_label.setObjectName("Muted")
            self._repolish(self.gallery_status_label)
            self.gallery_status_label.setText("全部图片已从本地缓存加载")

    def request_gallery(self) -> None:
        if not self.current_project or self._gallery_requested or not self._missing:
            return
        self._gallery_requested = True
        assets = [a for a in (self.current_project.get("assets") or []) if isinstance(a, dict) and a.get("url")]
        self.gallery_requested.emit(
            {
                "hash_id": self.current_hash_id,
                "artwork_url": self.current_project.get("original_url") or "",
                "urls": [str(a["url"]) for a in assets],
            }
        )

    def retry_gallery(self) -> None:
        if not self.current_project or not self._missing:
            return
        for url in self._missing:
            widget = self._image_widgets.get(url)
            if widget is not None:
                widget.image.set_placeholder("正在加载图片…", "将从该作品的公开页面加载")
                try:
                    widget.image.clicked.disconnect()
                except Exception:
                    pass
                widget.image.clicked.connect(lambda u=url: self._open_viewer(u))
        self.gallery_status_label.setObjectName("Muted")
        self._repolish(self.gallery_status_label)
        self.gallery_status_label.setText(f"正在重新加载 {len(self._missing)} 张图片…")
        self.retry_gallery_btn.hide()
        self.gallery_spinner.start()
        self._gallery_requested = False
        self.request_gallery()

    # ------------------------------------------------------------------ 来自工作线程的信号
    def on_image_downloaded(self, payload: dict) -> None:
        if not self.current_hash_id or payload.get("hash_id") != self.current_hash_id:
            return
        url = str(payload.get("url") or "")
        path = str(payload.get("path") or "")
        widget = self._image_widgets.get(url)
        if widget is None:
            return
        pixmap = QPixmap(path)
        if pixmap.isNull():
            return
        widget.image.set_pixmap(pixmap)
        self._image_pixmaps[url] = pixmap
        self._missing.discard(url)
        try:
            widget.image.clicked.disconnect()
        except Exception:
            pass
        widget.image.clicked.connect(lambda u=url: self._open_viewer(u))
        remaining = len(self._missing)
        if remaining > 0:
            self.gallery_status_label.setText(f"正在加载 {remaining} 张图片…")
        else:
            self.gallery_spinner.stop()
            self.gallery_status_label.setText("全部公开图片已加载")

    def on_gallery_ready(self, payload: dict) -> None:
        if not self.current_hash_id or payload.get("hash_id") != self.current_hash_id:
            return
        self._gallery_requested = False
        self.gallery_spinner.stop()
        missing = [str(u) for u in (payload.get("missing") or []) if u]
        if missing:
            self._missing = set(missing)
            for url in missing:
                widget = self._image_widgets.get(url)
                if widget is not None:
                    widget.image.set_placeholder("图片加载失败", "可点击“重试加载图片”或打开 ArtStation 原页面查看")
            self.gallery_status_label.setObjectName("WarningText")
            self._repolish(self.gallery_status_label)
            self.gallery_status_label.setText(f"{len(missing)} 张图片未能加载")
            self.retry_gallery_btn.show()
        else:
            self._missing.clear()
            self.gallery_status_label.setObjectName("Muted")
            self._repolish(self.gallery_status_label)
            self.gallery_status_label.setText("全部公开图片已加载")
            self.retry_gallery_btn.hide()

    def on_detail_ready(self, project: dict) -> None:
        if self.current_hash_id and str(project.get("hash_id") or "") == self.current_hash_id:
            self.show_project(project)

    def clear_current(self) -> None:
        self.current_hash_id = None
        self.current_project = None

    # ------------------------------------------------------------------ 交互
    def _scroll_top(self) -> None:
        try:
            self.scroll.verticalScrollBar().setValue(0)
        except Exception:
            pass

    def _open_external(self) -> None:
        if self.current_project:
            url = self.current_project.get("original_url") or ""
            if url:
                self.open_external.emit(str(url))

    def _open_viewer(self, url: str) -> None:
        pixmap = self._image_pixmaps.get(url)
        if pixmap is None:
            pixmap = self._image_loader.load_cached(url)
            if pixmap is not None:
                self._image_pixmaps[url] = pixmap
        if pixmap is None or pixmap.isNull():
            return
        index = 0
        for i, u in enumerate(self._image_widgets.keys()):
            if u == url:
                index = i
                break
        title = f"{self.current_project.get('title', '作品') if self.current_project else '作品'} · 图片 {index + 1:02d}"
        dialog = ImageViewerDialog(self, pixmap, title)
        dialog.exec()
