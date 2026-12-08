"""Background verification of installed game files against its release archive."""
import os
import tempfile
import zipfile
from pathlib import PurePosixPath

from PyQt6.QtCore import QThread, pyqtSignal
from infrastructure.google_drive import download_file


class IntegrityCheckWorker(QThread):
    progress = pyqtSignal(int)
    completed = pyqtSignal(bool, str)

    def __init__(self, archive_url: str, install_dir: str, parent=None):
        super().__init__(parent)
        self.archive_url = archive_url
        self.install_dir = os.path.abspath(install_dir)

    def run(self):
        try:
            with tempfile.TemporaryDirectory(prefix="launcher-verify-") as temp_dir:
                archive_path = os.path.join(temp_dir, "game.zip")
                download_file(
                    self.archive_url,
                    archive_path,
                    on_progress=lambda value: self.progress.emit(int(value * 65)),
                    should_stop=self.isInterruptionRequested,
                )
                if self.isInterruptionRequested():
                    return

                with zipfile.ZipFile(archive_path) as archive:
                    files = [item for item in archive.infolist() if not item.is_dir()]
                    if not files:
                        raise RuntimeError("В архиве игры не найдено файлов")

                    # Архивы с единственной корневой папкой устанавливаются без неё.
                    first_parts = [PurePosixPath(item.filename.replace("\\", "/")).parts
                                   for item in files]
                    strip_root = (
                        bool(first_parts)
                        and all(len(parts) > 1 and parts[0] == first_parts[0][0]
                                for parts in first_parts)
                    )

                    mismatches = []
                    for index, item in enumerate(files):
                        if self.isInterruptionRequested():
                            return
                        archive_path = PurePosixPath(item.filename.replace("\\", "/"))
                        parts = archive_path.parts
                        if (not parts or archive_path.is_absolute()
                                or any(part in ("..", "") for part in parts)
                                or ":" in parts[0]):
                            raise RuntimeError("Архив содержит небезопасный путь")
                        relative_parts = parts[1:] if strip_root else parts
                        if not relative_parts:
                            continue
                        local_path = os.path.join(self.install_dir, *relative_parts)
                        if not os.path.isfile(local_path):
                            mismatches.append(f"Отсутствует: {'/'.join(relative_parts)}")
                        elif os.path.getsize(local_path) != item.file_size:
                            mismatches.append(f"Размер отличается: {'/'.join(relative_parts)}")
                        else:
                            with archive.open(item) as source, open(local_path, "rb") as target:
                                while True:
                                    expected = source.read(1024 * 1024)
                                    if not expected:
                                        break
                                    if target.read(len(expected)) != expected:
                                        mismatches.append(f"Содержимое отличается: {'/'.join(relative_parts)}")
                                        break
                        self.progress.emit(65 + int((index + 1) / len(files) * 35))

                    if mismatches:
                        preview = "\n".join(mismatches[:10])
                        remaining = len(mismatches) - 10
                        if remaining > 0:
                            preview += f"\n…и ещё {remaining}"
                        self.completed.emit(
                            False,
                            f"Обнаружено проблем: {len(mismatches)}\n\n{preview}\n\n"
                            "Переустановите игру, чтобы восстановить файлы."
                        )
                    else:
                        self.completed.emit(
                            True,
                            "Все файлы игры совпадают с файлами в актуальном архиве."
                        )
        except Exception as error:
            self.completed.emit(False, f"Не удалось проверить файлы игры:\n{error}")
