"""通用界面组件：Logo、加载动画、卡片、流式布局、图片控件等。"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..image_loader import ImageLoader
from ..models import fmt_count, fmt_date


# ---------------------------------------------------------------------------
# 基础装饰组件
# ---------------------------------------------------------------------------
class LogoMark(QWidget):
    def __init__(self, parent=None, size: int = 36) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor("#22c4ff"))
        grad.setColorAt(1.0, QColor("#0a7fb5"))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(rect, 10, 10)
        font = QFont("Segoe UI", int(self.height() * 0.48))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#ffffff"))
        p.drawText(rect.adjusted(0, -1, 0, 0), Qt.AlignCenter, "A")


class Spinner(QWidget):
    def __init__(self, parent=None, size: int = 16, color: str = "#13aff0") -> None:
        super().__init__(parent)
        self._size = size
        self._color = QColor(color)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(70)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(size, size)
        self.hide()

    def start(self) -> None:
        self.show()
        if not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        self.hide()

    def _tick(self) -> None:
        self._angle = (self._angle + 30) % 360
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(self._color, 2.2)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        rect = QRectF(2, 2, self.width() - 4, self.height() - 4)
        p.drawArc(rect, int((90 - self._angle) * 16), int(250 * 16))


class Dot(QWidget):
    def __init__(self, parent=None, color: str = "#8b94a3", size: int = 8) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(size, size)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(self._color)
        p.drawEllipse(QRectF(0, 0, self.width(), self.height()))


class StatusChip(QFrame):
    clicked = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("StatusChip")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(36)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(13, 0, 14, 0)
        layout.setSpacing(8)
        self.dot = Dot(self, "#8b94a3", 8)
        self.label = QLabel("游客模式", self)
        self.label.setStyleSheet("font-size: 12px; font-weight: 600; color: #e8ebf1; background: transparent;")
        layout.addWidget(self.dot)
        layout.addWidget(self.label)
        self.setToolTip("点击查看 Edge 登录状态")

    def set_state(self, state: str, text: str) -> None:
        colors = {"logged_in": "#35c98a", "guest": "#8b94a3", "expired": "#ff5c6c", "checking": "#f0b429"}
        self.dot.set_color(colors.get(state, "#8b94a3"))
        self.label.setText(text)
        self.setToolTip("点击查看 Edge 登录状态")

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class YearComboBox(QComboBox):
    """自绘下拉箭头的年份选择框。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(36)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#9aa3b2"))
        font = QFont("Segoe UI Symbol", 9)
        p.setFont(font)
        arrow_rect = QRect(self.width() - 28, 0, 22, self.height())
        p.drawText(arrow_rect, Qt.AlignCenter, "▾")


class Avatar(QWidget):
    PALETTE = ("#2d7ff9", "#7c5cff", "#e05a8a", "#1fa88a", "#e08a2e", "#3f9bd8", "#b05cff", "#d05c5c")

    def __init__(self, name: str, size: int = 22, parent=None) -> None:
        super().__init__(parent)
        self._name = (name or "?").strip()
        self._size = size
        self.setFixedSize(size, size)

    def set_name(self, name: str) -> None:
        self._name = (name or "?").strip()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color_index = sum(ord(ch) for ch in self._name) % len(self.PALETTE)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.PALETTE[color_index]))
        p.drawEllipse(QRectF(0, 0, self._size, self._size))
        initial = self._name[:1].upper() if self._name else "?"
        font = QFont("Segoe UI", max(8, int(self._size * 0.46)))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(0, 0, self._size, self._size), Qt.AlignCenter, initial)


# ---------------------------------------------------------------------------
# 流式布局（标签 chips）
# ---------------------------------------------------------------------------
class FlowLayout(QLayout):
    def __init__(self, parent=None, margin: int = 0, h_spacing: int = 8, v_spacing: int = 8) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._h_space = h_spacing
        self._v_space = v_spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> Optional[QLayoutItem]:  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> Optional[QLayoutItem]:  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientations(Qt.Orientation(0))

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x = effective.x()
        y = effective.y()
        line_height = 0
        for item in self._items:
            widget = item.widget()
            if widget is not None and not widget.isVisible():
                continue
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h_space
            if next_x - self._h_space > effective.right() and line_height > 0:
                x = effective.x()
                y = y + line_height + self._v_space
                next_x = x + hint.width() + self._h_space
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


# ---------------------------------------------------------------------------
# 封面与作品卡片
# ---------------------------------------------------------------------------
class CoverLabel(QWidget):
    def __init__(self, parent=None, width: int = 300, height: int = 300) -> None:
        super().__init__(parent)
        self._pixmap: Optional[QPixmap] = None
        self._placeholder = "正在加载封面…"
        self.setFixedSize(width, height)

    def set_pixmap(self, pixmap: Optional[QPixmap]) -> None:
        self._pixmap = pixmap
        self.update()

    def set_placeholder(self, text: str) -> None:
        self._placeholder = text
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        path = QPainterPath()
        w, h = self.width(), self.height()
        radius = 12.0
        path.moveTo(0, radius)
        path.arcTo(QRectF(0, 0, radius * 2, radius * 2), 180, -90)
        path.lineTo(w - radius, 0)
        path.arcTo(QRectF(w - radius * 2, 0, radius * 2, radius * 2), 90, -90)
        path.lineTo(w, h)
        path.lineTo(0, h)
        path.closeSubpath()
        p.setClipPath(path)
        if self._pixmap is not None and not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                QSize(w, h), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            )
            sx = max(0, (scaled.width() - w) // 2)
            sy = max(0, (scaled.height() - h) // 2)
            p.drawPixmap(0, 0, scaled, sx, sy, w, h)
        else:
            grad = QLinearGradient(0, 0, w, h)
            grad.setColorAt(0.0, QColor("#1b2028"))
            grad.setColorAt(1.0, QColor("#12151a"))
            p.fillRect(0, 0, w, h, grad)
            p.setPen(QColor("#667080"))
            font = QFont("Microsoft YaHei UI", 10)
            p.setFont(font)
            p.drawText(QRect(0, 0, w, h), Qt.AlignCenter, self._placeholder)
        p.end()


class ProjectCard(QFrame):
    clicked = Signal(dict)

    COVER = 300
    CARD_HEIGHT = 426

    def __init__(self, project: dict, image_loader: ImageLoader, parent=None) -> None:
        super().__init__(parent)
        self.project = dict(project)
        self.cover_url = str(project.get("cover_url") or "")
        self._image_loader = image_loader
        self.setObjectName("ProjectCard")
        self.setFixedSize(self.COVER, self.CARD_HEIGHT)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setToolTip("点击查看完整介绍与全部公开图片")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.cover = CoverLabel(self, self.COVER, self.COVER)
        self.cover.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        root.addWidget(self.cover)

        body = QWidget(self)
        body.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(14, 11, 14, 12)
        body_layout.setSpacing(6)

        title = str(project.get("title") or "未知")
        self.title_label = QLabel(title, body)
        self.title_label.setObjectName("CardTitle")
        self.title_label.setWordWrap(True)
        self.title_label.setFixedHeight(42)
        self.title_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.title_label.setToolTip(title)
        self.title_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        body_layout.addWidget(self.title_label)

        author_row = QWidget(body)
        author_row.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        author_layout = QHBoxLayout(author_row)
        author_layout.setContentsMargins(0, 0, 0, 0)
        author_layout.setSpacing(7)
        author_name = str(project.get("author_name") or "未知")
        author_layout.addWidget(Avatar(author_name, 22, author_row))
        author_label = QLabel(author_name, author_row)
        author_label.setObjectName("CardAuthor")
        author_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        author_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        metrics = QFontMetrics(author_label.font())
        author_label.setText(metrics.elidedText(author_name, Qt.ElideRight, 230))
        author_label.setToolTip(author_name)
        author_layout.addWidget(author_label, 1)
        body_layout.addWidget(author_row)

        body_layout.addStretch(1)

        bottom = QWidget(body)
        bottom.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        bottom_layout = QHBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(5)
        heart = QLabel("♥", bottom)
        heart.setObjectName("CardHeart")
        heart.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        likes = QLabel(fmt_count(project.get("likes_count")), bottom)
        likes.setObjectName("CardLikes")
        likes.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        bottom_layout.addWidget(heart)
        bottom_layout.addWidget(likes)
        bottom_layout.addStretch(1)
        date_label = QLabel(fmt_date(project.get("published_at")), bottom)
        date_label.setObjectName("CardDate")
        date_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        bottom_layout.addWidget(date_label)
        body_layout.addWidget(bottom)

        root.addWidget(body, 1)

        if self.cover_url:
            self._image_loader.cover_ready.connect(self._on_cover_ready)
            self._image_loader.request_cover(self.cover_url)
        else:
            self.cover.set_placeholder("封面未知")

    def _on_cover_ready(self, url: str, pixmap) -> None:
        if url != self.cover_url:
            return
        if pixmap is None:
            self.cover.set_placeholder("封面加载失败")
        else:
            self.cover.set_pixmap(pixmap)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.project)
        super().mouseReleaseEvent(event)


# ---------------------------------------------------------------------------
# 网格布局
# ---------------------------------------------------------------------------
class FlowGrid(QWidget):
    CARD_W = 300
    GAP = 20
    MARGIN_X = 28

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(self.MARGIN_X, 22, self.MARGIN_X, 30)
        self._grid.setHorizontalSpacing(self.GAP)
        self._grid.setVerticalSpacing(22)
        self._grid.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        self._cards: list[QWidget] = []
        self._footer: Optional[QWidget] = None
        self._placeholder: Optional[QWidget] = None
        self._columns = 4

    def _calc_columns(self) -> int:
        width = self.width()
        if width <= 0:
            return 4
        cols = (width - 2 * self.MARGIN_X + self.GAP) // (self.CARD_W + self.GAP)
        return max(1, int(cols))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        new_cols = self._calc_columns()
        if new_cols != self._columns:
            self._columns = new_cols
            self._reflow()

    def add_card(self, card: QWidget) -> None:
        if self._placeholder is not None:
            self._placeholder.setParent(None)
            self._placeholder.deleteLater()
            self._placeholder = None
        self._cards.append(card)
        cols = max(1, self._columns)
        row, col = divmod(len(self._cards) - 1, cols)
        # 增量放置新卡片，避免每来一件作品就重排整个网格
        if self._footer is not None and self._grid.indexOf(self._footer) >= 0:
            self._grid.removeWidget(self._footer)
        self._grid.addWidget(card, row, col, Qt.AlignTop | Qt.AlignHCenter)
        if self._footer is not None:
            footer_row = (len(self._cards) + cols - 1) // cols
            self._grid.addWidget(self._footer, footer_row, 0, 1, cols, Qt.AlignHCenter | Qt.AlignTop)
        self._grid.activate()

    def clear_cards(self) -> None:
        for card in self._cards:
            card.setParent(None)
            card.deleteLater()
        self._cards.clear()
        self._reflow()

    def set_footer(self, footer: QWidget) -> None:
        if self._footer is not None:
            self._footer.setParent(None)
            self._footer.deleteLater()
        self._footer = footer
        self._reflow()

    def set_placeholder(self, widget: Optional[QWidget]) -> None:
        if self._placeholder is not None:
            self._placeholder.setParent(None)
            self._placeholder.deleteLater()
            self._placeholder = None
        self._placeholder = widget
        if widget is not None:
            widget.setParent(self)
        self._reflow()

    def _reflow(self) -> None:
        while self._grid.count():
            self._grid.takeAt(0)
        cols = max(1, self._columns)
        row = 0
        col = 0
        for card in self._cards:
            self._grid.addWidget(card, row, col, Qt.AlignTop | Qt.AlignHCenter)
            col += 1
            if col >= cols:
                col = 0
                row += 1
        if self._cards and col != 0:
            row += 1
        if self._placeholder is not None and not self._cards:
            self._grid.addWidget(self._placeholder, 0, 0, 1, cols, Qt.AlignHCenter | Qt.AlignTop)
            row = 1
        if self._footer is not None:
            self._grid.addWidget(self._footer, row, 0, 1, cols, Qt.AlignHCenter | Qt.AlignTop)
        self._grid.activate()

    @property
    def card_count(self) -> int:
        return len(self._cards)


# ---------------------------------------------------------------------------
# 空状态 / 占位
# ---------------------------------------------------------------------------
class EmptyState(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 70, 24, 60)
        layout.setSpacing(12)
        icon = QLabel("◎", self)
        icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet("font-size: 44px; color: #2d7f9f; background: transparent;")
        layout.addWidget(icon)
        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("EmptyTitle")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        self.subtitle_label = QLabel(subtitle, self)
        self.subtitle_label.setObjectName("EmptySubtitle")
        self.subtitle_label.setAlignment(Qt.AlignCenter)
        self.subtitle_label.setWordWrap(True)
        layout.addWidget(self.subtitle_label)
        self.button_row = QHBoxLayout()
        self.button_row.setSpacing(10)
        self.button_row.setAlignment(Qt.AlignCenter)
        layout.addSpacing(6)
        layout.addLayout(self.button_row)

    def add_button(self, button: QPushButton) -> None:
        self.button_row.addWidget(button)

    def set_text(self, title: str, subtitle: str = "") -> None:
        self.title_label.setText(title)
        self.subtitle_label.setText(subtitle)


# ---------------------------------------------------------------------------
# 详情页控件
# ---------------------------------------------------------------------------
class ScaledImageLabel(QWidget):
    clicked = Signal()

    def __init__(self, parent=None, placeholder: str = "正在加载图片…") -> None:
        super().__init__(parent)
        self._pixmap: Optional[QPixmap] = None
        self._scaled: Optional[QPixmap] = None
        self._placeholder = placeholder
        self._subtext = ""
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(180)
        self.setFixedHeight(260)
        self.setCursor(Qt.ArrowCursor)

    def set_pixmap(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self._placeholder = ""
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("点击放大查看")
        self._update_scaled()

    def set_placeholder(self, text: str, subtext: str = "") -> None:
        self._pixmap = None
        self._scaled = None
        self._placeholder = text
        self._subtext = subtext
        self.setCursor(Qt.ArrowCursor)
        self.setToolTip("")
        self.setFixedHeight(220)
        self.update()

    def has_pixmap(self) -> bool:
        return self._pixmap is not None and not self._pixmap.isNull()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._pixmap is not None:
            self._update_scaled()

    def _update_scaled(self) -> None:
        if self._pixmap is None or self._pixmap.isNull():
            return
        target_w = max(200, self.width())
        target_w = min(target_w, self._pixmap.width())
        if self._scaled is not None and self._scaled.width() == target_w:
            self.setFixedHeight(self._scaled.height())
            self.update()
            return
        self._scaled = self._pixmap.scaled(
            target_w, 100000, Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.setFixedHeight(max(120, self._scaled.height()))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        if self._scaled is not None and not self._scaled.isNull():
            x = (w - self._scaled.width()) // 2
            y = (h - self._scaled.height()) // 2
            p.drawPixmap(x, y, self._scaled)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#0f1115"))
            p.drawRoundedRect(QRectF(0, 0, w, h), 8, 8)
            p.setPen(QColor("#6f7887"))
            font = QFont("Microsoft YaHei UI", 10)
            p.setFont(font)
            text_rect = QRect(0, 0, w, h)
            if self._subtext:
                text_rect = QRect(0, 0, w, h - 16)
            p.drawText(text_rect, Qt.AlignCenter, self._placeholder)
            if self._subtext:
                p.setPen(QColor("#505967"))
                p.setFont(QFont("Microsoft YaHei UI", 9))
                p.drawText(QRect(0, h // 2 + 14, w, 30), Qt.AlignHCenter | Qt.AlignTop, self._subtext)
        p.end()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self.has_pixmap() and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class DetailImageWidget(QFrame):
    def __init__(self, index: int, total: int, asset: dict, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("ImageCard")
        self.index = index
        self.asset = asset
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.setContentsMargins(2, 0, 2, 0)
        index_label = QLabel(f"图片 {index + 1:02d} / {total:02d}", self)
        index_label.setObjectName("ImageIndex")
        header.addWidget(index_label)
        width = int(asset.get("width") or 0)
        height = int(asset.get("height") or 0)
        dims_text = f"{width} × {height}" if width and height else "尺寸未知"
        self.dims_label = QLabel(dims_text, self)
        self.dims_label.setObjectName("ImageDims")
        header.addWidget(self.dims_label)
        header.addStretch(1)
        self.hint_label = QLabel("点击图片可放大", self)
        self.hint_label.setObjectName("Muted")
        header.addWidget(self.hint_label)
        layout.addLayout(header)

        self.image = ScaledImageLabel(self, "正在加载图片…")
        layout.addWidget(self.image)


class AutoHeightTextBrowser(QTextBrowser):
    """根据内容自动调整高度、不出现内部滚动条的富文本浏览器。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Description")
        self.setOpenExternalLinks(True)
        self.setOpenLinks(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.document().setDocumentMargin(0)
        self.document().setDefaultStyleSheet(
            "p { margin-top: 0px; margin-bottom: 10px; line-height: 150%; }"
            "a { color: #13aff0; text-decoration: none; }"
            "li { margin-bottom: 4px; }"
            "h1, h2, h3, h4 { margin-top: 8px; margin-bottom: 8px; }"
        )
        self._adjusting = False

    def set_html(self, html: str) -> None:
        self.setHtml(html)
        self._adjust_height()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if not self._adjusting:
            self._adjust_height()

    def _adjust_height(self) -> None:
        if self._adjusting:
            return
        self._adjusting = True
        try:
            width = max(120, self.viewport().width())
            self.document().setTextWidth(width)
            height = self.document().size().height()
            self.setFixedHeight(int(height) + 8)
        finally:
            self._adjusting = False
