"""Loads game manifests, showing the last successful catalog before refreshing it."""
import json
import logging
import os
from dataclasses import asdict

from PyQt6.QtCore import QThread, pyqtSignal

from core.catalog import GameEntry, GameManifest
from infrastructure.manifests import ManifestRepository

log = logging.getLogger("launcher")


class CatalogWorker(QThread):
    cached_loaded = pyqtSignal(object)
    loaded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, master_url: str | dict[str, str], cache_path: str, parent=None):
        super().__init__(parent)
        self.master_url = master_url
        self.cache_path = cache_path

    def _load_cache(self):
        try:
            with open(self.cache_path, encoding="utf-8") as stream:
                payload = json.load(stream)
            if not isinstance(payload, dict):
                return []
            games = []
            for item in payload.get("games", []):
                entry = GameEntry.from_dict(item["entry"])
                manifest = GameManifest.from_dict(
                    item["manifest"], fallback_id=entry.id
                )
                games.append((entry, manifest))
            return games
        except (OSError, ValueError, TypeError, KeyError) as error:
            log.info("Локальный кеш каталога недоступен: %s", error)
            return []

    def _save_cache(self, games):
        directory = os.path.dirname(self.cache_path)
        os.makedirs(directory, exist_ok=True)
        temporary = self.cache_path + ".tmp"
        payload = {
            "games": [
                {"entry": asdict(entry), "manifest": asdict(manifest)}
                for entry, manifest in games
            ]
        }
        try:
            with open(temporary, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
            os.replace(temporary, self.cache_path)
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)

    def run(self):
        cached_games = self._load_cache()
        if cached_games:
            self.cached_loaded.emit(cached_games)

        if not self.master_url or (isinstance(self.master_url, dict) and not any(self.master_url.values())):
            if not cached_games:
                self.failed.emit("Не заданы URL общего манифеста и локальный кеш пуст")
            return

        try:
            repository = ManifestRepository()
            entries = repository.load_catalog(self.master_url)
            games = []
            errors = []
            for entry in entries:
                if self.isInterruptionRequested():
                    return
                try:
                    games.append((entry, repository.load_game(entry)))
                except Exception as exc:
                    errors.append(f"{entry.name}: {exc}")
            if not games:
                raise RuntimeError(
                    "; ".join(errors) or "В общем манифесте нет доступных игр"
                )
            if self.isInterruptionRequested():
                return
            try:
                self._save_cache(games)
            except OSError as cache_error:
                log.warning("Не удалось сохранить кеш каталога: %s", cache_error)
            self.loaded.emit(games)
        except Exception as exc:
            self.failed.emit(str(exc))
