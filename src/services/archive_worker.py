"""Background download and transactional installation worker for ZIP and Inno Setup packages."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

from PyQt6.QtCore import QThread, pyqtSignal
from infrastructure.google_drive import download_file


class ArchiveInstallWorker(QThread):
    progress = pyqtSignal(int)
    done = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, archive_url: str | None, install_dir: str,
                 installer_url: str | None = None,
                 installation_mode: str = "silent",
                 supplemental_files: dict[str, str] | None = None, parent=None):
        super().__init__(parent)
        self.archive_url = archive_url
        self.installer_url = installer_url
        self.installation_mode = installation_mode
        self.supplemental_files = dict(supplemental_files or {})
        self.install_dir = os.path.abspath(install_dir)
        self._process = None

    @staticmethod
    def _find_innoextract():
        candidates = ["innoextract.exe", "innoextract"]
        app_dirs = [os.path.dirname(sys.executable)]
        if getattr(sys, "_MEIPASS", None):
            app_dirs.append(sys._MEIPASS)
        for directory in app_dirs:
            for name in candidates:
                path = os.path.join(directory, name)
                if os.path.isfile(path):
                    return path
        for name in candidates:
            path = shutil.which(name)
            if path:
                return path
        raise RuntimeError(
            "Для режима extract нужен innoextract.exe. "
            "Поместите его рядом с лаунчером или добавьте в PATH."
        )

    def _run_process(self, command, progress_start=65, progress_end=99):
        # A file-backed log prevents a full stderr pipe from blocking the child process.
        with tempfile.TemporaryFile(mode="w+t", encoding="utf-8", errors="replace") as error_log:
            self._process = subprocess.Popen(
                command, stdout=subprocess.DEVNULL, stderr=error_log
            )
            progress = progress_start
            while self._process.poll() is None:
                if self.isInterruptionRequested():
                    self._process.terminate()
                    try:
                        self._process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        self._process.kill()
                    raise InterruptedError("Установка отменена")
                progress = min(progress_end, progress + 1)
                self.progress.emit(progress)
                time.sleep(0.35)
            code = self._process.returncode
            self._process = None
            error_log.seek(0)
            stderr = error_log.read()
        if code:
            detail = stderr.strip()[-1500:]
            raise RuntimeError(detail or f"Внешняя программа завершилась с кодом {code}")

    @staticmethod
    def _commit_payload(payload, install_dir):
        backup = install_dir + ".old"
        if os.path.exists(backup):
            shutil.rmtree(backup)
        if os.path.exists(install_dir):
            os.replace(install_dir, backup)
        try:
            os.replace(payload, install_dir)
        except Exception:
            if os.path.exists(backup) and not os.path.exists(install_dir):
                os.replace(backup, install_dir)
            raise
        if os.path.exists(backup):
            shutil.rmtree(backup)

    def _install_silent(self, installer_path):
        """Install into the final path so Inno Setup records the correct install location."""
        backup = self.install_dir + ".old"
        if os.path.exists(backup):
            shutil.rmtree(backup)
        if os.path.exists(self.install_dir):
            os.replace(self.install_dir, backup)
        try:
            self._run_process([
                installer_path, "/VERYSILENT", "/SUPPRESSMSGBOXES",
                "/NORESTART", "/SP-", f"/DIR={self.install_dir}"
            ])
            if not os.path.isdir(self.install_dir) or not os.listdir(self.install_dir):
                raise RuntimeError("Установщик не создал файлы игры")
        except Exception:
            if os.path.isdir(self.install_dir):
                shutil.rmtree(self.install_dir, ignore_errors=True)
            if os.path.exists(backup):
                os.replace(backup, self.install_dir)
            raise
        if os.path.exists(backup):
            shutil.rmtree(backup)

    def _install_zip(self, archive_path, extract_dir):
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
                self.progress.emit(65 + int((index + 1) / len(members) * 34))

    def run(self):
        staging = None
        installed_directly = False
        try:
            parent = os.path.dirname(self.install_dir)
            os.makedirs(parent, exist_ok=True)
            staging = tempfile.mkdtemp(prefix=".launcher-install-", dir=parent)
            extract_dir = os.path.join(staging, "payload")
            os.makedirs(extract_dir)
            if self.installer_url:
                installer_path = os.path.join(staging, "setup.exe")
                download_file(
                    self.installer_url, installer_path,
                    on_progress=lambda value: self.progress.emit(int(value * 65)),
                    should_stop=self.isInterruptionRequested,
                )
                if self.isInterruptionRequested():
                    return
                if self.installation_mode == "extract":
                    extractor = self._find_innoextract()
                    self._run_process([
                        extractor, "--quiet", "--output-dir", extract_dir, installer_path
                    ])
                elif self.installation_mode == "silent":
                    self._install_silent(installer_path)
                    installed_directly = True
                else:
                    raise RuntimeError(
                        f"Неподдерживаемый режим установки: {self.installation_mode}"
                    )
            elif self.archive_url:
                archive_path = os.path.join(staging, "game.zip")
                download_file(
                    self.archive_url, archive_path,
                    on_progress=lambda value: self.progress.emit(int(value * 65)),
                    should_stop=self.isInterruptionRequested,
                )
                if self.isInterruptionRequested():
                    return
                self._install_zip(archive_path, extract_dir)
            else:
                raise RuntimeError(
                    "В манифесте отсутствуют ссылки на установщик и ZIP-архив"
                )
            if self.isInterruptionRequested():
                return

            # Дополнительные файлы (например, отдельные EXE/PCK) скачиваются
            # во временную папку и копируются в игру только после установки пакета.
            staged_files = []
            for filename, url in self.supplemental_files.items():
                safe_name = os.path.basename(filename)
                if not safe_name or safe_name != filename:
                    raise RuntimeError(f"Некорректное имя дополнительного файла: {filename}")
                staged_path = os.path.join(staging, safe_name)
                download_file(
                    url, staged_path,
                    on_progress=lambda value: self.progress.emit(65 + int(value * 30)),
                    should_stop=self.isInterruptionRequested,
                )
                staged_files.append((staged_path, safe_name))
                if self.isInterruptionRequested():
                    return

            if not installed_directly:
                children = os.listdir(extract_dir)
                if not children:
                    raise RuntimeError("Установщик не создал файлы игры")
                payload = extract_dir
                if len(children) == 1 and os.path.isdir(os.path.join(extract_dir, children[0])):
                    payload = os.path.join(extract_dir, children[0])
                self._commit_payload(payload, self.install_dir)
            for staged_path, filename in staged_files:
                shutil.copy2(staged_path, os.path.join(self.install_dir, filename))
            self.progress.emit(100)
            self.done.emit()
        except InterruptedError:
            pass
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            if self._process is not None and self._process.poll() is None:
                self._process.terminate()
            if staging and os.path.exists(staging):
                shutil.rmtree(staging, ignore_errors=True)
