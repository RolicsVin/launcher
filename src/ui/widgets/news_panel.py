"""Matte news panel displayed over the selected game's background."""
from PyQt6.QtCore import Qt, pyqtSignal, QRectF, QPropertyAnimation, QParallelAnimationGroup, QEasingCurve
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ui.widgets import MattePanel


class SlidingImageViewer(QWidget):
    """Image viewport with a horizontal slide transition."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(180, 130)
        self.setStyleSheet(
            "background: rgba(0,0,0,35); border: 1px solid rgba(255,255,255,25); border-radius: 9px;"
        )
        self._labels = [QLabel(self), QLabel(self)]
        for label in self._labels:
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("background: transparent; border: none;")
        self._active = 0
        self._has_image = False
        self._animation_group = None

    def set_image(self, pixmap, direction=1):
        if pixmap.isNull():
            return
        if not self._has_image:
            self._labels[self._active].setPixmap(self._scaled(pixmap))
            self._has_image = True
            return
        if self._animation_group is not None:
            if self._animation_group.state() == self._animation_group.State.Running:
                return

        width = max(1, self.width())
        height = max(1, self.height())
        outgoing = self._labels[self._active]
        incoming_index = 1 - self._active
        incoming = self._labels[incoming_index]
        incoming.setPixmap(self._scaled(pixmap))
        incoming.setGeometry(direction * width, 0, width, height)
        outgoing.setGeometry(0, 0, width, height)
        incoming.show()
        outgoing.show()

        group = QParallelAnimationGroup(self)
        for label, start_x, end_x in (
            (outgoing, 0, -direction * width),
            (incoming, direction * width, 0),
        ):
            animation = QPropertyAnimation(label, b"pos", group)
            animation.setDuration(360)
            animation.setStartValue(label.pos())
            animation.setEndValue(label.pos().__class__(end_x, 0))
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            group.addAnimation(animation)

        self._animation_group = group
        group.finished.connect(lambda: self._finish_slide(incoming_index))
        group.start()

    def _finish_slide(self, active_index):
        self._active = active_index
        for index, label in enumerate(self._labels):
            label.setGeometry(self.rect())
            label.setVisible(index == self._active)
        self._animation_group = None

    def _scaled(self, pixmap):
        return pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for label in self._labels:
            label.setGeometry(self.rect())


class NewsPanel(MattePanel):
    news_activated = pyqtSignal(str)

    def __init__(self, background, background_origin, parent=None):
        super().__init__(background, background_origin, parent=parent)
        self._news = []
        self._image_entries = []
        self._image_index = -1
        self._current_pixmap = QPixmap()

        root = QHBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(14)

        left = QWidget(self)
        left.setStyleSheet("background: transparent;")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(9)

        heading = QLabel("НОВОСТИ", left)
        heading.setStyleSheet("color: white; font-size: 15px; font-weight: 700; background: transparent;")
        left_layout.addWidget(heading)

        self.news_scroll = QScrollArea(left)
        self.news_scroll.setWidgetResizable(True)
        self.news_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.news_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.news_scroll.setStyleSheet("""
            QScrollArea, QScrollArea QWidget { background: transparent; }
            QScrollBar:vertical { width: 5px; background: rgba(255,255,255,12); margin: 2px; }
            QScrollBar::handle:vertical { background: rgba(255,255,255,95); border-radius: 2px; min-height: 24px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
        """)
        self.news_list = QWidget()
        self.news_list.setStyleSheet("background: transparent;")
        self.news_list_layout = QVBoxLayout(self.news_list)
        self.news_list_layout.setContentsMargins(0, 0, 4, 0)
        self.news_list_layout.setSpacing(7)
        self.news_list_layout.addStretch(1)
        self.news_scroll.setWidget(self.news_list)
        left_layout.addWidget(self.news_scroll, 1)

        separator = QFrame(self)
        separator.setFrameShape(QFrame.Shape.VLine)
        separator.setStyleSheet("color: rgba(255,255,255,65);")

        right = QWidget(self)
        right.setStyleSheet("background: transparent;")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        self.image_viewer = SlidingImageViewer(right)
        self.image_viewer.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.image_label = self.image_viewer
        right_layout.addWidget(self.image_viewer, 1)

        navigation = QHBoxLayout()
        navigation.setContentsMargins(0, 0, 0, 0)
        navigation.addStretch(1)
        self.previous_button = QPushButton("‹", right)
        self.next_button = QPushButton("›", right)
        for button in (self.previous_button, self.next_button):
            button.setFixedSize(34, 28)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet("""
                QPushButton { color: white; font-size: 20px; background: rgba(255,255,255,20);
                              border: 1px solid rgba(255,255,255,45); border-radius: 7px; }
                QPushButton:hover { background: rgba(255,255,255,55); }
                QPushButton:disabled { color: rgba(255,255,255,65); }
            """)
        navigation.addWidget(self.previous_button)
        navigation.addWidget(self.next_button)
        right_layout.addLayout(navigation)

        root.addWidget(left, 1)
        root.addWidget(separator)
        root.addWidget(right, 1)

        self.previous_button.clicked.connect(lambda: self._step_image(-1))
        self.next_button.clicked.connect(lambda: self._step_image(1))

    def set_news(self, news):
        self._news = list(news or [])
        self._image_entries = [
            item for item in self._news
            if item.get("image_path") and QPixmap(item["image_path"]).isNull() is False
        ]
        while self.news_list_layout.count():
            item = self.news_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for item in self._news:
            button = QPushButton(item["title"], self.news_list)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(item["title"])
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            button.setMinimumHeight(34)
            button.setStyleSheet("""
                QPushButton { color: rgba(255,255,255,225); text-align: left;
                              background: rgba(255,255,255,12); border: 1px solid rgba(255,255,255,20);
                              border-radius: 6px; padding: 7px 9px; }
                QPushButton:hover { background: rgba(255,255,255,38); color: white; }
            """)
            button.clicked.connect(
                lambda _checked=False, entry=item: self._activate_news(entry)
            )
            self.news_list_layout.addWidget(button)
        self.news_list_layout.addStretch(1)

        if self._image_entries:
            self._show_image(0)
        else:
            self._image_index = -1
            self._current_pixmap = QPixmap()
            self.image_label.update()
        self._update_navigation()

    def _activate_news(self, item):
        if item.get("image_path"):
            image_index = next(
                (i for i, entry in enumerate(self._image_entries)
                 if entry["image_path"] == item["image_path"]),
                -1,
            )
            if image_index >= 0:
                self._show_image(image_index)
        self.news_activated.emit(item["url"])

    def _step_image(self, offset):
        if not self._image_entries:
            return
        self._show_image((self._image_index + offset) % len(self._image_entries))

    def _show_image(self, index):
        if not self._image_entries:
            return
        previous_index = self._image_index
        self._image_index = index % len(self._image_entries)
        self._previous_image_index = previous_index
        next_pixmap = QPixmap(self._image_entries[self._image_index]["image_path"])
        self._update_navigation()

        if self._current_pixmap.isNull():
            self._current_pixmap = next_pixmap
            self.image_viewer.set_image(next_pixmap)
            return
        if next_pixmap.cacheKey() == self._current_pixmap.cacheKey():
            return

        direction = 1 if index > self._previous_image_index else -1
        # При циклическом переходе через границу сохраняем направление кнопки.
        if abs(index - self._previous_image_index) > 1:
            direction = 1 if index == 0 else -1
        self._current_pixmap = next_pixmap
        self.image_viewer.set_image(next_pixmap, direction)

    def _render_image(self):
        if not self._current_pixmap.isNull():
            self.image_viewer._labels[self.image_viewer._active].setPixmap(
                self.image_viewer._scaled(self._current_pixmap)
            )

    def _update_navigation(self):
        enabled = len(self._image_entries) > 1
        self.previous_button.setEnabled(enabled)
        self.next_button.setEnabled(enabled)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._render_image()
