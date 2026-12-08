"""Main launcher window and UI event orchestration."""
import ctypes, json, logging, os, shutil, sys, threading
from PyQt6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QCheckBox, QFileDialog, QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPushButton, QVBoxLayout, QWidget
from BlurWindow.blurWindow import blur
from lake_launcher.config import *
from lake_launcher.infrastructure.windows import load_font, round_window_corners, rounded_pixmap, open_link
from lake_launcher.infrastructure.google_drive import fetch_remote_version
from lake_launcher.services.download_worker import DownloadWorker
from lake_launcher.services.launcher_services import InstallationService, GameService, SettingsRepository
from lake_launcher.core import Game, LauncherState, InstallationStatus
from lake_launcher.ui.widgets import DragMixin, GlassButton, SparksOverlay
from lake_launcher.ui.windows.settings_window import SettingsWindow
log = logging.getLogger("launcher")

class Launcher(DragMixin, QMainWindow):
    # сигнал из фонового потока проверки версии
    remote_version_ready = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        # Если blur не виден, раскомментируйте строку ниже:
        # self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(
            "Launcher { background-color: transparent; border: none; }")
        self.resize(WINDOW_W, WINDOW_H)

        self.game = Game("Lake of Souls", EXE_FILE_NAME, PCK_FILE_NAME)
        self.state = LauncherState(game_path=DEFAULT_GAME_PATH)
        self.installation_service = InstallationService()
        self.game_service = GameService()
        self.settings_repository = SettingsRepository(SETTINGS_PATH)
        self.download_worker = None
        self.settings_window = None
        self.ui_font = load_font(resource("Constantine.ttf"), 15)

        self.remote_version_ready.connect(self._on_remote_version)

        self.init_ui()

        self._logo_offset = QPointF(0, 0)
        self._parallax_timer = QTimer(self)
        self._parallax_timer.timeout.connect(self._update_logo_parallax)
        self._parallax_timer.start(16)     # ~60 FPS

        self.load_settings()
        self.update_button()
        self.show()

    # --- интерфейс ---
    def init_ui(self):
        # фон и логотип
        self._bg_pixmap = QPixmap(resource("bg1920x1080.png")).scaled(
            CONTENT_W, CONTENT_H)
        self.main_icon = QLabel(self)
        self.main_icon.setGeometry(CONTENT_X, 25, CONTENT_W, CONTENT_H)
        self.main_icon.setPixmap(rounded_pixmap(self._bg_pixmap, 16))

        logo_pixmap = QPixmap(resource("game_logo.png")).scaled(
            836, 836, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        self.logo = QLabel(self)
        self.logo.move(370, 0)
        self.logo.setPixmap(rounded_pixmap(logo_pixmap, 16))
        self._logo_base = self.logo.pos()
        self.logo.setGeometry(CONTENT_X + 170, 0,
                              logo_pixmap.width(), logo_pixmap.height())
        self.logo.setPixmap(rounded_pixmap(logo_pixmap, 16))

        # искры поверх фона и лого, под кнопками
        self.sparks = SparksOverlay(self)
        self.sparks.setGeometry(self.main_icon.geometry())

        # кнопки "Играть", "Установить", "Исправить" и мини-кнопка обновления
        self.play_button = self._glass_button(
            "Играть", ACTION_SIZE, ACTION_POS, handler=self.play_game)
        self.load_game = self._glass_button(
            "Установить", ACTION_SIZE, ACTION_POS, "download.png",
            handler=self.download_game)
        self.tool_button = self._glass_button(
            "Исправить", ACTION_SIZE, ACTION_POS, "tools.png",
            handler=self.download_game)
        self.mini_update_button = self._glass_button(
            "", (80, 80), (1135, 670), "download.png",
            handler=self.download_game)
        self._state_buttons = (self.play_button, self.load_game,
                               self.tool_button, self.mini_update_button)
        for button in self._state_buttons:
            button.hide()

        # Панель социальных сетей.
        # Чтобы добавить новую сеть, достаточно добавить запись в social_links.
        social_links = (
            ("Telegram", "tg.webp", TG_LINK),
            ("VK", "vk.webp", VK_LINK),
        )

        self.social_panel = QWidget(self)
        self.social_panel.setObjectName("socialPanel")
        self.social_panel.setStyleSheet("""
            QWidget#socialPanel {
                background-color: rgba(18, 20, 26, 145);
                border: 1px solid rgba(220, 225, 235, 75);
                border-radius: 14px;
            }
            QWidget#socialPanel QPushButton {
                background-color: rgba(255, 255, 255, 18);
                border: 1px solid rgba(255, 255, 255, 35);
                border-radius: 9px;
                padding: 0;
            }
            QWidget#socialPanel QPushButton:hover {
                background-color: rgba(255, 255, 255, 48);
                border: 1px solid rgba(255, 255, 255, 90);
            }
            QWidget#socialPanel QPushButton:pressed {
                background-color: rgba(255, 255, 255, 65);
            }
        """)

        social_layout = QVBoxLayout(self.social_panel)
        social_layout.setContentsMargins(8, 8, 8, 8)
        social_layout.setSpacing(8)

        for name, icon, link in social_links:
            button = QPushButton(self.social_panel)
            button.setObjectName(f"social_{name.lower()}")
            button.setToolTip(name)
            button.setFixedSize(36, 36)
            button.setIcon(QIcon(resource(icon)))
            button.setIconSize(QSize(24, 24))
            button.clicked.connect(
                lambda _=False, url=link: open_link(url)
            )
            social_layout.addWidget(button)

        self.social_panel.adjustSize()
        self.social_panel.move(
            WINDOW_W - self.social_panel.width() - 24,
            (WINDOW_H - self.social_panel.height()) // 2,
        )

        # "настройки", "свернуть", "закрыть"
        bold_font = QFont("arial", 15)
        bold_font.setBold(True)
        for text, icon, x, handler in (
                ("", "settings.png", 1270, self.open_settings),
                ("-", None, 1330, self.showMinimized),
                ("", "close.png", 1390, self.close)):
            self._glass_button(text, (50, 50), (x, 35), icon, 50,
                               bold_font, handler)

    def _update_logo_parallax(self):
        """Плавно сдвигает лого в сторону курсора."""
        if not self.isVisible() or self.isMinimized():
            return

        center = self.geometry().center()
        cursor = QCursor.pos()
        # положение курсора относительно центра окна, в диапазоне -1..1
        nx = max(-1.0, min(1.0, (cursor.x() - center.x()) / (self.width() / 2)))
        ny = max(-1.0, min(1.0, (cursor.y() - center.y()) / (self.height() / 2)))

        target = QPointF(nx * LOGO_PARALLAX, ny * LOGO_PARALLAX)
        # сглаживание: каждый кадр приближаемся к цели на часть расстояния
        self._logo_offset = (self._logo_offset
                             + (target - self._logo_offset) * LOGO_SMOOTHING)

        new_pos = self._logo_base + QPoint(round(self._logo_offset.x()),
                                           round(self._logo_offset.y()))
        if new_pos != self.logo.pos():
            self.logo.move(new_pos)

    def _glass_button(self, text, size, pos, icon=None, icon_size=35,
                      font=None, handler=None) -> GlassButton:
        """Создаёт стеклянную кнопку на общем размытом фоне."""
        button = GlassButton(
            text, self._bg_pixmap, self.main_icon.pos(), parent=self,
            icon=resource("icons", icon) if icon else None,
            icon_size=icon_size)
        button.resize(*size)
        button.move(*pos)
        button.setFont(font or self.ui_font)
        if handler:
            button.clicked.connect(handler)
        return button

    # --- состояние кнопок ---
    def update_button(self):
        """Отображает действие, соответствующее фактическому состоянию установки."""
        for button in self._state_buttons:
            button.hide()

        info = self.installation_service.inspect(
            self.state.game_path, self.game.executable_name, self.game.package_name
        )
        self.state.installation_status = info.status
        self.state.local_version = info.version
        if info.status is InstallationStatus.NOT_INSTALLED:
            self.load_game.show()
            return
        if info.status is not InstallationStatus.READY:
            self.tool_button.show()
            return

        self.play_button.show()
        self._check_remote_version()

    def _check_remote_version(self):
        """Запрашивает версию на сервере, не блокируя интерфейс."""
        def task():
            try:
                self.remote_version_ready.emit(fetch_remote_version())
            except Exception as e:   # офлайн: просто остаёмся без обновления
                log.warning("Не удалось получить версию: %s", e)

        threading.Thread(target=task, daemon=True).start()

    def _on_remote_version(self, remote_version: str):
        log.info("Версии: %s (локальная), %s (на сервере)",
                 self.state.local_version, remote_version)
        self.state.remote_version = remote_version
        # пока идёт скачивание или состояние сменилось, кнопку не трогаем
        if (self.state.update_available
                and self.download_worker is None
                and not self.play_button.isHidden()):
            self.mini_update_button.show()

    # --- действия ---
    def play_game(self):
        executable = os.path.join(self.state.game_path, self.game.executable_name)
        try:
            self.game_service.launch(executable)
        except OSError as error:
            log.error("Не удалось запустить игру: %s", error)
            return
        if self.state.close_on_play:
            self.close()

    def download_game(self):
        """Скачивает (или обновляет) игру в фоне."""
        if self.download_worker is not None:
            return

        self.state.begin_download()
        for button in self._state_buttons:
            button.hide()
        self.load_game.setEnabled(False)
        self.load_game.setText("Скачиваем 0%")
        self.load_game.show()

        worker = DownloadWorker(
            self.state.game_path,
            [(EXE_URL, self.game.executable_name), (PCK_URL, self.game.package_name)],
            parent=self)    # parent держит поток живым до завершения
        worker.progress.connect(self._on_download_progress)
        worker.done.connect(self._on_download_done)
        worker.failed.connect(self._on_download_failed)
        worker.finished.connect(worker.deleteLater)
        self.download_worker = worker
        worker.start()

    def _on_download_progress(self, percent: int):
        self.state.set_download_progress(percent)
        self.load_game.setText(f"Скачиваем {percent}%")

    def _on_download_done(self):
        self.state.finish_download()
        log.info("Установка завершена")
        self._finish_download()

    def _on_download_failed(self, message: str):
        self.state.fail_download(message)
        log.error("Ошибка скачивания: %s", message)
        self._finish_download()

    def _finish_download(self):
        self.download_worker = None
        self.load_game.setText("Установить")
        self.load_game.setEnabled(True)
        self.update_button()

    def delete_game(self):
        try:
            self.game_service.remove(self.state.game_path)
            log.info("Игра удалена")
        except OSError as error:
            log.exception("Не удалось удалить игру: %s", error)

    def save_settings(self):
        self.settings_repository.save({
            "game_path": self.state.game_path,
            "close_on_play": self.state.close_on_play,
        })

    def load_settings(self):
        try:
            data = self.settings_repository.load()
        except (OSError, ValueError) as error:
            log.info("Настройки по умолчанию (%s)", error)
            self.save_settings()
            return
        self.state.game_path = data.get("game_path", self.state.game_path)
        self.state.close_on_play = bool(data.get("close_on_play", False))

    def open_settings(self):
        if self.settings_window is None:
            self.settings_window = SettingsWindow(self)

        # синхронизируем виджеты с актуальными настройками
        self.settings_window.close_on_play_check.setChecked(self.state.close_on_play)
        self.settings_window.entry.setText(self.state.game_path)

        # центрируем относительно лаунчера
        center = self.geometry().center()
        settings = self.settings_window
        settings.move(center - settings.rect().center())
        self.settings_window.show()
        self.settings_window.raise_()
        self.settings_window.activateWindow()

    # --- события окна ---
    def paintEvent(self, event):
        # боковое меню
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(25, 25, 150, 750), 16, 16)
        painter.end()

    def showEvent(self, event):
        super().showEvent(event)
        blur(int(self.winId()))
        round_window_corners(self)

    def closeEvent(self, event):
        # не оставляем поток скачивания работать после закрытия окна
        if self.download_worker is not None:
            self.download_worker.requestInterruption()
            self.download_worker.wait(3000)
        super().closeEvent(event)
