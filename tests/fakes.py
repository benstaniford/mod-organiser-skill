"""Stand-ins for MO2's `mobase` module and organizer, for tests outside MO2."""

from __future__ import annotations

import enum
import os
import types
from typing import Any, Callable


class ModState(enum.IntFlag):
    EXISTS = 1
    ACTIVE = 2
    ESSENTIAL = 4
    EMPTY = 8
    ENDORSED = 16
    VALID = 32
    ALTERNATE = 64


class PluginState(enum.IntEnum):
    MISSING = 0
    INACTIVE = 1
    ACTIVE = 2


class GuessedString:
    def __init__(self, value: str = ""):
        self.value = value

    def __str__(self) -> str:
        return self.value


class VersionInfo:
    def __init__(self, value: str = ""):
        self.value = value

    def canonicalString(self) -> str:
        return self.value


fake_mobase = types.SimpleNamespace(
    ModState=ModState, PluginState=PluginState, GuessedString=GuessedString, VersionInfo=VersionInfo
)


class FakeMod:
    def __init__(self, name: str, path: str, version: str = "1.0", nexus_id: int = 0):
        self._name, self._path, self._version, self._nexus = name, path, version, nexus_id

    def name(self) -> str:
        return self._name

    def absolutePath(self) -> str:
        return self._path

    def version(self) -> VersionInfo:
        return VersionInfo(self._version)

    def newestVersion(self) -> VersionInfo:
        return VersionInfo(self._version)

    def nexusId(self) -> int:
        return self._nexus

    def isSeparator(self) -> bool:
        return self._name.endswith("_separator")

    def isForeign(self) -> bool:
        return False

    def categories(self) -> list[str]:
        return []

    def gameName(self) -> str:
        return "SkyrimVR"

    def url(self) -> str:
        return ""

    def installationFile(self) -> str:
        return ""

    def notes(self) -> str:
        return ""

    def comments(self) -> str:
        return ""


class FakeModList:
    def __init__(self, org: "FakeOrganizer"):
        self.org = org
        self.order: list[str] = []  # lowest priority first
        self.active: set[str] = set()

    def allMods(self) -> list[str]:
        return list(self.order)

    def allModsByProfilePriority(self, profile: Any = None) -> list[str]:
        return list(self.order)

    def displayName(self, name: str) -> str:
        return name[: -len("_separator")] if name.endswith("_separator") else name

    def getMod(self, name: str) -> FakeMod | None:
        return self.org.mods.get(name)

    def priority(self, name: str) -> int:
        return self.order.index(name)

    def state(self, name: str) -> ModState:
        st = ModState.EXISTS | ModState.VALID
        if name in self.active:
            st |= ModState.ACTIVE
        return st

    def setActive(self, names: Any, active: bool) -> Any:
        names = [names] if isinstance(names, str) else list(names)
        for n in names:
            (self.active.add if active else self.active.discard)(n)
        return len(names)

    def setPriority(self, name: str, priority: int) -> bool:
        if name not in self.order or not 0 <= priority < len(self.order):
            return False
        self.order.remove(name)
        self.order.insert(priority, name)
        return True

    def renameMod(self, mod: FakeMod, name: str) -> FakeMod:
        old = mod.name()
        self.order[self.order.index(old)] = name
        if old in self.active:
            self.active.discard(old)
            self.active.add(name)
        mod._name = name
        self.org.mods[name] = self.org.mods.pop(old)
        return mod

    def removeMod(self, mod: FakeMod) -> bool:
        self.order.remove(mod.name())
        self.active.discard(mod.name())
        del self.org.mods[mod.name()]
        return True


class FakePluginList:
    def __init__(self) -> None:
        self.plugins: list[str] = []  # in priority order
        self.states: dict[str, PluginState] = {}
        self.master_map: dict[str, list[str]] = {}
        self.origins: dict[str, str] = {}

    def pluginNames(self) -> list[str]:
        return list(self.plugins)

    def state(self, name: str) -> PluginState:
        return self.states.get(name, PluginState.MISSING)

    def setState(self, name: str, state: PluginState) -> None:
        self.states[name] = state

    def priority(self, name: str) -> int:
        return self.plugins.index(name)

    def loadOrder(self, name: str) -> int:
        active = [p for p in self.plugins if self.states.get(p) == PluginState.ACTIVE]
        return active.index(name) if name in active else -1

    def setPriority(self, name: str, priority: int) -> bool:
        self.plugins.remove(name)
        self.plugins.insert(priority, name)
        return True

    def masters(self, name: str) -> list[str]:
        return self.master_map.get(name, [])

    def origin(self, name: str) -> str:
        return self.origins.get(name, "data")

    def isMasterFlagged(self, name: str) -> bool:
        return name.lower().endswith(".esm")

    def isLightFlagged(self, name: str) -> bool:
        return name.lower().endswith(".esl")


class FakeDownloadManager:
    def __init__(self) -> None:
        self.complete_cbs: list[Callable[[int], None]] = []
        self.failed_cbs: list[Callable[[int], None]] = []
        self.paths: dict[int, str] = {}
        self.started: list[list[str]] = []

    def onDownloadComplete(self, cb: Callable[[int], None]) -> bool:
        self.complete_cbs.append(cb)
        return True

    def onDownloadFailed(self, cb: Callable[[int], None]) -> bool:
        self.failed_cbs.append(cb)
        return True

    def downloadPath(self, dl_id: int) -> str:
        return self.paths.get(dl_id, "")

    def startDownloadURLs(self, urls: list[str]) -> int:
        self.started.append(list(urls))
        return len(self.started)

    def finish(self, dl_id: int, path: str, ok: bool = True) -> None:
        self.paths[dl_id] = path
        for cb in self.complete_cbs if ok else self.failed_cbs:
            cb(dl_id)


class FakeGame:
    def gameName(self) -> str:
        return "Skyrim VR"

    def gameShortName(self) -> str:
        return "SkyrimVR"

    def gameNexusName(self) -> str:
        return "skyrimspecialedition"

    def nexusGameID(self) -> int:
        return 1704

    def gameVersion(self) -> str:
        return "1.4.15"

    def executables(self) -> list[Any]:
        return []


class FakeOrganizer:
    """Mods live as real folders under `root/mods` so file-based handlers work."""

    def __init__(self, root: str):
        self.root = root
        self.mods: dict[str, FakeMod] = {}
        self._mod_list = FakeModList(self)
        self._plugin_list = FakePluginList()
        self._dm = FakeDownloadManager()
        self.vfs: dict[str, list[str]] = {}  # rel path (lower) -> origins
        self.install_result: str | None = None  # mod name installMod creates
        self.refreshed = 0
        self.refresh_saves: list[bool] = []
        self.plugin_settings: dict[tuple[str, str], Any] = {("Simple Installer", "silent"): False}
        self.silent_seen: list[Any] = []  # Simple Installer "silent" at each installMod
        for d in ("mods", "downloads", "overwrite"):
            os.makedirs(os.path.join(root, d), exist_ok=True)

    # helpers for tests
    def add_mod(self, name: str, files: dict[str, str] | None = None, active: bool = True, nexus_id: int = 0) -> FakeMod:
        path = os.path.join(self.root, "mods", name)
        os.makedirs(path, exist_ok=True)
        for rel, content in (files or {}).items():
            full = os.path.join(path, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w") as fh:
                fh.write(content)
        mod = FakeMod(name, path, nexus_id=nexus_id)
        self.mods[name] = mod
        self._mod_list.order.append(name)
        if active:
            self._mod_list.active.add(name)
        return mod

    def add_download(self, file: str, meta: dict[str, str] | None = None) -> str:
        path = os.path.join(self.root, "downloads", file)
        with open(path, "wb") as fh:
            fh.write(b"x" * 10)
        if meta is not None:
            with open(path + ".meta", "w") as fh:
                fh.write("[General]\n" + "".join(f"{k}={v}\n" for k, v in meta.items()))
        return path

    # IOrganizer surface
    def appVersion(self) -> VersionInfo:
        return VersionInfo("2.5.2")

    def basePath(self) -> str:
        return self.root

    def profileName(self) -> str:
        return "Default"

    def profilePath(self) -> str:
        return os.path.join(self.root, "profiles", "Default")

    def modsPath(self) -> str:
        return os.path.join(self.root, "mods")

    def downloadsPath(self) -> str:
        return os.path.join(self.root, "downloads")

    def overwritePath(self) -> str:
        return os.path.join(self.root, "overwrite")

    def managedGame(self) -> FakeGame:
        return FakeGame()

    def modList(self) -> FakeModList:
        return self._mod_list

    def pluginList(self) -> FakePluginList:
        return self._plugin_list

    def downloadManager(self) -> FakeDownloadManager:
        return self._dm

    def refresh(self, save_changes: bool = True) -> None:
        """Like MO2: plugins of active mods join the list (inactive), then plugins.txt
        is reloaded, which undoes any setState that was not written to disk."""
        if getattr(self, "_in_refresh_callbacks", False):
            return  # like MO2: a refresh requested from a refresh callback is dropped
        self.refreshed += 1
        self.refresh_saves.append(save_changes)
        pl = self._plugin_list
        for name in self._mod_list.order:
            if name not in self._mod_list.active:
                continue
            path = self.mods[name].absolutePath()
            for f in sorted(os.listdir(path)) if os.path.isdir(path) else []:
                if f.lower().endswith((".esp", ".esm", ".esl")) and f not in pl.plugins:
                    pl.plugins.append(f)
                    pl.states[f] = PluginState.INACTIVE
                    pl.origins[f] = name
        txt = os.path.join(self.profilePath(), "plugins.txt")
        if os.path.isfile(txt):
            with open(txt, encoding="utf-8") as fh:
                listed = {ln.strip().lstrip("*").lower(): ln.startswith("*") for ln in fh if ln.strip() and not ln.startswith("#")}
            for p in pl.plugins:
                if p.lower() in listed:
                    pl.states[p] = PluginState.ACTIVE if listed[p.lower()] else PluginState.INACTIVE
        callbacks, self._next_refresh = getattr(self, "_next_refresh", []), []
        self._in_refresh_callbacks = True
        try:
            for cb in callbacks:
                cb()
        finally:
            self._in_refresh_callbacks = False

    def onNextRefresh(self, callback: Callable[[], None], immediate_if_possible: bool = True) -> bool:
        self._next_refresh = getattr(self, "_next_refresh", []) + [callback]
        return True

    def createMod(self, name: GuessedString) -> FakeMod:
        return self.add_mod(str(name), active=False)

    def pluginSetting(self, plugin: str, key: str) -> Any:
        return self.plugin_settings.get((plugin, key))

    def setPluginSetting(self, plugin: str, key: str, value: Any) -> None:
        self.plugin_settings[(plugin, key)] = value

    def installMod(self, filename: str, name_suggestion: str = "") -> FakeMod | None:
        self.silent_seen.append(self.pluginSetting("Simple Installer", "silent"))
        if self.install_result is None:
            return None
        name = name_suggestion or self.install_result
        if name in self.mods:
            return self.mods[name]
        return self.add_mod(name, {"Plugin.esp": ""}, active=False)

    def getFileOrigins(self, filename: str) -> list[str]:
        return self.vfs.get(filename.lower(), [])

    def resolvePath(self, filename: str) -> str:
        origins = self.getFileOrigins(filename)
        return os.path.join(self.root, "mods", origins[0], filename) if origins else ""

    def listDirectories(self, directory: str) -> list[str]:
        prefix = directory.lower() + "\\" if directory else ""
        dirs = set()
        for rel in self.vfs:
            if rel.startswith(prefix):
                rest = rel[len(prefix) :]
                if "\\" in rest:
                    dirs.add(rest.split("\\", 1)[0])
        return sorted(dirs)

    def findFiles(self, directory: str, pattern: str) -> list[str]:
        prefix = directory.lower() + "\\" if directory else ""
        return [
            self.resolvePath(rel)
            for rel in self.vfs
            if rel.startswith(prefix) and "\\" not in rel[len(prefix) :]
        ]

    def startApplication(self, exe: str, args: list[str] = [], cwd: str = "", profile: str = "") -> int:
        return 42

    def waitForApplication(self, handle: int, refresh: bool = True) -> tuple[bool, int]:
        return (True, 0)
