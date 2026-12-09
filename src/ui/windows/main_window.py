"""Main launcher window and UI event orchestration."""
import ctypes, logging, os
from PyQt6.QtCore import QEasingCurve, QEvent, QParallelAnimationGroup, QPropertyAnimation, QPoint, QPointF, QRectF, QSize, Qt, QTimer, QUrl
from PyQt6.QtGui import QAction, QActionGroup, QColor, QCursor, QDesktopServices, QFont, QIcon, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import QApplication, QCheckBox, QFileDialog, QGraphicsBlurEffect, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QGraphicsPixmapItem, QGraphicsScene, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressDialog, QPushButton, QScrollArea, QVBoxLayout, QWidget, QWidgetAction
try:
    from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PyQt6.QtMultimediaWidgets import QVideoWidget
except ImportError:
    QAudioOutput = QMediaPlayer = QVideoWidget = None
from BlurWindow.blurWindow import blur
from config import *
from infrastructure.windows import round_window_corners, rounded_pixmap, open_link
from services.launcher_services import GameService, SettingsRepository
from core import LauncherState
from ui.widgets import DragMixin, GlassButton, GameSwitchButton, SparksOverlay
from ui.widgets.news_panel import NewsPanel
from ui.windows.settings_window import SettingsWindow
from services.catalog_worker import CatalogWorker
from services.media_preload_worker import MediaPreloadWorker
from services.archive_worker import ArchiveInstallWorker
from services.integrity_worker import IntegrityCheckWorker
from services.media_cache import MediaCache
from services.news_worker import NewsWorker
from config import MASTER_MANIFEST_URL, GAMES_DIR, MEDIA_CACHE_DIR, CATALOG_CACHE_PATH
log = logging.getLogger("launcher")

class Launcher(DragMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        self._window_animation = None
        self._has_shown = False
        self._close_after_fade = False
        self._minimize_after_fade = False
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setWindowOpacity(0.0)
        # Если blur не виден, раскомментируйте строку ниже:
        # self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(
            "Launcher { background-color: transparent; border: none; }")
        self.resize(WINDOW_W, WINDOW_H)
        self.setMouseTracking(True)

        self.state = LauncherState(game_path=GAMES_DIR)
        self.game_service = GameService()
        self.settings_repository = SettingsRepository(SETTINGS_PATH)
        self.last_game_id = None
        self.game_engine_overrides = {}
        self.settings_window = None
        self.ui_font = QFont("Arial", 15)

        self.catalog_worker = None
        self.media_preload_worker = None
        self.media_preload_workers = []
        self.news_workers = []
        self.preloaded_media = {}
        self.archive_worker = None
        self.archive_install_game = None
        self.archive_install_path = None
        self.integrity_worker = None
        self.integrity_progress = None
        self._single_game_update_available = False
        self._single_game_check_finished = False
        self.catalog_games = []
        self.game_buttons = {}
        self.overview_buttons = {}
        self._overview_mode = False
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

    # --- интерфейс ---
    def init_ui(self):
        # фон и логотип
        # Фон игры загружается из манифеста; локального фонового изображения нет.
        self._bg_pixmap = QPixmap(CONTENT_W, CONTENT_H)
        self._bg_pixmap.fill(Qt.GlobalColor.transparent)
        self._default_bg_pixmap = self._bg_pixmap.copy()
        self.main_icon = QLabel(self)
        self.main_icon.setGeometry(CONTENT_X, 25, CONTENT_W, CONTENT_H)
        self.main_icon.clear()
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

        # game_logo.png пользователь добавляет в корень проекта;
        # второй путь поддерживает размещение внутри assets/images.
        logo_candidates = (
            resource("game_logo.png"),
            resource("assets", "images", "game_logo.png"),
        )
        logo_path = next((path for path in logo_candidates if os.path.isfile(path)), None)
        self.logo = QLabel(self)
        if logo_path:
            logo_pixmap = QPixmap(logo_path)
            if not logo_pixmap.isNull():
                logo_pixmap = logo_pixmap.scaled(
                    836, 836, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)
                self.logo.setPixmap(rounded_pixmap(logo_pixmap, 16))
            else:
                log.warning("Не удалось прочитать логотип игры: %s", logo_path)
        else:
            log.warning("game_logo.png не найден; основной логотип скрыт")
        self.logo.setGeometry(CONTENT_X + 170, 0, 836, 836)
        self._logo_base = self.logo.pos()

        # искры поверх фона и лого, под кнопками
        # Закоментированны, но не удалять!!! Они нужны!!!
        # self.sparks = SparksOverlay(self)
        # self.sparks.setGeometry(self.main_icon.geometry())

        # Кнопки действий для выбранной игры.
        self.play_button = self._glass_button(
            "Играть", ACTION_SIZE, ACTION_POS,
            handler=self.play_game, radius=15)
        self.load_game = self._glass_button(
            "Установить", ACTION_SIZE, ACTION_POS, "download.png",
            handler=self.download_game, radius=15)
        # Компактная кнопка меню расположена поверх правого края «Играть».
        options_x = ACTION_POS[0] + ACTION_SIZE[0] - 44
        self.options_button = self._glass_button(
            "•••", (44, ACTION_SIZE[1]), (options_x, ACTION_POS[1]),
            icon_size=None, handler=self.open_game_options, radius=15)
        self.options_button.setToolTip("Дополнительные действия")
        self.options_button.set_colors(
            tint=QColor(80, 80, 80, 150),
            border=QColor(220, 225, 235, 180),
            text_color=QColor(255, 255, 255),
        )
        self._create_game_options_menu()
        self._state_buttons = (self.play_button, self.load_game, self.options_button)
        for button in self._state_buttons:
            button.hide()

        # Переключатель появляется при наведении курсора к верхнему краю окна,
        # если для игры доступны оба варианта фона.
        self.background_mode_button = QPushButton("Фон: Видео ▾", self)
        self.background_mode_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.background_mode_button.setFixedSize(150, 38)
        self.background_mode_button.move((WINDOW_W - 150) // 2, 28)
        self.background_mode_button.setStyleSheet("""
            QPushButton {
                color: white;
                background: rgba(18, 20, 26, 190);
                border: 1px solid rgba(220, 225, 235, 100);
                border-radius: 10px;
                padding: 5px 12px;
            }
            QPushButton:hover { background: rgba(55, 60, 72, 220); }
        """)
        self.background_mode_menu = QMenu(self)
        self.background_image_action = QAction("Картинка", self)
        self.background_video_action = QAction("Видео", self)
        self.background_image_action.triggered.connect(
            lambda: self._set_background_mode("image")
        )
        self.background_video_action.triggered.connect(
            lambda: self._set_background_mode("video")
        )
        self.background_mode_menu.addAction(self.background_image_action)
        self.background_mode_menu.addAction(self.background_video_action)
        self.background_mode_button.clicked.connect(
            lambda: self.background_mode_menu.popup(
                self.background_mode_button.mapToGlobal(
                    QPoint(0, self.background_mode_button.height())
                )
            )
        )
        self.background_mode_menu.aboutToHide.connect(
            self._refresh_background_mode_button
        )
        self.background_mode_button.hide()

        # Панель социальных сетей.
        # Чтобы добавить новую сеть, достаточно добавить запись в social_links.
        social_links = (
            ("Telegram", "tg.webp", TG_LINK),
            ("VK", "vk.webp", VK_LINK),
            ("GitHub", "githab.webp", GITHUB_LINK),
            ("YouTube", "youtube.webp", YOUTUBE_LINK),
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
            button.tooltip_position = "left"
            button.setFixedSize(36, 36)
            button.setIcon(QIcon(resource("assets", "icons", icon)))
            button.setIconSize(QSize(24, 24))
            button.clicked.connect(
                lambda _=False, url=link: open_link(url)
            )
            social_layout.addWidget(button)

        # Тень всей панели социальных сетей (не только её кнопок).
        self._apply_button_shadow(self.social_panel)
        self.social_panel.adjustSize()
        self.social_panel.move(
            WINDOW_W - self.social_panel.width() - 35,
            (WINDOW_H - self.social_panel.height()) // 2,
        )

        # "настройки", "свернуть", "закрыть"
        bold_font = QFont("arial", 15)
        bold_font.setBold(True)
        for text, icon, x, handler, tooltip_text in (
                ("", "settings.png", 1270, self.open_settings, "Настройки"),
                ("-", None, 1330, self.minimize_with_animation, "Свернуть"),
                ("", "close.png", 1390, self.close, "Выключить")):
            button = self._glass_button(
                text, (50, 50), (x, 35), icon, 50, bold_font, handler
            )
            button.setToolTip(tooltip_text)
            button.tooltip_position = "bottom"

        # Логотип в верхней части чёрной левой панели.
        sidebar_logo_pixmap = QPixmap(
            resource("assets", "images", "logo.png")
        )
        if not sidebar_logo_pixmap.isNull():
            sidebar_logo_pixmap = sidebar_logo_pixmap.scaled(
                64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            self.sidebar_logo = QLabel(self)
            self.sidebar_logo.setGeometry(
                45, 39, 64, 64
            )
            self.sidebar_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.sidebar_logo.setPixmap(sidebar_logo_pixmap)
        else:
            log.warning("Не удалось загрузить логотип: assets/images/logo.png")

        # Игры из общего манифеста отображаются в чёрной левой панели.
        self.game_switcher = QWidget(self)
        self.game_switcher.setGeometry(27, 25, 100, 750)
        self.game_switcher.setStyleSheet("background: transparent;")
        self.game_switcher_layout = QVBoxLayout(self.game_switcher)
        self.game_switcher_layout.setContentsMargins(0, 0, 0, 0)
        self.game_switcher_layout.setSpacing(10)
        self.game_switcher_layout.addStretch(1)
        # Не ставим graphics effect на контейнер: дочерние кнопки
        # используют собственные эффекты тени.
        self._game_switcher_animation = None
        self.game_switcher.show()

        # Кнопка режима обзора: четыре белых квадрата со смещением по диагонали.
        overview_icon = QPixmap(36, 36)
        overview_icon.fill(Qt.GlobalColor.transparent)
        icon_painter = QPainter(overview_icon)
        icon_painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        icon_painter.setPen(Qt.PenStyle.NoPen)
        # От заднего прямоугольника к переднему: от серого к белому.
        for offset, shade in zip((18, 12, 6, 0), (125, 165, 210, 255)):
            icon_painter.setBrush(QColor(shade, shade, shade))
            icon_painter.drawRoundedRect(QRectF(3 + offset, 3 + offset, 15, 15), 2, 2)
        icon_painter.end()
        self.overview_toggle_button = GameSwitchButton(self)
        self.overview_toggle_button.setIcon(QIcon(overview_icon))
        self.overview_toggle_button.setIconSize(QSize(48, 48))
        self.overview_toggle_button.setToolTip("Обзор игр")
        self.overview_toggle_button.setStyleSheet("""
            QPushButton { background: rgba(255,255,255,18);
                border: 1px solid rgba(255,255,255,45); border-radius: 10px;
                padding: 0px; }
            QPushButton:hover { background: rgba(255,255,255,55); }
            QPushButton:checked { background: rgba(255,255,255,75);
                border: 1px solid rgba(255,255,255,150); }
        """)
        # Центрируем кнопку внутри чёрной панели с небольшим нижним отступом.
        sidebar_rect = QRectF(25, 25, 104, 750)
        toggle_size = self.overview_toggle_button.size()
        self.overview_toggle_button.move(
            round(sidebar_rect.center().x() - toggle_size.width() / 2),
            round(sidebar_rect.bottom() - toggle_size.height() - 12),
        )
        self.overview_toggle_button.clicked.connect(self._toggle_overview_mode)

        # Прокручиваемая колонка превью 120x120 располагается на игровом фоне.
        self.overview_scroll = QScrollArea(self)
        self.overview_scroll.setGeometry(CONTENT_X + 15, 40, 324, 720)
        self.overview_scroll.setWidgetResizable(True)
        self.overview_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.overview_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.overview_scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical { width: 6px; background: transparent; }
            QScrollBar::handle:vertical { background: rgba(255,255,255,100); border-radius: 3px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
        """)
        self.overview_content = QWidget()
        self.overview_content.setStyleSheet("background: transparent;")
        self.overview_layout = QVBoxLayout(self.overview_content)
        self.overview_layout.setContentsMargins(6, 6, 6, 6)
        self.overview_layout.setSpacing(14)
        self.overview_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        # Верхний и нижний растягиваемые элементы центрируют короткий список
        # по вертикали; при переполнении они схлопываются, сохраняя прокрутку.
        self.overview_layout.addStretch(1)
        self.overview_scroll.setWidget(self.overview_content)
        self.overview_scroll.hide()

        # Панель новостей расположена на фоне игры, за пределами чёрной панели.
        self.news_panel = NewsPanel(self._bg_pixmap, self.main_icon.pos(), parent=self)
        # Панель компактнее, но сохраняет исходные пропорции и нижний отступ.
        self._news_panel_geometry = QRectF(270 - 110, WINDOW_H - 245 - 15, 560, 220).toRect()
        # Отдельная подложка нужна, поскольку сама панель использует
        # QGraphicsOpacityEffect для плавного появления и скрытия.
        self.news_panel_shadow = QWidget(self)
        self.news_panel_shadow.setGeometry(self._news_panel_geometry)
        self.news_panel_shadow.setStyleSheet(
            'background: rgba(18, 20, 26, 178); border-radius: 15px;'
        )
        shadow = QGraphicsDropShadowEffect(self.news_panel_shadow)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 7)
        shadow.setColor(QColor(0, 0, 0, 190))
        self.news_panel_shadow.setGraphicsEffect(shadow)
        self.news_panel_shadow.hide()
        self.news_panel.setGeometry(self._news_panel_geometry)
        self._news_panel_opacity = QGraphicsOpacityEffect(self.news_panel)
        self._news_panel_opacity.setOpacity(1.0)
        self.news_panel.setGraphicsEffect(self._news_panel_opacity)
        self._news_panel_animation = None
        self.news_panel.news_activated.connect(
            lambda url: QDesktopServices.openUrl(QUrl(url))
        )
        self.news_panel.hide()

        # Единая мягкая тень для стандартных кнопок главного окна.
        # Внутренние кнопки NewsPanel исключены: на самой панели уже стоит
        # QGraphicsOpacityEffect для fade-анимации. Вложенные эффекты на
        # дочерних кнопках конфликтуют с композитингом родительского виджета.
        for button in self.findChildren(QPushButton):
            if self.news_panel.isAncestorOf(button):
                continue
            self._apply_button_shadow(button)

    def _init_game_catalog(self):
        """Инициализирует выбранный режим: каталог или одну игру из config.py."""
        if SINGLE_GAME_MODE:
            from core.catalog import GameEntry, GameManifest

            manifest = GameManifest(
                id=SINGLE_GAME_ID,
                name=SINGLE_GAME_NAME,
                version=None,
                archive_url=SINGLE_GAME_ARCHIVE_URL or None,
                installer_url=SINGLE_GAME_INSTALLER_URL or None,
                installation_mode=SINGLE_GAME_INSTALLATION_MODE,
                executable=SINGLE_GAME_EXECUTABLE,
                news_url=SINGLE_GAME_NEWS_URL or None,
            )
            entry = GameEntry(
                id=manifest.id, name=manifest.name,
                manifest_url="single-game-mode",
            )
            # Фоны режима одной игры — ресурсы самого лаунчера, а не игры.
            image_path = (
                os.path.join(RESOURCE_DIR, SINGLE_GAME_BACKGROUND_IMAGE)
                if SINGLE_GAME_BACKGROUND_IMAGE else ""
            )
            video_path = (
                os.path.join(RESOURCE_DIR, SINGLE_GAME_BACKGROUND_VIDEO)
                if SINGLE_GAME_BACKGROUND_VIDEO else ""
            )
            if image_path and not os.path.isfile(image_path):
                log.warning("Фон лаунчера не найден: %s", image_path)
            if video_path and not os.path.isfile(video_path):
                log.warning("Видеофон лаунчера не найден: %s", video_path)
            self._on_catalog_loaded([(entry, manifest)], local_media={
                manifest.id: {
                    "icon": None, "background": None,
                    "background_image": image_path if os.path.isfile(image_path) else "",
                    "background_video": video_path if os.path.isfile(video_path) else "",
                }
            })
            return

        self.catalog_worker = CatalogWorker(
            MASTER_MANIFEST_URL, CATALOG_CACHE_PATH, self
        )
        self.catalog_worker.cached_loaded.connect(self._on_catalog_loaded)
        self.catalog_worker.loaded.connect(self._on_catalog_loaded)
        self.catalog_worker.failed.connect(self._on_catalog_failed)
        self.catalog_worker.start()

    def _on_catalog_failed(self, error):
        if self.catalog_games:
            log.warning("Не удалось обновить каталог, используем локальный кеш: %s", error)
        else:
            log.error("Каталог игр: %s", error)
        self.show()

    def _on_catalog_loaded(self, games, local_media=None):
        self.catalog_games = games
        # Сразу показываем каталог и кнопку запуска. Загрузка недостающих
        # картинок и фонов не должна блокировать отображение окна.
        if local_media is not None:
            self._on_media_preload_loaded(local_media)
            return
        self._on_media_preload_loaded(self.preloaded_media)
        worker = MediaPreloadWorker(games, self.media_cache, self)
        self.media_preload_worker = worker
        self.media_preload_workers.append(worker)
        worker.loaded.connect(self._on_media_preload_loaded)
        worker.finished.connect(
            lambda current=worker: self._on_media_preload_finished(current)
        )
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_media_preload_finished(self, worker):
        if worker in self.media_preload_workers:
            self.media_preload_workers.remove(worker)
        if self.media_preload_worker is worker:
            self.media_preload_worker = (
                self.media_preload_workers[-1] if self.media_preload_workers else None
            )

    def _on_media_preload_loaded(self, media):
        self.preloaded_media = media
        # Каталог может обновиться во время fade. Останавливаем анимацию
        # до удаления кнопок, на которых она выполнялась.
        if self._game_switcher_animation is not None:
            self._game_switcher_animation.stop()
            self._game_switcher_animation.deleteLater()
            self._game_switcher_animation = None
        while self.game_switcher_layout.count():
            item = self.game_switcher_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.game_buttons = {}
        self.game_switcher_layout.addStretch(1)
        for entry, manifest in self.catalog_games:
            # Кнопка выбора игры отображает только иконку; название доступно
            # во всплывающей подсказке, чтобы текст не перекрывал изображение.
            button = GameSwitchButton(self.game_switcher)
            button.setToolTip(entry.name)
            button.tooltip_position = "right"
            button.setAccessibleName(entry.name)
            button.setIconSize(QSize(76, 76))
            button.setStyleSheet("""
                QPushButton { background: rgba(255,255,255,18);
                    border: 1px solid rgba(255,255,255,45); border-radius: 12px;
                    padding: 0px; }
                QPushButton:hover { background: rgba(255,255,255,55); }
                QPushButton:checked { background: rgba(255,255,255,75);
                    border: 1px solid rgba(255,255,255,150); }
            """)
            button.setVisualOpacity(0.0 if self._overview_mode else 1.0)
            self.game_buttons[manifest.id] = button
            button.clicked.connect(
                lambda checked=False, item=(entry, manifest), target=button:
                    self._select_catalog_game(item, target))
            self.game_switcher_layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.game_switcher_layout.addStretch(1)
        self._rebuild_overview_buttons()
        if SINGLE_GAME_MODE:
            self.game_switcher.hide()
            self.overview_scroll.hide()
            self.overview_toggle_button.hide()

        for _entry, manifest in self.catalog_games:
            cached = self.preloaded_media.get(manifest.id, {})
            self._apply_game_media(manifest.id, cached.get("icon") or "", "", manifest.background_type,
                                      cached.get("background_image") or "",
                                      cached.get("background_video") or "")

        if self.catalog_games:
            # Восстанавливаем последнюю выбранную игру; если её больше нет в каталоге,
            # используем первую доступную.
            selected_item = next(
                (item for item in self.catalog_games if item[1].id == self.last_game_id),
                self.catalog_games[0],
            )
            selected_manifest = selected_item[1]
            self._select_catalog_game(
                selected_item, self.game_buttons.get(selected_manifest.id)
            )
        if SINGLE_GAME_MODE:
            self._start_single_game_update_check()
        self.show()

    def _select_catalog_game(self, item, button=None):
        entry, manifest = item
        self.current_manifest = manifest
        self._load_news_for_manifest(manifest)
        self.last_game_id = manifest.id
        for index in range(self.game_switcher_layout.count()):
            widget = self.game_switcher_layout.itemAt(index).widget()
            if widget:
                widget.setChecked(widget is button)
        self.state.game_path = os.path.join(GAMES_DIR, manifest.id)
        if not SINGLE_GAME_MODE:
            self.state.remote_version = manifest.version
        self.save_settings()
        self.update_button()

        cached = self.preloaded_media.get(manifest.id, {})
        preview_is_target = (
            getattr(self, "_overview_preview_game_id", None) == manifest.id
        )
        self._overview_preview_game_id = None
        self._apply_game_media(
            manifest.id, "", cached.get("background") or "",
            manifest.background_type,
            cached.get("background_image") or "",
            cached.get("background_video") or "",
            preserve_displayed_background=preview_is_target,
        )

    def _rebuild_overview_buttons(self):
        """Создаёт крупные кнопки с центральными фрагментами фонов игр."""
        while self.overview_layout.count():
            item = self.overview_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.removeEventFilter(self)
                widget.deleteLater()
        self.overview_buttons.clear()
        self.overview_layout.addStretch(1)

        for entry, manifest in self.catalog_games:
            button = GameSwitchButton(self.overview_content, button_size=120, canvas_padding=3, hover_scale=1.5, expand_layout=True)
            button.setCheckable(False)
            button.setToolTip(entry.name)
            button.tooltip_position = "right"
            button.setAccessibleName(entry.name)
            button.setIconSize(QSize(120, 120))
            button.setStyleSheet("""
                QPushButton { background: rgba(255,255,255,18);
                    border: 1px solid rgba(255,255,255,55); border-radius: 15px;
                    padding: 0px; }
                QPushButton:hover { background: rgba(255,255,255,55); }
                QPushButton:checked { background: rgba(255,255,255,75);
                    border: 1px solid rgba(255,255,255,170); }
            """)
            cached = self.preloaded_media.get(manifest.id, {})
            thumbnail_path = (
                cached.get("background_image")
                or (cached.get("background") if manifest.background_type == "image" else None)
                or cached.get("icon")
            )
            if thumbnail_path and os.path.isfile(thumbnail_path):
                source = QPixmap(thumbnail_path)
                if not source.isNull():
                    scaled = source.scaled(
                        120, 120, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    x = max(0, (scaled.width() - 120) // 2)
                    y = max(0, (scaled.height() - 120) // 2)
                    button.setIcon(QIcon(scaled.copy(x, y, 120, 120)))
            button.installEventFilter(self)
            button.clicked.connect(
                lambda checked=False, item=(entry, manifest), target=button:
                    self._choose_overview_game(item, target)
            )
            self.overview_buttons[button] = (entry, manifest)
            self.overview_layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.overview_layout.addStretch(1)

    def _toggle_overview_mode(self, *_):
        self._set_overview_mode(not self._overview_mode)

    def _set_overview_mode(self, enabled, restore_background=True):
        self._overview_mode = bool(enabled)
        self.overview_toggle_button.setChecked(self._overview_mode)
        if self._overview_mode:
            self._animate_game_switcher(False)
            for button in self._state_buttons:
                button.hide()
            self._animate_news_panel(False)
            self.overview_scroll.show()
            self.overview_scroll.raise_()
            self.overview_toggle_button.raise_()
        else:
            self.overview_scroll.hide()
            self._animate_game_switcher(True)
            self.update_button()
            # При выборе игры из обзора не возвращаем старый фон:
            # предпросмотр уже показывает целевую игру.
            if restore_background and self.current_manifest is not None:
                self._preview_overview_background(self.current_manifest)

    def _animate_game_switcher(self, visible):
        """Плавно показывает или скрывает кнопки выбора игр на боковой панели."""
        previous = self._game_switcher_animation
        if previous is not None:
            previous.stop()
            previous.deleteLater()
            self._game_switcher_animation = None

        widget = self.game_switcher
        buttons = list(self.game_buttons.values())

        if visible:
            widget.show()
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            widget.raise_()
            target_opacity = 1.0
        else:
            # Не отключаем QWidget: disabled-состояние наследуется кнопками
            # и заставляет Qt рисовать их обесцвеченными во время fade-out.
            # Вместо этого временно пропускаем события мыши сквозь контейнер.
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            target_opacity = 0.0

        group = QParallelAnimationGroup(self)
        for button in buttons:
            animation = QPropertyAnimation(button, b"visualOpacity", group)
            animation.setDuration(260)
            animation.setStartValue(button.visualOpacity)
            animation.setEndValue(target_opacity)
            animation.setEasingCurve(
                QEasingCurve.Type.OutCubic if visible
                else QEasingCurve.Type.InCubic
            )
            group.addAnimation(animation)

        self._game_switcher_animation = group

        def finish():
            if self._game_switcher_animation is not group:
                return
            self._game_switcher_animation = None
            if not visible:
                widget.hide()
            else:
                widget.raise_()
                self.overview_toggle_button.raise_()
            group.deleteLater()

        group.finished.connect(finish)
        if buttons:
            group.start()
        else:
            finish()

    def _preview_overview_background(self, manifest):
        """Показывает фон игры без изменения выбранной игры и её настроек."""
        cached = self.preloaded_media.get(manifest.id, {})
        previous_manifest = self.current_manifest
        self.current_manifest = manifest
        self._apply_game_media(
            manifest.id, "", cached.get("background") or "",
            manifest.background_type,
            cached.get("background_image") or "",
            cached.get("background_video") or "",
        )
        self.current_manifest = previous_manifest
        if self._overview_mode:
            self._overview_preview_game_id = manifest.id

    def _restore_overview_background_if_needed(self):
        if not self._overview_mode:
            return
        if any(button.underMouse() for button in self.overview_buttons):
            return
        if self.current_manifest is not None:
            self._preview_overview_background(self.current_manifest)

    def _choose_overview_game(self, item, button):
        # Сохраняем уже показанный предпросмотр до выбора игры.
        # Иначе выход из обзора сначала вернёт предыдущий фон.
        self._set_overview_mode(False, restore_background=False)
        self._select_catalog_game(item, self.game_buttons.get(item[1].id))

    def eventFilter(self, watched, event):
        if watched in self.overview_buttons:
            if event.type() == QEvent.Type.Enter:
                if self._overview_mode:
                    self._preview_overview_background(self.overview_buttons[watched][1])
            elif event.type() == QEvent.Type.Leave:
                QTimer.singleShot(90, self._restore_overview_background_if_needed)
        return super().eventFilter(watched, event)

    def _animate_news_panel(self, visible):
        """Плавно показывает или скрывает панель новостей."""
        previous = self._news_panel_animation
        if previous is not None:
            previous.stop()
            previous.deleteLater()
            self._news_panel_animation = None

        panel = self.news_panel
        effect = self._news_panel_opacity
        base_pos = self._news_panel_geometry.topLeft()
        hidden_pos = base_pos + QPoint(0, 14)

        if visible:
            if not panel.isVisible():
                panel.move(hidden_pos)
                self.news_panel_shadow.move(hidden_pos)
                effect.setOpacity(0.0)
                self.news_panel_shadow.show()
                panel.show()

            # Не lower(): это отправляет тень за все дочерние виджеты окна,
            # где её может закрыть фон. stackUnder() ставит её непосредственно
            # под панель новостей. Повторяем при каждом показе, поскольку
            # другие виджеты могут изменить порядок слоёв после первого show().
            self.news_panel_shadow.stackUnder(panel)
            # Поднимаем всю панель одним слоем. Кнопки находятся внутри
            # вложенного контейнера right; отдельный raise_() для них меняет
            # только порядок среди соседей этого контейнера и не помогает
            # при наложении виджетов главного окна.
            panel.raise_()

            start_pos = panel.pos()
            start_opacity = effect.opacity()
            end_pos = base_pos
            end_opacity = 1.0
        else:
            if not panel.isVisible():
                return
            start_pos = panel.pos()
            start_opacity = effect.opacity()
            end_pos = hidden_pos
            end_opacity = 0.0

        group = QParallelAnimationGroup(self)
        shadow_position = QPropertyAnimation(self.news_panel_shadow, b"pos", group)
        shadow_position.setDuration(280)
        shadow_position.setStartValue(self.news_panel_shadow.pos())
        shadow_position.setEndValue(end_pos)
        shadow_position.setEasingCurve(
            QEasingCurve.Type.OutCubic if visible else QEasingCurve.Type.InCubic
        )
        group.addAnimation(shadow_position)
        position = QPropertyAnimation(panel, b"pos", group)
        position.setDuration(280)
        position.setStartValue(start_pos)
        position.setEndValue(end_pos)
        position.setEasingCurve(
            QEasingCurve.Type.OutCubic if visible else QEasingCurve.Type.InCubic
        )
        opacity = QPropertyAnimation(effect, b"opacity", group)
        opacity.setDuration(280)
        opacity.setStartValue(start_opacity)
        opacity.setEndValue(end_opacity)
        opacity.setEasingCurve(
            QEasingCurve.Type.OutCubic if visible else QEasingCurve.Type.InCubic
        )
        group.addAnimation(position)
        group.addAnimation(opacity)

        def finish():
            if self._news_panel_animation is not group:
                return
            self._news_panel_animation = None
            if not visible:
                panel.hide()
                self.news_panel_shadow.hide()
                panel.move(base_pos)
                self.news_panel_shadow.move(base_pos)
                effect.setOpacity(1.0)
            group.deleteLater()

        group.finished.connect(finish)
        self._news_panel_animation = group
        group.start()

    def _load_news_for_manifest(self, manifest):
        """Загружает новостную ленту выбранной игры в отдельном потоке."""
        for worker in self.news_workers:
            if worker.isRunning():
                worker.requestInterruption()
        self.news_panel.set_news([])
        self._animate_news_panel(False)
        if not manifest.news_url:
            log.info("Для игры %s не задана ссылка на новости", manifest.name)
            return

        worker = NewsWorker(manifest.news_url, self.media_cache, self)
        self.news_workers.append(worker)
        worker.loaded.connect(
            lambda items, game_id=manifest.id: self._on_news_loaded(game_id, items)
        )
        worker.failed.connect(
            lambda error, game_id=manifest.id: self._on_news_failed(game_id, error)
        )
        worker.finished.connect(
            lambda current=worker: self._on_news_worker_finished(current)
        )
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_news_loaded(self, game_id, news):
        if not self.current_manifest or self.current_manifest.id != game_id:
            return
        self.news_panel.set_news(news)
        if news:
            self.news_panel.set_background(self._bg_pixmap, self.main_icon.pos())
            self._animate_news_panel(True)

    def _on_news_failed(self, game_id, error):
        if self.current_manifest and self.current_manifest.id == game_id:
            log.warning("Новости игры %s недоступны: %s", game_id, error)
            self._animate_news_panel(False)

    def _on_news_worker_finished(self, worker):
        if worker in self.news_workers:
            self.news_workers.remove(worker)

    def _begin_background_transition(self):
        """Плавно убирает предыдущий фон, открывая уже загруженный новый."""
        old_pixmap = self._bg_pixmap
        if old_pixmap.isNull():
            return

        # Убираем незавершённый предыдущий переход, если пользователь быстро
        # переключает игры несколько раз подряд.
        previous = getattr(self, "_background_transition", None)
        if previous is not None:
            previous.stop()
            previous.deleteLater()
        previous_label = getattr(self, "_background_transition_label", None)
        if previous_label is not None:
            previous_label.hide()
            previous_label.deleteLater()

        overlay = QLabel(self)
        overlay.setGeometry(self.main_icon.geometry())
        overlay.setPixmap(rounded_pixmap(old_pixmap, 16))
        overlay.setScaledContents(False)
        opacity = QGraphicsOpacityEffect(overlay)
        opacity.setOpacity(1.0)
        overlay.setGraphicsEffect(opacity)
        overlay.lower()
        self.main_icon.lower()
        overlay.show()
        self._background_transition_label = overlay

        animation = QPropertyAnimation(opacity, b"opacity", self)
        animation.setDuration(500)
        animation.setStartValue(1.0)
        animation.setEndValue(0.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        def finish():
            if self._background_transition_label is overlay:
                self._background_transition_label = None
            overlay.hide()
            overlay.deleteLater()
            if self._background_transition is animation:
                self._background_transition = None
            animation.deleteLater()

        animation.finished.connect(finish)
        self._background_transition = animation
        animation.start()

    def _reset_game_background(self):
        if self.video_player is not None:
            self.video_player.stop()
            self.video_background.hide()
        self.main_icon.show()
        # Фоновый QLabel не должен перекрывать кнопки после повторного show().
        self.main_icon.lower()
        self._bg_pixmap = self._default_bg_pixmap.copy()
        self.main_icon.clear()
        self._refresh_glass_buttons_background()

    def _apply_game_media(
        self, game_id, icon_path, background_path, background_type,
        image_path="", video_path="", preserve_displayed_background=False
    ):
        # Иконка относится к конкретной кнопке и должна обновляться даже для
        # игры, которая в данный момент не выбрана.
        button = self.game_buttons.get(game_id)
        if icon_path and os.path.isfile(icon_path) and button is not None:
            source_pixmap = QPixmap(icon_path)
            if not source_pixmap.isNull():
                button_size: QSize = button.size()
                button_size.setWidth(button_size.width() - 4)
                button_size.setHeight(button_size.height() - 4)
                scaled_pixmap = source_pixmap.scaled(
                    button_size,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                x = (scaled_pixmap.width() - button_size.width()) // 2
                y = (scaled_pixmap.height() - button_size.height()) // 2
                icon_pixmap = QPixmap(button_size)
                icon_pixmap.fill(Qt.GlobalColor.transparent)
                painter = QPainter(icon_pixmap)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                clip_path = QPainterPath()
                clip_path.addRoundedRect(QRectF(icon_pixmap.rect()), 12, 12)
                painter.setClipPath(clip_path)
                painter.drawPixmap(-x, -y, scaled_pixmap)
                painter.end()
                button.setIcon(QIcon(icon_pixmap))

        if self.current_manifest is None or self.current_manifest.id != game_id:
            return

        # Поддержка старого кеша, где был только один background-файл.
        if not image_path and not video_path and background_path:
            if background_type == "video":
                video_path = background_path
            else:
                image_path = background_path

        self._background_image_path = image_path
        self._background_video_path = video_path
        self._background_mode = (
            background_type if (
                (background_type == "image" and image_path)
                or (background_type == "video" and video_path)
            ) else ("image" if image_path else "video" if video_path else "image")
        )
        has_both = bool(image_path and video_path)
        self.background_mode_button.setVisible(has_both)
        if preserve_displayed_background:
            # Целевой фон уже отображается в предпросмотре. Не запускаем
            # fade-переход и не перезапускаем видеопоток с начала.
            self.background_mode_button.setText(
                "Фон: Картинка ▾" if self._background_mode == "image"
                else "Фон: Видео ▾"
            )
            self.background_image_action.setEnabled(bool(image_path))
            self.background_video_action.setEnabled(bool(video_path))
            return
        self._set_background_mode(self._background_mode, animate=True)

    def _set_background_mode(self, mode, animate=True):
        """Переключает выбранный тип фона, если соответствующий файл загружен."""
        if mode == "image":
            path = getattr(self, "_background_image_path", "")
        elif mode == "video":
            path = getattr(self, "_background_video_path", "")
        else:
            return
        if not path or not os.path.isfile(path):
            log.warning("Фон типа %s ещё не загружен или недоступен", mode)
            return

        if animate:
            self._begin_background_transition()
        if mode == "video":
            if self.video_player is None:
                log.warning("Для видеофонов установите PyQt6-Multimedia")
                return
            self.main_icon.hide()
            self.video_background.show()
            self.video_background.lower()
            self.video_player.setSource(QUrl.fromLocalFile(path))
            self.video_player.play()
        else:
            if self.video_player is not None:
                self.video_player.stop()
                self.video_background.hide()
            self.main_icon.show()
            self.main_icon.lower()
            pixmap = QPixmap(path)
            if pixmap.isNull():
                log.warning("Не удалось загрузить изображение фона: %s", path)
                return
            self._bg_pixmap = pixmap.scaled(
                CONTENT_W, CONTENT_H, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            self.main_icon.setPixmap(rounded_pixmap(self._bg_pixmap, 16))
            self._refresh_glass_buttons_background()

        self._background_mode = mode
        self.background_mode_button.setText(
            "Фон: Картинка ▾" if mode == "image" else "Фон: Видео ▾"
        )
        self.background_image_action.setEnabled(bool(self._background_image_path))
        self.background_video_action.setEnabled(bool(self._background_video_path))

    def _refresh_background_mode_button(self):
        if not hasattr(self, "background_mode_button"):
            return
        has_both = bool(
            getattr(self, "_background_image_path", "")
            and getattr(self, "_background_video_path", "")
        )
        if not has_both:
            self.background_mode_button.hide()

    def _update_catalog_buttons(self):
        manifest = self.current_manifest
        if not manifest:
            return
        for button in self._state_buttons:
            button.hide()
        executable = os.path.join(self.state.game_path, manifest.executable) if manifest.executable else ""
        pck_path = os.path.join(self.state.game_path, SINGLE_GAME_PCK_NAME) if SINGLE_GAME_MODE and SINGLE_GAME_PCK_NAME else ""
        installation_incomplete = (
            not executable or not os.path.isfile(executable)
            or bool(pck_path and not os.path.isfile(pck_path))
        )
        installed_version = None
        if not SINGLE_GAME_MODE:
            version_file = os.path.join(self.state.game_path, ".launcher-version")
            try:
                with open(version_file, encoding="utf-8") as stream:
                    installed_version = stream.read().strip()
            except OSError:
                pass
        if installation_incomplete:
            self.update_game_action.setVisible(False)
            self.load_game.setText("Установить")
            self.load_game.setEnabled(True)
            self.load_game.show()
            self.load_game.raise_()
        else:
            # Установленную игру можно запускать даже при несовпадении версий
            # или отсутствии сети. Обновление вынесено в меню.
            self.options_button.show()
            self.play_button.show()
            self.update_game_action.setVisible(
                self._single_game_update_available if SINGLE_GAME_MODE
                else installed_version != manifest.version
            )
            self.play_button.raise_()
            self.options_button.raise_()

    def _create_game_options_menu(self):
        """Создаёт меню дополнительных действий для установленной игры."""
        self.game_options_menu = QMenu(self)
        self.game_options_menu.setStyleSheet("""
            QMenu {
                background-color: rgba(24, 26, 32, 245);
                color: white;
                border: 1px solid rgba(220, 225, 235, 90);
                border-radius: 8px;
                padding: 6px;
            }
            QMenu::item {
                padding: 9px 18px;
                border-radius: 5px;
            }
            QMenu::item:selected {
                background-color: rgba(255, 255, 255, 35);
            }
            QMenu::separator {
                height: 1px;
                background: rgba(255, 255, 255, 45);
                margin: 5px 8px;
            }
        """)

        self.update_game_action = QAction("Обновить игру", self)
        self.update_game_action.triggered.connect(self.download_game)
        self.update_game_action.setVisible(False)
        self.game_options_menu.addAction(self.update_game_action)

        self.engine_menu = self.game_options_menu.addMenu("Движок запуска")
        self.engine_action_group = QActionGroup(self)
        self.engine_action_group.setExclusive(True)
        self.engine_actions = {}
        for engine_key, engine_label in (
            ("default", "По умолчанию (настройки игры)"),
            ("forward", "Forward+"),
            ("mobile", "Mobile"),
            ("compatibility", "Compatibility"),
        ):
            action = QAction(engine_label, self)
            action.setCheckable(True)
            self.engine_action_group.addAction(action)
            self.engine_menu.addAction(action)
            self.engine_actions[engine_key] = action
            action.triggered.connect(
                lambda checked=False, value=engine_key: self._set_game_engine(value)
            )

        shortcut_action = QAction("Создать ярлык на рабочем столе", self)
        shortcut_action.triggered.connect(self.create_desktop_shortcut)
        self.game_options_menu.addAction(shortcut_action)

        integrity_action = QAction("Проверить целостность файлов игры", self)
        integrity_action.triggered.connect(self.check_game_integrity)
        self.game_options_menu.addAction(integrity_action)

        self.game_options_menu.addSeparator()
        delete_widget_action = QWidgetAction(self.game_options_menu)
        delete_button = QPushButton("Удалить", self.game_options_menu)
        delete_button.setCursor(Qt.CursorShape.PointingHandCursor)
        delete_button.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #ff5b5b;
                border: none;
                text-align: left;
                padding: 9px 18px;
            }
            QPushButton:hover {
                background-color: rgba(255, 91, 91, 35);
            }
        """)
        delete_button.clicked.connect(self.game_options_menu.hide)
        delete_button.clicked.connect(self.confirm_delete_game)
        delete_widget_action.setDefaultWidget(delete_button)
        self.game_options_menu.addAction(delete_widget_action)

    def _effective_game_engine(self):
        if self.current_manifest is None:
            return None
        return self.game_engine_overrides.get(self.current_manifest.id)

    def _refresh_game_engine_menu(self):
        if self.current_manifest is None:
            return
        override = self.game_engine_overrides.get(self.current_manifest.id)
        selected_key = override or "default"
        for key, action in self.engine_actions.items():
            action.setChecked(key == selected_key)

    def _set_game_engine(self, engine_key):
        if self.current_manifest is None:
            return
        game_id = self.current_manifest.id
        if engine_key == "default":
            self.game_engine_overrides.pop(game_id, None)
        else:
            self.game_engine_overrides[game_id] = engine_key
        self._refresh_game_engine_menu()
        self.save_settings()

    def open_game_options(self):
        if self.current_manifest is None:
            return
        self._refresh_game_engine_menu()
        menu_size = self.game_options_menu.sizeHint()
        menu_pos = self.options_button.mapToGlobal(
            QPoint(self.options_button.width(), 0))
        self.game_options_menu.popup(
            menu_pos - QPoint(menu_size.width(), menu_size.height()))

    def create_desktop_shortcut(self):
        """Создаёт Windows-ярлык для исполняемого файла выбранной игры."""
        if self.current_manifest is None:
            return
        executable = os.path.abspath(os.path.join(
            self.state.game_path, self.current_manifest.executable))
        if not os.path.isfile(executable):
            QMessageBox.warning(self, "Ярлык не создан",
                                "Исполняемый файл игры не найден.")
            return
        try:
            import win32com.client
            shell = win32com.client.Dispatch("WScript.Shell")
            desktop = shell.SpecialFolders("Desktop")
            shortcut_name = "".join(
                "_" if char in '<>:"/|?*\\\\' else char
                for char in self.current_manifest.name
            ).strip().rstrip(".") or "Game"
            shortcut_path = os.path.join(desktop, f"{shortcut_name}.lnk")
            shortcut = shell.CreateShortCut(shortcut_path)
            shortcut.Targetpath = executable
            shortcut.WorkingDirectory = os.path.dirname(executable)
            shortcut.IconLocation = executable
            shortcut.save()
        except Exception as error:
            log.exception("Не удалось создать ярлык игры")
            QMessageBox.critical(self, "Ошибка создания ярлыка", str(error))
            return
        QMessageBox.information(self, "Ярлык создан",
                                "Ярлык игры добавлен на рабочий стол.")

    def check_game_integrity(self):
        """Сверяет SHA-256 локальных файлов с удалёнными файлами релиза."""
        if self.current_manifest is None or self.integrity_worker is not None:
            return
        supplemental_files = {}
        if SINGLE_GAME_MODE:
            if SINGLE_GAME_PCK_URL:
                supplemental_files[SINGLE_GAME_PCK_NAME] = SINGLE_GAME_PCK_URL
            if SINGLE_GAME_EXECUTABLE_URL:
                supplemental_files[self.current_manifest.executable] = SINGLE_GAME_EXECUTABLE_URL
        verification_archive_url = (
            None if SINGLE_GAME_MODE and SINGLE_GAME_INSTALLER_URL
            else self.current_manifest.archive_url
        )
        if not verification_archive_url and not supplemental_files:
            QMessageBox.information(
                self, "Проверка целостности",
                "Не заданы ссылки на архив или отдельные файлы для проверки."
            )
            return
        self.integrity_progress = QProgressDialog(
            "Скачивание архива и проверка файлов игры…", None, 0, 100, self)
        self.integrity_progress.setWindowTitle("Проверка целостности")
        self.integrity_progress.setWindowModality(Qt.WindowModality.WindowModal)
        self.integrity_progress.setMinimumDuration(0)
        self.integrity_progress.setValue(0)
        self.integrity_progress.show()

        self.integrity_worker = IntegrityCheckWorker(
            verification_archive_url, self.state.game_path,
            supplemental_files=supplemental_files, parent=self)
        self.integrity_worker.progress.connect(self.integrity_progress.setValue)
        self.integrity_worker.completed.connect(self._on_integrity_check_done)
        self.integrity_worker.failed.connect(self._on_integrity_check_failed)
        self.integrity_worker.finished.connect(self.integrity_worker.deleteLater)
        self.integrity_worker.start()

    def _start_single_game_update_check(self):
        """Автоматически сравнивает локальные файлы с опубликованными хешами."""
        if not SINGLE_GAME_MODE or self.integrity_worker is not None:
            return
        if not self.current_manifest or not os.path.isfile(os.path.join(
            self.state.game_path, self.current_manifest.executable
        )):
            self._single_game_check_finished = True
            return
        if SINGLE_GAME_PCK_NAME and not os.path.isfile(os.path.join(
            self.state.game_path, SINGLE_GAME_PCK_NAME
        )):
            self._single_game_check_finished = True
            return
        supplemental_files = {}
        if SINGLE_GAME_PCK_URL:
            supplemental_files[SINGLE_GAME_PCK_NAME] = SINGLE_GAME_PCK_URL
        if SINGLE_GAME_EXECUTABLE_URL:
            supplemental_files[SINGLE_GAME_EXECUTABLE] = SINGLE_GAME_EXECUTABLE_URL
        verification_archive_url = (
            None if SINGLE_GAME_INSTALLER_URL
            else self.current_manifest.archive_url if self.current_manifest else None
        )
        if not self.current_manifest or (
            not verification_archive_url and not supplemental_files
        ):
            log.warning("Для режима одной игры не настроены источники проверки хешей")
            self._single_game_check_finished = True
            return
        self.integrity_worker = IntegrityCheckWorker(
            verification_archive_url, self.state.game_path,
            supplemental_files=supplemental_files, parent=self)
        self.integrity_worker.progress.connect(
            lambda value: log.debug("Проверка обновления: %s%%", value)
        )
        self.integrity_worker.completed.connect(
            self._on_single_game_update_check_done
        )
        self.integrity_worker.failed.connect(
            self._on_single_game_update_check_failed
        )
        self.integrity_worker.finished.connect(self.integrity_worker.deleteLater)
        self.integrity_worker.start()

    def _on_single_game_update_check_done(self, files_match, message):
        self.integrity_worker = None
        self._single_game_check_finished = True
        self._single_game_update_available = not files_match
        if not files_match:
            log.info("Обнаружено обновление игры: %s", message)
        else:
            log.info("Файлы игры актуальны (SHA-256 совпадает)")
        self._update_catalog_buttons()

    def _on_single_game_update_check_failed(self, error):
        self.integrity_worker = None
        self._single_game_check_finished = True
        log.warning("Не удалось проверить обновление игры: %s", error)
        self._update_catalog_buttons()

    def _on_integrity_check_done(self, success, message):
        self.integrity_worker = None
        if SINGLE_GAME_MODE:
            self._single_game_update_available = not success
            self._single_game_check_finished = True
            self._update_catalog_buttons()
        if self.integrity_progress is not None:
            self.integrity_progress.close()
            self.integrity_progress.deleteLater()
            self.integrity_progress = None
        if success:
            QMessageBox.information(self, "Проверка завершена", message)
        else:
            QMessageBox.warning(self, "Проблемы с файлами игры", message)

    def _on_integrity_check_failed(self, error):
        self.integrity_worker = None
        if self.integrity_progress is not None:
            self.integrity_progress.close()
            self.integrity_progress.deleteLater()
            self.integrity_progress = None
        QMessageBox.warning(self, "Проверка не выполнена", error)

    def confirm_delete_game(self):
        if self.current_manifest is None:
            return
        answer = QMessageBox.question(
            self, "Удаление игры",
            f"Удалить игру «{self.current_manifest.name}» со всеми файлами?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.delete_game()

    def _download_catalog_game(self):
        if self.archive_worker is not None or not self.current_manifest:
            return
        manifest = self.current_manifest
        self.archive_install_game = manifest
        self.archive_install_path = self.state.game_path
        self.load_game.setEnabled(False)
        self.load_game.setText("Скачивание 0%")
        supplemental_files = {}
        if SINGLE_GAME_MODE:
            if SINGLE_GAME_PCK_URL:
                supplemental_files[SINGLE_GAME_PCK_NAME] = SINGLE_GAME_PCK_URL
            if SINGLE_GAME_EXECUTABLE_URL:
                supplemental_files[manifest.executable] = SINGLE_GAME_EXECUTABLE_URL
        self.archive_worker = ArchiveInstallWorker(
            manifest.archive_url, self.archive_install_path,
            installer_url=manifest.installer_url,
            installation_mode=manifest.installation_mode,
            supplemental_files=supplemental_files,
            parent=self)
        self.archive_worker.progress.connect(
            lambda value: self.load_game.setText(f"Скачивание {value}%")
        )
        self.archive_worker.done.connect(self._on_catalog_install_done)
        self.archive_worker.failed.connect(self._on_catalog_install_failed)
        self.archive_worker.finished.connect(self.archive_worker.deleteLater)
        self.archive_worker.start()

    def _on_catalog_install_done(self):
        if not SINGLE_GAME_MODE:
            try:
                os.makedirs(self.archive_install_path, exist_ok=True)
                with open(os.path.join(self.archive_install_path, ".launcher-version"), "w", encoding="utf-8") as stream:
                    stream.write(self.archive_install_game.version)
            except OSError as error:
                log.error("Не удалось сохранить версию игры: %s", error)
        else:
            self._single_game_update_available = False
            self._single_game_check_finished = True
        self.archive_worker = None
        self.archive_install_game = None
        self.archive_install_path = None
        if SINGLE_GAME_MODE and self.current_manifest is not None:
            image_path = (
                os.path.join(RESOURCE_DIR, SINGLE_GAME_BACKGROUND_IMAGE)
                if SINGLE_GAME_BACKGROUND_IMAGE else ""
            )
            video_path = (
                os.path.join(RESOURCE_DIR, SINGLE_GAME_BACKGROUND_VIDEO)
                if SINGLE_GAME_BACKGROUND_VIDEO else ""
            )
            self._apply_game_media(
                self.current_manifest.id, "", "", "image",
                image_path if os.path.isfile(image_path) else "",
                video_path if os.path.isfile(video_path) else "",
            )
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

        # Кнопка выбора фона видна только у верхнего края окна.
        if hasattr(self, "background_mode_button"):
            local_cursor = self.mapFromGlobal(QCursor.pos())
            inside_window = self.rect().contains(local_cursor)
            near_top = inside_window and local_cursor.y() <= 125
            has_both = bool(
                getattr(self, "_background_image_path", "")
                and getattr(self, "_background_video_path", "")
            )
            menu_open = self.background_mode_menu.isVisible()
            self.background_mode_button.setVisible(
                has_both and (near_top or menu_open)
            )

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

    def _refresh_glass_buttons_background(self):
        """Обновляет размытие стеклянных кнопок после смены фона игры."""
        for button in self.findChildren(GlassButton):
            button.set_background(self._bg_pixmap, self.main_icon.pos())
        if hasattr(self, "news_panel"):
            self.news_panel.set_background(self._bg_pixmap, self.main_icon.pos())

    @staticmethod
    def _apply_button_shadow(button):
        """Добавляет мягкую тень стандартной кнопке."""
        shadow = QGraphicsDropShadowEffect(button)
        shadow.setBlurRadius(16)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 170))
        button.setGraphicsEffect(shadow)

    def _glass_button(self, text, size, pos, icon=None, icon_size=35,
                      font=None, handler=None, radius=30) -> GlassButton:
        """Создаёт стеклянную кнопку на общем размытом фоне."""
        button = GlassButton(
            text, self._bg_pixmap, self.main_icon.pos(), parent=self,
            radius=radius,
            icon=resource("assets", "icons", icon) if icon else None,
            icon_size=icon_size)
        button.resize(*size)
        button.move(*pos)
        button.setFont(font or self.ui_font)
        if handler:
            button.clicked.connect(handler)
        return button

    # --- состояние кнопок ---
    def update_button(self):
        """Обновляет кнопки для выбранной игры из каталога."""
        if self.current_manifest is None:
            for button in self._state_buttons:
                button.hide()
            return
        self._update_catalog_buttons()

    # --- действия ---
    def play_game(self):
        if self.current_manifest is None:
            return
        executable = os.path.join(
            self.state.game_path, self.current_manifest.executable)
        try:
            self.game_service.launch(executable, self._effective_game_engine())
        except OSError as error:
            log.error("Не удалось запустить игру: %s", error)
            return
        if self.state.close_on_play:
            self.close()

    def download_game(self):
        """Устанавливает или обновляет выбранную игру из каталога."""
        self._download_catalog_game()

    def delete_game(self):
        try:
            self.game_service.remove(self.state.game_path)
            log.info("Игра удалена")
            self._update_catalog_buttons()
        except OSError as error:
            log.exception("Не удалось удалить игру: %s", error)
            QMessageBox.critical(self, "Ошибка удаления", str(error))

    def save_settings(self):
        self.settings_repository.save({
            "game_path": self.state.game_path,
            "close_on_play": self.state.close_on_play,
            "last_game_id": self.last_game_id,
            "game_engine_overrides": self.game_engine_overrides,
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
        self.last_game_id = data.get("last_game_id")
        stored_engines = data.get("game_engine_overrides", {})
        if isinstance(stored_engines, dict):
            valid_engines = {"forward", "mobile", "compatibility"}
            self.game_engine_overrides = {
                str(game_id): engine for game_id, engine in stored_engines.items()
                if engine in valid_engines
            }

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
    def _animate_window_opacity(self, target, on_finished=None):
        """Плавно меняет прозрачность всего окна."""
        if self._window_animation is not None:
            self._window_animation.stop()
            self._window_animation.deleteLater()

        animation = QPropertyAnimation(self, b"windowOpacity", self)
        animation.setDuration(260)
        animation.setStartValue(self.windowOpacity())
        animation.setEndValue(target)
        animation.setEasingCurve(
            QEasingCurve.Type.OutCubic if target > self.windowOpacity()
            else QEasingCurve.Type.InCubic
        )
        self._window_animation = animation

        def finish():
            if self._window_animation is animation:
                self._window_animation = None
            animation.deleteLater()
            if on_finished is not None:
                on_finished()

        animation.finished.connect(finish)
        animation.start()

    def minimize_with_animation(self):
        """Сначала скрывает окно, затем сворачивает его в панель задач."""
        if self.isMinimized() or self._minimize_after_fade:
            return
        self._minimize_after_fade = True

        def minimize():
            self._minimize_after_fade = False
            self.showMinimized()

        self._animate_window_opacity(0.0, minimize)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            # При восстановлении окно уже имеет нулевую прозрачность,
            # оставленную анимацией сворачивания.
            if not self.isMinimized() and self.isVisible():
                self._animate_window_opacity(1.0)

    def paintEvent(self, event):
        # боковое меню
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(SIDEBAR_COLOR))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(25, 25, 104, 750), 16, 16)
        painter.end()

    def showEvent(self, event):
        super().showEvent(event)
        blur(int(self.winId()))
        round_window_corners(self)
        if not self._has_shown:
            self._has_shown = True
            self._animate_window_opacity(1.0)

    def closeEvent(self, event):
        if not self._close_after_fade:
            event.ignore()

            def close_after_fade():
                self._close_after_fade = True
                self.close()

            self._animate_window_opacity(0.0, close_after_fade)
            return

        if self.integrity_worker is not None:
            self.integrity_worker.requestInterruption()
            self.integrity_worker.wait(3000)
        if self.archive_worker is not None:
            self.archive_worker.requestInterruption()
            self.archive_worker.wait(3000)
        if self.catalog_worker is not None:
            self.catalog_worker.requestInterruption()
            self.catalog_worker.wait(3000)
        for worker in self.media_preload_workers:
            worker.requestInterruption()
        for worker in list(self.media_preload_workers):
            worker.wait(3000)
        for worker in self.news_workers:
            worker.requestInterruption()
        for worker in list(self.news_workers):
            worker.wait(3000)
        super().closeEvent(event)