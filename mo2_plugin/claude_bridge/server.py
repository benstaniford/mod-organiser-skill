"""Qt TCP server that exposes the Bridge on 127.0.0.1.

Runs on MO2's main thread: QTcpServer delivers socket events through the Qt
event loop, so every mobase call happens on the GUI thread. No threads.

Discovery: %LOCALAPPDATA%\\ModOrganizer\\claude-bridge\\<pid>.json holds the
port and a random token. The CLI reads it; the file is removed on stop.
"""

from __future__ import annotations

import json
import os
import secrets
import time
import traceback
from typing import Any, Callable

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtNetwork import QAbstractSocket, QHostAddress, QTcpServer, QTcpSocket

from .handlers import BRIDGE_VERSION, Bridge
from .protocol import MAX_LINE_BYTES, encode, handle_line


def discovery_dir() -> str:
    base = os.environ.get("MO2_BRIDGE_DIR")
    if base:
        return base
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(local, "ModOrganizer", "claude-bridge")


class BridgeServer(QObject):
    def __init__(self, bridge: Bridge, describe: Callable[[], dict[str, Any]], log: Callable[[str], None]):
        super().__init__()
        self.bridge = bridge
        self.describe = describe
        self.log = log
        self.token = secrets.token_hex(24)
        self.server = QTcpServer(self)
        self.server.newConnection.connect(self._guard(self._on_new_connection))
        self._buffers: dict[QTcpSocket, bytearray] = {}
        self._timers: set[QTimer] = set()
        self.discovery_file = os.path.join(discovery_dir(), f"{os.getpid()}.json")

    # ------------------------------------------------------------- lifecycle

    @property
    def port(self) -> int:
        return int(self.server.serverPort()) if self.server.isListening() else 0

    def is_running(self) -> bool:
        return self.server.isListening()

    def start(self) -> None:
        if self.server.isListening():
            return
        if not self.server.listen(QHostAddress(QHostAddress.SpecialAddress.LocalHost), 0):
            raise RuntimeError(f"could not listen: {self.server.errorString()}")
        self.write_discovery()
        self.log(f"claude_bridge: listening on 127.0.0.1:{self.port}")

    def stop(self) -> None:
        for sock in list(self._buffers):
            sock.abort()
        self._buffers.clear()
        if self.server.isListening():
            self.server.close()
        try:
            os.remove(self.discovery_file)
        except OSError:
            pass

    def write_discovery(self) -> None:
        if not self.server.isListening():
            return
        info = {
            "port": self.port,
            "token": self.token,
            "pid": os.getpid(),
            "bridge_version": BRIDGE_VERSION,
            "started": time.time(),
        }
        try:
            info.update(self.describe())
        except Exception:
            self.log(f"claude_bridge: describe failed: {traceback.format_exc()}")
        os.makedirs(os.path.dirname(self.discovery_file), exist_ok=True)
        tmp = self.discovery_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(info, fh, indent=2)
        os.replace(tmp, self.discovery_file)

    # ------------------------------------------------------------- scheduling

    def call_later(self, ms: int, fn: Callable[[], None]) -> None:
        """Run fn on the Qt event loop after ms milliseconds."""
        timer = QTimer(self)
        timer.setSingleShot(True)
        self._timers.add(timer)

        def fire() -> None:
            self._timers.discard(timer)
            timer.deleteLater()
            fn()

        timer.timeout.connect(self._guard(fire))
        timer.start(max(0, int(ms)))

    # ------------------------------------------------------------- sockets

    def _guard(self, fn: Callable[..., None]) -> Callable[..., None]:
        # An exception escaping a PyQt slot aborts the whole process (and MO2
        # with it), so every slot goes through here.
        def wrapped(*args: Any) -> None:
            try:
                fn(*args)
            except Exception:
                self.log(f"claude_bridge: error in slot: {traceback.format_exc()}")

        return wrapped

    def _on_new_connection(self) -> None:
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            if sock is None:
                return
            peer = sock.peerAddress()
            if not peer.isLoopback():
                sock.abort()
                continue
            self._buffers[sock] = bytearray()
            sock.readyRead.connect(self._guard(lambda s=sock: self._on_ready_read(s)))
            sock.disconnected.connect(self._guard(lambda s=sock: self._on_disconnected(s)))

    def _on_disconnected(self, sock: QTcpSocket) -> None:
        self._buffers.pop(sock, None)
        sock.deleteLater()

    def _send(self, sock: QTcpSocket, data: bytes) -> None:
        if sock in self._buffers and sock.state() == QAbstractSocket.SocketState.ConnectedState:
            sock.write(data)
            sock.flush()

    def _on_ready_read(self, sock: QTcpSocket) -> None:
        buf = self._buffers.get(sock)
        if buf is None:
            return
        buf.extend(bytes(sock.readAll()))
        if len(buf) > MAX_LINE_BYTES and b"\n" not in buf:
            self._send(sock, encode({"id": None, "ok": False, "error": "request too large"}))
            sock.disconnectFromHost()
            return
        while b"\n" in buf:
            idx = buf.index(b"\n")
            line = bytes(buf[:idx]).strip()
            del buf[: idx + 1]
            if line:
                handle_line(self.bridge, self.token, line, lambda data, s=sock: self._send(s, data), self.log)
