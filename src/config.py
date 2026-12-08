"""Application constants and resource paths."""
import os, sys
from PyQt6.QtGui import QColor
APP_ID = "lake_of_souls.launcher"

# --- пути и ресурсы ---------------------------------------------------------
if getattr(sys, "frozen", False):
    RES_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    APP_DIR = os.path.dirname(sys.executable)
else:
    RES_DIR = APP_DIR = os.path.dirname(os.path.abspath(__file__))

SETTINGS_PATH = os.path.join(APP_DIR, "settings.json")
# Вставь сюда ссылку на общий JSON-манифест игр из Google Drive.
MASTER_MANIFEST_URL = ""
GAMES_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "TeamLauncher", "games")
MEDIA_CACHE_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "TeamLauncher", "media")
DEFAULT_GAME_PATH = os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "lake_of_souls")


def resource(*parts: str) -> str:
    """Путь к ресурсу рядом со скриптом (или внутри exe)."""
    return os.path.join(RES_DIR, *parts)

# --- игра и ссылки ----------------------------------------------------------
VERSION_URL = "https://drive.google.com/file/d/1DPJs8r586U_GdCSt_m63cvZGm7Mu5mYj/view?usp=sharing"
EXE_URL = ("https://drive.google.com/file/d/"
           "1W7IyXL5zGzpnW-k6KM54nUHUV1uYwc5I/view?usp=drive_link")
PCK_URL = ("https://drive.google.com/file/d/"
           "1SvRGcOW3BH9yUePVzjLtRShAXuW1XF7g/view?usp=drive_link")
VK_LINK = "https://vk.ru/club239057834"
TG_LINK = "https://t.me/obrazec9"

EXE_FILE_NAME = "lake_of_souls.exe"
PCK_FILE_NAME = "lake_of_souls.pck"

# --- геометрия окна ---------------------------------------------------------
WINDOW_W, WINDOW_H = 1525 - 50, 800
CONTENT_X, CONTENT_W, CONTENT_H = 200, 1250, 750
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
