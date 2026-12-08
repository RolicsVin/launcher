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
