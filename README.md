# Lake of Souls Launcher

## Development

Python 3.10+ and Windows 10/11 are required.

```powershell
py -m venv .venv
.venv\Scripts\activate
py -m pip install -e .
py main.py
```

## Structure

- `src/config.py` — constants and resource paths.
- `core/` — framework-independent domain models, enums and application state. This layer does not depend on PyQt or infrastructure.
- `infrastructure/` — Windows integration and file transport.
- `services/` — game actions and settings persistence. Services use Core types.
- `ui/widgets/` — reusable PyQt widgets.
- `ui/windows/` — main and settings windows. UI reads and updates `LauncherState` from Core.
- `app.py` — application bootstrap.

`launcher.py` remains a compatibility entry point. New development should use `main.py`.


## Single-game mode

Set `SINGLE_GAME_MODE = True` in `src/config.py` to run the launcher for one
preconfigured game. This mode bypasses the master catalog and all game manifests;
the existing multi-game mode remains the default and is selected with
`SINGLE_GAME_MODE = False`.

Configure the game directly in `src/config.py`:

- `SINGLE_GAME_ID`, `SINGLE_GAME_NAME` — game identity. Single-game mode does not store or compare a version.
- `SINGLE_GAME_ARCHIVE_URL` — ZIP package URL (optional when an installer is configured).
- `SINGLE_GAME_INSTALLER_URL` — Inno Setup URL; takes priority over ZIP when both are set.
- `SINGLE_GAME_INSTALLATION_MODE` — `silent` or `extract`.
- `SINGLE_GAME_EXECUTABLE` — executable filename inside the installed game directory.
- `SINGLE_GAME_EXECUTABLE_URL` and `SINGLE_GAME_PCK_URL` — optional standalone downloads
  that are placed into the game directory after package installation.
- `SINGLE_GAME_PCK_NAME` — destination filename for the PCK.
- `SINGLE_GAME_BACKGROUND_IMAGE` and `SINGLE_GAME_BACKGROUND_VIDEO` — optional paths
  relative to the launcher's bundled resource directory (normally the project root in
  development and PyInstaller's bundled assets directory in a packaged build). Backgrounds
  ship with the launcher and are never downloaded with the game.
- `SINGLE_GAME_NEWS_URL` — optional URL of the same JSON news format described below.

Package, EXE and PCK URLs use the same supported HTTP(S), GitHub/LFS, Google Drive and
Dropbox download transport as the multi-game installer. Leave optional URLs or background
paths empty to disable those resources. The game still uses the normal install directory,
settings, news panel, update action and launch flow.

On startup, the launcher compares local SHA-256 hashes with remote files. For ZIP installations,
it checks every file inside the configured archive. For Inno Setup installations, configure
direct EXE/PCK URLs because the installer package itself cannot be compared with installed
files. Any missing or changed checked file exposes the update action. Single-game mode does
not store a version string or use a `.launcher-version` marker.

## Multi-game catalog

The launcher supports GitHub and Google Drive for the master catalog and per-game manifests. Configure `MASTER_MANIFEST_GITHUB_URL` and `MASTER_MANIFEST_GOOGLE_URL` in `src/config.py`. GitHub is always tried first; Google Drive is used automatically if the GitHub URL is empty or its file cannot be downloaded or parsed. Either source can be used independently. No Windows environment variable is required.

For a per-game manifest, `manifest_url` may be a single URL (backward compatible) or an object with both providers:

```json
{
  "id": "lake-of-souls",
  "name": "Lake of Souls",
  "manifest_url": {
    "github": "https://github.com/owner/repository/blob/main/games/lake-of-souls.json",
    "google_drive": "https://drive.google.com/file/d/FILE_ID/view"
  }
}
```

GitHub `blob` links are converted to raw file links automatically. Git LFS-managed files (including ZIP archives) are downloaded as their actual binary contents through the Git LFS protocol; the small LFS pointer text is never treated as the archive itself. Google Drive files must be readable by anyone with the link.

Example master manifest:

```json
{
  "games": [
    {
      "id": "lake-of-souls",
      "name": "Lake of Souls",
      "manifest_url": "https://drive.google.com/file/d/GAME_MANIFEST_ID/view"
    }
  ]
}
```

Example game manifest with both background variants:

```json
{
  "game": {
    "id": "lake-of-souls",
    "name": "Lake of Souls",
    "version": "1.2.0",
    "archive_url": "https://drive.google.com/file/d/GAME_ZIP_ID/view",
    "executable": "LakeOfSouls.exe",
    "icon_url": "https://drive.google.com/file/d/ICON_ID/view",
    "background": {
      "type": "video",
      "image": "https://drive.google.com/file/d/BACKGROUND_IMAGE_ID/view",
      "video": "https://drive.google.com/file/d/BACKGROUND_VIDEO_ID/view"
    }
  }
}
```

The `background.image` and `background.video` fields can also be objects
with a `url` field. Alternatively, use top-level `background_image_url` and
`background_video_url`. The optional `background.type` field selects
which variant is shown initially (`image` or `video`). When both variants
are provided, move the cursor to the top of the launcher to reveal the
background selector. Existing manifests using `background.type` and
`background.url`, or the legacy `background_url`, remain supported.

Image and video formats are detected from the Google Drive response when the
sharing URL does not expose a file extension. Video backgrounds require the
`PyQt6-Multimedia` package.

Each game is installed separately under `%LOCALAPPDATA%\TeamLauncher\games\<game-id>`.
The configured installer or ZIP package is downloaded to a temporary directory when applicable.
ZIP and Inno Setup extraction prepare files before replacing the game directory; silent Inno Setup
runs against the final target directory so its uninstall metadata records the correct location.
A failed operation preserves the previous installation when possible. A version marker
(`.launcher-version`) is maintained per game.

### Inno Setup and ZIP installation

If a per-game manifest provides `installer_url`, the launcher downloads that installer first. The `archive_url` ZIP is the fallback and is selected when no installer URL is configured; a failed installer is reported rather than silently switching to ZIP.

`installation_mode` controls the Inno Setup path:
- `silent` — run Inno Setup unattended with `/VERYSILENT`, `/SUPPRESSMSGBOXES`, `/NORESTART`, `/SP-`, and the final game directory passed as `/DIR`.
- `extract` — unpack the Inno Setup payload without running setup scripts. This mode requires `innoextract.exe` beside the launcher or available in `PATH`.

Example:

```json
{
  "game": {
    "id": "lake-of-souls",
    "name": "Lake of Souls",
    "version": "1.2.0",
    "installer_url": "https://example.com/game-setup.exe",
    "archive_url": "https://example.com/game.zip",
    "installation_mode": "silent",
    "executable": "LakeOfSouls.exe"
  }
}
```

Use `installation_mode: "extract"` to unpack instead of running setup. If `installer_url` is absent, the ZIP archive is used. Extraction mode does not execute Inno Setup scripts, registry changes, or prerequisite installers; use `silent` when those actions are required.

Installer and ZIP downloads are staged temporarily. Silent setup runs in the final target directory after the previous game directory is backed up; extraction and ZIP payloads are prepared in staging before the directory swap. A failed operation restores the previous game directory when possible.

### Game news

A game manifest may optionally define `news_url` with a URL to a JSON news feed.
The URL may be a direct HTTP(S) link, a Google Drive sharing link, a Dropbox
sharing link, or a GitHub `blob` page. The launcher converts supported sharing
URLs to direct file URLs before requesting the JSON. If `news_url` is omitted,
the news panel stays hidden and the game remains fully usable.

The feed is a JSON object. Each property name is a news title; its value is an
object containing a required `url` to open in the browser and an optional
`image` URL to preview in the launcher. The launcher accepts `link` as an
alias for `url`, and `image_url` as an alias for `image`.

```json
{
  "Вышло обновление": {
    "url": "https://example.com/news/update",
    "image": "https://example.com/images/update.jpg"
  },
  "Новости без изображения": {
    "url": "https://example.com/news/announcement"
  }
}
```

See `test_data/obrazec9_manifest.json` and `test_data/news.json` for a
complete sample. News JSON and preview images load in background threads;
preview images are stored in the launcher's media cache.

Supported master manifest fields: `games` (array of objects with `id`, `name`, and
`manifest_url` / `manifest` / `url`). Supported game manifest fields: `id`, `name`,
`version`, optional `engine` (`forward`, `mobile` or `compatibility`; defaults to `forward` / Godot Forward+), optional `installer_url` / `installer` / `setup_url`,
optional `installation_mode` (`silent` or `extract`), optional
`archive_url` / `archive` / `download_url` / `zip_url`, `executable`,
`icon_url` / `icon`, `background_url`, `background_image_url`, `background_video_url`, `background`, and optional `news_url`.