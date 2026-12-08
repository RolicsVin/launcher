"""Compatibility entry point; use main.py for new setups."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
from lake_launcher.app import main
if __name__ == "__main__":
    raise SystemExit(main())
