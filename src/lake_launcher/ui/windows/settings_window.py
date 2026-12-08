"""Settings dialog."""
import os
from PyQt6.QtCore import QPoint, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter
from PyQt6.QtWidgets import QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget
from lake_launcher.config import FLAT_BUTTON_STYLE, resource
from lake_launcher.infrastructure.windows import round_window_corners
from lake_launcher.ui.widgets import DragMixin
class SettingsWindow(DragMixin, QWidget):
    def __init__(self, launcher):
        super().__init__(
            launcher, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.launcher: Launcher = launcher
        font = launcher.ui_font

        self.setWindowTitle("Настройки")
        self.resize(500, 400)

        layout = QVBoxLayout(self)

        title = QLabel("Настройки")
        title.setStyleSheet(
            "color: white; font-size: 40px; font-weight: bold;")
        title.setFont(font)
        layout.addWidget(title)
        layout.addSpacing(15)

        path_label = QLabel("Путь к игре:")
        path_label.setFont(font)
        layout.addWidget(path_label)

        path_row = QHBoxLayout()    # без parent: layout у окна уже есть
        layout.addLayout(path_row)

        select_btn = QPushButton()
        select_btn.setFont(font)
        select_btn.setIcon(QIcon(resource("icons", "open_folder.png")))
        select_btn.setIconSize(QSize(30, 30))
        select_btn.clicked.connect(self.select_path)
        path_row.addWidget(select_btn)

        self.entry = QLineEdit(launcher.state.game_path)
        self.entry.setFont(font)
        self.entry.setStyleSheet("font-size: 15px;")
        path_row.addWidget(self.entry)
        layout.addSpacing(15)

        self.close_on_play_check = QCheckBox(
            "Закрывать лаунчер при запуске игры")
        self.close_on_play_check.setFont(font)
        self.close_on_play_check.setStyleSheet(
            "color: white; font-size: 15px;")
        self.close_on_play_check.setChecked(launcher.state.close_on_play)
        layout.addWidget(self.close_on_play_check)
        layout.addSpacing(15)

        delete_game = QPushButton("Удалить игру")
        delete_game.setStyleSheet("color: red;")
        delete_game.setFont(font)
        delete_game.clicked.connect(launcher.delete_game)
        layout.addWidget(delete_game)

        layout.addStretch()

        save_btn = QPushButton("Сохранить")
        save_btn.setStyleSheet(FLAT_BUTTON_STYLE)
        save_btn.setFont(font)
        save_btn.clicked.connect(self.save)
        layout.addWidget(save_btn)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0))
        p.end()

    def showEvent(self, event):
        super().showEvent(event)
        round_window_corners(self)

    def select_path(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Выберите папку с игрой", self.entry.text())
        if folder:
            self.entry.setText(folder)

    def save(self):
        launcher = self.launcher
        path = self.entry.text().strip()
        if path:    # путь применяется только по кнопке «Сохранить»
            launcher.state.game_path = os.path.normpath(path)
        launcher.state.close_on_play = self.close_on_play_check.isChecked()
        self.close()
        launcher.save_settings()
        launcher.update_button()
