"""Request handlers for the Claude Bridge.

Everything here is Qt-free so it can be unit tested against a fake organizer.
`Bridge` takes the MO2 organizer, the `mobase` module and a `call_later(ms, fn)`
scheduler. Each public method is exposed under a dotted name (see METHODS).

A handler returns a JSON-serialisable result, raises BridgeError for a
user-facing failure, or returns a Deferred for operations that finish later
(downloads, installs, waiting for a program).
"""

from __future__ import annotations

import configparser
import fnmatch
import os
import time
from typing import Any, Callable

BRIDGE_VERSION = "0.1.0"

PLUGIN_EXTS = (".esp", ".esm", ".esl")
ARCHIVE_EXTS = (".7z", ".zip", ".rar", ".fomod", ".001")
IGNORED_DOWNLOAD_EXTS = (".meta", ".unfinished", ".part", ".tmp")

# How long `install` waits for MO2's post-install refresh before giving up on
# enabling the new plugins, and how many refreshes it tries.
INSTALL_REFRESH_TIMEOUT_MS = 60_000
INSTALL_REFRESH_ATTEMPTS = 3
# MO2's Simple Installer skips its "Quick Install" dialog when this setting is on.
SIMPLE_INSTALLER = "Simple Installer"

INSTALL_CANCELLED = (
    "installation was cancelled or failed (check MO2's window). If MO2 asked "
    "'No category found ... proceed without setting a category?', answering No "
    "cancels the install: run it again and answer Yes (the category only affects "
    "MO2's filter pane)."
)

# Games whose MO2 plugin reports no Nexus domain but whose mods live in another one.
NEXUS_DOMAIN_FALLBACK = {"skyrimvr": "skyrimspecialedition", "fallout4vr": "fallout4"}


def nexus_domain(game: Any) -> str:
    domain = _safe(lambda: game.gameNexusName(), "") or ""
    if not domain:
        short = (_safe(lambda: game.gameShortName(), "") or "").lower()
        domain = NEXUS_DOMAIN_FALLBACK.get(short, "")
    return domain


class BridgeError(Exception):
    """An error reported back to the CLI as {"ok": false, "error": ...}."""


# MO2 writes modlist.txt ~200 ms after a change; let that land before removing a mod.
REMOVE_SETTLE_MS = 1500


class Deferred:
    """A result that arrives later. The server waits on it before replying."""

    def __init__(self) -> None:
        self.done = False
        self.ok: bool | None = None
        self.value: Any = None
        self._callbacks: list[Callable[["Deferred"], None]] = []

    def resolve(self, value: Any) -> None:
        self._finish(True, value)

    def reject(self, message: str) -> None:
        self._finish(False, message)

    def add_callback(self, cb: Callable[["Deferred"], None]) -> None:
        if self.done:
            cb(self)
        else:
            self._callbacks.append(cb)

    def _finish(self, ok: bool, value: Any) -> None:
        if self.done:
            return
        self.done, self.ok, self.value = True, ok, value
        callbacks, self._callbacks = self._callbacks, []
        for cb in callbacks:
            cb(self)


# --------------------------------------------------------------------------- helpers


def _safe(fn: Callable[[], Any], default: Any = None) -> Any:
    try:
        return fn()
    except Exception:
        return default


def _version_str(v: Any) -> str:
    if v is None:
        return ""
    for attr in ("canonicalString", "displayString"):
        s = _safe(lambda: getattr(v, attr)())
        if s:
            return str(s)
    return str(v) if not hasattr(v, "canonicalString") else ""


def _flag(value: Any, flag: Any) -> bool:
    try:
        return bool(int(value) & int(flag))
    except Exception:
        try:
            return bool(value & flag)
        except Exception:
            return False


def _strip_qt_value(value: str) -> str:
    value = value.strip()
    if value.startswith("@ByteArray(") and value.endswith(")"):
        value = value[len("@ByteArray(") : -1]
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        value = value[1:-1]
    return value.replace("\\\\", "\\").replace('\\"', '"')


def read_meta(path: str) -> dict[str, str]:
    """Read an MO2 .meta file (QSettings ini). Returns {} if missing/broken."""
    if not os.path.isfile(path):
        return {}
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str  # keep key case
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            parser.read_file(fh)
    except Exception:
        return {}
    if not parser.has_section("General"):
        return {}
    return {k: _strip_qt_value(v) for k, v in parser.items("General")}


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except Exception:
        return default


def _truthy(value: Any) -> bool:
    return str(value).strip().lower() in ("true", "1", "yes")


# --------------------------------------------------------------------------- bridge


class Bridge:
    def __init__(self, organizer: Any, mobase: Any, call_later: Callable[[int, Callable[[], None]], None]):
        self.org = organizer
        self.mobase = mobase
        self.call_later = call_later
        self.busy: str | None = None
        # MO2 updates file origins (the VFS view) only on a refresh, so after a
        # mod is moved or toggled the vfs.* answers are stale until then.
        self._vfs_stale = False
        self._event_seq = 0
        self._download_events: list[dict[str, Any]] = []
        self._download_waiters: list[tuple[Callable[[dict[str, Any]], bool], Deferred]] = []
        self.methods: dict[str, Callable[[dict[str, Any]], Any]] = {
            "ping": self.ping,
            "status": self.status,
            "refresh": self.refresh,
            "mods.list": self.mods_list,
            "mods.info": self.mods_info,
            "mods.set_active": self.mods_set_active,
            "mods.set_priority": self.mods_set_priority,
            "mods.rename": self.mods_rename,
            "mods.remove": self.mods_remove,
            "mods.create_separator": self.mods_create_separator,
            "plugins.list": self.plugins_list,
            "plugins.set_active": self.plugins_set_active,
            "plugins.set_priority": self.plugins_set_priority,
            "plugins.missing_masters": self.plugins_missing_masters,
            "downloads.list": self.downloads_list,
            "downloads.start": self.downloads_start,
            "downloads.wait": self.downloads_wait,
            "install": self.install,
            "vfs.origin": self.vfs_origin,
            "vfs.ls": self.vfs_ls,
            "vfs.conflicts": self.vfs_conflicts,
            "executables.list": self.executables_list,
            "run": self.run,
        }

    # ---------------------------------------------------------------- dispatch

    def dispatch(self, method: str, params: dict[str, Any] | None) -> Any:
        fn = self.methods.get(method)
        if fn is None:
            raise BridgeError(f"unknown method '{method}'. Known: {', '.join(sorted(self.methods))}")
        return fn(params or {})

    def attach_signals(self) -> None:
        """Hook MO2 download signals so `downloads.wait` sees every completion,
        including nxm downloads started from the browser."""
        dm = self.org.downloadManager()
        dm.onDownloadComplete(lambda i: self.on_download_event(i, "complete"))
        dm.onDownloadFailed(lambda i: self.on_download_event(i, "failed"))

    # ---------------------------------------------------------------- basics

    def ping(self, p: dict[str, Any]) -> dict[str, Any]:
        return {"pong": True, "bridge_version": BRIDGE_VERSION}

    def status(self, p: dict[str, Any]) -> dict[str, Any]:
        org = self.org
        game = _safe(org.managedGame)
        mod_names = list(_safe(lambda: org.modList().allModsByProfilePriority(), []) or [])
        ml = org.modList()
        active_mods = sum(1 for n in mod_names if _flag(_safe(lambda n=n: ml.state(n), 0), self.mobase.ModState.ACTIVE))
        pl = org.pluginList()
        plugin_names = list(_safe(pl.pluginNames, []) or [])
        active_plugins = sum(1 for n in plugin_names if self._plugin_active(n))
        base = _safe(org.basePath, "") or ""
        return {
            "bridge_version": BRIDGE_VERSION,
            "mo2_version": _version_str(_safe(org.appVersion)),
            "instance": os.path.basename(os.path.normpath(base)) if base else "",
            "base_path": base,
            "profile": _safe(org.profileName, ""),
            "game": {
                "name": _safe(lambda: game.gameName(), ""),
                "short_name": _safe(lambda: game.gameShortName(), ""),
                "nexus_domain": nexus_domain(game),
                "nexus_game_id": _safe(lambda: game.nexusGameID(), 0),
                "directory": _safe(lambda: game.gameDirectory().absolutePath(), ""),
                "data_directory": _safe(lambda: game.dataDirectory().absolutePath(), ""),
                "version": _safe(lambda: game.gameVersion(), ""),
            },
            "paths": {
                "mods": _safe(org.modsPath, ""),
                "downloads": _safe(org.downloadsPath, ""),
                "overwrite": _safe(org.overwritePath, ""),
                "profile": _safe(org.profilePath, ""),
            },
            "counts": {
                "mods": len(mod_names),
                "mods_active": active_mods,
                "plugins": len(plugin_names),
                "plugins_active": active_plugins,
            },
            "busy": self.busy,
            "download_event_seq": self._event_seq,
        }

    def refresh(self, p: dict[str, Any]) -> dict[str, Any]:
        self.org.refresh(bool(p.get("save", True)))
        self._vfs_stale = False
        return {"refreshed": True, "saved": bool(p.get("save", True))}

    # ---------------------------------------------------------------- mods

    def _resolve_mod(self, name: str) -> str:
        if not name:
            raise BridgeError("mod name is required")
        names = list(self.org.modList().allMods())
        if name in names:
            return name
        lowered = {n.lower(): n for n in names}
        if name.lower() in lowered:
            return lowered[name.lower()]
        # allow the separator display name
        sep = name.lower() + "_separator"
        if sep in lowered:
            return lowered[sep]
        close = [n for n in names if name.lower() in n.lower()][:10]
        hint = f" Did you mean: {', '.join(close)}?" if close else ""
        raise BridgeError(f"no mod named '{name}'.{hint}")

    def _mod_plugin_files(self, mod: Any) -> list[str]:
        path = _safe(mod.absolutePath, "") or ""
        if not path or not os.path.isdir(path):
            return []
        return sorted(f for f in os.listdir(path) if f.lower().endswith(PLUGIN_EXTS))

    def _mod_summary(self, name: str) -> dict[str, Any]:
        ml = self.org.modList()
        mod = _safe(lambda: ml.getMod(name))
        state = _safe(lambda: ml.state(name), 0)
        ms = self.mobase.ModState
        separator = bool(_safe(lambda: mod.isSeparator(), False)) if mod else name.endswith("_separator")
        return {
            "name": name,
            "display_name": (name[: -len("_separator")] if separator and name.endswith("_separator")
                             else _safe(lambda: ml.displayName(name), name) or name),
            "priority": _safe(lambda: ml.priority(name), -1),
            "active": _flag(state, ms.ACTIVE),
            "separator": separator,
            "foreign": bool(_safe(lambda: mod.isForeign(), False)) if mod else False,
            "valid": _flag(state, ms.VALID),
            "empty": _flag(state, ms.EMPTY),
            "version": _version_str(_safe(lambda: mod.version())) if mod else "",
            "nexus_id": _safe(lambda: mod.nexusId(), 0) if mod else 0,
        }

    def _mods_by_priority(self) -> list[str]:
        ml = self.org.modList()
        try:
            return list(ml.allModsByProfilePriority())
        except Exception:
            # MO2's priority index can be stale right after a removal, until it refreshes.
            names = list(ml.allMods())
            return sorted(names, key=lambda n: _safe(lambda: ml.priority(n), 1 << 30))

    def mods_list(self, p: dict[str, Any]) -> list[dict[str, Any]]:
        names = self._mods_by_priority()
        pattern = (p.get("filter") or "").lower()
        state = p.get("state", "all")
        out = []
        for name in names:
            if pattern and not (fnmatch.fnmatch(name.lower(), pattern) or pattern in name.lower()):
                continue
            info = self._mod_summary(name)
            if state == "active" and not info["active"]:
                continue
            if state == "inactive" and (info["active"] or info["separator"]):
                continue
            if not p.get("separators", True) and info["separator"]:
                continue
            out.append(info)
        return out

    def mods_info(self, p: dict[str, Any]) -> dict[str, Any]:
        name = self._resolve_mod(p.get("name", ""))
        mod = self.org.modList().getMod(name)
        info = self._mod_summary(name)
        path = _safe(mod.absolutePath, "") or ""
        file_count = 0
        if path and os.path.isdir(path):
            for _root, _dirs, files in os.walk(path):
                file_count += len(files)
        info.update(
            {
                "path": path,
                "plugins": self._mod_plugin_files(mod),
                "file_count": file_count,
                "newest_version": _version_str(_safe(lambda: mod.newestVersion())),
                "categories": list(_safe(mod.categories, []) or []),
                "game": _safe(mod.gameName, ""),
                "url": _safe(mod.url, ""),
                "installation_file": _safe(mod.installationFile, ""),
                "notes": _safe(mod.notes, ""),
                "comments": _safe(mod.comments, ""),
            }
        )
        return info

    def mods_set_active(self, p: dict[str, Any]) -> dict[str, Any]:
        names = [self._resolve_mod(n) for n in p.get("names", [])]
        if not names:
            raise BridgeError("no mod names given")
        active = bool(p.get("active", True))
        self.org.modList().setActive(names, active)
        self._vfs_stale = True
        return {"names": names, "active": active}

    def mods_set_priority(self, p: dict[str, Any]) -> dict[str, Any]:
        name = self._resolve_mod(p.get("name", ""))
        priority = int(p["priority"])
        ml = self.org.modList()
        if not ml.setPriority(name, priority):
            raise BridgeError(f"MO2 refused to move '{name}' to priority {priority}")
        self._vfs_stale = True
        return {"name": name, "priority": _safe(lambda: ml.priority(name), priority)}

    def mods_rename(self, p: dict[str, Any]) -> dict[str, Any]:
        name = self._resolve_mod(p.get("name", ""))
        new_name = (p.get("new_name") or "").strip()
        if not new_name:
            raise BridgeError("new name is required")
        ml = self.org.modList()
        renamed = ml.renameMod(ml.getMod(name), new_name)
        if renamed is None:
            raise BridgeError(f"MO2 could not rename '{name}' to '{new_name}'")
        # Read the name before refreshing: the refresh can free the mod object,
        # and touching it afterwards crashes MO2.
        renamed_name = renamed.name()
        self._vfs_stale = True
        self.org.refresh(True)
        return {"old_name": name, "name": renamed_name}

    def mods_remove(self, p: dict[str, Any]) -> Deferred:
        name = self._resolve_mod(p.get("name", ""))
        ml = self.org.modList()
        # IModList.removeMod shrinks MO2's mod collection but leaves the profile's
        # per-index state stale until a refresh rebuilds it. Any mod-list save in that
        # window fails ("invalid mod index") or, via refresh(True), scrambles the list
        # and crashed MO2. MO2 saves the mod list ~200 ms after each change, so disable
        # the mod (as MO2's Remove button does), wait for that save and any pending one
        # to land, then remove and refresh without saving.
        ml.setActive(name, False)
        d = Deferred()

        def remove() -> None:
            try:
                mod = ml.getMod(name)
                if mod is None:
                    d.reject(f"mod '{name}' disappeared before it could be removed")
                    return
                if not ml.removeMod(mod):
                    d.reject(f"MO2 could not remove '{name}'")
                    return
                self.org.refresh(False)
                d.resolve({"removed": name})
            except Exception as exc:  # runs from a Qt timer: never let it escape
                d.reject(f"removing '{name}' failed: {exc}")

        self.call_later(REMOVE_SETTLE_MS, remove)
        return d

    def mods_create_separator(self, p: dict[str, Any]) -> dict[str, Any]:
        label = (p.get("name") or "").strip()
        if not label:
            raise BridgeError("separator name is required")
        dir_name = label if label.endswith("_separator") else label + "_separator"
        if dir_name.lower() in (n.lower() for n in self.org.modList().allMods()):
            raise BridgeError(f"separator '{label}' already exists")
        mod = self.org.createMod(self.mobase.GuessedString(dir_name))
        if mod is None:
            raise BridgeError(f"MO2 could not create separator '{label}'")
        name = mod.name()
        priority = p.get("priority")
        d = Deferred()

        def placed() -> None:
            # The new mod only joins the mod list once MO2's refresh completes.
            try:
                ml = self.org.modList()
                if priority is not None:
                    ml.setPriority(name, int(priority))
                d.resolve({"name": name, "priority": _safe(lambda: ml.priority(name), -1)})
            except Exception as exc:
                d.reject(f"separator created but could not be moved: {exc}")

        self.org.onNextRefresh(placed, False)
        self.org.refresh(True)
        return d

    # ---------------------------------------------------------------- plugins

    def _plugin_active(self, name: str) -> bool:
        st = _safe(lambda: self.org.pluginList().state(name))
        return st is not None and st == self.mobase.PluginState.ACTIVE

    def _resolve_plugin(self, name: str) -> str:
        names = list(self.org.pluginList().pluginNames())
        lowered = {n.lower(): n for n in names}
        if name.lower() in lowered:
            return lowered[name.lower()]
        close = [n for n in names if name.lower() in n.lower()][:10]
        hint = f" Did you mean: {', '.join(close)}?" if close else ""
        raise BridgeError(f"no plugin named '{name}'.{hint}")

    def _plugin_info(self, name: str, present: dict[str, bool]) -> dict[str, Any]:
        pl = self.org.pluginList()
        st = _safe(lambda: pl.state(name))
        ps = self.mobase.PluginState
        state = "active" if st == ps.ACTIVE else "inactive" if st == ps.INACTIVE else "missing"
        masters = list(_safe(lambda: pl.masters(name), []) or [])
        missing = [m for m in masters if m.lower() not in present]
        inactive = [m for m in masters if m.lower() in present and not present[m.lower()]]
        return {
            "name": name,
            "state": state,
            "priority": _safe(lambda: pl.priority(name), -1),
            "load_order": _safe(lambda: pl.loadOrder(name), -1),
            "master_flag": bool(_safe(lambda: pl.isMasterFlagged(name), False)),
            "light_flag": bool(_safe(lambda: pl.isLightFlagged(name), False)),
            "origin": _safe(lambda: pl.origin(name), ""),
            "masters": masters,
            "missing_masters": missing,
            "inactive_masters": inactive,
        }

    def _present_plugins(self) -> dict[str, bool]:
        return {n.lower(): self._plugin_active(n) for n in self.org.pluginList().pluginNames()}

    def plugins_list(self, p: dict[str, Any]) -> list[dict[str, Any]]:
        present = self._present_plugins()
        pattern = (p.get("filter") or "").lower()
        state = p.get("state", "all")
        out = []
        for name in self.org.pluginList().pluginNames():
            if pattern and not (fnmatch.fnmatch(name.lower(), pattern) or pattern in name.lower()):
                continue
            info = self._plugin_info(name, present)
            if state in ("active", "inactive") and info["state"] != state:
                continue
            out.append(info)
        out.sort(key=lambda i: i["priority"])
        return out

    def plugins_set_active(self, p: dict[str, Any]) -> dict[str, Any]:
        names = [self._resolve_plugin(n) for n in p.get("names", [])]
        if not names:
            raise BridgeError("no plugin names given")
        active = bool(p.get("active", True))
        saved = self._set_plugin_states({n: active for n in names})
        return {"names": names, "active": active, "saved": saved}

    def _set_plugin_states(self, wanted: dict[str, bool]) -> bool:
        """Set plugin states in MO2 and write them to the profile's plugins.txt.

        IPluginList.setState only changes MO2's in-memory list: nothing saves it,
        and the next refresh reloads plugins.txt and undoes it. So the bridge
        updates plugins.txt itself. MO2's own later saves write the same state.
        Returns False if there was no plugins.txt to update.
        """
        pl = self.org.pluginList()
        ps = self.mobase.PluginState
        was_active = {n: self._plugin_active(n) for n in wanted}
        for n, active in wanted.items():
            pl.setState(n, ps.ACTIVE if active else ps.INACTIVE)
        path = os.path.join(_safe(self.org.profilePath, "") or "", "plugins.txt")
        if not os.path.isfile(path):
            return False
        with open(path, "rb") as fh:
            raw = fh.read()
        newline = "\r\n" if b"\r\n" in raw else "\n"
        lines = raw.decode("utf-8", errors="surrogateescape").splitlines()
        index = {line.lstrip("*").strip().lower(): i for i, line in enumerate(lines)
                 if line.strip() and not line.startswith("#")}
        for n, active in wanted.items():
            i = index.get(n.lower())
            if i is not None:
                lines[i] = ("*" if active else "") + lines[i].lstrip("*")
            elif active and not was_active[n]:
                # A plugin MO2 hasn't written yet. Plugins that were already
                # active but unlisted are the game's own masters: leave them out.
                lines.append("*" + n)
        tmp = path + ".claude-tmp"
        with open(tmp, "wb") as fh:
            fh.write((newline.join(lines) + newline).encode("utf-8", errors="surrogateescape"))
        os.replace(tmp, path)
        return True

    def plugins_set_priority(self, p: dict[str, Any]) -> dict[str, Any]:
        name = self._resolve_plugin(p.get("name", ""))
        priority = int(p["priority"])
        pl = self.org.pluginList()
        if not pl.setPriority(name, priority):
            raise BridgeError(f"MO2 refused to move '{name}' to priority {priority}")
        return {"name": name, "priority": _safe(lambda: pl.priority(name), priority)}

    def plugins_missing_masters(self, p: dict[str, Any]) -> list[dict[str, Any]]:
        present = self._present_plugins()
        problems = []
        for name in self.org.pluginList().pluginNames():
            if not present.get(name.lower()):
                continue
            info = self._plugin_info(name, present)
            if info["missing_masters"] or info["inactive_masters"]:
                problems.append(
                    {
                        "plugin": name,
                        "origin": info["origin"],
                        "missing_masters": info["missing_masters"],
                        "inactive_masters": info["inactive_masters"],
                    }
                )
        return problems

    # ---------------------------------------------------------------- downloads

    def _download_record(self, path: str) -> dict[str, Any]:
        meta = read_meta(path + ".meta")
        try:
            st = os.stat(path)
            size, mtime = st.st_size, st.st_mtime
        except OSError:
            size, mtime = 0, 0.0
        return {
            "file": os.path.basename(path),
            "path": path,
            "size": size,
            "modified": mtime,
            "mod_name": meta.get("modName", ""),
            "name": meta.get("name", ""),
            "version": meta.get("version", ""),
            "nexus_id": _int(meta.get("modID")),
            "file_id": _int(meta.get("fileID")),
            "game": meta.get("gameName", ""),
            "installed": _truthy(meta.get("installed", "")),
            "uninstalled": _truthy(meta.get("uninstalled", "")),
            "removed": _truthy(meta.get("removed", "")),
        }

    def _download_files(self) -> list[str]:
        root = self.org.downloadsPath()
        if not root or not os.path.isdir(root):
            return []
        out = []
        for f in os.listdir(root):
            full = os.path.join(root, f)
            if os.path.isfile(full) and not f.lower().endswith(IGNORED_DOWNLOAD_EXTS):
                out.append(full)
        return out

    def downloads_list(self, p: dict[str, Any]) -> dict[str, Any]:
        records = [self._download_record(f) for f in self._download_files()]
        records = [r for r in records if not r["removed"]]
        if p.get("not_installed"):
            records = [r for r in records if not r["installed"]]
        pattern = (p.get("filter") or "").lower()
        if pattern:
            records = [r for r in records if pattern in r["file"].lower() or pattern in r["mod_name"].lower()]
        records.sort(key=lambda r: r["modified"], reverse=True)
        return {"downloads": records, "event_seq": self._event_seq, "recent_events": self._download_events[-20:]}

    def downloads_start(self, p: dict[str, Any]) -> dict[str, Any]:
        urls = [u for u in p.get("urls", []) if u]
        if not urls:
            raise BridgeError("no URLs given")
        dl_id = self.org.downloadManager().startDownloadURLs(urls)
        return {"id": dl_id}

    def on_download_event(self, dl_id: int, status: str) -> None:
        """MO2 calls this from its download manager: never let an exception
        escape back into MO2."""
        try:
            self._on_download_event(dl_id, status)
        except Exception:
            pass

    def _on_download_event(self, dl_id: int, status: str) -> None:
        path = _safe(lambda: self.org.downloadManager().downloadPath(dl_id), "") or ""
        self._event_seq += 1
        event: dict[str, Any] = {"seq": self._event_seq, "id": dl_id, "status": status, "time": time.time()}
        if path:
            event.update(self._download_record(path))
        self._download_events.append(event)
        del self._download_events[:-200]
        for pred, d in list(self._download_waiters):
            if not d.done and pred(event):
                self._download_waiters.remove((pred, d))
                if status == "complete":
                    d.resolve(event)
                else:
                    d.reject(f"download {dl_id} failed: {event.get('file') or path}")
        self._download_waiters = [(pr, d) for pr, d in self._download_waiters if not d.done]

    def downloads_wait(self, p: dict[str, Any]) -> Any:
        """Wait for a download to finish.

        Selectors (first match wins):
          id        - an id from downloads.start
          nexus_id  - a Nexus mod id (optionally file_id); returns at once if a
                      matching completed archive is already in the downloads dir
          since     - any download completing after event seq `since`
          (none)    - the next download that completes from now
        """
        timeout = float(p.get("timeout", 600))
        if p.get("id") is not None:
            want = int(p["id"])
            for ev in reversed(self._download_events):
                if ev["id"] == want:
                    return ev if ev["status"] == "complete" else self._raise_failed(ev)
            pred: Callable[[dict[str, Any]], bool] = lambda ev: ev["id"] == want
        elif p.get("nexus_id"):
            nexus_id, file_id = int(p["nexus_id"]), int(p.get("file_id") or 0)

            def pred(ev: dict[str, Any]) -> bool:
                return ev.get("nexus_id") == nexus_id and (not file_id or ev.get("file_id") == file_id)

            if not p.get("fresh"):
                existing = [
                    r for r in (self._download_record(f) for f in self._download_files())
                    if not r["removed"] and pred(r)
                ]
                if existing:
                    existing.sort(key=lambda r: r["modified"], reverse=True)
                    return dict(existing[0], status="complete", already_present=True)
        else:
            since = int(p["since"]) if p.get("since") is not None else self._event_seq
            for ev in self._download_events:
                if ev["seq"] > since:
                    return ev if ev["status"] == "complete" else self._raise_failed(ev)
            pred = lambda ev: ev["seq"] > since

        d = Deferred()
        self._download_waiters.append((pred, d))
        self.call_later(int(timeout * 1000), lambda: d.reject(f"timed out after {timeout:.0f}s waiting for download"))
        return d

    @staticmethod
    def _raise_failed(ev: dict[str, Any]) -> Any:
        raise BridgeError(f"download {ev['id']} failed: {ev.get('file', '')}")

    # ---------------------------------------------------------------- install

    def _resolve_archive(self, archive: str) -> str:
        if not archive:
            raise BridgeError("archive is required")
        if os.path.isabs(archive):
            if os.path.isfile(archive):
                return archive
            raise BridgeError(f"archive not found: {archive}")
        root = self.org.downloadsPath()
        candidate = os.path.join(root, archive)
        if os.path.isfile(candidate):
            return candidate
        files = self._download_files()
        lowered = {os.path.basename(f).lower(): f for f in files}
        if archive.lower() in lowered:
            return lowered[archive.lower()]
        matches = [f for f in files if archive.lower() in os.path.basename(f).lower()]
        if len(matches) == 1:
            return matches[0]
        if matches:
            names = ", ".join(os.path.basename(m) for m in matches[:10])
            raise BridgeError(f"'{archive}' matches several downloads: {names}")
        raise BridgeError(f"no download matching '{archive}' in {root}")

    def install(self, p: dict[str, Any]) -> Deferred:
        if self.busy:
            raise BridgeError(f"MO2 bridge is busy ({self.busy}); try again when it finishes")
        path = self._resolve_archive(p.get("archive", ""))
        name = p.get("name") or ""
        enable = bool(p.get("enable", True))
        quiet = not p.get("interactive", False)
        ml = self.org.modList()
        before = set(ml.allMods())
        d = Deferred()

        def done() -> None:
            self.busy = None

        def run() -> None:
            self.busy = f"installing {os.path.basename(path)}"
            try:
                plugins_before = {n.lower() for n in self.org.pluginList().pluginNames()}
                mod = self._install_mod(path, name, quiet)
                if mod is None:
                    d.reject(INSTALL_CANCELLED)
                    done()
                    return
                mod_name = mod.name()
                result = {
                    "mod": mod_name,
                    "archive": path,
                    "new": mod_name not in before,
                    "enabled": enable,
                    "priority": _safe(lambda: ml.priority(mod_name), -1),
                    "path": _safe(mod.absolutePath, ""),
                    "plugins": self._mod_plugin_files(mod),
                    "version": _version_str(_safe(mod.version)),
                    "plugins_enabled": [],
                    "plugins_not_found": [],
                }
            except Exception as exc:  # never let an exception escape into Qt
                d.reject(f"install failed: {exc}")
                done()
                return
            if not enable:
                d.resolve(result)
                done()
                return
            self._activate_after_refresh(result, plugins_before, d, done)

        self.call_later(0, run)
        return d

    def _install_mod(self, path: str, name: str, quiet: bool) -> Any:
        """Call `installMod`. With `quiet`, MO2's Simple Installer is switched to
        silent for this one call, so a plain archive installs without the Quick
        Install dialog. Wizards (FOMOD, BAIN) still show. The user's own setting
        is restored as soon as `installMod` returns, so installs started from
        MO2's window are unaffected."""
        if not quiet:
            return self.org.installMod(path, name)
        prev = _safe(lambda: self.org.pluginSetting(SIMPLE_INSTALLER, "silent"), None)
        try:
            self.org.setPluginSetting(SIMPLE_INSTALLER, "silent", True)
        except Exception:
            return self.org.installMod(path, name)  # no Simple Installer: just install
        try:
            return self.org.installMod(path, name)
        finally:
            try:
                was_on = prev.strip().lower() == "true" if isinstance(prev, str) else bool(prev)
                self.org.setPluginSetting(SIMPLE_INSTALLER, "silent", was_on)
            except Exception:
                pass

    def _activate_after_refresh(
        self, result: dict[str, Any], plugins_before: set[str], d: Deferred, done: Callable[[], None]
    ) -> None:
        """Enable the installed mod once MO2's post-install refresh has finished.

        Activating a mod makes MO2 enable its plugins and add its files to the
        directory structure at once. During the refresh MO2 runs after an install
        the new mod is not registered yet, so activating it then fails with
        "Plugin not found" and "invalid origin name" error dialogs.
        """
        state = {"activated": False}

        def activate() -> None:
            if d.done:
                return
            state["activated"] = True
            try:
                self.org.modList().setActive(result["mod"], True)
            except Exception as exc:
                d.reject(f"installed '{result['mod']}' but could not enable it: {exc}")
                done()
                return
            if result["plugins"]:
                # Leave MO2's refresh callback first: a refresh requested from
                # inside it is dropped, so the next callback would never come.
                self.call_later(0, lambda: self._enable_new_plugins_after_refresh(result, plugins_before, d, done))
            else:
                self._vfs_stale = True
                d.resolve(result)
                done()

        def timed_out() -> None:
            if not d.done and not state["activated"]:
                result["enabled"] = False
                result["plugins_not_found"] = [f for f in result["plugins"] if f.lower() not in plugins_before]
                result["warning"] = (
                    "MO2 did not finish refreshing in time, so the mod was left disabled; "
                    "enable it with `mods enable`, then its plugins with `plugins enable`"
                )
                d.resolve(result)
                done()

        self.org.onNextRefresh(activate, False)
        self.org.refresh(True)
        self.call_later(INSTALL_REFRESH_TIMEOUT_MS, timed_out)

    def _enable_new_plugins_after_refresh(
        self, result: dict[str, Any], plugins_before: set[str], d: Deferred, done: Callable[[], None]
    ) -> None:
        """Enable the plugins an install added, once MO2's plugin list knows them.

        The new mod's plugins only join the plugin list after MO2's asynchronous
        refresh. Enabling them earlier fails with "Plugin not found". Plugins that
        were already in the list (a reinstall) keep their current state.
        """
        new_files = [f for f in result["plugins"] if f.lower() not in plugins_before]
        attempts = [0]

        def finish() -> None:
            try:
                names = {n.lower(): n for n in self.org.pluginList().pluginNames()}
                missing = [f for f in new_files if f.lower() not in names]
                if missing and attempts[0] < INSTALL_REFRESH_ATTEMPTS:
                    attempts[0] += 1
                    self.call_later(0, request_refresh)  # not from inside the callback
                    return
                found = [names[f.lower()] for f in new_files if f.lower() in names]
                if found:
                    self._set_plugin_states({n: True for n in found})
                result["plugins_enabled"] = found
                result["plugins_not_found"] = missing
                result["priority"] = _safe(lambda: self.org.modList().priority(result["mod"]), result["priority"])
                self._vfs_stale = False
                d.resolve(result)
            except Exception as exc:
                d.reject(f"installed '{result['mod']}' but could not enable its plugins: {exc}")
            finally:
                if d.done:
                    done()

        def request_refresh() -> None:
            self.org.onNextRefresh(finish, False)
            self.org.refresh(True)

        def timed_out() -> None:
            if not d.done:
                result["plugins_not_found"] = new_files
                result["warning"] = "MO2 did not finish refreshing in time; enable the plugins with `plugins enable`"
                d.resolve(result)
                done()

        self.org.onNextRefresh(finish, False)
        self.org.refresh(True)
        self.call_later(INSTALL_REFRESH_TIMEOUT_MS, timed_out)

    # ---------------------------------------------------------------- vfs

    @staticmethod
    def _norm_rel(path: str) -> str:
        return path.replace("/", "\\").strip("\\")

    def _with_fresh_vfs(self, compute: Callable[[], Any]) -> Any:
        """Run `compute` now, or after a refresh if mods moved or changed since the last one."""
        if not self._vfs_stale:
            return compute()
        d = Deferred()

        def go() -> None:
            self._vfs_stale = False
            try:
                d.resolve(compute())
            except BridgeError as exc:
                d.reject(str(exc))
            except Exception as exc:
                d.reject(f"vfs query failed: {exc}")

        self.org.onNextRefresh(go, False)
        self.org.refresh(True)
        return d

    def vfs_origin(self, p: dict[str, Any]) -> Any:
        return self._with_fresh_vfs(lambda: self._vfs_origin(p))

    def vfs_ls(self, p: dict[str, Any]) -> Any:
        return self._with_fresh_vfs(lambda: self._vfs_ls(p))

    def vfs_conflicts(self, p: dict[str, Any]) -> Any:
        return self._with_fresh_vfs(lambda: self._vfs_conflicts(p))

    def _vfs_origin(self, p: dict[str, Any]) -> dict[str, Any]:
        rel = self._norm_rel(p.get("path", ""))
        if not rel:
            raise BridgeError("path is required (relative to Data)")
        origins = list(self.org.getFileOrigins(rel) or [])
        return {
            "path": rel,
            "winner": origins[0] if origins else None,
            "origins": origins,
            "real_path": _safe(lambda: self.org.resolvePath(rel), "") or "",
        }

    def _vfs_ls(self, p: dict[str, Any]) -> dict[str, Any]:
        rel = self._norm_rel(p.get("path", ""))
        dirs = sorted(self.org.listDirectories(rel) or [], key=str.lower)
        files = []
        for f in self.org.findFiles(rel, "*") or []:
            base = os.path.basename(f)
            rel_file = f"{rel}\\{base}" if rel else base
            origins = list(_safe(lambda rf=rel_file: self.org.getFileOrigins(rf), []) or [])
            files.append({"name": base, "origin": origins[0] if origins else "", "real_path": f})
        files.sort(key=lambda x: x["name"].lower())
        return {"path": rel, "directories": dirs, "files": files}

    def _vfs_conflicts(self, p: dict[str, Any]) -> dict[str, Any]:
        name = self._resolve_mod(p.get("name", ""))
        mod = self.org.modList().getMod(name)
        root = mod.absolutePath()
        limit = int(p.get("limit", 200))
        max_files = int(p.get("max_files", 20000))
        winning, losing = [], []
        scanned = 0
        truncated = False
        for dirpath, _dirs, files in os.walk(root):
            for f in files:
                rel = os.path.relpath(os.path.join(dirpath, f), root)
                if rel.lower() == "meta.ini":
                    continue
                scanned += 1
                if scanned > max_files:
                    truncated = True
                    break
                origins = list(_safe(lambda r=rel: self.org.getFileOrigins(r), []) or [])
                if len(origins) < 2:
                    continue
                others = [o for o in origins if o != name]
                entry = {"file": rel, "winner": origins[0], "others": others}
                (winning if origins[0] == name else losing).append(entry)
            if truncated:
                break
        return {
            "mod": name,
            "files_scanned": scanned,
            "truncated": truncated,
            "winning_count": len(winning),
            "losing_count": len(losing),
            "winning": winning[:limit],
            "losing": losing[:limit],
            "note": "Loose files only; BSA contents are not checked.",
        }

    # ---------------------------------------------------------------- executables

    def executables_list(self, p: dict[str, Any]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        ini = os.path.join(self.org.basePath(), "ModOrganizer.ini")
        if os.path.isfile(ini):
            parser = configparser.RawConfigParser(strict=False, interpolation=None)
            parser.optionxform = str
            try:
                with open(ini, encoding="utf-8", errors="replace") as fh:
                    parser.read_file(fh)
            except Exception:
                parser = None
            if parser is not None and parser.has_section("customExecutables"):
                sec = dict(parser.items("customExecutables"))
                for i in range(1, _int(sec.get("size")) + 1):
                    title = _strip_qt_value(sec.get(f"{i}\\title", ""))
                    if title:
                        out.append(
                            {
                                "title": title,
                                "binary": _strip_qt_value(sec.get(f"{i}\\binary", "")),
                                "arguments": _strip_qt_value(sec.get(f"{i}\\arguments", "")),
                                "custom": True,
                            }
                        )
        seen = {e["title"].lower() for e in out}
        for exe in _safe(lambda: self.org.managedGame().executables(), []) or []:
            title = _safe(exe.title, "")
            if title and title.lower() not in seen:
                out.append(
                    {"title": title, "binary": _safe(lambda e=exe: e.binary().absoluteFilePath(), ""), "arguments": "", "custom": False}
                )
        return out

    def run(self, p: dict[str, Any]) -> Any:
        exe = p.get("executable") or ""
        if not exe:
            raise BridgeError("executable is required (a title from `executables` or a path)")
        if self.busy:
            raise BridgeError(f"MO2 bridge is busy ({self.busy})")
        args = list(p.get("args") or [])
        handle = self.org.startApplication(exe, args, p.get("cwd") or "", p.get("profile") or "")
        if not handle:
            raise BridgeError(f"MO2 could not start '{exe}'")
        if not p.get("wait"):
            return {"started": exe, "handle": int(handle)}
        d = Deferred()

        def wait() -> None:
            self.busy = f"running {exe}"
            try:
                result = self.org.waitForApplication(handle, True)
                ok, code = (result if isinstance(result, tuple) else (bool(result), None))
                d.resolve({"started": exe, "finished": bool(ok), "exit_code": code})
            except Exception as exc:
                d.reject(f"waiting for '{exe}' failed: {exc}")
            finally:
                self.busy = None

        self.call_later(0, wait)
        return d
