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

        self.game_path = DEFAULT_GAME_PATH
        self.close_on_play = False
        self.download_worker = None
        self.local_version = None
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

        # ссылки на соцсети
        for icon, link, y in (("tg.webp", TG_LINK, 50),
                              ("vk.webp", VK_LINK, 175)):
            button = QPushButton(self)
            button.resize(100, 100)
            button.setIcon(QIcon(resource(icon)))
            button.setIconSize(QSize(70, 70))
            button.move(50, y)
            button.setStyleSheet(FLAT_BUTTON_STYLE)
            button.clicked.connect(lambda _=False, url=link: open_link(url))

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
        """Показывает нужную кнопку: «Играть», «Установить» или «Исправить».

        Кнопка обновления появляется позже, после фоновой проверки версии.
        """
        for button in self._state_buttons:
            button.hide()

        exe_path = os.path.join(self.game_path, EXE_FILE_NAME)
        pck_path = os.path.join(self.game_path, PCK_FILE_NAME)

        # игры нет совсем: установка
        if not os.path.isfile(exe_path) and not os.path.isfile(pck_path):
            self.load_game.show()
            return

        # не хватает файла или он пустой: исправление
        if not all(os.path.isfile(p) and os.path.getsize(p) > 0
                   for p in (exe_path, pck_path)):
            self.tool_button.show()
            return

        # exe не читается (битый): исправление
        try:
            self.local_version = get_file_version(exe_path)
        except Exception as e:
            log.warning("Не удалось прочитать версию exe: %s", e)
            self.tool_button.show()
            return

        # играть можно сразу, проверка версии идёт в фоне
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
                 self.local_version, remote_version)
        # пока идёт скачивание или состояние сменилось, кнопку не трогаем
        if (remote_version != self.local_version
                and self.download_worker is None
                and not self.play_button.isHidden()):
            self.mini_update_button.show()

    # --- действия ---
    def play_game(self):
        exe_path = os.path.join(self.game_path, EXE_FILE_NAME)
        try:
            os.startfile(exe_path)
        except OSError as e:
            log.error("Не удалось запустить игру: %s", e)
            return   # игра не запустилась: лаунчер не закрываем

        if self.close_on_play:
            self.close()

    def download_game(self):
        """Скачивает (или обновляет) игру в фоне."""
        if self.download_worker is not None:
            return

        for button in self._state_buttons:
            button.hide()
        self.load_game.setEnabled(False)
        self.load_game.setText("Скачиваем 0%")
        self.load_game.show()

        worker = DownloadWorker(
            self.game_path,
            [(EXE_URL, EXE_FILE_NAME), (PCK_URL, PCK_FILE_NAME)],
            parent=self)    # parent держит поток живым до завершения
        worker.progress.connect(
            lambda percent: self.load_game.setText(f"Скачиваем {percent}%"))
        worker.done.connect(self._on_download_done)
        worker.failed.connect(self._on_download_failed)
        worker.finished.connect(worker.deleteLater)
        self.download_worker = worker
        worker.start()

    def _on_download_done(self):
        log.info("Установка завершена")
        self._finish_download()

    def _on_download_failed(self, message: str):
        log.error("Ошибка скачивания: %s", message)
        self._finish_download()

    def _finish_download(self):
        self.download_worker = None
        self.load_game.setText("Установить")
        self.load_game.setEnabled(True)
        self.update_button()

    def delete_game(self):
        try:
            shutil.rmtree(self.game_path)
            print('Игра удалена')
        except Exception as e:
            print(f'Не удалось удалить игру; {e}')

    # --- настройки ---
    def save_settings(self):
        data = {"game_path": self.game_path,
                "close_on_play": self.close_on_play}
        with open(SETTINGS_PATH, "w", encoding="utf8") as f:
            json.dump(data, f, ensure_ascii=False)

    def load_settings(self):
        try:
            with open(SETTINGS_PATH, encoding="utf8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:   # нет файла или он повреждён
            log.info("Настройки по умолчанию (%s)", e)
            self.save_settings()
            return
        self.game_path = data.get("game_path", self.game_path)
        self.close_on_play = data.get("close_on_play", False)

    def open_settings(self):
        if self.settings_window is None:
            self.settings_window = SettingsWindow(self)

        # синхронизируем виджеты с актуальными настройками
        self.settings_window.close_on_play_check.setChecked(self.close_on_play)
        self.settings_window.entry.setText(self.game_path)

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
