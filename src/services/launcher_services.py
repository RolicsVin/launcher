"""Application services: installation inspection, game actions and settings persistence."""
import json
import os
import shutil
import subprocess

from infrastructure.windows import get_file_version
from core.enums import InstallationStatus
from core.models import InstallationInfo

class InstallationService:
    def inspect(self, game_path: str, exe_name: str, pck_name: str) -> InstallationInfo:
        exe = os.path.join(game_path, exe_name)
        pck = os.path.join(game_path, pck_name)
        if not os.path.exists(exe) and not os.path.exists(pck):
            return InstallationInfo(InstallationStatus.NOT_INSTALLED)
        if not all(os.path.isfile(path) and os.path.getsize(path) > 0 for path in (exe, pck)):
            return InstallationInfo(InstallationStatus.INCOMPLETE)
        try:
            return InstallationInfo(InstallationStatus.READY, get_file_version(exe))
        except Exception:
            return InstallationInfo(InstallationStatus.CORRUPTED)

class GameService:
    def launch(self, executable: str, engine: str | None = None) -> None:
        if not os.path.isfile(executable):
            raise FileNotFoundError(executable)
        command = [executable]
        if engine is not None:
            renderers = {
                "forward": "forward_plus",
                "mobile": "mobile",
                "compatibility": "gl_compatibility",
            }
            renderer = renderers.get(str(engine).lower())
            if renderer is None:
                raise ValueError(f"Неизвестный движок запуска: {engine}")
            command.extend(["--rendering-method", renderer])
        subprocess.Popen(
            command,
            cwd=os.path.dirname(os.path.abspath(executable)),
        )

    def remove(self, game_path: str) -> None:
        if os.path.isdir(game_path):
            shutil.rmtree(game_path)

class SettingsRepository:
    def __init__(self, path: str):
        self.path = path

    def load(self) -> dict:
        with open(self.path, encoding="utf-8") as stream:
            data = json.load(stream)
        if not isinstance(data, dict):
            raise ValueError("Файл настроек должен содержать JSON-объект")
        return data

    def save(self, data: dict) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        temporary = self.path + ".tmp"
        try:
            with open(temporary, "w", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)