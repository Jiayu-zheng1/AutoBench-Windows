"""QApplication bootstrap and lifecycle."""

import sys

from PySide6.QtWidgets import QApplication

from app.utils.constants import APP_NAME, APP_VERSION
from app.views.main_window import MainWindow


class Application:
    """Manages QApplication lifecycle."""

    def __init__(self):
        self._qapp = None
        self._window = None

    def create(self):
        self._qapp = QApplication(sys.argv)
        self._qapp.setApplicationName(APP_NAME)
        self._qapp.setApplicationDisplayName(APP_NAME)
        self._qapp.setApplicationVersion(APP_VERSION)
        self._qapp.setOrganizationName(APP_NAME)
        self._window = MainWindow()

    def show(self):
        self._window.show()

    def run(self):
        return sys.exit(self._qapp.exec())
