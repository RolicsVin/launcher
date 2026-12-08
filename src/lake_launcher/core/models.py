"""Domain models. These classes have no Qt or infrastructure dependencies."""
from dataclasses import dataclass
from .enums import InstallationStatus, DownloadStatus


@dataclass(frozen=True)
class Game:
    name: str
    executable_name: str
    package_name: str


@dataclass(frozen=True)
class InstallationInfo:
    status: InstallationStatus
    version: str | None = None


@dataclass(frozen=True)
class DownloadProgress:
    completed_percent: int = 0
    current_file: str | None = None
    status: DownloadStatus = DownloadStatus.IDLE
    error: str | None = None

    def __post_init__(self):
        if not 0 <= self.completed_percent <= 100:
            raise ValueError("Прогресс загрузки должен быть в диапазоне 0..100")
