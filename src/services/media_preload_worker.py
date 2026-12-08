"""Preloads every game's icon and background before the launcher is shown."""
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from PyQt6.QtCore import QThread, pyqtSignal

log = logging.getLogger("launcher")


class MediaPreloadWorker(QThread):
    loaded = pyqtSignal(object)

    def __init__(self, games, media_cache, parent=None):
        super().__init__(parent)
        self.games = games
        self.media_cache = media_cache

    def run(self):
        results = {
            manifest.id: {"icon": None, "background": None, "background_image": None, "background_video": None}
            for _entry, manifest in self.games
        }
        tasks = []
        for _entry, manifest in self.games:
            if manifest.icon_url:
                tasks.append((manifest.id, "icon", manifest.icon_url, None, manifest.name))
            image_url = manifest.background_image_url
            video_url = manifest.background_video_url
            if image_url:
                tasks.append((
                    manifest.id, "background_image", image_url, "image", manifest.name
                ))
            if video_url:
                tasks.append((
                    manifest.id, "background_video", video_url, "video", manifest.name
                ))
            if not image_url and not video_url and manifest.background_url:
                tasks.append((
                    manifest.id, "background", manifest.background_url,
                    manifest.background_type, manifest.name
                ))

        if tasks:
            worker_count = min(12, len(tasks))
            with ThreadPoolExecutor(max_workers=worker_count) as executor:
                futures = {
                    executor.submit(self.media_cache.get, url, expected_type):
                        (game_id, kind, game_name)
                    for game_id, kind, url, expected_type, game_name in tasks
                }
                for future in as_completed(futures):
                    if self.isInterruptionRequested():
                        return
                    game_id, kind, game_name = futures[future]
                    try:
                        results[game_id][kind] = future.result()
                    except Exception as error:
                        log.warning(
                            "Не удалось предварительно загрузить %s игры %s: %s",
                            "иконку" if kind == "icon" else "фон",
                            game_name,
                            error,
                        )

        if not self.isInterruptionRequested():
            self.loaded.emit(results)
