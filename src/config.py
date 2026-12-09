"""Application constants, user-data locations and bundled resource paths."""
import os
import sys
from pathlib import Path

from PyQt6.QtGui import QColor

APP_ID = "lake_of_souls.launcher"

# --- режим одной игры -------------------------------------------------------
# False: обычный каталог с мастер-манифестом и манифестами игр.
# True: одна игра, все ссылки и метаданные задаются ниже; манифесты не используются.
SINGLE_GAME_MODE = True
SINGLE_GAME_ID = "obrazec9"
SINGLE_GAME_NAME = "Образец №9"
SINGLE_GAME_VERSION = "1.0.0"
SINGLE_GAME_ARCHIVE_URL = "https://drive.google.com/file/d/1-pVD2uMTrvbMkEGTw8y250Z4QdWva8QH/view?usp=drive_link"       # ZIP-архив игры (при отсутствии Inno Setup).
SINGLE_GAME_INSTALLER_URL = ""      # Inno Setup; имеет приоритет над ZIP.
SINGLE_GAME_INSTALLATION_MODE = "silent"  # silent или extract.
SINGLE_GAME_EXECUTABLE = "Obrazec_9_beta4.exe"
SINGLE_GAME_EXECUTABLE_URL = ""    # Необязательная отдельная ссылка на EXE.
SINGLE_GAME_PCK_NAME = "Obrazec_9_beta4.pck"
SINGLE_GAME_PCK_URL = ""           # Необязательная отдельная ссылка на PCK.
SINGLE_GAME_BACKGROUND_IMAGE = "assets/images/background.png"  # Относительно ресурсов лаунчера; пусто — отключить.
SINGLE_GAME_BACKGROUND_VIDEO = ""   # Относительно ресурсов лаунчера; пусто — отключить.
SINGLE_GAME_NEWS_URL = "https://drive.google.com/file/d/1LslMRO4HsN3cPQYvMVRRqt9UzgJj-Cq6/view?usp=drive_link"           # JSON-лента новостей.

# Ресурсы входят в сборку PyInstaller или лежат в корне репозитория.
if getattr(sys, "frozen", False):
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    RESOURCE_DIR = Path(__file__).resolve().parents[1]

# Пользовательские данные не должны попадать во временную папку _MEIPASS
# или в каталог установки приложения.
LOCAL_DATA_ROOT = Path(
    os.environ.get("LOCALAPPDATA")
    or os.environ.get("APPDATA")
    or Path.home()
)
USER_DATA_DIR = LOCAL_DATA_ROOT / "TeamLauncher"
SETTINGS_PATH = str(USER_DATA_DIR / "settings.json")
GAMES_DIR = str(USER_DATA_DIR / "games")
MEDIA_CACHE_DIR = str(USER_DATA_DIR / "media")
CATALOG_CACHE_PATH = str(USER_DATA_DIR / "catalog.json")

# Источники общего каталога. GitHub имеет приоритет; Google Drive — резервный источник.
MASTER_MANIFEST_GITHUB_URL = "https://github.com/The-Iris-Studio/products/blob/main/manifest.json"
MASTER_MANIFEST_GOOGLE_URL = "https://drive.google.com/file/d/19GdjIRYv0pmPzWMF26nqgsgplxF79k3T/view?usp=drive_link"
# Совместимость со старым именем константы.
MASTER_MANIFEST_URL = {
    "github": MASTER_MANIFEST_GITHUB_URL,
    "google_drive": MASTER_MANIFEST_GOOGLE_URL,
}


def resource(*parts: str) -> str:
    """Возвращает абсолютный путь к ресурсу в исходниках или сборке."""
    path = RESOURCE_DIR.joinpath(*parts)
    return str(path)


# --- ссылки на социальные сети ---------------------------------------------
VK_LINK = "https://vk.ru/club239057834"
TG_LINK = "https://t.me/obrazec9"
GITHUB_LINK = "https://github.com/The-Iris-Studio"
YOUTUBE_LINK = "https://www.youtube.com/channel/UCtMb7w2rUow1-xwcRS09HlA"


# --- геометрия окна ---------------------------------------------------------
WINDOW_W, WINDOW_H = 1525 - 50, 800
CONTENT_X, CONTENT_W, CONTENT_H = 144, 1306, 750
ACTION_SIZE = (200, 80)
ACTION_POS = (1225, 670)

# --- параллакс лого ---------------------------------------------------------
LOGO_PARALLAX = 12
LOGO_SMOOTHING = 0.1

# --- DWM (Windows 11) -------------------------------------------------------
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2

GLASS_TINT = QColor(100, 80, 80)
GLASS_BORDER = QColor(100, 100, 100, 100)

# Цвет левой панели лаунчера: #RRGGBB или #AARRGGBB (с альфа-каналом).
SIDEBAR_COLOR = "#000000"

FLAT_BUTTON_STYLE = """
    QPushButton {
        background-color: rgba(60, 60, 60, 40);
        border: 1px solid rgba(60, 60, 60, 90);
        border-radius: 14px;
        color: white;
        padding: 8px 20px;
    }
    QPushButton:hover   { background-color: rgba(100, 100, 100, 70); }
    QPushButton:pressed { background-color: rgba(100, 100, 100, 25); }
"""

# --- искры ------------------------------------------------------------------
SPARK_RATE = 3
SPARK_ANGLE = (28, 55)
SPARK_SPEED = (160 // 4, 380 // 4)
SPARK_LIFE = (7, 13)
SPARK_SIZE = (1.5, 3.5)
