"""Loads master and per-game JSON manifests from GitHub or Google Drive."""
import requests

from core.catalog import GameEntry, GameManifest
from infrastructure.google_drive import drive_direct_url


def _source_urls(url):
    """Return configured URLs in deterministic GitHub-first order."""
    if isinstance(url, str):
        return [url] if url.strip() else []
    if not isinstance(url, dict):
        return []
    ordered = []
    for key in ("github", "github_url", "raw", "google_drive", "google", "drive"):
        value = url.get(key)
        if isinstance(value, str) and value.strip() and value not in ordered:
            ordered.append(value.strip())
    for value in url.values():
        if isinstance(value, str) and value.strip() and value not in ordered:
            ordered.append(value.strip())
    return ordered


class ManifestRepository:
    def __init__(self, timeout: int = 25):
        self.timeout = timeout
        self.session = requests.Session()

    def _read_json(self, url) -> dict:
        urls = _source_urls(url)
        if not urls:
            raise ValueError("Не задана ссылка на манифест")
        errors = []
        for source_url in urls:
            try:
                response = self.session.get(drive_direct_url(source_url), timeout=self.timeout)
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "").lower()
                if "text/html" in content_type:
                    raise RuntimeError("Сервер вернул HTML вместо JSON; проверьте прямую ссылку и права доступа")
                try:
                    payload = response.json()
                except ValueError as exc:
                    raise ValueError("Файл манифеста не является корректным JSON") from exc
                if not isinstance(payload, dict):
                    raise ValueError("Корень манифеста должен быть JSON-объектом")
                return payload
            except Exception as exc:
                errors.append(f"{source_url}: {exc}")
        raise RuntimeError("Не удалось загрузить манифест ни из одного источника: " + " | ".join(errors))

    def load_catalog(self, master_url) -> list[GameEntry]:
        payload = self._read_json(master_url)
        raw_games = payload.get("games")
        if not isinstance(raw_games, list):
            raise ValueError("В общем манифесте ожидается массив games")
        entries = [GameEntry.from_dict(item) for item in raw_games]
        ids = [entry.id for entry in entries]
        if len(ids) != len(set(ids)):
            raise ValueError("В общем манифесте обнаружены повторяющиеся id игр")
        return entries

    def load_game(self, entry: GameEntry) -> GameManifest:
        payload = self._read_json(entry.manifest_url)
        game_data = payload.get("game", payload)
        return GameManifest.from_dict(game_data, fallback_id=entry.id)
