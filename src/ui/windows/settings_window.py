"""Settings dialog."""
import os

from PyQt6.QtCore import QSize, Qt, QUrl
from PyQt6.QtGui import QColor, QDesktopServices, QIcon, QPainter
from PyQt6.QtWidgets import (
    QCheckBox, QFileDialog, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTabWidget, QVBoxLayout, QWidget,
)

from config import FLAT_BUTTON_STYLE, GITHUB_LINK, resource
from infrastructure.windows import round_window_corners
from ui.widgets import DragMixin


class SettingsWindow(DragMixin, QWidget):
    def __init__(self, launcher):
        super().__init__(
            launcher, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
        )
        self.launcher = launcher
        font = launcher.ui_font

        self.setWindowTitle("Настройки")
        self.resize(520, 430)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)

        title = QLabel("Настройки")
        title.setStyleSheet("color: white; font-size: 32px; font-weight: bold;")
        title.setFont(font)
        layout.addWidget(title)
        layout.addSpacing(8)

        self.tabs = QTabWidget(self)
        self.tabs.setFont(font)
        self.tabs.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid rgba(255, 255, 255, 45);
                border-radius: 8px;
                background: transparent;
                top: -1px;
            }
            QTabBar::tab {
                color: rgba(255, 255, 255, 175);
                background: rgba(255, 255, 255, 12);
                border: 1px solid rgba(255, 255, 255, 35);
                border-bottom: none;
                padding: 8px 18px;
                margin-right: 4px;
                border-top-left-radius: 7px;
                border-top-right-radius: 7px;
            }
            QTabBar::tab:selected {
                color: white;
                background: rgba(255, 255, 255, 32);
            }
            QTabBar::tab:hover { background: rgba(255, 255, 255, 24); }
        """)
        layout.addWidget(self.tabs, 1)

        # Основные настройки
        general_tab = QWidget()
        general_layout = QVBoxLayout(general_tab)
        general_layout.setContentsMargins(14, 16, 14, 14)

        path_label = QLabel("Путь к игре:")
        path_label.setFont(font)
        path_label.setStyleSheet("color: white;")
        general_layout.addWidget(path_label)

        path_row = QHBoxLayout()
        general_layout.addLayout(path_row)

        select_btn = QPushButton()
        select_btn.setFont(font)
        select_btn.setIcon(QIcon(resource("assets", "icons", "open_folder.png")))
        select_btn.setIconSize(QSize(30, 30))
        select_btn.clicked.connect(self.select_path)
        path_row.addWidget(select_btn)

        self.entry = QLineEdit(launcher.state.game_path)
        self.entry.setFont(font)
        self.entry.setStyleSheet("font-size: 15px;")
        path_row.addWidget(self.entry)
        general_layout.addSpacing(15)

        self.close_on_play_check = QCheckBox(
            "Закрывать лаунчер при запуске игры"
        )
        self.close_on_play_check.setFont(font)
        self.close_on_play_check.setStyleSheet(
            "color: white; font-size: 15px;"
        )
        self.close_on_play_check.setChecked(launcher.state.close_on_play)
        general_layout.addWidget(self.close_on_play_check)
        general_layout.addSpacing(15)

        delete_game = QPushButton("Удалить игру")
        delete_game.setStyleSheet("color: red;")
        delete_game.setFont(font)
        delete_game.clicked.connect(launcher.delete_game)
        general_layout.addWidget(delete_game)
        general_layout.addStretch()

        self.tabs.addTab(general_tab, "Общие")

        # О программе
        about_tab = QWidget()
        about_layout = QVBoxLayout(about_tab)
        about_layout.setContentsMargins(20, 22, 20, 18)
        about_layout.setSpacing(10)

        app_name = QLabel("Lake of Souls Launcher")
        app_name.setFont(font)
        app_name.setStyleSheet(
            "color: white; font-size: 23px; font-weight: bold;"
        )
        about_layout.addWidget(app_name)

        description = QLabel(
            "Лаунчер для управления игровыми проектами: "
            "установка, обновление и проверка целостности файлов."
        )
        description.setFont(font)
        description.setWordWrap(True)
        description.setStyleSheet(
            "color: rgba(255, 255, 255, 190); font-size: 14px;"
        )
        about_layout.addWidget(description)
        about_layout.addSpacing(12)

        developer_label = QLabel("Разработчик")
        developer_label.setFont(font)
        developer_label.setStyleSheet(
            "color: rgba(255, 255, 255, 145); font-size: 13px;"
        )
        about_layout.addWidget(developer_label)

        studio_link = QLabel(
            '<a href="https://github.com/The-Iris-Studio">'
            "The Iris Studio</a>"
        )
        studio_link.setFont(font)
        studio_link.setOpenExternalLinks(True)
        studio_link.setStyleSheet(
            "QLabel { color: white; font-size: 15px; }"
            "QLabel a { color: white; text-decoration: none; }"
            "QLabel a:hover { color: #b9c9ff; }"
        )
        about_layout.addWidget(studio_link)

        project_label = QLabel("Репозиторий проекта")
        project_label.setFont(font)
        project_label.setStyleSheet(
            "color: rgba(255, 255, 255, 145); font-size: 13px;"
        )
        about_layout.addWidget(project_label)

        project_link = QLabel(
            f'<a href="{GITHUB_LINK.replace("The-Iris-Studio", "RolicsVin/launcher")}">'
            "GitHub — Lake of Souls Launcher</a>"
        )
        project_link.setFont(font)
        project_link.setOpenExternalLinks(True)
        project_link.setStyleSheet(
            "QLabel { color: white; font-size: 15px; }"
            "QLabel a { color: white; text-decoration: none; }"
            "QLabel a:hover { color: #b9c9ff; }"
        )
        about_layout.addWidget(project_link)
        about_layout.addStretch()

        self.tabs.addTab(about_tab, "О программе")

        layout.addSpacing(10)
        save_btn = QPushButton("Сохранить")
        save_btn.setStyleSheet(FLAT_BUTTON_STYLE)
        save_btn.setFont(font)
        save_btn.clicked.connect(self.save)
        layout.addWidget(save_btn)

        # Тень применяется ко всем кнопкам диалога, включая выбор папки.
        for button in self.findChildren(QPushButton):
            shadow = QGraphicsDropShadowEffect(button)
            shadow.setBlurRadius(16)
            shadow.setOffset(0, 4)
            shadow.setColor(QColor(0, 0, 0, 170))
            button.setGraphicsEffect(shadow)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0))
        p.end()

    def showEvent(self, event):
        super().showEvent(event)
        round_window_corners(self)

    def select_path(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Выберите папку с игрой", self.entry.text()
        )
        if folder:
            self.entry.setText(folder)

    def save(self):
        launcher = self.launcher
        path = self.entry.text().strip()
        if path:
            launcher.state.game_path = os.path.normpath(path)
        launcher.state.close_on_play = self.close_on_play_check.isChecked()
        self.close()
        launcher.save_settings()
        launcher.update_button()
