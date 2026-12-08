"""Downloads remote game icons and backgrounds into a local cache."""
import hashlib
import os
from email.message import Message
from urllib.parse import urlparse

import requests
from infrastructure.google_drive import drive_direct_url


_CONTENT_SUFFIXES = {
    "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
    "image/bmp": ".bmp", "video/mp4": ".mp4", "video/webm": ".webm",
}


class MediaCache:
    def __init__(self, cache_dir: str):
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)

    def get(self, share_url: str | None, expected_type: str | None = None) -> str | None:
        if not share_url:
            return None
        suffix = os.path.splitext(urlparse(share_url).path)[1].lower()
        if suffix not in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".mp4", ".webm"}:
            suffix = ""
        key = hashlib.sha256(share_url.encode("utf-8")).hexdigest()
        if suffix:
            cached = os.path.join(self.cache_dir, key + suffix)
            if os.path.isfile(cached) and os.path.getsize(cached):
                return cached
        else:
            # Google Drive share URLs usually have no file extension. Search
            # by URL hash before making a network request so offline launches
            # can reuse media downloaded during an earlier session.
            for filename in os.listdir(self.cache_dir):
                if filename.startswith(key + ".") and not filename.endswith(".part"):
                    cached = os.path.join(self.cache_dir, filename)
                    if os.path.isfile(cached) and os.path.getsize(cached):
                        return cached
        response = requests.get(drive_direct_url(share_url), stream=True, timeout=30)
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
        if "text/html" in content_type:
            raise RuntimeError("Google Drive вернул HTML вместо медиафайла")
        if not suffix:
            disposition = Message()
            disposition["content-disposition"] = response.headers.get("Content-Disposition", "")
            filename = disposition.get_filename() or ""
            filename_suffix = os.path.splitext(filename)[1].lower()
            allowed = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".mp4", ".webm"}
            suffix = filename_suffix if filename_suffix in allowed else _CONTENT_SUFFIXES.get(
                content_type, ".mp4" if expected_type == "video" else ".png")
        path = os.path.join(self.cache_dir, key + suffix)
        if os.path.isfile(path) and os.path.getsize(path):
            response.close()
            return path
        temporary = path + ".part"
        try:
            with open(temporary, "wb") as stream:
                for chunk in response.iter_content(128 * 1024):
                    if chunk:
                        stream.write(chunk)
            os.replace(temporary, path)
        finally:
            response.close()
            if os.path.exists(temporary):
                os.remove(temporary)
        return path
