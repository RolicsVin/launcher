"""Manifest domain models for a multi-game launcher."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GameManifest:
    id: str
    name: str
    version: str
    archive_url: str
    executable: str
    icon_url: str | None = None
    background_url: str | None = None
    background_type: str = "image"
    manifest_url: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any], fallback_id: str | None = None):
        if not isinstance(data, dict):
            raise ValueError("Манифест игры должен быть JSON-объектом")
        game_id = str(data.get("id") or fallback_id or "").strip()
        name = str(data.get("name") or "").strip()
        archive = data.get("archive_url") or data.get("archive") or data.get("download_url") or data.get("zip_url")
        if isinstance(archive, dict):
            archive = archive.get("url")
        executable = data.get("executable") or data.get("executable_name") or ""
        if not game_id or not name or not archive:
            raise ValueError("В манифесте игры обязательны поля id, name и archive_url")
        background = data.get("background")
        background_url = data.get("background_url")
        background_type = data.get("background_type")
        if isinstance(background, dict):
            background_url = background.get("url") or background_url
            background_type = background.get("type") or background_type
        elif isinstance(background, str):
            background_url = background_url or background
        background_type = str(background_type or "").lower()
        if not background_type:
            background_type = "video" if str(background_url or "").lower().split("?")[0].endswith((".mp4", ".webm", ".mkv")) else "image"
        if background_type not in {"image", "video"}:
            raise ValueError(f"Неизвестный тип фона: {background_type}")
        icon = data.get("icon_url") or data.get("icon")
        if isinstance(icon, dict):
            icon = icon.get("url")
        return cls(
            id=game_id,
            name=name,
            version=str(data.get("version") or "1.0.0"),
            archive_url=str(archive),
            executable=str(executable),
            icon_url=icon,
            background_url=background_url,
            background_type=background_type,
            manifest_url=data.get("manifest_url"),
        )


@dataclass(frozen=True)
class GameEntry:
    id: str
    name: str
    manifest_url: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]):
        if not isinstance(data, dict):
            raise ValueError("Запись игры в общем манифесте должна быть объектом")
        game_id = str(data.get("id") or "").strip()
        name = str(data.get("name") or "").strip()
        url = data.get("manifest_url") or data.get("manifest") or data.get("url")
        if isinstance(url, dict):
            url = url.get("url")
        if not game_id or not name or not url:
            raise ValueError("В записи общей библиотеки обязательны id, name и manifest_url")
        return cls(game_id, name, str(url))
