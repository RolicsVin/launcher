"""Application-wide custom tooltips for the launcher."""
from PyQt6.QtCore import QEvent, QObject, QPoint, QRectF, Qt, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QHelpEvent
from PyQt6.QtWidgets import (
    QApplication, QLabel, QVBoxLayout, QWidget,
)


class TooltipBubble(QWidget):
    """White rounded tooltip with a hand-drawn pointer and subtle shadow."""

    ARROW_HEIGHT = 9
    HORIZONTAL_PADDING = 13
    VERTICAL_PADDING = 8
    MAX_TEXT_WIDTH = 320

    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.arrow_at_top = False

        self.label = QLabel(self)
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setStyleSheet(
            "QLabel { color: #171717; background: transparent;"
            " font-family: Arial; font-size: 13px; }"
        )
        self.label.setMaximumWidth(self.MAX_TEXT_WIDTH)

        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(
            self.HORIZONTAL_PADDING, self.VERTICAL_PADDING,
            self.HORIZONTAL_PADDING, self.VERTICAL_PADDING + self.ARROW_HEIGHT,
        )
        self.layout.addWidget(self.label)


    def set_text(self, text):
        self.label.setText(text)
        self.label.adjustSize()
        self.adjustSize()

    def set_arrow_at_top(self, enabled):
        self.arrow_at_top = bool(enabled)
        bottom = self.VERTICAL_PADDING + (0 if enabled else self.ARROW_HEIGHT)
        top = self.VERTICAL_PADDING + (self.ARROW_HEIGHT if enabled else 0)
        self.layout.setContentsMargins(
            self.HORIZONTAL_PADDING, top, self.HORIZONTAL_PADDING, bottom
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

        # Draw the shadow inside the translucent window. QGraphicsDropShadowEffect
        # expands the dirty region beyond the layered window and can make Windows
        # reject UpdateLayeredWindowIndirect updates.
        painter.save()
        painter.translate(0, 1)
        painter.setPen(QPen(QColor(0, 0, 0, 28), 3.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.restore()

        painter.setPen(QPen(QColor(235, 235, 235), 0.7))
        painter.setBrush(QColor(255, 255, 255))
        painter.drawPath(path)
        painter.end()


class CustomToolTipFilter(QObject):
    """Intercept native Qt tooltip events and display TooltipBubble instead."""

    def __init__(self, application):
        super().__init__(application)
        self.application = application
        self.tooltip = TooltipBubble()
        self.fade = QPropertyAnimation(self.tooltip, b"windowOpacity", self.tooltip)
        self.fade.setDuration(120)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade.finished.connect(self._finish_fade)
        self._hiding = False
        self._target = None
        self.application.installEventFilter(self)

    def eventFilter(self, watched, event):
        event_type = event.type()

        if event_type == QEvent.Type.ToolTip:
            text = watched.toolTip() if hasattr(watched, "toolTip") else ""
            if text and isinstance(event, QHelpEvent):
                self._show(text, event.globalPos(), watched)
            else:
                self._fade_out()
            event.ignore()
            return True

        if event_type in (QEvent.Type.Leave, QEvent.Type.Hide):
            if watched is self._target and self.tooltip.isVisible():
                self._fade_out()

        return False

    def _show(self, text, cursor_pos, target):
        self.fade.stop()
        self._hiding = False
        self._target = target
        self.tooltip.setWindowOpacity(0.0)
        self.tooltip.set_text(text)

        screen = QApplication.screenAt(cursor_pos) or QApplication.primaryScreen()
        available = screen.availableGeometry()
        target_top = target.mapToGlobal(target.rect().topLeft())
        target_bottom = target.mapToGlobal(target.rect().bottomRight())
        target_center_x = (target_top.x() + target_bottom.x()) // 2

        size = self.tooltip.sizeHint()
        x = target_center_x - size.width() // 2
        x = max(available.left() + 6, min(
            x, available.right() - size.width() - 6
        ))

        y = target_top.y() - size.height() - 8
        arrow_at_top = False
        if y < available.top() + 4:
            y = target_bottom.y() + 8
            arrow_at_top = True
        self.tooltip.set_arrow_at_top(arrow_at_top)
        size = self.tooltip.sizeHint()
        y = target_top.y() - size.height() - 8 if not arrow_at_top else target_bottom.y() + 8
        y = max(available.top() + 4, min(
            y, available.bottom() - size.height() - 4
        ))

        self.tooltip.move(QPoint(x, y))
        self.tooltip.show()
        self.tooltip.raise_()
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.start()

    def _fade_out(self):
        if not self.tooltip.isVisible() or self._hiding:
            return
        self._hiding = True
        self.fade.stop()
        self.fade.setDuration(90)
        self.fade.setStartValue(self.tooltip.windowOpacity())
        self.fade.setEndValue(0.0)
        self.fade.start()

    def _finish_fade(self):
        if self._hiding:
            self.tooltip.hide()
            self._hiding = False
        self.fade.setDuration(120)
