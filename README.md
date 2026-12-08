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

- `src/lake_launcher/config.py` — constants and resource paths.
- `core/` — framework-independent domain models, enums and application state. This layer does not depend on PyQt or infrastructure.
- `infrastructure/` — Windows integration and Google Drive transport.
- `services/` — installation inspection, game actions, settings persistence and background download worker. Services use Core types.
- `ui/widgets/` — reusable PyQt widgets.
- `ui/windows/` — main and settings windows. UI reads and updates `LauncherState` from Core.
- `app.py` — application bootstrap.

`launcher.py` remains a compatibility entry point. New development should use `main.py`.


## Multi-game catalog

The launcher can load a catalog and per-game manifests from Google Drive. Set the environment variable
`LAUNCHER_MASTER_MANIFEST_URL` to the Google Drive sharing URL of the master JSON file before starting
the launcher. The Drive file must be readable by anyone with the link.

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

Example game manifest:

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
      "url": "https://drive.google.com/file/d/BACKGROUND_ID/view"
    }
  }
}
```

The `background.type` field accepts `image` or `video`. Image and video formats are detected from
the Google Drive response when the sharing URL does not expose a file extension. Video backgrounds
require the `PyQt6-Multimedia` package.

Each game is installed separately under `%LOCALAPPDATA%\\TeamLauncher\\games\\<game-id>`.
The ZIP archive is downloaded to a temporary directory, checked against path traversal, extracted,
and then swapped into place. A failed installation preserves the previous installation when possible.
A version marker (`.launcher-version`) is maintained per game.

Supported master manifest fields: `games` (array of objects with `id`, `name`, and
`manifest_url` / `manifest` / `url`). Supported game manifest fields: `id`, `name`,
`version`, `archive_url` / `archive` / `download_url`, `executable`,
`icon_url` / `icon`, and `background_url` or `background`.
