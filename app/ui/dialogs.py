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
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .widgets import Dot, Spinner


class LoginDialog(QDialog):
    browser_login_requested = Signal()
    browser_login_finish_requested = Signal()
    password_login_requested = Signal(str, str)
    check_login_requested = Signal()
    logout_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ArtStation 账号登录")
        self.setModal(True)
        self.setMinimumWidth(620)
        self.setMaximumWidth(700)
        self._busy = False
        self._logged_in = False
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(12)

        title = QLabel("ArtStation 账号登录", self)
        title.setObjectName("DialogTitle")
        root.addWidget(title)

        desc = QLabel(
            "工具的后台浏览器平时隐藏运行，不会弹出 Edge 窗口。登录有两种方式，推荐使用“方式一”。\n"
            "登录会话保存在工具独立配置目录（data/msedge_profile）中，下次启动自动复用；不会读取或改动你日常使用的 Edge。",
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

        # 方式一（推荐）：普通 Edge 窗口登录
        self.clean_box = QFrame(self)
        self.clean_box.setObjectName("Panel")
        clean_layout = QVBoxLayout(self.clean_box)
        clean_layout.setContentsMargins(16, 14, 16, 14)
        clean_layout.setSpacing(8)
        clean_title = QLabel("方式一（推荐）：普通 Edge 窗口登录", self.clean_box)
        clean_title.setObjectName("FieldLabel")
        clean_layout.addWidget(clean_title)
        clean_desc = QLabel(
            "暂停后台自动化浏览器，用同一个独立配置目录打开一个普通的 Edge 窗口（不带自动化/调试特征，最接近日常浏览器，"
            "触发风控的概率最低）。请在弹出的窗口中正常输入账号密码，并完成可能出现的“One more step”人机验证或两步验证；"
            "登录成功后关闭该 Edge 窗口，或点击“登录完成，检测并接管”，软件会自动保存会话并恢复后台隐藏运行。"
            "人机验证必须由真人完成，工具不会自动求解或绕过。",
            self.clean_box,
        )
        clean_desc.setObjectName("DialogStatus")
        clean_desc.setWordWrap(True)
        clean_layout.addWidget(clean_desc)
        clean_buttons = QHBoxLayout()
        clean_buttons.setSpacing(8)
        self.clean_btn = QPushButton("普通 Edge 窗口登录（推荐）", self.clean_box)
        self.clean_btn.setObjectName("PrimaryButton")
        self.clean_btn.setCursor(Qt.PointingHandCursor)
        self.clean_btn.clicked.connect(self.browser_login_requested.emit)
        clean_buttons.addWidget(self.clean_btn)
        self.finish_btn = QPushButton("登录完成，检测并接管", self.clean_box)
        self.finish_btn.setObjectName("PrimaryButton")
        self.finish_btn.setCursor(Qt.PointingHandCursor)
        self.finish_btn.clicked.connect(self.browser_login_finish_requested.emit)
        self.finish_btn.hide()
        clean_buttons.addWidget(self.finish_btn)
        clean_buttons.addStretch(1)
        clean_layout.addLayout(clean_buttons)
        root.addWidget(self.clean_box)

        # 方式二（备用）：软件内账号登录表单
        self.form_box = QFrame(self)
        self.form_box.setObjectName("Panel")
        form_layout = QVBoxLayout(self.form_box)
        form_layout.setContentsMargins(16, 14, 16, 14)
        form_layout.setSpacing(8)

        form_title = QLabel("方式二（备用）：软件内提交账号（自动填表，可能被 ArtStation 风控拦截）", self.form_box)
        form_title.setObjectName("FieldLabel")
        form_layout.addWidget(form_title)

        email_label = QLabel("ArtStation 账号邮箱", self.form_box)
        email_label.setObjectName("FieldLabel")
        form_layout.addWidget(email_label)
        self.email_edit = QLineEdit(self.form_box)
        self.email_edit.setObjectName("LoginInput")
        self.email_edit.setPlaceholderText("email@example.com")
        self.email_edit.setClearButtonEnabled(True)
        self.email_edit.setMaxLength(254)
        form_layout.addWidget(self.email_edit)

        password_row = QHBoxLayout()
        password_row.setSpacing(12)
        password_col = QVBoxLayout()
        password_col.setSpacing(8)
        password_label = QLabel("密码", self.form_box)
        password_label.setObjectName("FieldLabel")
        password_col.addWidget(password_label)
        self.password_edit = QLineEdit(self.form_box)
        self.password_edit.setObjectName("LoginInput")
        self.password_edit.setPlaceholderText("输入密码（仅本次使用，不会保存）")
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.password_edit.setMaxLength(256)
        self.password_edit.returnPressed.connect(self._request_password_login)
        password_col.addWidget(self.password_edit)
        password_row.addLayout(password_col, 1)

        self.login_btn = QPushButton("登录", self.form_box)
        self.login_btn.setObjectName("PrimaryButton")
        self.login_btn.setCursor(Qt.PointingHandCursor)
        self.login_btn.setMinimumWidth(96)
        self.login_btn.setMinimumHeight(40)
        self.login_btn.clicked.connect(self._request_password_login)
        password_row.addWidget(self.login_btn, 0, Qt.AlignBottom)
        form_layout.addLayout(password_row)
        root.addWidget(self.form_box)

        privacy = QLabel(
            "隐私说明：密码只写入工具专用 Edge 的 ArtStation 登录页表单用于本次登录，不会被保存、写入日志或上传到其他位置；"
            "登录成功后密码输入框会自动清空。退出登录仅清除工具独立配置中的会话，不影响你日常使用的 Edge。",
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
        buttons.setSpacing(8)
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
        self.clean_btn.setEnabled(enabled)
        self.finish_btn.setEnabled(enabled)
        self.login_btn.setEnabled(enabled)
        self.check_btn.setEnabled(enabled)
        self.logout_btn.setEnabled(enabled)
        self.email_edit.setEnabled(enabled)
        self.password_edit.setEnabled(enabled)

    def _request_password_login(self) -> None:
        if self._busy:
            return
        email = self.email_edit.text().strip()
        password = self.password_edit.text()
        if not email or not password:
            self.stop_busy("请输入 ArtStation 账号邮箱和密码。", "warning")
            return
        if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
            self.stop_busy("邮箱格式不正确，请输入注册 ArtStation 时使用的邮箱地址。", "warning")
            return
        self.set_busy("正在提交登录，请稍候…")
        self.password_login_requested.emit(email, password)

    def set_busy(self, message: str) -> None:
        self._busy = True
        self._set_buttons_enabled(False)
        self.finish_btn.hide()
        self.action_label.setObjectName("DialogStatus")
        self._repolish(self.action_label)
        self.action_label.setText(message)
        self.spinner.start()

    def set_prompt(self, message: str) -> None:
        """登录忙碌期间更新提示文字（不改变忙碌状态和按钮可用性）。"""
        if self._busy:
            self.action_label.setText(message)

    def stop_busy(self, message: str = "", kind: str = "normal") -> None:
        self._busy = False
        self._set_buttons_enabled(True)
        self.finish_btn.hide()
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
            self.password_edit.clear()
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
        if action == "login_prompt":
            # 登录过程中的阶段性提示（等待验证/两步验证/普通窗口登录等），保持忙碌状态并更新文字
            stage = result.get("stage")
            self.action_label.setObjectName("WarningLabel" if stage == "page_challenge" else "DialogStatus")
            self._repolish(self.action_label)
            self.action_label.setText(message)
            if stage == "clean_window":
                # 等待用户在普通 Edge 窗口中操作：显示“登录完成，检测并接管”按钮
                self.spinner.stop()
                self.finish_btn.show()
                self.finish_btn.setEnabled(True)
            elif not self.spinner.isVisible():
                self.spinner.start()
            return
        if action in ("password_login", "browser_login"):
            if ok:
                status = result.get("status") or {}
                self.password_edit.clear()
                self.clear_warning()
                if status:
                    self.set_status(status)
                self.stop_busy(message or "登录成功。", "success")
            else:
                self.password_edit.clear()
                self.stop_busy(message or "登录失败。", "error")
        elif action == "open_login":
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
        "browser": "后台浏览器异常时会自动重启（登录会话保留）。请确认网络正常后重试。",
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
