"""主窗口：工具栏、作品网格、分页加载、登录状态与访问限制提示。"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFontMetrics
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..browser_worker import BrowserWorker
from ..config import APP_NAME, APP_VERSION, PAGE_SIZE
from ..image_loader import ImageLoader
from ..models import fmt_count, year_options
from .detail_view import DetailView
from .dialogs import AccessNoticeDialog, LoginDialog
from .widgets import (
    Dot,
    EmptyState,
    FlowGrid,
    LogoMark,
    ProjectCard,
    Spinner,
    StatusChip,
    YearComboBox,
)

log = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self, worker: Optional[BrowserWorker] = None, image_loader: Optional[ImageLoader] = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} V{APP_VERSION}")
        self.resize(1440, 900)
        self.setMinimumSize(1080, 720)

        self.image_loader = image_loader or ImageLoader(self)
        self.worker = worker or BrowserWorker(self)

        self.current_year_key = str(datetime.now().year)
        self.current_page = 0
        self.has_more = True
        self.api_limit_reached = False
        self.api_total: Optional[int] = None
        self.is_loading = False
        self.load_id = 0
        self.loaded_ids: set[int] = set()
        self.projects_by_id: dict[int, dict] = {}
        self.browser_ready = False
        self.initial_load_done = False
        self.pending_retry: Optional[dict] = None
        self._status_full = ""
        self.login_status: dict = {"logged_in": False, "display_name": "", "username": ""}
        self._login_expired = False
        self.login_dialog: Optional[LoginDialog] = None
        self.notice_dialog: Optional[AccessNoticeDialog] = None
        self._closing = False

        self._build_ui()
        self._connect_worker()
        self._update_info()
        self._set_status("正在启动 Edge 并连接 ArtStation…", busy=True)
        self.worker.start()

    # ------------------------------------------------------------------ 构建界面
    def _build_ui(self) -> None:
        root = QWidget(self)
        root.setObjectName("Root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_toolbar())
        layout.addWidget(self._build_info_bar())

        self.stack = QStackedWidget(root)
        self.stack.addWidget(self._build_grid_page())
        self.detail_view = DetailView(self.image_loader, self.stack)
        self.detail_view.back_requested.connect(self._back_to_grid)
        self.detail_view.open_external.connect(self._open_external)
        self.detail_view.gallery_requested.connect(self._on_gallery_requested)
        self.stack.addWidget(self.detail_view)
        layout.addWidget(self.stack, 1)

        self._show_placeholder(
            "正在启动 Edge 并连接 ArtStation…",
            "浏览器在后台隐藏运行（不显示 Edge 窗口）。如出现人机验证，会自动弹出 Edge 窗口，请手动完成，本工具不会尝试绕过；也可点击右上角登录状态在软件内登录账号。",
        )

    def _build_toolbar(self) -> QWidget:
        bar = QFrame(self)
        bar.setObjectName("Toolbar")
        bar.setFixedHeight(68)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(22, 0, 22, 0)
        layout.setSpacing(12)

        layout.addWidget(LogoMark(bar, 36))
        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(1)
        title = QLabel(APP_NAME, bar)
        title.setObjectName("AppTitle")
        subtitle = QLabel(f"V{__version__} · ArtStation 公开作品浏览", bar)
        subtitle.setObjectName("AppSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        layout.addLayout(title_col)
        layout.addStretch(1)

        self.status_chip = StatusChip(bar)
        self.status_chip.set_state("checking", "正在检测登录…")
        self.status_chip.clicked.connect(lambda: self.show_login_dialog())
        layout.addWidget(self.status_chip)

        year_label = QLabel("年份", bar)
        year_label.setObjectName("Muted")
        layout.addWidget(year_label)
        self.year_combo = YearComboBox(bar)
        for label, key in year_options():
            self.year_combo.addItem(label, key)
        idx = self.year_combo.findData(self.current_year_key)
        if idx >= 0:
            self.year_combo.setCurrentIndex(idx)
        self.year_combo.currentIndexChanged.connect(self._on_year_changed)
        self.year_combo.setToolTip("默认展示当前年度发布的作品；可选择其他年份或全部年份。")
        layout.addWidget(self.year_combo)

        self.refresh_btn = QPushButton("⟳  刷新", bar)
        self.refresh_btn.setObjectName("GhostButton")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setToolTip("清除当前年份的搜索页缓存，重新获取第 1 页并刷新作品详情")
        self.refresh_btn.clicked.connect(self._on_refresh)
        layout.addWidget(self.refresh_btn)

        self.spinner = Spinner(bar, 16)
        layout.addWidget(self.spinner)
        self.status_label = QLabel("", bar)
        self.status_label.setObjectName("StatusText")
        self.status_label.setMinimumWidth(160)
        self.status_label.setMaximumWidth(320)
        layout.addWidget(self.status_label)
        return bar

    def _build_info_bar(self) -> QWidget:
        bar = QFrame(self)
        bar.setObjectName("InfoBar")
        bar.setFixedHeight(40)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(24, 0, 24, 0)
        layout.setSpacing(8)
        layout.addWidget(Dot(bar, "#13aff0", 6))
        self.rank_label = QLabel("", bar)
        self.rank_label.setObjectName("RankLabel")
        layout.addWidget(self.rank_label)
        layout.addStretch(1)
        self.scope_label = QLabel("", bar)
        self.scope_label.setObjectName("ScopeLabel")
        self.scope_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(self.scope_label)
        return bar

    def _build_grid_page(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.scroll = QScrollArea(page)
        self.scroll.setObjectName("GridScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.flow = FlowGrid()
        self.scroll.setWidget(self.flow)
        layout.addWidget(self.scroll)

        self.footer = QWidget(self.flow)
        self.footer.setFixedWidth(760)
        self.footer.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        footer_layout = QVBoxLayout(self.footer)
        footer_layout.setContentsMargins(0, 6, 0, 10)
        footer_layout.setSpacing(10)
        self.footer_summary = QLabel("", self.footer)
        self.footer_summary.setObjectName("FooterSummary")
        self.footer_summary.setAlignment(Qt.AlignCenter)
        self.footer_summary.setWordWrap(True)
        footer_layout.addWidget(self.footer_summary)
        self.load_more_btn = QPushButton("加载更多", self.footer)
        self.load_more_btn.setObjectName("LoadMoreButton")
        self.load_more_btn.setCursor(Qt.PointingHandCursor)
        self.load_more_btn.setMinimumWidth(280)
        self.load_more_btn.setFixedHeight(44)
        self.load_more_btn.clicked.connect(self._on_load_more)
        footer_layout.addWidget(self.load_more_btn, 0, Qt.AlignHCenter)
        self.footer_hint = QLabel("", self.footer)
        self.footer_hint.setObjectName("FooterHint")
        self.footer_hint.setAlignment(Qt.AlignCenter)
        self.footer_hint.setWordWrap(True)
        footer_layout.addWidget(self.footer_hint)
        self.footer.hide()
        self.flow.set_footer(self.footer)
        return page

    # ------------------------------------------------------------------ 工作线程信号
    def _connect_worker(self) -> None:
        w = self.worker
        w.browser_ready.connect(self._on_browser_ready)
        w.browser_failed.connect(self._on_browser_failed)
        w.login_changed.connect(self._on_login_changed)
        w.login_expired.connect(self._on_login_expired)
        w.login_action.connect(self._on_login_action)
        w.page_progress.connect(self._on_page_progress)
        w.page_item.connect(self._on_page_item)
        w.page_loaded.connect(self._on_page_loaded)
        w.page_failed.connect(self._on_page_failed)
        w.detail_ready.connect(self._on_detail_ready)
        w.detail_failed.connect(self._on_detail_failed)
        w.image_downloaded.connect(self.detail_view.on_image_downloaded)
        w.gallery_ready.connect(self.detail_view.on_gallery_ready)
        w.notice.connect(self._on_notice)

    # ------------------------------------------------------------------ 状态与提示
    def _set_status(self, text: str, busy: bool = False) -> None:
        self._status_full = text
        metrics = QFontMetrics(self.status_label.font())
        self.status_label.setText(metrics.elidedText(text, Qt.ElideRight, 300))
        self.status_label.setToolTip(text)
        if busy:
            self.spinner.start()
        else:
            self.spinner.stop()

    def _update_info(self) -> None:
        year_text = "全部年份" if self.current_year_key == "all" else f"{self.current_year_key} 年"
        self.rank_label.setText(
            f"原生点赞排序 · {year_text} · 已加载 {len(self.loaded_ids):,} 件"
        )
        self.rank_label.setToolTip(
            "排名方式：ArtStation 搜索接口 sorting=likes（服务端按点赞数从高到低返回，pro_first=0，不优先展示 Pro 作品）。\n"
            "年份过滤：published_at date_range + 按作品发布年份精确筛选；成人内容会被过滤。"
        )
        if self.api_total is not None:
            self.scope_label.setText(
                f"ArtStation 报告约 {self.api_total:,} 件（实时变化） · 本地缓存已启用"
            )
        else:
            self.scope_label.setText("ArtStation 搜索接口 likes 排序（非 Pro 优先） · 本地缓存已启用")
        self.scope_label.setToolTip(
            "数据来源：ArtStation 公开搜索接口与作品详情接口。\n"
            "已获取的搜索页（6 小时）与作品详情（24 小时）会缓存到本地；点击“刷新”可强制更新。"
        )

    def _show_placeholder(self, title: str, subtitle: str = "", button_text: str = "", callback=None) -> None:
        placeholder = EmptyState(title, subtitle)
        if button_text:
            btn = QPushButton(button_text)
            btn.setObjectName("PrimaryButton")
            btn.setCursor(Qt.PointingHandCursor)
            if callback is not None:
                btn.clicked.connect(callback)
            placeholder.add_button(btn)
        self.flow.set_placeholder(placeholder)

    def _set_footer(self, summary: str, hint: str = "", load_button: Optional[tuple[str, bool]] = None) -> None:
        self.footer.show()
        self.footer_summary.setText(summary)
        self.footer_hint.setText(hint)
        if load_button is not None:
            text, enabled = load_button
            self.load_more_btn.setText(text)
            self.load_more_btn.setEnabled(enabled)

    def _footer_after_loaded(self, payload: dict) -> None:
        loaded = len(self.loaded_ids)
        parts = [f"已加载 {loaded:,} 件作品"]
        if self.api_total is not None:
            parts.append(f"ArtStation 报告约 {self.api_total:,} 件（实时变化）")
        if payload.get("filtered_count"):
            parts.append(f"已过滤/跳过 {payload['filtered_count']} 件（成人内容、年份边界或重复项）")
        if payload.get("failed_count"):
            parts.append(f"详情获取失败 {payload['failed_count']} 件")
        summary = " · ".join(parts)
        if self.has_more:
            button = (f"加载更多（第 {self.current_page + 1} 页）", True)
            hint = (
                f"每页 {PAGE_SIZE} 件 · 不设固定 Top 数量 · "
                "已获取的搜索页与作品详情会缓存到本地，避免重复请求"
            )
        elif self.api_limit_reached:
            button = ("已到达接口分页上限", False)
            hint = "ArtStation 接口限制 page × per_page ≤ 10,000；每页 24 件，因此最多可继续加载到约 9,984 件。"
        else:
            button = ("没有更多作品了", False)
            hint = "已加载当前筛选条件下的全部可浏览作品。"
        self._set_footer(summary, hint, button)

    def _show_access_dialog(self, kind: str, message: str, retry_callback=None, title: Optional[str] = None) -> None:
        if self.notice_dialog is not None:
            try:
                self.notice_dialog.close()
            except Exception:
                pass
        dialog = AccessNoticeDialog(self, kind, message, title=title)
        if retry_callback is not None:
            dialog.retry_requested.connect(retry_callback)
        else:
            dialog.retry_requested.connect(self._retry_after_block)
        dialog.login_requested.connect(
            lambda: self.show_login_dialog(expired=True, expired_message="请重新登录后再继续。")
        )
        dialog.finished.connect(lambda _result, d=dialog: self._on_notice_finished(d))
        self.notice_dialog = dialog
        dialog.show()
        self._center_dialog(dialog)

    def _on_notice_finished(self, dialog: AccessNoticeDialog) -> None:
        if self.notice_dialog is dialog:
            self.notice_dialog = None

    def _center_dialog(self, dialog: QWidget) -> None:
        try:
            dialog.adjustSize()
            center = self.frameGeometry().center()
            dialog.move(center - dialog.rect().center())
        except Exception:
            pass

    # ------------------------------------------------------------------ 浏览器生命周期
    def _on_browser_ready(self, payload: dict) -> None:
        self.browser_ready = True
        self._browser_name = payload.get("browser") or "Microsoft Edge"
        blocked = payload.get("blocked_kind")
        if blocked:
            message = payload.get("message") or "ArtStation 返回了访问限制页面。"
            if blocked == "challenge":
                self._set_status("已暂停：需要完成人机验证", busy=False)
                self._show_placeholder(
                    "需要完成人机验证",
                    "已暂停连接 ArtStation，不会尝试绕过验证。请在弹出的 Edge 窗口中完成安全验证（例如点击/勾选验证框），页面进入 ArtStation 后点击“重试”。",
                    "重试",
                    lambda: self.worker.submit("retry_ready"),
                )
            else:
                self._set_status("已暂停：无法连接 ArtStation", busy=False)
                self._show_placeholder(
                    "无法连接 ArtStation",
                    f"{message}",
                    "重试",
                    lambda: self.worker.submit("retry_ready"),
                )
            self._show_access_dialog(
                blocked,
                message,
                retry_callback=lambda: self.worker.submit("retry_ready"),
            )
            return
        if not self.initial_load_done:
            self.initial_load_done = True
            self.start_load(1, reset=True, refresh=False)
        elif self.pending_retry is not None:
            self._retry_after_block()
        elif not self.loaded_ids and not self.is_loading:
            self.start_load(1, reset=True, refresh=False)

    def _on_browser_failed(self, message: str) -> None:
        self.browser_ready = False
        self.is_loading = False
        self._set_status("浏览器启动失败", busy=False)
        self._show_placeholder(
            "无法启动 Microsoft Edge",
            f"{message}\n\n请确认已安装 Microsoft Edge，并关闭占用应用专用配置目录（data/msedge_profile）的其他程序后重新启动本工具。",
        )
        self._set_footer("浏览器未就绪", "无法连接 ArtStation。", ("加载更多", False))
        self.footer.hide()

    # ------------------------------------------------------------------ 分页加载
    def start_load(self, page: int, reset: bool = False, refresh: bool = False) -> None:
        if self.is_loading and not reset:
            return
        self.load_id += 1
        load_id = self.load_id
        if reset:
            self.loaded_ids.clear()
            self.projects_by_id.clear()
            self.current_page = 0
            self.has_more = True
            self.api_limit_reached = False
            self.api_total = None
            self.pending_retry = None
            self.flow.clear_cards()
            self.footer.hide()
            self.stack.setCurrentIndex(0)
            self._show_placeholder(
                "正在加载作品…",
                "正在请求 ArtStation 原生点赞排序，并逐件获取真实详情。首次加载需要一些时间；浏览器在后台运行，无需打开或保持 Edge 窗口。",
            )
            self._update_info()
        self.is_loading = True
        self.pending_retry = {"page": page, "refresh": refresh}
        self._set_status("正在刷新当前年份…" if refresh else "正在请求 ArtStation 搜索…", busy=True)
        self.load_more_btn.setEnabled(False)
        self.load_more_btn.setText("正在加载…")
        if self.footer.isVisible():
            self.footer_summary.setText("正在加载下一页…")
        self.worker.submit_load(
            load_id,
            year_key=self.current_year_key,
            page=page,
            per_page=PAGE_SIZE,
            refresh=refresh,
        )

    def _on_year_changed(self, index: int) -> None:
        key = self.year_combo.itemData(index)
        if not key:
            return
        key = str(key)
        if key == self.current_year_key:
            return
        self.current_year_key = key
        self.start_load(1, reset=True, refresh=False)

    def _on_refresh(self) -> None:
        self.start_load(1, reset=True, refresh=True)

    def _on_load_more(self) -> None:
        if self.is_loading or not self.has_more:
            return
        self.start_load(self.current_page + 1, reset=False, refresh=False)

    def _on_page_progress(self, payload: dict) -> None:
        if int(payload.get("load_id", -1)) != self.load_id:
            return
        phase = payload.get("phase")
        if phase == "search":
            message = payload.get("message") or "正在请求 ArtStation 搜索…"
            self._set_status(message, busy=True)
            if self.footer.isVisible():
                self.footer_summary.setText(message)
        elif phase == "detail":
            done = int(payload.get("done", 0))
            total = int(payload.get("total", 0))
            message = f"正在获取作品详情 {min(done + 1, total)}/{total}…"
            self._set_status(message, busy=True)
            if self.footer.isVisible():
                self.footer_summary.setText(message)

    def _add_project(self, project: dict) -> bool:
        try:
            pid = int(project.get("id") or 0)
        except (TypeError, ValueError):
            return False
        if not pid or pid in self.loaded_ids:
            return False
        self.loaded_ids.add(pid)
        self.projects_by_id[pid] = project
        card = ProjectCard(project, self.image_loader)
        card.clicked.connect(self.open_detail)
        self.flow.add_card(card)
        self._update_info()
        return True

    def _on_page_item(self, payload: dict) -> None:
        if int(payload.get("load_id", -1)) != self.load_id:
            return
        project = payload.get("project")
        if isinstance(project, dict):
            self._add_project(project)
            if self.footer.isVisible():
                self.footer_summary.setText(f"已加载 {len(self.loaded_ids):,} 件，正在继续获取详情…")

    def _on_page_loaded(self, payload: dict) -> None:
        if int(payload.get("load_id", -1)) != self.load_id:
            return
        self.is_loading = False
        self.pending_retry = None
        for project in payload.get("items") or []:
            if isinstance(project, dict):
                self._add_project(project)
        self.current_page = int(payload.get("page", 1))
        self.has_more = bool(payload.get("has_more"))
        self.api_limit_reached = bool(payload.get("api_limit_reached"))
        self.api_total = payload.get("total_count")
        self._update_info()

        loaded = len(self.loaded_ids)
        if loaded == 0:
            if self.has_more:
                self._set_footer(
                    "本页暂无符合条件的新作品（可能因缓存或排序变化）",
                    "可以继续加载下一页，或切换年份/刷新。",
                    (f"加载更多（第 {self.current_page + 1} 页）", True),
                )
                self._show_placeholder(
                    "本页暂无符合条件的作品",
                    "可以点击下方“加载更多”继续获取下一页，或切换年份/刷新。",
                )
            else:
                self.footer.hide()
                self._show_placeholder(
                    "没有找到符合条件的作品",
                    "当前年份或筛选条件下没有可展示的作品。可以切换年份，或点击刷新重试。",
                    "刷新重试",
                    lambda: self.start_load(1, reset=True, refresh=True),
                )
        else:
            self._footer_after_loaded(payload)

        if payload.get("from_cache"):
            text = f"就绪 · 来自本地缓存（未重复请求搜索）"
        else:
            elapsed = float(payload.get("elapsed") or 0.0)
            text = f"就绪 · 已加载 {len(payload.get('items') or [])} 件，耗时 {elapsed:.1f} 秒"
        if payload.get("failed_count"):
            text += f" · 跳过 {payload['failed_count']} 件详情失败"
        self._set_status(text, busy=False)

    def _on_page_failed(self, payload: dict) -> None:
        if int(payload.get("load_id", -1)) != self.load_id:
            return
        self.is_loading = False
        page_value = payload.get("page")
        if page_value is None:
            page_value = self.pending_retry.get("page", 1) if self.pending_retry else 1
        page = int(page_value)
        self.pending_retry = {"page": page, "refresh": False}
        for project in payload.get("partial") or []:
            if isinstance(project, dict):
                self._add_project(project)
        kind = str(payload.get("kind") or "api")
        message = str(payload.get("message") or "加载失败。")
        self._update_info()
        self._set_status("已暂停：加载被中断，请查看提示", busy=False)

        if len(self.loaded_ids) == 0:
            self._show_placeholder(
                "加载已暂停",
                message,
                "重试",
                self._retry_after_block,
            )
        if kind == "api_limit":
            self.has_more = False
            self.api_limit_reached = True
            self._set_footer(
                f"已加载 {len(self.loaded_ids):,} 件 · 已到达接口分页上限",
                "ArtStation 接口限制 page × per_page ≤ 10,000；每页 24 件，因此最多约 9,984 件。",
                ("已到达接口分页上限", False),
            )
        else:
            self._set_footer(
                f"已暂停加载 · 已加载 {len(self.loaded_ids):,} 件",
                "处理访问限制或错误后，点击“重试”继续；本工具不会自动重试或绕过限制。",
                ("已暂停 · 请重试", False),
            )
        self._show_access_dialog(kind, message)

    def _retry_after_block(self) -> None:
        if self.is_loading:
            return
        if self.pending_retry is not None:
            page = int(self.pending_retry.get("page", 1))
            self.start_load(page, reset=(page == 1), refresh=False)
        elif not self.browser_ready:
            self._set_status("正在重试连接 ArtStation…", busy=True)
            self._show_placeholder("正在重试连接 ArtStation…", "请稍候。")
            self.worker.submit("retry_ready")
        else:
            self.start_load(1, reset=True, refresh=False)

    # ------------------------------------------------------------------ 登录
    def show_login_dialog(self, expired: bool = False, expired_message: str = "") -> None:
        if self.login_dialog is None:
            dialog = LoginDialog(self)
            dialog.browser_login_requested.connect(self._request_browser_login)
            dialog.browser_login_finish_requested.connect(self._request_finish_browser_login)
            dialog.password_login_requested.connect(self._request_password_login)
            dialog.check_login_requested.connect(self._request_check_login)
            dialog.logout_requested.connect(self._request_logout)
            dialog.finished.connect(lambda _result, d=dialog: self._on_login_dialog_closed(d))
            self.login_dialog = dialog
        dialog = self.login_dialog
        dialog.set_status(self.login_status)
        if expired or self._login_expired:
            dialog.set_expired(expired_message or "登录状态已失效，请重新登录。公共作品数据仍可以游客模式浏览。")
        if not dialog.isVisible():
            dialog.show()
            self._center_dialog(dialog)
        else:
            dialog.raise_()
            dialog.activateWindow()

    def _on_login_dialog_closed(self, dialog: LoginDialog) -> None:
        if self.login_dialog is dialog:
            self.login_dialog = None

    def _request_browser_login(self) -> None:
        if self.login_dialog is not None:
            self.login_dialog.set_busy("正在切换到普通 Edge 窗口，请稍候…")
        self.worker.submit("browser_login")

    def _request_finish_browser_login(self) -> None:
        self.worker.request_finish_clean_login()
        if self.login_dialog is not None:
            self.login_dialog.finish_btn.hide()
            self.login_dialog.set_prompt("正在关闭普通 Edge 窗口并检测登录状态…")
            self.login_dialog.spinner.start()

    def _request_password_login(self, email: str, password: str) -> None:
        if self.login_dialog is not None:
            self.login_dialog.email_edit.setText(email)
            self.login_dialog.set_busy("正在后台提交登录，请稍候…")
        self.worker.submit("password_login", email=email, password=password)

    def _request_check_login(self) -> None:
        if self.login_dialog is not None:
            self.login_dialog.set_busy("正在检测登录状态…")
        self.worker.submit("check_login")

    def _request_logout(self) -> None:
        if self.login_dialog is not None:
            self.login_dialog.set_busy("正在清除应用专用 Edge 配置中的登录会话…")
        self.worker.submit("logout")

    def _on_login_changed(self, status: dict) -> None:
        self.login_status = status or {"logged_in": False}
        logged_in = bool(self.login_status.get("logged_in"))
        if logged_in:
            self._login_expired = False
            name = str(self.login_status.get("display_name") or "已登录用户")
            metrics = QFontMetrics(self.status_chip.label.font())
            text = metrics.elidedText(f"已登录 · {name}", Qt.ElideRight, 150)
            self.status_chip.set_state("logged_in", text)
        elif self._login_expired:
            self.status_chip.set_state("expired", "登录已失效")
        else:
            self.status_chip.set_state("guest", "游客模式")
        if self.login_dialog is not None:
            self.login_dialog.set_status(self.login_status)
            if logged_in:
                self.login_dialog.clear_warning()

    def _on_login_expired(self, payload: dict) -> None:
        self._login_expired = True
        self.status_chip.set_state("expired", "登录已失效")
        message = str(payload.get("message") or "登录状态已失效，请重新登录。")
        if self.login_dialog is not None:
            self.login_dialog.set_status(self.login_status)
            self.login_dialog.set_expired(message)
        else:
            self.show_login_dialog(expired=True, expired_message=message)

    def _on_login_action(self, result: dict) -> None:
        action = result.get("action")
        ok = bool(result.get("ok"))
        if self.login_dialog is not None:
            self.login_dialog.handle_action(result)
        if action == "logout" and ok:
            self._login_expired = False
            self.status_chip.set_state("guest", "游客模式")
        elif action == "check_login" and ok:
            status = result.get("status") or {}
            if status.get("logged_in"):
                self._login_expired = False

    # ------------------------------------------------------------------ 详情页
    def open_detail(self, project: dict) -> None:
        if not isinstance(project, dict):
            return
        self.detail_view.show_project(project)
        self.stack.setCurrentIndex(1)
        if not project.get("detail_loaded"):
            self.worker.submit("load_detail", hash_id=str(project.get("hash_id") or ""), project=project)

    def _back_to_grid(self) -> None:
        self.detail_view.clear_current()
        self.stack.setCurrentIndex(0)

    def _on_detail_ready(self, payload: dict) -> None:
        project = payload.get("project")
        if not isinstance(project, dict):
            return
        pid = project.get("id")
        if pid in self.projects_by_id:
            self.projects_by_id[pid] = project
        self.detail_view.on_detail_ready(project)

    def _on_detail_failed(self, payload: dict) -> None:
        hash_id = str(payload.get("hash_id") or "")
        if hash_id != (self.detail_view.current_hash_id or ""):
            return
        kind = str(payload.get("kind") or "api")
        message = str(payload.get("message") or "获取作品详情失败。")
        project = self.detail_view.current_project

        def retry_detail() -> None:
            if project:
                self.worker.submit("load_detail", hash_id=hash_id, project=project)

        self._show_access_dialog(kind, message, retry_callback=retry_detail)

    def _on_gallery_requested(self, payload: dict) -> None:
        self.worker.submit_low("download_gallery", **payload)

    def _open_external(self, url: str) -> None:
        if not url:
            return
        ok = QDesktopServices.openUrl(QUrl(url))
        if not ok:
            QMessageBox.warning(self, "无法打开链接", f"系统未能打开浏览器：\n{url}")

    def _on_notice(self, payload: dict) -> None:
        kind = str(payload.get("kind") or "api")
        message = str(payload.get("message") or "操作失败。")
        if self.notice_dialog is not None and self.notice_dialog.isVisible():
            return
        self._show_access_dialog(kind, message, retry_callback=self._retry_after_block)

    # ------------------------------------------------------------------ 关闭
    def closeEvent(self, event) -> None:  # noqa: N802
        if self._closing:
            event.accept()
            return
        self._closing = True
        for dialog in (self.notice_dialog, self.login_dialog):
            try:
                if dialog is not None:
                    dialog.close()
            except Exception:
                pass
        try:
            self.image_loader.shutdown()
        except Exception:
            pass
        try:
            self.worker.stop()
            if not self.worker.wait(9000):
                log.warning("工作线程未在 9 秒内退出，尝试强制结束")
                self.worker.terminate()
                self.worker.wait(1500)
        except Exception:
            log.warning("关闭工作线程失败", exc_info=True)
        event.accept()
