"""Loads a game's news feed and caches its optional preview images."""
import logging

import requests
from PyQt6.QtCore import QThread, pyqtSignal

from infrastructure.google_drive import drive_direct_url

log = logging.getLogger("launcher")


class NewsWorker(QThread):
    loaded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, news_url: str, media_cache, parent=None):
        super().__init__(parent)
        self.news_url = news_url
        self.media_cache = media_cache

    def run(self):
        if not self.news_url:
            self.loaded.emit([])
            return

        try:
            with requests.get(
                drive_direct_url(self.news_url), timeout=25
            ) as response:
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "").lower()
                if "text/html" in content_type:
                    raise RuntimeError(
                        "Ссылка на новости вернула HTML вместо JSON. "
                        "Проверьте ссылку и доступ к файлу."
                    )
                try:
                    payload = response.json()
                except ValueError as error:
                    raise ValueError("Файл новостей не является корректным JSON") from error

            if not isinstance(payload, dict):
                raise ValueError("Корень файла новостей должен быть JSON-объектом")

            news = []
            for title, raw_item in payload.items():
                if self.isInterruptionRequested():
                    return
                if not isinstance(title, str) or not isinstance(raw_item, dict):
                    log.warning("Пропущена некорректная запись новостей: %r", title)
                    continue

                url = raw_item.get("url") or raw_item.get("link") or raw_item.get("news_url")
                image_url = (
                    raw_item.get("image") or raw_item.get("image_url")
                    or raw_item.get("picture")
                )
                if not isinstance(url, str) or not url.startswith(("http://", "https://")):
                    log.warning("У новости «%s» отсутствует корректная ссылка", title)
                    continue

                image_path = None
                if isinstance(image_url, str) and image_url.startswith(("http://", "https://")):
                    try:
                        image_path = self.media_cache.get(image_url, "image")
                    except Exception as error:
                        log.warning("Не удалось загрузить изображение новости «%s»: %s", title, error)

                news.append({
                    "title": title,
                    "url": url,
                    "image_path": image_path,
                })

            if not self.isInterruptionRequested():
                self.loaded.emit(news)
        except Exception as error:
            if not self.isInterruptionRequested():
                log.warning("Не удалось загрузить новости (%s): %s", self.news_url, error)
                self.failed.emit(str(error))
