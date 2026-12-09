"""Application-wide custom tooltips for the launcher."""
from PyQt6.QtCore import QEvent, QObject, QPoint, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget


class TooltipBubble(QWidget):
    """White rounded tooltip with a manually painted directional pointer."""

    ARROW_SIZE = 9
    HORIZONTAL_PADDING = 13
    VERTICAL_PADDING = 8
    MAX_TEXT_WIDTH = 320

    def __init__(self):
        flags = (
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowStaysOnTopHint
        )
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.arrow_side = "bottom"

        self.label = QLabel(self)
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setMaximumWidth(self.MAX_TEXT_WIDTH)
        self.label.setStyleSheet(
            "QLabel { color: #171717; background: transparent;"
            " font-family: Arial; font-size: 13px; }"
        )
        self.content_layout = QVBoxLayout(self)
        self.content_layout.addWidget(self.label)
        self._update_margins()

    def _update_margins(self):
        left = self.HORIZONTAL_PADDING + (self.ARROW_SIZE if self.arrow_side == "left" else 0)
        right = self.HORIZONTAL_PADDING + (self.ARROW_SIZE if self.arrow_side == "right" else 0)
        top = self.VERTICAL_PADDING + (self.ARROW_SIZE if self.arrow_side == "top" else 0)
        bottom = self.VERTICAL_PADDING + (self.ARROW_SIZE if self.arrow_side == "bottom" else 0)
        self.content_layout.setContentsMargins(left, top, right, bottom)

    def set_text(self, text):
        self.label.setText(text)
        self.label.adjustSize()
        self.adjustSize()

    def set_arrow_side(self, side):
        if side not in ("top", "bottom", "left", "right"):
            side = "bottom"
        self.arrow_side = side
        self._update_margins()
        self.adjustSize()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        inset_left = self.ARROW_SIZE if self.arrow_side == "left" else 0
        inset_right = self.ARROW_SIZE if self.arrow_side == "right" else 0
        inset_top = self.ARROW_SIZE if self.arrow_side == "top" else 0
        inset_bottom = self.ARROW_SIZE if self.arrow_side == "bottom" else 0
        body = QRectF(self.rect()).adjusted(
            1 + inset_left, 1 + inset_top,
            -1 - inset_right, -1 - inset_bottom
        )
        path = QPainterPath()
        path.addRoundedRect(body, 9, 9)

        pointer = QPainterPath()
        cx, cy = body.center().x(), body.center().y()
        if self.arrow_side == "top":
            pointer.moveTo(cx - 7, body.top() + 1)
            pointer.lineTo(cx, body.top() - self.ARROW_SIZE)
            pointer.lineTo(cx + 7, body.top() + 1)
        elif self.arrow_side == "bottom":
            pointer.moveTo(cx - 7, body.bottom() - 1)
            pointer.lineTo(cx, body.bottom() + self.ARROW_SIZE)
            pointer.lineTo(cx + 7, body.bottom() - 1)
        elif self.arrow_side == "left":
            pointer.moveTo(body.left() + 1, cy - 7)
            pointer.lineTo(body.left() - self.ARROW_SIZE, cy)
            pointer.lineTo(body.left() + 1, cy + 7)
        else:
            pointer.moveTo(body.right() - 1, cy - 7)
            pointer.lineTo(body.right() + self.ARROW_SIZE, cy)
            pointer.lineTo(body.right() - 1, cy + 7)
        pointer.closeSubpath()
        path = path.united(pointer)

        painter.save()
        painter.translate(0, 1)
        painter.setPen(QPen(QColor(0, 0, 0, 30), 3))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.restore()
        painter.setPen(QPen(QColor(230, 230, 230), 0.7))
        painter.setBrush(QColor(255, 255, 255))
        painter.drawPath(path)
        painter.end()


class CustomToolTipFilter(QObject):
    """Show custom tooltips for widgets that have setToolTip()."""

    SHOW_DELAY_MS = 450

    def __init__(self, application):
        super().__init__(application)
        self.application = application
        self.tooltip = TooltipBubble()
        self._target = None
        self._pending_target = None
        self._show_timer = QTimer(self)
        self._show_timer.setSingleShot(True)
        self._show_timer.setInterval(self.SHOW_DELAY_MS)
        self._show_timer.timeout.connect(self._show_pending)
        self.application.installEventFilter(self)

    def eventFilter(self, watched, event):
        event_type = event.type()
        if event_type == QEvent.Type.Enter:
            text = watched.toolTip() if hasattr(watched, "toolTip") else ""
            if text:
                self._pending_target = watched
                self._show_timer.start()
            return False
        if event_type in (QEvent.Type.Leave, QEvent.Type.Hide):
            if watched is self._pending_target:
                self._show_timer.stop()
                self._pending_target = None
            if watched is self._target:
                self._hide_tooltip()
            return False
        if event_type == QEvent.Type.ToolTip:
            event.ignore()
            return True
        if event_type == QEvent.Type.MouseButtonPress:
            if watched is self._target or watched is self._pending_target:
                self._hide_tooltip()
        return False

    def _show_pending(self):
        target = self._pending_target
        self._pending_target = None
        if target is None or not target.isVisible() or not target.underMouse():
            return
        text = target.toolTip() if hasattr(target, "toolTip") else ""
        if text:
            self._show(text, target)

    def _show(self, text, target):
        self._target = target
        self.tooltip.set_text(text)
        target_rect = target.rect()
        top_left = target.mapToGlobal(target_rect.topLeft())
        bottom_right = target.mapToGlobal(target_rect.bottomRight())
        center_x = (top_left.x() + bottom_right.x()) // 2
        center_y = (top_left.y() + bottom_right.y()) // 2
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is None:
            return
        available = screen.availableGeometry()

        position = getattr(target, "tooltip_position", "top")
        if position == "left":
            self.tooltip.set_arrow_side("right")
            size = self.tooltip.sizeHint()
            x = top_left.x() - size.width() - 8
            y = center_y - size.height() // 2
            if x < available.left() + 4:
                x = top_left.x() + target_rect.width() + 8
                self.tooltip.set_arrow_side("left")
        elif position == "right":
            self.tooltip.set_arrow_side("left")
            size = self.tooltip.sizeHint()
            x = bottom_right.x() + 8
            y = center_y - size.height() // 2
            if x + size.width() > available.right() - 4:
                x = top_left.x() - size.width() - 8
                self.tooltip.set_arrow_side("right")
        elif position == "bottom":
            self.tooltip.set_arrow_side("top")
            size = self.tooltip.sizeHint()
            x = center_x - size.width() // 2
            y = bottom_right.y() + 8
            if y + size.height() > available.bottom() - 4:
                y = top_left.y() - size.height() - 8
                self.tooltip.set_arrow_side("bottom")
        else:
            self.tooltip.set_arrow_side("bottom")
            size = self.tooltip.sizeHint()
            x = center_x - size.width() // 2
            y = top_left.y() - size.height() - 8
            if y < available.top() + 4:
                y = bottom_right.y() + 8
                self.tooltip.set_arrow_side("top")

        size = self.tooltip.sizeHint()
        x = max(available.left() + 4, min(x, available.right() - size.width() - 4))
        y = max(available.top() + 4, min(y, available.bottom() - size.height() - 4))
        self.tooltip.move(QPoint(x, y))
        self.tooltip.show()
        self.tooltip.raise_()

    def _hide_tooltip(self):
        self._show_timer.stop()
        self._pending_target = None
        self._target = None
        self.tooltip.hide()
