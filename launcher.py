"""Compatibility entry point; use main.py for new setups."""
from lake_launcher.app import main
if __name__ == "__main__":
    raise SystemExit(main())
