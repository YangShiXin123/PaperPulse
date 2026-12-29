from __future__ import annotations

import argparse
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from paper_pulse.storage import PaperStorage
from paper_pulse.ui import PaperPulseWidget
from paper_pulse.ui.theme import build_app_icon

SINGLE_INSTANCE_KEY = "PaperPulseDesktopWidget_SingleInstance_v1"


def _notify_running_instance() -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SINGLE_INSTANCE_KEY)
    if sock.waitForConnected(250):
        sock.write(b"SHOW")
        sock.flush()
        sock.waitForBytesWritten(250)
        sock.disconnectFromServer()
        return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PaperPulse Windows desktop literature widget")
    parser.add_argument("--smoke-test", action="store_true", help="Verify GUI initialization and exit cleanly")
    parser.add_argument("--db", default=None, help="Optional custom SQLite database path")
    args = parser.parse_args(argv)

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("PaperPulse")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(build_app_icon(64))

    if not args.smoke_test and _notify_running_instance():
        return 0

    server: QLocalServer | None = None
    if not args.smoke_test:
        QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
        server = QLocalServer()
        server.listen(SINGLE_INSTANCE_KEY)

    storage = PaperStorage(args.db) if args.db else PaperStorage()
    widget = PaperPulseWidget(storage=storage, auto_sync=not args.smoke_test)

    if server is not None:
        def _on_new_connection() -> None:
            conn = server.nextPendingConnection()
            if conn is not None:
                conn.readAll()
                conn.close()
            if not widget.isVisible() or widget.dock.is_collapsed:
                widget.toggle_visibility()
            else:
                widget.raise_()
                widget.activateWindow()

        server.newConnection.connect(_on_new_connection)

    widget.show()

    if args.smoke_test:
        QTimer.singleShot(600, widget.quit_app)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
