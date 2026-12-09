"""Manifest domain models for a multi-game launcher."""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GameManifest:
    id: str
    name: str
    version: str | None
    archive_url: str | None
    executable: str
    engine: str = "forward"
    installer_url: str | None = None
    installation_mode: str = "silent"
    icon_url: str | None = None
    background_url: str | None = None
    background_image_url: str | None = None
    background_video_url: str | None = None
    background_type: str = "image"
    manifest_url: str | None = None
    news_url: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any], fallback_id: str | None = None):
        if not isinstance(data, dict):
            raise ValueError("Манифест игры должен быть JSON-объектом")
        game_id = str(data.get("id") or fallback_id or "").strip()
        name = str(data.get("name") or "").strip()
        archive = data.get("archive_url") or data.get("archive") or data.get("download_url") or data.get("zip_url")
        if isinstance(archive, dict):
            archive = archive.get("url")
        installer = data.get("installer_url") or data.get("installer") or data.get("setup_url")
        if isinstance(installer, dict):
            installer = installer.get("url")
        mode = str(data.get("installation_mode") or data.get("install_mode") or "silent").strip().lower()
        mode_aliases = {"extract": "extract", "unpack": "extract", "silent": "silent", "install": "silent"}
        if mode not in mode_aliases:
            raise ValueError(f"Неизвестный режим установки: {mode}. Допустимы extract и silent")
        mode = mode_aliases[mode]
        executable = data.get("executable") or data.get("executable_name") or ""
        engine_value = str(data.get("engine") or "forward").strip().lower()
        engine_aliases = {
            "forward": "forward", "forward_plus": "forward", "forward+": "forward",
            "mobile": "mobile",
            "compatibility": "compatibility", "combality": "compatibility",
            "gl_compatibility": "compatibility", "gl-compatibility": "compatibility",
        }
        if engine_value not in engine_aliases:
            raise ValueError(
                f"Неизвестный движок: {engine_value}. Допустимы forward, mobile и compatibility"
            )
        engine = engine_aliases[engine_value]
        if not game_id or not name or not (archive or installer):
            raise ValueError("В манифесте игры обязательны поля id, name и хотя бы одна ссылка: archive_url или installer_url")
        background = data.get("background")
        background_url = data.get("background_url")
        background_type = str(data.get("background_type") or "").lower()
        background_image_url = data.get("background_image_url") or data.get("image_background_url")
        background_video_url = data.get("background_video_url") or data.get("video_background_url")

        def media_url(value):
            if isinstance(value, dict):
                return value.get("url")
            return value if isinstance(value, str) else None

        if isinstance(background, dict):
            background_url = background.get("url") or background_url
            background_type = str(background.get("type") or background_type).lower()
            background_image_url = (
                media_url(background.get("image")) or background.get("image_url")
                or background_image_url
            )
            background_video_url = (
                media_url(background.get("video")) or background.get("video_url")
                or background_video_url
            )
        elif isinstance(background, str):
            background_url = background_url or background

        # Старый формат background_url/background_type остаётся совместимым.
        if background_url:
            inferred_type = background_type or (
                "video" if str(background_url).lower().split("?")[0].endswith(
                    (".mp4", ".webm", ".mkv")
                ) else "image"
            )
            if inferred_type == "video":
                background_video_url = background_video_url or background_url
            else:
                background_image_url = background_image_url or background_url

        if background_image_url and not background_type:
            background_type = "image"
        elif background_video_url and not background_type:
            background_type = "video"
        elif not background_type:
            background_type = "image"
        if background_type not in {"image", "video"}:
            raise ValueError(f"Неизвестный тип фона: {background_type}")
        # background_url — совместимое поле для старого кода и кешей.
        background_url = background_url or (
            background_video_url if background_type == "video" else background_image_url
        )
        icon = data.get("icon_url") or data.get("icon")
        if isinstance(icon, dict):
            icon = icon.get("url")
        return cls(
            id=game_id,
            name=name,
            version=str(data.get("version") or "1.0.0"),
            archive_url=str(archive) if archive else None,
            executable=str(executable),
            engine=engine,
            installer_url=str(installer) if installer else None,
            installation_mode=mode,
            icon_url=icon,
            background_url=background_url,
            background_image_url=background_image_url,
            background_video_url=background_video_url,
            background_type=background_type,
            manifest_url=data.get("manifest_url"),
            news_url=(data.get("news_url") or (data.get("news", {}).get("url") if isinstance(data.get("news"), dict) else data.get("news"))),
        )


@dataclass(frozen=True)
class GameEntry:
    id: str
    name: str
    manifest_url: str | dict[str, str]

    @classmethod
    def from_dict(cls, data: dict[str, Any]):
        if not isinstance(data, dict):
            raise ValueError("Запись игры в общем манифесте должна быть объектом")
        game_id = str(data.get("id") or "").strip()
        name = str(data.get("name") or "").strip()
        url = data.get("manifest_url") or data.get("manifest") or data.get("url")
        if isinstance(url, dict) and not any(
            key in url for key in ("github", "github_url", "raw", "google_drive", "google", "drive")
        ):
            url = url.get("url")
        if not game_id or not name or not url:
            raise ValueError("В записи общей библиотеки обязательны id, name и manifest_url")
        if isinstance(url, dict):
            url = {
                str(key): str(value).strip()
                for key, value in url.items()
                if isinstance(value, str) and value.strip()
            }
            if not url:
                raise ValueError("В записи игры не задана ни одна ссылка на манифест")
        else:
            url = str(url)
        return cls(game_id, name, url)