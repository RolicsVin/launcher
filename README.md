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
- `infrastructure/` — Windows integration and Google Drive transport.
- `services/` — background download worker.
- `ui/widgets/` — reusable PyQt widgets.
- `ui/windows/` — main and settings windows.
- `app.py` — application bootstrap.

`launcher.py` remains a compatibility entry point. New development should use `main.py`.
