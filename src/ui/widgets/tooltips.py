"""Application-wide custom tooltips for the launcher."""
from PyQt6.QtCore import QEvent, QPoint, QRectF, Qt, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QHelpEvent
from PyQt6.QtWidgets import (
    QApplication,
    QGraphicsDropShadowEffect,
    QLabel,
    QVBoxLayout,
    QWidget,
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

        self.label = QLabel(self)
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setStyleSheet(
            "QLabel { color: #171717; background: transparent;"
            " font-family: Arial; font-size: 13px; }"
        )
        self.label.setMaximumWidth(self.MAX_TEXT_WIDTH)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            self.HORIZONTAL_PADDING,
            self.VERTICAL_PADDING,
            self.HORIZONTAL_PADDING,
            self.VERTICAL_PADDING + self.ARROW_HEIGHT,
        )
        layout.addWidget(self.label)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 75))
        self.setGraphicsEffect(shadow)

        self.opacity_effect = None
        self.fade_animation = None

    def set_text(self, text):
        self.label.setText(text)
        self.label.adjustSize()
        self.adjustSize()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        body = QRectF(self.rect()).adjusted(1, 1, -1, -self.ARROW_HEIGHT)
        path = QPainterPath()
        path.addRoundedRect(body, 9, 9)

        center_x = body.center().x()
        pointer = QPainterPath()
        pointer.moveTo(center_x - 7, body.bottom() - 1)
        pointer.lineTo(center_x, body.bottom() + self.ARROW_HEIGHT)
        pointer.lineTo(center_x + 7, body.bottom() - 1)
        pointer.closeSubpath()
        path = path.united(pointer)

        painter.setPen(QPen(QColor(235, 235, 235), 0.7))
        painter.setBrush(QColor(255, 255, 255))
        painter.drawPath(path)
        painter.end()


class CustomToolTipFilter:
    """Intercept native Qt tooltip events and display TooltipBubble instead."""

    def __init__(self, application):
        self.application = application
        self.tooltip = TooltipBubble()
        self.application.installEventFilter(self)

    def eventFilter(self, watched, event):
        event_type = event.type()

        if event_type == QEvent.Type.ToolTip:
            text = watched.toolTip() if hasattr(watched, "toolTip") else ""
            if not text:
                self.tooltip.hide()
                event.ignore()
                return True

            help_event = event
            if isinstance(help_event, QHelpEvent):
                self._show(text, help_event.globalPos(), watched)
            event.ignore()
            return True

        if event_type in (QEvent.Type.Leave, QEvent.Type.Hide):
            if self.tooltip.isVisible():
                self.tooltip.hide()

        return False

    def _show(self, text, cursor_pos, target):
        self.tooltip.set_text(text)
        size = self.tooltip.sizeHint()
        screen = QApplication.screenAt(cursor_pos) or QApplication.primaryScreen()
        available = screen.availableGeometry()

        target_rect = target.rect()
        target_top = target.mapToGlobal(target_rect.topLeft())
        target_bottom = target.mapToGlobal(target_rect.bottomRight())
        target_center_x = (target_top.x() + target_bottom.x()) // 2

        x = target_center_x - size.width() // 2
        x = max(available.left() + 6, min(
            x, available.right() - size.width() - 6
        ))

        # Prefer placing the tooltip above the hovered control.
        y = target_top.y() - size.height() - 8
        if y < available.top() + 4:
            y = target_bottom.y() + 8
            # The pointer remains a small visual cue toward the control.
        y = max(available.top() + 4, min(
            y, available.bottom() - size.height() - 4
        ))

        self.tooltip.move(QPoint(x, y))
        self.tooltip.show()
        self.tooltip.raise_()
