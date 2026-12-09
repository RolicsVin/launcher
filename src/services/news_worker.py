"""Loads a game's news feed with persistent stale-while-revalidate caching."""
import hashlib
import json
import logging
import os
import time

import requests
from PyQt6.QtCore import QThread, pyqtSignal

from infrastructure.google_drive import drive_direct_url

log = logging.getLogger("launcher")

# Не чаще одного сетевого обновления на одну ленту за этот интервал.
NEWS_CACHE_TTL = 10 * 60


class NewsWorker(QThread):
    loaded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, news_url: str, media_cache, parent=None):
        super().__init__(parent)
        self.news_url = news_url
        self.media_cache = media_cache
        self.cache_path = self._make_cache_path(news_url, media_cache.cache_dir)

    @staticmethod
    def _make_cache_path(news_url, cache_dir):
        key = hashlib.sha256(news_url.encode("utf-8")).hexdigest()
        directory = os.path.join(cache_dir, "news")
        os.makedirs(directory, exist_ok=True)
        return os.path.join(directory, key + ".json")

    def _read_cache(self):
        try:
            with open(self.cache_path, encoding="utf-8") as stream:
                payload = json.load(stream)
            news = payload.get("news")
            checked_at = float(payload.get("checked_at", 0))
            if not isinstance(news, list):
                return None, 0
            valid_news = [
                item for item in news
                if isinstance(item, dict)
                and isinstance(item.get("title"), str)
                and isinstance(item.get("url"), str)
            ]
            return valid_news, checked_at
        except (OSError, ValueError, TypeError, AttributeError):
            return None, 0

    def _write_cache(self, news, checked_at=None):
        temporary = self.cache_path + ".tmp"
        payload = {
            "checked_at": checked_at if checked_at is not None else time.time(),
            "news": news,
        }
        try:
            with open(temporary, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
            os.replace(temporary, self.cache_path)
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)

    def run(self):
        if not self.news_url:
            self.loaded.emit([])
            return

        cached_news, checked_at = self._read_cache()
        has_cache = cached_news is not None
        if has_cache:
            # Сразу показываем ранее загруженную ленту, не ожидая сеть.
            self.loaded.emit(cached_news)
            if time.time() - checked_at < NEWS_CACHE_TTL:
                return
            if self.isInterruptionRequested():
                return
            # Фиксируем попытку до запроса: быстрое переключение игр не
            # запускает параллельное повторное обновление одной и той же ленты.
            try:
                self._write_cache(cached_news)
            except OSError as error:
                log.warning("Не удалось обновить время проверки кеша новостей: %s", error)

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

            if self.isInterruptionRequested():
                return
            self._write_cache(news)
            # Если кеш был показан ранее, повторный сигнал обновит панель
            # только при фактическом завершении свежей загрузки.
            self.loaded.emit(news)
        except Exception as error:
            if self.isInterruptionRequested():
                return
            log.warning("Не удалось обновить новости (%s): %s", self.news_url, error)
            # При наличии кеша оставляем уже показанные новости на экране.
            if not has_cache:
                self.failed.emit(str(error))
