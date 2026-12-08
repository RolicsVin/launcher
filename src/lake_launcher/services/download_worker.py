"""Background Qt worker for game downloads."""
import os
from PyQt6.QtCore import QThread, pyqtSignal
from lake_launcher.infrastructure.google_drive import download_file
class DownloadWorker(QThread):
    progress = pyqtSignal(int)   # общий прогресс 0..100
    done = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, game_path: str, files, parent=None):
        super().__init__(parent)
        self._game_path = game_path
        self._files = files      # [(url, имя_файла), ...]

    def run(self):
        try:
            os.makedirs(self._game_path, exist_ok=True)
            count = len(self._files)
            for i, (url, name) in enumerate(self._files):
                download_file(
                    url, os.path.join(self._game_path, name),
                    on_progress=lambda p, i=i: self.progress.emit(
                        int((i + p) / count * 100)),
                    should_stop=self.isInterruptionRequested,
                )
                if self.isInterruptionRequested():
                    return
            self.done.emit()
        except Exception as e:
            self.failed.emit(str(e))
