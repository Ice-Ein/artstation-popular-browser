"""对话框：Edge 登录、访问受限提示、图片查看器。"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .widgets import Dot, Spinner


class LoginDialog(QDialog):
    open_login_requested = Signal()
    reload_login_requested = Signal()
    check_login_requested = Signal()
    logout_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edge 登录状态")
        self.setModal(True)
        self.setMinimumWidth(600)
        self.setMaximumWidth(660)
        self._busy = False
        self._logged_in = False
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)

        title = QLabel("Edge 登录状态", self)
        title.setObjectName("DialogTitle")
        root.addWidget(title)

        desc = QLabel(
            "本工具使用 Microsoft Edge 的独立配置目录（data/msedge_profile）打开 ArtStation 登录页，由你在浏览器中手动登录。"
            "登录会话保存在该目录中，下次启动会自动复用，不会读取或改动你日常使用的 Edge。\n"
            "登录步骤：在 Edge 窗口中输入账号密码并点击 Sign in；ArtStation 可能弹出“One more step / Please complete a security check”"
            "（hCaptcha 图片或动态验证），这是网站的人机验证，需要你在 Edge 窗口中手动完成，工具不会绕过。"
            "若验证框空白或卡住，请点击下方“重新加载登录页”。登录成功后回到这里点击“检测登录状态”。\n"
            "说明：Edge 不允许自动化工具直接接管默认配置目录，因此无法直接读取你日常 Edge 里的登录状态；"
            "请在工具打开的 Edge 窗口中登录一次，之后无需重复登录。",
            self,
        )
        desc.setObjectName("DialogBody")
        desc.setWordWrap(True)
        root.addWidget(desc)

        self.status_box = QFrame(self)
        self.status_box.setObjectName("NoticeBox")
        status_layout = QHBoxLayout(self.status_box)
        status_layout.setContentsMargins(14, 11, 14, 11)
        status_layout.setSpacing(10)
        self.status_dot = Dot(self.status_box, "#8b94a3", 9)
        self.status_label = QLabel("游客模式：未登录（可正常浏览公开作品）", self.status_box)
        self.status_label.setObjectName("DialogStatus")
        self.status_label.setWordWrap(True)
        status_layout.addWidget(self.status_dot, 0, Qt.AlignTop)
        status_layout.addWidget(self.status_label, 1)
        root.addWidget(self.status_box)

        self.warning_box = QFrame(self)
        self.warning_box.setObjectName("NoticeBoxWarning")
        warning_layout = QHBoxLayout(self.warning_box)
        warning_layout.setContentsMargins(14, 10, 14, 10)
        self.warning_label = QLabel("", self.warning_box)
        self.warning_label.setObjectName("WarningLabel")
        self.warning_label.setWordWrap(True)
        warning_layout.addWidget(self.warning_label, 1)
        self.warning_box.hide()
        root.addWidget(self.warning_box)

        privacy = QLabel(
            "隐私说明：不会读取或保存你的密码，也不会上传登录凭证。"
            "如需退出，可点击下方“退出登录”，仅清除工具独立 Edge 配置中的会话，不影响你日常 Edge。",
            self,
        )
        privacy.setObjectName("Muted")
        privacy.setWordWrap(True)
        root.addWidget(privacy)

        self.action_row = QHBoxLayout()
        self.action_row.setSpacing(8)
        self.spinner = Spinner(self, 16)
        self.action_label = QLabel("", self)
        self.action_label.setObjectName("DialogStatus")
        self.action_label.setWordWrap(True)
        self.action_row.addWidget(self.spinner, 0, Qt.AlignVCenter)
        self.action_row.addWidget(self.action_label, 1)
        root.addLayout(self.action_row)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        self.open_btn = QPushButton("打开 Edge 登录页", self)
        self.open_btn.setObjectName("PrimaryButton")
        self.open_btn.setCursor(Qt.PointingHandCursor)
        self.open_btn.clicked.connect(self.open_login_requested.emit)
        buttons.addWidget(self.open_btn)

        self.reload_btn = QPushButton("重新加载登录页", self)
        self.reload_btn.setObjectName("GhostButton")
        self.reload_btn.setCursor(Qt.PointingHandCursor)
        self.reload_btn.clicked.connect(self.reload_login_requested.emit)
        buttons.addWidget(self.reload_btn)

        self.check_btn = QPushButton("检测登录状态", self)
        self.check_btn.setObjectName("GhostButton")
        self.check_btn.setCursor(Qt.PointingHandCursor)
        self.check_btn.clicked.connect(self.check_login_requested.emit)
        buttons.addWidget(self.check_btn)

        self.logout_btn = QPushButton("退出登录", self)
        self.logout_btn.setObjectName("DangerButton")
        self.logout_btn.setCursor(Qt.PointingHandCursor)
        self.logout_btn.clicked.connect(self.logout_requested.emit)
        self.logout_btn.hide()
        buttons.addWidget(self.logout_btn)

        buttons.addStretch(1)
        self.close_btn = QPushButton("关闭", self)
        self.close_btn.setObjectName("GhostButton")
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.clicked.connect(self.close)
        buttons.addWidget(self.close_btn)
        root.addLayout(buttons)

    def _set_buttons_enabled(self, enabled: bool) -> None:
        self.open_btn.setEnabled(enabled)
        self.reload_btn.setEnabled(enabled)
        self.check_btn.setEnabled(enabled)
        self.logout_btn.setEnabled(enabled)

    def set_busy(self, message: str) -> None:
        self._busy = True
        self._set_buttons_enabled(False)
        self.action_label.setObjectName("DialogStatus")
        self._repolish(self.action_label)
        self.action_label.setText(message)
        self.spinner.start()

    def stop_busy(self, message: str = "", kind: str = "normal") -> None:
        self._busy = False
        self._set_buttons_enabled(True)
        self.spinner.stop()
        object_names = {"normal": "DialogStatus", "success": "SuccessLabel", "error": "ErrorLabel", "warning": "WarningLabel"}
        self.action_label.setObjectName(object_names.get(kind, "DialogStatus"))
        self._repolish(self.action_label)
        self.action_label.setText(message)

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()

    def set_status(self, status: dict) -> None:
        logged_in = bool(status.get("logged_in"))
        self._logged_in = logged_in
        if logged_in:
            name = status.get("display_name") or status.get("full_name") or "已登录用户"
            username = status.get("username") or ""
            extra = f"（@{username}）" if username and username != name else ""
            self.status_dot.set_color("#35c98a")
            self.status_label.setText(f"已登录：{name}{extra}\n登录会话已保存在工具独立 Edge 配置中（下次启动自动复用）。")
            self.logout_btn.show()
        else:
            self.status_dot.set_color("#8b94a3")
            self.status_label.setText("游客模式：未登录（可正常浏览公开作品）")
            self.logout_btn.hide()

    def set_expired(self, message: str) -> None:
        self.warning_label.setText(message or "登录状态已失效，请重新登录。")
        self.warning_box.show()

    def clear_warning(self) -> None:
        self.warning_box.hide()
        self.warning_label.setText("")

    def handle_action(self, result: dict) -> None:
        action = result.get("action")
        ok = bool(result.get("ok"))
        message = result.get("message") or ""
        if action == "open_login":
            if ok:
                self.stop_busy(message, "normal")
            else:
                self.stop_busy(message, "error")
        elif action == "check_login":
            status = result.get("status") or {}
            if ok and status.get("logged_in"):
                self.clear_warning()
                self.set_status(status)
                self.stop_busy("登录成功，会话已保存到工具独立 Edge 配置，下次启动会自动复用，无需重复登录。", "success")
            elif ok:
                self.set_status(status)
                self.stop_busy("尚未检测到登录状态。请先在 Edge 登录页完成登录，再点击“检测登录状态”。", "warning")
            else:
                self.stop_busy(message or "检测登录状态失败。", "error")
        elif action == "logout":
            if ok:
                self.clear_warning()
                self.stop_busy(message or "已退出登录。", "success")
            else:
                self.stop_busy(message or "退出登录失败。", "error")


class AccessNoticeDialog(QDialog):
    retry_requested = Signal()
    login_requested = Signal()

    TITLES = {
        "challenge": "需要完成人机验证",
        "rate_limit": "请求过于频繁（HTTP 429）",
        "auth": "需要重新登录",
        "forbidden": "访问受限（HTTP 403）",
        "browser": "浏览器请求异常",
        "api_limit": "已达到接口分页上限",
        "api": "ArtStation 接口异常",
        "network": "无法连接 ArtStation",
    }

    HINTS = {
        "challenge": "已暂停数据加载，不会尝试绕过验证。请在弹出的 Edge 窗口中完成安全验证（例如点击/勾选验证框，或按页面提示操作），页面进入 ArtStation 后回到这里点击“重试”。",
        "rate_limit": "已暂停加载，不会自动重试或绕过限制。建议等待几分钟后再点击“重试”。",
        "auth": "请重新登录后再继续。公共作品数据仍可以游客模式浏览。",
        "forbidden": "ArtStation 拒绝了本次请求。请稍后再试；如持续出现，可在 Edge 中打开 ArtStation 确认账号状态。",
        "browser": "请确认 Edge 窗口仍然打开且网络正常，然后重试。",
        "api_limit": "ArtStation 搜索接口限制 page × per_page ≤ 10000。本工具每页 24 件，因此最多可继续加载到约 9,984 件；这不是本地人为设置的上限。",
        "api": "ArtStation 服务可能暂时不可用，请稍后重试。",
        "network": "网络连接被重置或超时（例如 net::ERR_CONNECTION_CLOSED）。请检查网络/代理后点击“重试”；工具不会高频重试。",
    }

    def __init__(self, parent, kind: str, message: str, title: Optional[str] = None) -> None:
        super().__init__(parent)
        self.kind = kind
        self.setWindowTitle(title or self.TITLES.get(kind, "提示"))
        self.setModal(True)
        self.setMinimumWidth(560)
        self.setMaximumWidth(640)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)

        heading = QLabel(self.windowTitle(), self)
        heading.setObjectName("DialogTitle")
        root.addWidget(heading)

        body = QLabel(message or "操作已暂停。", self)
        body.setObjectName("DialogBody")
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        root.addWidget(body)

        hint_text = self.HINTS.get(kind, "")
        if hint_text:
            warn_kinds = ("challenge", "rate_limit", "auth", "api_limit", "network")
            hint_box = QFrame(self)
            hint_box.setObjectName("NoticeBoxWarning" if kind in warn_kinds else "NoticeBox")
            hint_layout = QHBoxLayout(hint_box)
            hint_layout.setContentsMargins(14, 11, 14, 11)
            hint = QLabel(hint_text, hint_box)
            hint.setObjectName("WarningLabel" if kind in warn_kinds else "DialogStatus")
            hint.setWordWrap(True)
            hint_layout.addWidget(hint, 1)
            root.addWidget(hint_box)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch(1)
        if kind == "auth":
            login_btn = QPushButton("重新登录", self)
            login_btn.setObjectName("PrimaryButton")
            login_btn.setCursor(Qt.PointingHandCursor)
            login_btn.clicked.connect(self._on_login)
            buttons.addWidget(login_btn)
        elif kind != "api_limit":
            retry_btn = QPushButton("重试", self)
            retry_btn.setObjectName("PrimaryButton")
            retry_btn.setCursor(Qt.PointingHandCursor)
            retry_btn.clicked.connect(self._on_retry)
            buttons.addWidget(retry_btn)
        close_btn = QPushButton("知道了", self)
        close_btn.setObjectName("GhostButton")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        root.addLayout(buttons)

    def _on_retry(self) -> None:
        self.accept()
        self.retry_requested.emit()

    def _on_login(self) -> None:
        self.accept()
        self.login_requested.emit()


class ZoomView(QWidget):
    """支持滚轮缩放和拖动平移的图片查看区域。"""

    def __init__(self, pixmap: QPixmap, parent=None) -> None:
        super().__init__(parent)
        self._pixmap = pixmap
        self._zoom = 1.0
        self._offset = QPoint(0, 0)
        self._dragging = False
        self._last_pos = QPoint()
        self.setMinimumSize(400, 300)
        self.setCursor(Qt.OpenHandCursor)
        self.setStyleSheet("background: #07080a;")

    def _fit_scale(self) -> float:
        if self._pixmap.isNull() or self.width() <= 0 or self.height() <= 0:
            return 1.0
        return min(self.width() / self._pixmap.width(), self.height() / self._pixmap.height())

    def reset_view(self) -> None:
        self._zoom = 1.0
        self._offset = QPoint(0, 0)
        self.update()

    def wheelEvent(self, event) -> None:  # noqa: N802
        delta = event.angleDelta().y()
        if delta == 0:
            return
        factor = 1.15 if delta > 0 else 1 / 1.15
        new_zoom = max(0.2, min(8.0, self._zoom * factor))
        self._zoom = new_zoom
        self.update()
        event.accept()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._last_pos = event.position().toPoint()
            self.setCursor(Qt.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragging:
            pos = event.position().toPoint()
            self._offset += pos - self._last_pos
            self._last_pos = pos
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._dragging = False
            self.setCursor(Qt.OpenHandCursor)
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self.reset_view()
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#07080a"))
        if self._pixmap.isNull():
            p.setPen(QColor("#8b94a3"))
            p.drawText(self.rect(), Qt.AlignCenter, "图片无法显示")
            return
        scale = self._fit_scale() * self._zoom
        w = max(1, int(self._pixmap.width() * scale))
        h = max(1, int(self._pixmap.height() * scale))
        x = (self.width() - w) // 2 + self._offset.x()
        y = (self.height() - h) // 2 + self._offset.y()
        p.drawPixmap(x, y, w, h, self._pixmap)


class ImageViewerDialog(QDialog):
    def __init__(self, parent, pixmap: QPixmap, title: str = "图片查看") -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setStyleSheet("QDialog { background: #07080a; }")
        screen = QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.resize(int(geo.width() * 0.9), int(geo.height() * 0.88))
        else:
            self.resize(1280, 800)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        top = QFrame(self)
        top.setStyleSheet("QFrame { background: #101216; border-bottom: 1px solid #22252c; }")
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(18, 10, 14, 10)
        top_layout.setSpacing(12)
        title_label = QLabel(title, top)
        title_label.setStyleSheet("color: #f2f4f7; font-size: 13px; font-weight: 600; background: transparent; border: none;")
        title_label.setSizePolicy(title_label.sizePolicy().horizontalPolicy(), title_label.sizePolicy().verticalPolicy())
        top_layout.addWidget(title_label, 1)
        hint = QLabel("滚轮缩放 · 拖动平移 · 双击适应窗口 · Esc 关闭", top)
        hint.setStyleSheet("color: #7f8897; font-size: 12px; background: transparent; border: none;")
        top_layout.addWidget(hint)
        close_btn = QPushButton("关闭", top)
        close_btn.setObjectName("GhostButton")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        top_layout.addWidget(close_btn)
        root.addWidget(top)

        self.view = ZoomView(pixmap, self)
        root.addWidget(self.view, 1)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key_Escape:
            self.accept()
            return
        super().keyPressEvent(event)
