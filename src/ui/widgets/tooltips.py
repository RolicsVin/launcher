"""Application-wide custom tooltips for the launcher.

The tooltip is shown from Enter events instead of relying on Qt's native
QEvent.ToolTip delivery. This is more predictable for custom top-level windows
on Windows and avoids layered-window opacity animations.
"""
from PyQt6.QtCore import QEvent, QObject, QPoint, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget


class TooltipBubble(QWidget):
    """White rounded tooltip with a manually painted pointer."""

    ARROW_HEIGHT = 9
    HORIZONTAL_PADDING = 13
    VERTICAL_PADDING = 8
    MAX_TEXT_WIDTH = 320

    def __init__(self):
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowStaysOnTopHint
        )
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.arrow_at_top = False

        self.label = QLabel(self)
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setMaximumWidth(self.MAX_TEXT_WIDTH)
        self.label.setStyleSheet(
            "QLabel { color: #171717; background: transparent;"
            " font-family: Arial; font-size: 13px; }"
        )

        self.content_layout = QVBoxLayout(self)
        self.content_layout.setContentsMargins(
            self.HORIZONTAL_PADDING,
            self.VERTICAL_PADDING,
            self.HORIZONTAL_PADDING,
            self.VERTICAL_PADDING + self.ARROW_HEIGHT,
        )
        self.content_layout.addWidget(self.label)

    def set_text(self, text):
        self.label.setText(text)
        self.label.adjustSize()
        self.adjustSize()

    def set_arrow_at_top(self, enabled):
        self.arrow_at_top = bool(enabled)
        top = self.VERTICAL_PADDING + (self.ARROW_HEIGHT if enabled else 0)
        bottom = self.VERTICAL_PADDING + (0 if enabled else self.ARROW_HEIGHT)
        self.content_layout.setContentsMargins(
            self.HORIZONTAL_PADDING, top,
            self.HORIZONTAL_PADDING, bottom,
        )
        self.adjustSize()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        top_inset = self.ARROW_HEIGHT if self.arrow_at_top else 0
        bottom_inset = 0 if self.arrow_at_top else self.ARROW_HEIGHT
        body = QRectF(self.rect()).adjusted(
            1, 1 + top_inset, -1, -1 - bottom_inset
        )

        path = QPainterPath()
        path.addRoundedRect(body, 9, 9)

        center_x = body.center().x()
        pointer = QPainterPath()
        if self.arrow_at_top:
            pointer.moveTo(center_x - 7, body.top() + 1)
            pointer.lineTo(center_x, body.top() - self.ARROW_HEIGHT)
            pointer.lineTo(center_x + 7, body.top() + 1)
        else:
            pointer.moveTo(center_x - 7, body.bottom() - 1)
            pointer.lineTo(center_x, body.bottom() + self.ARROW_HEIGHT)
            pointer.lineTo(center_x + 7, body.bottom() - 1)
        pointer.closeSubpath()
        path = path.united(pointer)

        # Shadow is painted inside the window bounds; no graphics effect or
        # expanded layered-window dirty region is involved.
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
    """Show custom tooltips for every widget that has setToolTip()."""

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
            # Suppress Qt's native tooltip. The delayed Enter handler displays
            # our own bubble instead.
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
        if not text:
            return
        self._show(text, target)

    def _show(self, text, target):
        self._target = target
        self.tooltip.set_text(text)

        target_top = target.mapToGlobal(target.rect().topLeft())
        target_bottom = target.mapToGlobal(target.rect().bottomRight())
        center_x = (target_top.x() + target_bottom.x()) // 2

        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is None:
            return
        available = screen.availableGeometry()

        self.tooltip.set_arrow_at_top(False)
        size = self.tooltip.sizeHint()
        x = center_x - size.width() // 2
        x = max(available.left() + 5, min(
            x, available.right() - size.width() - 5
        ))

        y = target_top.y() - size.height() - 8
        arrow_at_top = y < available.top() + 4
        self.tooltip.set_arrow_at_top(arrow_at_top)
        size = self.tooltip.sizeHint()
        if arrow_at_top:
            y = target_bottom.y() + 8
        else:
            y = target_top.y() - size.height() - 8
        y = max(available.top() + 4, min(
            y, available.bottom() - size.height() - 4
        ))

        self.tooltip.move(QPoint(x, y))
        self.tooltip.show()
        self.tooltip.raise_()

    def _hide_tooltip(self):
        self._show_timer.stop()
        self._pending_target = None
        self._target = None
        self.tooltip.hide()
