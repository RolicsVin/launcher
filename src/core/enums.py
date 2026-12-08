"""Domain enums shared by the application layers."""
from enum import Enum, auto


class InstallationStatus(Enum):
    NOT_INSTALLED = auto()
    INCOMPLETE = auto()
    CORRUPTED = auto()
    READY = auto()


class DownloadStatus(Enum):
    IDLE = auto()
    RUNNING = auto()
    COMPLETED = auto()
    FAILED = auto()
    CANCELLED = auto()
