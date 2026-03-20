#!/usr/bin/env python3
import sys

from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from api import UsagePoller
from tray import TrayManager


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("claude-usage-kde")
    app.setQuitOnLastWindowClosed(False)

    if not QSystemTrayIcon.isSystemTrayAvailable():
        print("System tray not available — cannot run.", file=sys.stderr)
        sys.exit(1)

    poller = UsagePoller()
    tray = TrayManager(poller)
    tray.show()
    poller.start()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
