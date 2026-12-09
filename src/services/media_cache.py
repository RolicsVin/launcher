"""Downloads remote game icons and backgrounds into a local cache."""
import hashlib
import os
from email.message import Message
from urllib.parse import urlparse

import requests
from infrastructure.google_drive import drive_direct_url


_CONTENT_SUFFIXES = {
    "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
    "image/bmp": ".bmp", "image/gif": ".gif",
    "video/mp4": ".mp4", "video/webm": ".webm",
}
_ALLOWED_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".mp4", ".webm",
}


class MediaCache:
    def __init__(self, cache_dir: str):
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)

    def get(self, share_url: str | None, expected_type: str | None = None) -> str | None:
        if not share_url:
            return None
        if not isinstance(share_url, str):
            raise TypeError("Ссылка на медиафайл должна быть строкой")

        # drive_direct_url также преобразует GitHub /blob/ в raw.githubusercontent.com.
        direct_url = drive_direct_url(share_url)
        suffix = os.path.splitext(urlparse(direct_url).path)[1].lower()
        if suffix not in _ALLOWED_SUFFIXES:
            suffix = ""

        key = hashlib.sha256(share_url.encode("utf-8")).hexdigest()
        if suffix:
            cached = os.path.join(self.cache_dir, key + suffix)
            if os.path.isfile(cached) and os.path.getsize(cached):
                return cached
        else:
            # Ссылки Google Drive обычно не содержат расширения. Для GitHub
            # без расширения этот же поиск позволяет повторно использовать кеш.
            for filename in os.listdir(self.cache_dir):
                if filename.startswith(key + ".") and not filename.endswith(".part"):
                    cached = os.path.join(self.cache_dir, filename)
                    if os.path.isfile(cached) and os.path.getsize(cached):
                        return cached

        temporary = None
        response = None
        try:
            response = requests.get(direct_url, stream=True, timeout=30)
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if "text/html" in content_type:
                raise RuntimeError(
                    "Вместо медиафайла сервер вернул HTML. "
                    "Проверьте GitHub/Google Drive ссылку и доступ к файлу."
                )

            if not suffix:
                disposition = Message()
                disposition["content-disposition"] = response.headers.get("Content-Disposition", "")
                filename = disposition.get_filename() or ""
                filename_suffix = os.path.splitext(filename)[1].lower()
                suffix = filename_suffix if filename_suffix in _ALLOWED_SUFFIXES else (
                    _CONTENT_SUFFIXES.get(
                        content_type, ".mp4" if expected_type == "video" else ".png"
                    )
                )

            path = os.path.join(self.cache_dir, key + suffix)
            if os.path.isfile(path) and os.path.getsize(path):
                return path

            temporary = path + ".part"
            with open(temporary, "wb") as stream:
                for chunk in response.iter_content(128 * 1024):
                    if chunk:
                        stream.write(chunk)
            if not os.path.getsize(temporary):
                raise RuntimeError("Сервер вернул пустой медиафайл")
            os.replace(temporary, path)
            return path
        finally:
            if response is not None:
                response.close()
            if temporary and os.path.exists(temporary):
                os.remove(temporary)
