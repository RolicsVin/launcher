"""Application composition root."""
import ctypes, logging, os, sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QIcon
from config import APP_ID, resource
from ui.windows.main_window import Launcher

def main():
    logging.basicConfig(level=logging.INFO)
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(resource("assets", "icons", "app.ico")))
    window = Launcher()
    return app.exec()

if __name__ == "__main__":
    raise SystemExit(main())
