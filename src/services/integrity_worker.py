"""Background SHA-256 verification of installed files against remote release files."""
import hashlib
import os
import tempfile
import zipfile
from pathlib import PurePosixPath

from PyQt6.QtCore import QThread, pyqtSignal
from infrastructure.google_drive import download_file


class IntegrityCheckWorker(QThread):
    progress = pyqtSignal(int)
    # True means every checked local file matches its remote SHA-256 hash.
    completed = pyqtSignal(bool, str)
    failed = pyqtSignal(str)

    def __init__(self, archive_url: str | None, install_dir: str,
                 supplemental_files: dict[str, str] | None = None, parent=None):
        super().__init__(parent)
        self.archive_url = archive_url
        self.install_dir = os.path.abspath(install_dir)
        self.supplemental_files = dict(supplemental_files or {})

    @staticmethod
    def _hash_stream(stream):
        digest = hashlib.sha256()
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
        return digest.hexdigest()

    @classmethod
    def _hash_file(cls, path):
        with open(path, "rb") as stream:
            return cls._hash_stream(stream)

    def run(self):
        try:
            if not self.archive_url and not self.supplemental_files:
                raise RuntimeError("Не заданы ссылки на файлы для проверки")

            with tempfile.TemporaryDirectory(prefix="launcher-verify-") as temp_dir:
                mismatches = []
                checks = []

                if self.archive_url:
                    archive_path = os.path.join(temp_dir, "game.zip")
                    download_file(
                        self.archive_url, archive_path,
                        on_progress=lambda value: self.progress.emit(int(value * 45)),
                        should_stop=self.isInterruptionRequested,
                    )
                    if self.isInterruptionRequested():
                        return

                    with zipfile.ZipFile(archive_path) as archive:
                        files = [item for item in archive.infolist() if not item.is_dir()]
                        if not files:
                            raise RuntimeError("В архиве игры не найдено файлов")
                        first_parts = [
                            PurePosixPath(item.filename.replace("\\\\", "/")).parts
                            for item in files
                        ]
                        strip_root = (
                            bool(first_parts)
                            and all(len(parts) > 1 and parts[0] == first_parts[0][0]
                                    for parts in first_parts)
                        )
                        for item in files:
                            archive_member = PurePosixPath(item.filename.replace("\\\\", "/"))
                            parts = archive_member.parts
                            if (not parts or archive_member.is_absolute()
                                    or any(part in ("..", "") for part in parts)
                                    or ":" in parts[0]):
                                raise RuntimeError("Архив содержит небезопасный путь")
                            relative_parts = parts[1:] if strip_root else parts
                            if relative_parts:
                                checks.append((
                                    "/".join(relative_parts),
                                    lambda member=item, source=archive: self._hash_stream(source.open(member)),
                                ))

                for filename, url in self.supplemental_files.items():
                    safe_name = os.path.basename(filename)
                    if not safe_name or safe_name != filename:
                        raise RuntimeError(f"Некорректное имя файла: {filename}")
                    remote_path = os.path.join(temp_dir, f"remote-{len(checks)}")
                    download_file(
                        url, remote_path,
                        on_progress=lambda value: self.progress.emit(45 + int(value * 45)),
                        should_stop=self.isInterruptionRequested,
                    )
                    if self.isInterruptionRequested():
                        return
                    remote_hash = self._hash_file(remote_path)
                    checks.append((safe_name, remote_hash))

                total = len(checks)
                if not total:
                    raise RuntimeError("Не найдено файлов для проверки")

                for index, (relative_name, expected_hash) in enumerate(checks):
                    if self.isInterruptionRequested():
                        return
                    local_path = os.path.join(self.install_dir, *relative_name.split("/"))
                    if not os.path.isfile(local_path):
                        mismatches.append(f"Отсутствует: {relative_name}")
                    else:
                        if callable(expected_hash):
                            actual_remote_hash = expected_hash()
                        else:
                            actual_remote_hash = expected_hash
                        local_hash = self._hash_file(local_path)
                        if local_hash != actual_remote_hash:
                            mismatches.append(f"Хеш отличается: {relative_name}")
                    self.progress.emit(90 + int((index + 1) / total * 10))

                if mismatches:
                    preview = "\\n".join(mismatches[:10])
                    remaining = len(mismatches) - 10
                    if remaining > 0:
                        preview += f"\\n…и ещё {remaining}"
                    self.completed.emit(
                        False,
                        f"Обнаружены изменённые или отсутствующие файлы: {len(mismatches)}\\n\\n{preview}"
                    )
                else:
                    self.completed.emit(True, "SHA-256 всех проверенных файлов совпадает.")
        except Exception as error:
            self.failed.emit(f"Не удалось проверить файлы игры: {error}")
