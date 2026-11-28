"""Single-instance guard based on a per-user local socket."""

from __future__ import annotations

import getpass
import logging

from PySide6.QtCore import QCoreApplication, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

log = logging.getLogger(__name__)

_ACTIVATE = b"quickocr-activate\n"


class SingleInstanceGuard(QObject):
    """Ensures only one QuickOCR instance owns the tray icon.

    When a second copy starts it forwards an activation request to the first
    copy and exits.  The guard fails open: if the local socket cannot be
    created, the application still starts.
    """

    activation_requested = Signal()

    def __init__(self, key: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        user = getpass.getuser() or "user"
        self._key = key or f"QuickOCR-{user}"
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_new_connection)
        self._is_primary = False
        self._connections: list[QLocalSocket] = []

    @property
    def is_primary(self) -> bool:
        return self._is_primary

    def acquire(self) -> bool:
        """Return True when this process should keep running."""
        socket = QLocalSocket()
        socket.connectToServer(self._key)
        if socket.waitForConnected(250):
            try:
                # On Windows a QLocalSocket payload is flushed by the event
                # loop.  The connection itself is therefore the activation
                # signal; the payload is only informational.
                socket.write(_ACTIVATE)
                socket.flush()
                QCoreApplication.processEvents()
            finally:
                socket.disconnectFromServer()
            log.info("Another QuickOCR instance is running; activation forwarded")
            return False

        # Remove a stale socket left by a previous crash (Windows named pipe).
        QLocalServer.removeServer(self._key)
        if not self._server.listen(self._key):
            log.warning("Could not create single-instance server: %s", self._server.errorString())
            self._is_primary = True
            return True

        self._is_primary = True
        return True

    def release(self) -> None:
        self._server.close()
        QLocalServer.removeServer(self._key)

    def _on_new_connection(self) -> None:
        while self._server.hasPendingConnections():
            connection = self._server.nextPendingConnection()
            if connection is None:
                continue
            self._connections.append(connection)
            connection.readyRead.connect(lambda c=connection: self._read(c))
            connection.disconnected.connect(lambda c=connection: self._cleanup(c))
            if connection.bytesAvailable():
                self._read(connection)
            # Any client that reaches this private pipe wants the window.
            self.activation_requested.emit()

    def _read(self, connection: QLocalSocket) -> None:
        # Drained for cleanliness; activation is triggered by the connection.
        if connection.bytesAvailable():
            connection.readAll()

    def _cleanup(self, connection: QLocalSocket) -> None:
        # A short-lived second process may disconnect before readyRead is
        # delivered, so drain anything still buffered before removing it.
        if connection.bytesAvailable():
            self._read(connection)
        if connection in self._connections:
            self._connections.remove(connection)
        try:
            connection.readyRead.disconnect()
            connection.disconnected.disconnect()
        except (RuntimeError, TypeError):
            pass
        connection.deleteLater()
