"""Loads all game manifests without blocking the Qt UI."""
from PyQt6.QtCore import QThread, pyqtSignal
from infrastructure.manifests import ManifestRepository


class CatalogWorker(QThread):
    loaded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, master_url: str, parent=None):
        super().__init__(parent)
        self.master_url = master_url

    def run(self):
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
                raise RuntimeError("; ".join(errors) or "В общем манифесте нет доступных игр")
            self.loaded.emit(games)
        except Exception as exc:
            self.failed.emit(str(exc))
