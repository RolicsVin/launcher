"""Application composition root."""
import ctypes, logging, os, sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QIcon
from lake_launcher.config import APP_ID, resource
from lake_launcher.ui.windows.main_window import Launcher

def main():
    logging.basicConfig(level=logging.INFO)
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(resource("icons", "app.ico")))
    window = Launcher()
    return app.exec()

if __name__ == "__main__":
    raise SystemExit(main())
