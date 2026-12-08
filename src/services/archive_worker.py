"""Background ZIP download and safe extraction worker."""
import os
import shutil
import tempfile
import zipfile

from PyQt6.QtCore import QThread, pyqtSignal
from infrastructure.google_drive import download_file


class ArchiveInstallWorker(QThread):
    progress = pyqtSignal(int)
    done = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, archive_url: str, install_dir: str, parent=None):
        super().__init__(parent)
        self.archive_url = archive_url
        self.install_dir = os.path.abspath(install_dir)

    def run(self):
        staging = None
        try:
            parent = os.path.dirname(self.install_dir)
            os.makedirs(parent, exist_ok=True)
            staging = tempfile.mkdtemp(prefix=".launcher-install-", dir=parent)
            archive_path = os.path.join(staging, "game.zip")
            download_file(
                self.archive_url, archive_path,
                on_progress=lambda value: self.progress.emit(int(value * 65)),
                should_stop=self.isInterruptionRequested,
            )
            if self.isInterruptionRequested():
                return
            extract_dir = os.path.join(staging, "extracted")
            os.makedirs(extract_dir)
            with zipfile.ZipFile(archive_path) as archive:
                members = archive.infolist()
                if not members:
                    raise RuntimeError("ZIP-архив пуст")
                root = os.path.realpath(extract_dir)
                for index, member in enumerate(members):
                    target = os.path.realpath(os.path.join(extract_dir, member.filename))
                    if os.path.commonpath((root, target)) != root:
                        raise RuntimeError("Архив содержит небезопасный путь")
                    archive.extract(member, extract_dir)
                    self.progress.emit(65 + int((index + 1) / len(members) * 35))
            if self.isInterruptionRequested():
                return
            payload = extract_dir
            children = os.listdir(extract_dir)
            if len(children) == 1 and os.path.isdir(os.path.join(extract_dir, children[0])):
                payload = os.path.join(extract_dir, children[0])
            backup = self.install_dir + ".old"
            if os.path.exists(backup):
                shutil.rmtree(backup)
            if os.path.exists(self.install_dir):
                os.replace(self.install_dir, backup)
            try:
                os.replace(payload, self.install_dir)
            except Exception:
                if os.path.exists(backup) and not os.path.exists(self.install_dir):
                    os.replace(backup, self.install_dir)
                raise
            if os.path.exists(backup):
                shutil.rmtree(backup)
            self.done.emit()
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            if staging and os.path.exists(staging):
                shutil.rmtree(staging, ignore_errors=True)
