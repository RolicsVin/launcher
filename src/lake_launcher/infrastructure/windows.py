"""Windows integration and Qt image helpers."""
import ctypes, os, sys, logging, re

import requests
from ctypes import wintypes
from PyQt6.QtCore import QPoint, QRect, QRectF, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QFont, QFontDatabase, QImage, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import QWidget
import win32api

from lake_launcher.config import (
    DWMWA_WINDOW_CORNER_PREFERENCE,
    DWMWCP_ROUND,
    VERSION_URL,
)

log = logging.getLogger(__name__)
def get_file_version(path: str) -> str:
    info = win32api.GetFileVersionInfo(path, "\\")
    ms, ls = info["FileVersionMS"], info["FileVersionLS"]
    return f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"


def load_font(path: str, size: int) -> QFont:
    """Загружает шрифт из файла; при неудаче возвращает Arial."""
    font_id = QFontDatabase.addApplicationFont(path)
    families = (QFontDatabase.applicationFontFamilies(font_id)
                if font_id != -1 else [])
    return QFont(families[0] if families else "Arial", size)


def round_window_corners(widget: QWidget, preference: int = DWMWCP_ROUND):
    """Просит DWM скруглить углы окна. Возвращает True при успехе."""
    if sys.platform != "win32":
        return False
    pref = ctypes.c_int(preference)
    result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
        wintypes.HWND(int(widget.winId())),
        DWMWA_WINDOW_CORNER_PREFERENCE,
        ctypes.byref(pref),
        ctypes.sizeof(pref),
    )
    return result == 0      # S_OK


def rounded_pixmap(source: QPixmap, radius: float) -> QPixmap:
    """Скругляет углы pixmap."""
    result = QPixmap(source.size())
    result.fill(Qt.GlobalColor.transparent)

    painter = QPainter(result)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing
                           | QPainter.RenderHint.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(QRectF(source.rect()), radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, source)
    painter.end()
    return result


def open_link(url: str):
    """Открывает ссылку в браузере по умолчанию."""
    if not QDesktopServices.openUrl(QUrl(url)):
        log.warning("Не удалось открыть ссылку: %s", url)


def drive_direct_url(share_url: str) -> str:
    """Превращает ссылку .../file/d/<ID>/view в прямую ссылку на скачивание."""
    match = (re.search(r"/d/([\w-]+)", share_url)
             or re.search(r"[?&]id=([\w-]+)", share_url))
    if not match:
        raise ValueError(f"Не удалось найти ID файла в ссылке: {share_url}")
    return ("https://drive.usercontent.google.com/download"
            f"?id={match.group(1)}&export=download&confirm=t")


def _check_not_html(response: requests.Response):
    if "text/html" in response.headers.get("Content-Type", ""):
        raise RuntimeError("Google Drive вернул HTML: проверьте, что у файла "
                           "открыт доступ «Все, у кого есть ссылка»")


def fetch_remote_version() -> str:
    """Загружает версию игры с Google Drive."""
    response = requests.get(drive_direct_url(VERSION_URL), timeout=15)
    response.raise_for_status()
    _check_not_html(response)
    return response.text.strip()


def download_file(share_url: str, dest: str, on_progress=None,
                  should_stop=None):
    """Скачивает файл с Google Drive. Временный .part всегда удаляется."""
    tmp = dest + ".part"
    try:
        with requests.get(drive_direct_url(share_url), stream=True,
                          timeout=30) as response:
            response.raise_for_status()
            _check_not_html(response)

            total = int(response.headers.get("Content-Length", 0))
            done = 0
            with open(tmp, "wb") as f:
                for chunk in response.iter_content(chunk_size=65536):
                    if should_stop and should_stop():
                        return
                    f.write(chunk)
                    done += len(chunk)
                    if on_progress and total:
                        on_progress(done / total)

        if total and done != total:
            raise RuntimeError("Файл скачан не полностью")
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
