"""Mutable application state, independent from the UI framework."""
from dataclasses import dataclass, field
from .enums import InstallationStatus, DownloadStatus
from .models import DownloadProgress


@dataclass
class LauncherState:
    game_path: str
    close_on_play: bool = False
    installation_status: InstallationStatus = InstallationStatus.NOT_INSTALLED
    local_version: str | None = None
    remote_version: str | None = None
    download: DownloadProgress = field(default_factory=DownloadProgress)

    @property
    def update_available(self) -> bool:
        return (
            self.installation_status is InstallationStatus.READY
            and self.local_version is not None
            and self.remote_version is not None
            and self.local_version != self.remote_version
        )

    def begin_download(self) -> None:
        self.download = DownloadProgress(status=DownloadStatus.RUNNING)

    def set_download_progress(self, percent: int, current_file: str | None = None) -> None:
        if self.download.status is not DownloadStatus.RUNNING:
            return
        self.download = DownloadProgress(
            completed_percent=max(0, min(100, int(percent))),
            current_file=current_file,
            status=DownloadStatus.RUNNING,
        )

    def finish_download(self) -> None:
        self.download = DownloadProgress(100, status=DownloadStatus.COMPLETED)

    def fail_download(self, message: str) -> None:
        self.download = DownloadProgress(
            self.download.completed_percent,
            self.download.current_file,
            DownloadStatus.FAILED,
            message,
        )

    def cancel_download(self) -> None:
        self.download = DownloadProgress(
            self.download.completed_percent,
            self.download.current_file,
            DownloadStatus.CANCELLED,
        )
