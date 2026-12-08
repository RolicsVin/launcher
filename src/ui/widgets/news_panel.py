"""Matte news panel displayed over the selected game's background."""
from PyQt6.QtCore import Qt, pyqtSignal, QRectF
from PyQt6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ui.widgets import MattePanel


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

        self.image_label = QLabel("Изображений пока нет", right)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setMinimumSize(180, 130)
        self.image_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.image_label.setStyleSheet("""
            QLabel { color: rgba(255,255,255,150); background: rgba(0,0,0,35);
                     border: 1px solid rgba(255,255,255,25); border-radius: 9px; }
        """)
        right_layout.addWidget(self.image_label, 1)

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
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("Для новостей нет изображений")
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
        self._image_index = index % len(self._image_entries)
        self._current_pixmap = QPixmap(self._image_entries[self._image_index]["image_path"])
        self._render_image()
        self._update_navigation()

    def _render_image(self):
        if self._current_pixmap.isNull():
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("Не удалось открыть изображение")
            return
        self.image_label.setText("")
        self.image_label.setPixmap(self._current_pixmap.scaled(
            self.image_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))

    def _update_navigation(self):
        enabled = len(self._image_entries) > 1
        self.previous_button.setEnabled(enabled)
        self.next_button.setEnabled(enabled)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._render_image()
