"""Loads master and per-game JSON manifests hosted on Google Drive."""
import json
import requests

from core.catalog import GameEntry, GameManifest
from infrastructure.google_drive import drive_direct_url


class ManifestRepository:
    def __init__(self, timeout: int = 25):
        self.timeout = timeout
        self.session = requests.Session()

    def _read_json(self, url: str) -> dict:
        if not url:
            raise ValueError("Не задана ссылка на общий манифест")
        response = self.session.get(drive_direct_url(url), timeout=self.timeout)
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").lower()
        if "text/html" in content_type:
            raise RuntimeError("Google Drive вернул HTML вместо JSON. Проверьте доступ «Все, у кого есть ссылка»")
        try:
            payload = response.json()
        except ValueError as exc:
            raise ValueError("Файл манифеста не является корректным JSON") from exc
        if not isinstance(payload, dict):
            raise ValueError("Корень манифеста должен быть JSON-объектом")
        return payload

    def load_catalog(self, master_url: str) -> list[GameEntry]:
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
