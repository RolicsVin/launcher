"""Application constants and resource paths."""
import os, sys
from PyQt6.QtGui import QColor
APP_ID = "lake_of_souls.launcher"

# --- пути и ресурсы ---------------------------------------------------------
if getattr(sys, "frozen", False):
    RES_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
    RES_DIR = os.path.dirname(APP_DIR)

SETTINGS_PATH = os.path.join(APP_DIR, "settings.json")
# Вставь сюда ссылку на общий JSON-манифест игр из Google Drive.
MASTER_MANIFEST_URL = "https://drive.google.com/file/d/19GdjIRYv0pmPzWMF26nqgsgplxF79k3T/view?usp=drive_link"
GAMES_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "TeamLauncher", "games")
MEDIA_CACHE_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "TeamLauncher", "media")
CATALOG_CACHE_PATH = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "TeamLauncher", "catalog.json")


def resource(*parts: str) -> str:
    """Путь к ресурсу рядом со скриптом (или внутри exe)."""
    return os.path.join(RES_DIR, *parts)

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
LOGO_PARALLAX = 12       # максимальное смещение лого, px
LOGO_SMOOTHING = 0.1    # плавность: меньше = плавнее/медленнее

# --- DWM (Windows 11) -------------------------------------------------------
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2        # обычное скругление (~8 px)

GLASS_TINT = QColor(100, 80, 80)
GLASS_BORDER = QColor(100, 100, 100, 100)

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
SPARK_RATE = 3            # искр в секунду
SPARK_ANGLE = (28, 55)     # угол полёта над горизонталью, градусы
SPARK_SPEED = (160 // 4, 380 // 4)   # скорость, px/с
SPARK_LIFE = (7, 13)    # время жизни, с
SPARK_SIZE = (1.5, 3.5)    # радиус ядра, px
