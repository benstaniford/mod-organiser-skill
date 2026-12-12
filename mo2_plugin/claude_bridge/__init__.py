"""Claude Bridge: lets the `mo2` CLI (and so Claude) drive Mod Organizer 2.

Install by linking this folder into MO2's `plugins` directory (see
scripts/install.ps1). The server starts once MO2's main window is up and
stops when MO2 quits or the plugin is disabled in MO2's settings.
"""

from __future__ import annotations

import os

import mobase
from PyQt6.QtCore import QCoreApplication, qWarning
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMessageBox

from .handlers import BRIDGE_VERSION, Bridge, nexus_domain
from .server import BridgeServer


def _log(message: str) -> None:
    try:
        qWarning(message)
    except Exception:
        print(message)


class ClaudeBridgePlugin(mobase.IPluginTool):
    NAME = "Claude Bridge"

    def __init__(self) -> None:
        super().__init__()
        self._organizer: mobase.IOrganizer | None = None
        self._server: BridgeServer | None = None
        self._bridge: Bridge | None = None
        self._parent = None
        self._error = ""

    # ------------------------------------------------------------ IPlugin

    def init(self, organizer: mobase.IOrganizer) -> bool:
        self._organizer = organizer
        organizer.onUserInterfaceInitialized(lambda _window: self._safe_start())
        organizer.onProfileChanged(lambda _old, _new: self._refresh_discovery())
        organizer.onPluginEnabled(self.NAME, self._safe_start)
        organizer.onPluginDisabled(self.NAME, self._stop)
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._stop)
        return True

    def name(self) -> str:
        return self.NAME

    def localizedName(self) -> str:
        return self.tr("Claude Bridge")

    def author(self) -> str:
        return "mod-organiser-skill"

    def description(self) -> str:
        return self.tr(
            "Local server that lets the mo2 command-line tool (and Claude) list, install and "
            "manage mods and plugins. Listens on 127.0.0.1 only, with a per-session token."
        )

    def version(self) -> mobase.VersionInfo:
        return mobase.VersionInfo(BRIDGE_VERSION)

    def settings(self) -> list[mobase.PluginSetting]:
        return []

    # ------------------------------------------------------------ IPluginTool

    def displayName(self) -> str:
        return self.tr("Claude Bridge")

    def tooltip(self) -> str:
        return self.tr("Show the Claude Bridge status")

    def icon(self) -> QIcon:
        return QIcon()

    def setParentWidget(self, widget) -> None:
        self._parent = widget

    def display(self) -> None:
        running = self._server is not None and self._server.is_running()
        if running:
            text = (
                f"Claude Bridge {BRIDGE_VERSION} is running on 127.0.0.1:{self._server.port}.\n\n"
                f"Discovery file:\n{self._server.discovery_file}\n\n"
                "Try it from a terminal:  python -m mo2cli status"
            )
        else:
            text = f"Claude Bridge is not running.\n\n{self._error}".strip()
        box = QMessageBox(self._parent)
        box.setWindowTitle("Claude Bridge")
        box.setText(text)
        toggle = box.addButton("Stop server" if running else "Start server", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is toggle:
            if running:
                self._stop()
            else:
                self._safe_start()

    # ------------------------------------------------------------ server

    def _safe_start(self) -> None:
        try:
            self._start()
            self._error = ""
        except Exception as exc:
            self._error = f"Last error: {exc}"
            _log(f"claude_bridge: failed to start: {exc!r}")

    def _start(self) -> None:
        org = self._organizer
        if org is None or not org.isPluginEnabled(self.NAME):
            return
        if self._server is not None and self._server.is_running():
            return
        if self._bridge is None:
            # One Bridge for the life of MO2: download signal handlers cannot be
            # unregistered, so they are attached exactly once.
            self._bridge = Bridge(org, mobase, self._call_later)
            self._bridge.attach_signals()
        self._server = BridgeServer(self._bridge, self._describe, _log)
        self._server.start()

    def _call_later(self, ms: int, fn) -> None:
        if self._server is not None:
            self._server.call_later(ms, fn)

    def _stop(self) -> None:
        if self._server is not None:
            try:
                self._server.stop()
            except Exception as exc:
                _log(f"claude_bridge: stop failed: {exc!r}")
        self._server = None

    def _refresh_discovery(self) -> None:
        if self._server is not None:
            try:
                self._server.write_discovery()
            except Exception as exc:
                _log(f"claude_bridge: discovery update failed: {exc!r}")

    def _describe(self) -> dict:
        org = self._organizer
        base = org.basePath()
        game = org.managedGame()
        return {
            "instance": os.path.basename(os.path.normpath(base)),
            "base_path": base,
            "profile": org.profileName(),
            "game": game.gameName() if game else "",
            "nexus_domain": nexus_domain(game) if game else "",
        }

    def tr(self, text: str) -> str:
        return QCoreApplication.translate("ClaudeBridgePlugin", text)


def createPlugin() -> mobase.IPlugin:
    return ClaudeBridgePlugin()
