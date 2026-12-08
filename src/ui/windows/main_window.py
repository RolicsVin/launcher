"""Main launcher window and UI event orchestration."""
import ctypes, json, logging, os, shutil, sys, threading
from PyQt6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QCheckBox, QFileDialog, QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPushButton, QVBoxLayout, QWidget
try:
    from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PyQt6.QtMultimediaWidgets import QVideoWidget
except ImportError:
    QAudioOutput = QMediaPlayer = QVideoWidget = None
from BlurWindow.blurWindow import blur
from config import *
from infrastructure.windows import load_font, round_window_corners, rounded_pixmap, open_link
from infrastructure.google_drive import fetch_remote_version
from services.download_worker import DownloadWorker
from services.launcher_services import InstallationService, GameService, SettingsRepository
from core import Game, LauncherState, InstallationStatus
from ui.widgets import DragMixin, GlassButton, SparksOverlay
from ui.windows.settings_window import SettingsWindow
from services.catalog_worker import CatalogWorker
from services.archive_worker import ArchiveInstallWorker
from services.media_cache import MediaCache
from config import MASTER_MANIFEST_URL, GAMES_DIR, MEDIA_CACHE_DIR
log = logging.getLogger("launcher")

class Launcher(DragMixin, QMainWindow):
    # сигнал из фонового потока проверки версии
    remote_version_ready = pyqtSignal(str)
    media_ready = pyqtSignal(str, str, str, str)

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
        self.media_ready.connect(self._apply_game_media)
        self.catalog_worker = None
        self.archive_worker = None
        self.archive_install_game = None
        self.archive_install_path = None
        self.catalog_games = []
        self.current_manifest = None
        self.media_cache = MediaCache(MEDIA_CACHE_DIR)

        self.init_ui()

        self._logo_offset = QPointF(0, 0)
        self._parallax_timer = QTimer(self)
        self._parallax_timer.timeout.connect(self._update_logo_parallax)
        self._parallax_timer.start(16)     # ~60 FPS

        self.load_settings()
        self.update_button()
        self._init_game_catalog()
        self.show()

    # --- интерфейс ---
    def init_ui(self):
        # фон и логотип
        self._bg_pixmap = QPixmap(resource("bg1920x1080.png")).scaled(
            CONTENT_W, CONTENT_H)
        self._default_bg_pixmap = self._bg_pixmap.copy()
        self.main_icon = QLabel(self)
        self.main_icon.setGeometry(CONTENT_X, 25, CONTENT_W, CONTENT_H)
        self.main_icon.setPixmap(rounded_pixmap(self._bg_pixmap, 16))
        self.video_background = None
        self.video_player = None
        if QVideoWidget is not None:
            self.video_background = QVideoWidget(self)
            self.video_background.setGeometry(self.main_icon.geometry())
            self.video_background.hide()
            self.video_player = QMediaPlayer(self)
            self.video_audio = QAudioOutput(self)
            self.video_player.setAudioOutput(self.video_audio)
            self.video_player.setVideoOutput(self.video_background)
            self.video_audio.setVolume(0.0)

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

        # Игры из общего манифеста отображаются в чёрной левой панели.
        self.game_switcher = QWidget(self)
        self.game_switcher.setGeometry(38, 42, 124, 700)
        self.game_switcher.setStyleSheet("background: transparent;")
        self.game_switcher_layout = QVBoxLayout(self.game_switcher)
        self.game_switcher_layout.setContentsMargins(0, 0, 0, 0)
        self.game_switcher_layout.setSpacing(10)
        self.game_switcher_layout.addStretch(1)
        self.game_switcher.show()

    def _init_game_catalog(self):
        """Загружает общий каталог и манифесты игр в фоновом потоке."""
        if not MASTER_MANIFEST_URL:
            log.info("Общий манифест не настроен: задайте LAUNCHER_MASTER_MANIFEST_URL")
            return
        self.catalog_worker = CatalogWorker(MASTER_MANIFEST_URL, self)
        self.catalog_worker.loaded.connect(self._on_catalog_loaded)
        self.catalog_worker.failed.connect(lambda error: log.error("Каталог игр: %s", error))
        self.catalog_worker.start()

    def _on_catalog_loaded(self, games):
        self.catalog_games = games
        while self.game_switcher_layout.count():
            item = self.game_switcher_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for entry, manifest in games:
            button = QPushButton(entry.name, self.game_switcher)
            button.setToolTip(entry.name)
            button.setFixedSize(112, 76)
            button.setIconSize(QSize(48, 48))
            button.setStyleSheet("""
                QPushButton { color: white; background: rgba(255,255,255,18);
                    border: 1px solid rgba(255,255,255,45); border-radius: 12px;
                    padding: 5px; font-size: 10px; }
                QPushButton:hover { background: rgba(255,255,255,55); }
                QPushButton:checked { background: rgba(255,255,255,75);
                    border: 1px solid rgba(255,255,255,150); }
            """)
            button.setCheckable(True)
            button.clicked.connect(
                lambda checked=False, item=(entry, manifest), target=button:
                    self._select_catalog_game(item, target))
            self.game_switcher_layout.addWidget(button)
        self.game_switcher_layout.addStretch(1)
        if games:
            self._select_catalog_game(games[0], self.game_switcher_layout.itemAt(0).widget())

    def _select_catalog_game(self, item, button=None):
        entry, manifest = item
        self.current_manifest = manifest
        self._reset_game_background()
        for index in range(self.game_switcher_layout.count()):
            widget = self.game_switcher_layout.itemAt(index).widget()
            if widget:
                widget.setChecked(widget is button)
        self.game = Game(manifest.name, manifest.executable, "")
        self.state.game_path = os.path.join(GAMES_DIR, manifest.id)
        self.state.remote_version = manifest.version
        self.update_button()

        def media_task():
            try:
                icon_path = self.media_cache.get(manifest.icon_url) if manifest.icon_url else None
                background_path = self.media_cache.get(manifest.background_url, manifest.background_type) if manifest.background_url else None
                self.media_ready.emit(manifest.id, icon_path or "", background_path or "", manifest.background_type)
            except Exception as error:
                log.warning("Не удалось загрузить медиа игры %s: %s", manifest.name, error)
        threading.Thread(target=media_task, daemon=True).start()

    def _reset_game_background(self):
        if self.video_player is not None:
            self.video_player.stop()
            self.video_background.hide()
        self.main_icon.show()
        self._bg_pixmap = self._default_bg_pixmap.copy()
        self.main_icon.setPixmap(rounded_pixmap(self._bg_pixmap, 16))

    def _apply_game_media(self, game_id, icon_path, background_path, background_type):
        if self.current_manifest is None or self.current_manifest.id != game_id:
            return
        if icon_path and os.path.isfile(icon_path):
            for index in range(self.game_switcher_layout.count()):
                button = self.game_switcher_layout.itemAt(index).widget()
                if button and button.text() == self.current_manifest.name:
                    button.setIcon(QIcon(icon_path))
        if background_path and background_type == "video" and os.path.isfile(background_path):
            if self.video_player is None:
                log.warning("Для видеофонов установите PyQt6-Multimedia")
            else:
                self.main_icon.hide()
                self.video_background.show()
                self.video_player.setSource(QUrl.fromLocalFile(background_path))
                self.video_player.play()
        elif background_path and background_type == "image" and os.path.isfile(background_path):
            if self.video_player is not None:
                self.video_player.stop()
                self.video_background.hide()
            self.main_icon.show()
            pixmap = QPixmap(background_path)
            if not pixmap.isNull():
                self._bg_pixmap = pixmap.scaled(
                    CONTENT_W, CONTENT_H, Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)
                self.main_icon.setPixmap(rounded_pixmap(self._bg_pixmap, 16))

    def _update_catalog_buttons(self):
        manifest = self.current_manifest
        if not manifest:
            return
        for button in self._state_buttons:
            button.hide()
        executable = os.path.join(self.state.game_path, manifest.executable) if manifest.executable else ""
        version_file = os.path.join(self.state.game_path, ".launcher-version")
        installed_version = ""
        try:
            with open(version_file, encoding="utf-8") as stream:
                installed_version = stream.read().strip()
        except OSError:
            pass
        if not executable or not os.path.isfile(executable):
            self.load_game.setText("Установить")
            self.load_game.setEnabled(True)
            self.load_game.show()
        elif installed_version != manifest.version:
            self.load_game.setText("Обновить")
            self.load_game.setEnabled(True)
            self.load_game.show()
        else:
            self.play_button.show()

    def _download_catalog_game(self):
        if self.archive_worker is not None or not self.current_manifest:
            return
        manifest = self.current_manifest
        self.archive_install_game = manifest
        self.archive_install_path = self.state.game_path
        self.load_game.setEnabled(False)
        self.load_game.setText("Скачиваем 0%")
        self.archive_worker = ArchiveInstallWorker(
            manifest.archive_url, self.archive_install_path, parent=self)
        self.archive_worker.progress.connect(
            lambda value: self.load_game.setText(f"Скачиваем {value}%"))
        self.archive_worker.done.connect(self._on_catalog_install_done)
        self.archive_worker.failed.connect(self._on_catalog_install_failed)
        self.archive_worker.finished.connect(self.archive_worker.deleteLater)
        self.archive_worker.start()

    def _on_catalog_install_done(self):
        try:
            os.makedirs(self.archive_install_path, exist_ok=True)
            with open(os.path.join(self.archive_install_path, ".launcher-version"), "w", encoding="utf-8") as stream:
                stream.write(self.archive_install_game.version)
        except OSError as error:
            log.error("Не удалось сохранить версию игры: %s", error)
        self.archive_worker = None
        self.archive_install_game = None
        self.archive_install_path = None
        self._update_catalog_buttons()

    def _on_catalog_install_failed(self, error):
        log.error("Ошибка установки игры: %s", error)
        failed_game_id = self.archive_install_game.id if self.archive_install_game else None
        self.archive_worker = None
        self.archive_install_game = None
        self.archive_install_path = None
        if self.current_manifest and self.current_manifest.id == failed_game_id:
            self.load_game.setEnabled(True)
            self.load_game.setText("Повторить")
            self.load_game.show()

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
        if self.current_manifest is not None:
            self._update_catalog_buttons()
            return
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
        if self.current_manifest is not None:
            return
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
        executable = os.path.join(self.state.game_path, self.current_manifest.executable if self.current_manifest else self.game.executable_name)
        try:
            self.game_service.launch(executable)
        except OSError as error:
            log.error("Не удалось запустить игру: %s", error)
            return
        if self.state.close_on_play:
            self.close()

    def download_game(self):
        """Скачивает (или обновляет) выбранную игру в фоне."""
        if self.current_manifest is not None:
            self._download_catalog_game()
            return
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
        if self.archive_worker is not None:
            self.archive_worker.requestInterruption()
            self.archive_worker.wait(3000)
        if self.catalog_worker is not None:
            self.catalog_worker.requestInterruption()
            self.catalog_worker.wait(3000)
        super().closeEvent(event)
