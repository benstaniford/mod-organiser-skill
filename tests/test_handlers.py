from __future__ import annotations

import pytest

from claude_bridge.handlers import BridgeError, Deferred, read_meta
from fakes import PluginState


def test_status_reports_game_and_counts(bridge, org):
    org.add_mod("SkyUI")
    org.add_mod("Off", active=False)
    s = bridge.dispatch("status", {})
    assert s["game"]["name"] == "Skyrim VR"
    assert s["game"]["nexus_domain"] == "skyrimspecialedition"
    assert s["profile"] == "Default"
    assert s["counts"]["mods"] == 2 and s["counts"]["mods_active"] == 1
    assert s["mo2_version"] == "2.5.2"


def test_unknown_method(bridge):
    with pytest.raises(BridgeError, match="unknown method"):
        bridge.dispatch("nope", {})


def test_mods_list_filters(bridge, org):
    org.add_mod("Armor_separator", active=False)
    org.add_mod("SkyUI")
    org.add_mod("Unofficial Patch", active=False)
    names = [m["name"] for m in bridge.dispatch("mods.list", {})]
    assert names == ["Armor_separator", "SkyUI", "Unofficial Patch"]
    active = bridge.dispatch("mods.list", {"state": "active"})
    assert [m["name"] for m in active] == ["SkyUI"]
    inactive = bridge.dispatch("mods.list", {"state": "inactive"})
    assert [m["name"] for m in inactive] == ["Unofficial Patch"]  # separators excluded
    assert bridge.dispatch("mods.list", {"filter": "sky*"})[0]["name"] == "SkyUI"
    sep = bridge.dispatch("mods.list", {"filter": "armor"})[0]
    assert sep["separator"] and sep["display_name"] == "Armor"


def test_mod_name_resolution_is_case_insensitive_and_hints(bridge, org):
    org.add_mod("SkyUI", active=False)
    bridge.dispatch("mods.set_active", {"names": ["skyui"], "active": True})
    assert "SkyUI" in org.modList().active
    with pytest.raises(BridgeError, match="Did you mean: SkyUI"):
        bridge.dispatch("mods.info", {"name": "Sky"})


def test_mods_info_lists_plugins(bridge, org):
    org.add_mod("Patch", {"Patch.esp": "", "textures/a.dds": "", "Readme.txt": ""}, nexus_id=99)
    info = bridge.dispatch("mods.info", {"name": "Patch"})
    assert info["plugins"] == ["Patch.esp"]
    assert info["file_count"] == 3
    assert info["nexus_id"] == 99


def test_priority_rename_remove(bridge, org, sched):
    for n in ("A", "B", "C"):
        org.add_mod(n)
    assert bridge.dispatch("mods.set_priority", {"name": "C", "priority": 0})["priority"] == 0
    assert org.modList().order == ["C", "A", "B"]
    with pytest.raises(BridgeError):
        bridge.dispatch("mods.set_priority", {"name": "C", "priority": 99})
    assert bridge.dispatch("mods.rename", {"name": "A", "new_name": "Alpha"})["name"] == "Alpha"
    d = bridge.dispatch("mods.remove", {"name": "B"})
    sched.fire_timeouts()
    assert d.ok and d.value == {"removed": "B"}
    assert org.modList().order == ["C", "Alpha"]


def test_remove_disables_waits_then_refreshes_without_saving(bridge, org, sched):
    for n in ("A", "B"):
        org.add_mod(n)
    ml = org.modList()
    ml.setActive("B", True)
    d = bridge.dispatch("mods.remove", {"name": "B"})
    # disabled at once, removed only after MO2's delayed mod-list save has had time
    assert "B" not in ml.active and ml.order == ["A", "B"] and not d.done
    sched.fire_timeouts()
    assert d.ok and ml.order == ["A"]
    assert org.refresh_saves[-1] is False  # saving would use MO2's stale indices


def test_remove_failure_rejects(bridge, org, sched):
    org.add_mod("A")
    org.modList().removeMod = lambda mod: False
    d = bridge.dispatch("mods.remove", {"name": "A"})
    sched.fire_timeouts()
    assert d.ok is False and "could not remove" in d.value


def test_create_separator(bridge, org):
    org.add_mod("A")
    d = bridge.dispatch("mods.create_separator", {"name": "Graphics", "priority": 0})
    assert d.ok, d.value
    res = d.value
    assert res["name"] == "Graphics_separator" and res["priority"] == 0
    assert bridge.dispatch("mods.list", {"filter": "graphics"})[0]["display_name"] == "Graphics"
    with pytest.raises(BridgeError, match="already exists"):
        bridge.dispatch("mods.create_separator", {"name": "Graphics"})


def _setup_plugins(org):
    pl = org.pluginList()
    pl.plugins = ["Skyrim.esm", "SkyUI_SE.esp", "Patch.esp", "Off.esp"]
    pl.states = {
        "Skyrim.esm": PluginState.ACTIVE,
        "SkyUI_SE.esp": PluginState.ACTIVE,
        "Patch.esp": PluginState.ACTIVE,
        "Off.esp": PluginState.INACTIVE,
    }
    pl.master_map = {"Patch.esp": ["Skyrim.esm", "Off.esp", "Gone.esm"], "SkyUI_SE.esp": ["Skyrim.esm"]}
    pl.origins = {"Patch.esp": "Patch"}


def test_plugins_list_and_missing_masters(bridge, org):
    _setup_plugins(org)
    rows = bridge.dispatch("plugins.list", {})
    assert [r["name"] for r in rows] == ["Skyrim.esm", "SkyUI_SE.esp", "Patch.esp", "Off.esp"]
    patch = rows[2]
    assert patch["missing_masters"] == ["Gone.esm"]
    assert patch["inactive_masters"] == ["Off.esp"]
    assert patch["load_order"] == 2
    problems = bridge.dispatch("plugins.missing_masters", {})
    assert problems == [
        {"plugin": "Patch.esp", "origin": "Patch", "missing_masters": ["Gone.esm"], "inactive_masters": ["Off.esp"]}
    ]


def test_plugins_enable_and_move(bridge, org):
    _setup_plugins(org)
    bridge.dispatch("plugins.set_active", {"names": ["off.esp"], "active": True})
    assert org.pluginList().states["Off.esp"] == PluginState.ACTIVE
    bridge.dispatch("plugins.set_priority", {"name": "Off.esp", "priority": 1})
    assert org.pluginList().plugins[1] == "Off.esp"
    assert bridge.dispatch("plugins.missing_masters", {})[0]["inactive_masters"] == []


def test_downloads_list_reads_meta(bridge, org):
    org.add_download("SkyUI-12604-6-12.zip", {"modID": "12604", "fileID": "851754", "modName": "SkyUI", "installed": "true"})
    org.add_download("Other.7z")
    org.add_download("Partial.7z.unfinished")
    res = bridge.dispatch("downloads.list", {})
    files = {d["file"]: d for d in res["downloads"]}
    assert set(files) == {"SkyUI-12604-6-12.zip", "Other.7z"}
    assert files["SkyUI-12604-6-12.zip"]["nexus_id"] == 12604
    assert files["SkyUI-12604-6-12.zip"]["installed"] is True
    assert [d["file"] for d in bridge.dispatch("downloads.list", {"not_installed": True})["downloads"]] == ["Other.7z"]


def test_read_meta_handles_qt_values(tmp_path):
    p = tmp_path / "x.meta"
    p.write_text('[General]\nmodName="Quoted Name"\ngameName=@ByteArray(skyrimse)\n')
    meta = read_meta(str(p))
    assert meta["modName"] == "Quoted Name" and meta["gameName"] == "skyrimse"
    assert read_meta(str(tmp_path / "missing.meta")) == {}


def test_downloads_wait_next(bridge, org, sched):
    d = bridge.dispatch("downloads.wait", {})
    assert isinstance(d, Deferred) and not d.done
    path = org.add_download("New.7z", {"modID": "5", "fileID": "6"})
    org.downloadManager().finish(1, path)
    assert d.done and d.ok and d.value["file"] == "New.7z" and d.value["nexus_id"] == 5
    # an event that already happened is returned immediately with --since
    assert bridge.dispatch("downloads.wait", {"since": 0})["file"] == "New.7z"
    # and by id
    assert bridge.dispatch("downloads.wait", {"id": 1})["file"] == "New.7z"


def test_downloads_wait_nexus_id(bridge, org, sched):
    org.add_download("Old.7z", {"modID": "7", "fileID": "1"})
    already = bridge.dispatch("downloads.wait", {"nexus_id": 7})
    assert already["already_present"] and already["file"] == "Old.7z"
    d = bridge.dispatch("downloads.wait", {"nexus_id": 7, "file_id": 2})
    assert isinstance(d, Deferred)
    org.downloadManager().finish(3, org.add_download("Other.7z", {"modID": "8", "fileID": "2"}))
    assert not d.done
    org.downloadManager().finish(4, org.add_download("New.7z", {"modID": "7", "fileID": "2"}))
    assert d.ok and d.value["file"] == "New.7z"


def test_downloads_wait_failure_and_timeout(bridge, org, sched):
    d = bridge.dispatch("downloads.wait", {})
    org.downloadManager().finish(9, org.add_download("Bad.7z"), ok=False)
    assert d.done and not d.ok and "failed" in d.value
    d2 = bridge.dispatch("downloads.wait", {"timeout": 1})
    sched.fire_timeouts()
    assert d2.done and not d2.ok and "timed out" in d2.value


def test_downloads_start(bridge, org):
    assert bridge.dispatch("downloads.start", {"urls": ["https://x/y.7z"]}) == {"id": 1}
    with pytest.raises(BridgeError):
        bridge.dispatch("downloads.start", {"urls": []})


def test_install_success(bridge, org, sched):
    org.add_download("SkyUI-12604.zip")
    org.install_result = "SkyUI"
    d = bridge.dispatch("install", {"archive": "skyui"})
    assert isinstance(d, Deferred) and not d.done
    sched.flush()
    assert d.ok, d.value
    assert d.value["mod"] == "SkyUI" and d.value["new"] and d.value["enabled"]
    assert d.value["plugins"] == ["Plugin.esp"]
    assert "SkyUI" in org.modList().active
    assert bridge.busy is None


def test_install_cancelled_and_ambiguous(bridge, org, sched):
    org.add_download("A-1.7z")
    org.add_download("A-2.7z")
    with pytest.raises(BridgeError, match="matches several"):
        bridge.dispatch("install", {"archive": "A-"})
    with pytest.raises(BridgeError, match="no download"):
        bridge.dispatch("install", {"archive": "zzz"})
    d = bridge.dispatch("install", {"archive": "A-1.7z"})
    sched.flush()
    assert not d.ok and "cancelled" in d.value


def test_install_skips_quick_install_dialog_and_restores_setting(bridge, org, sched):
    org.add_download("Simple-1.7z")
    org.install_result = "Simple"
    d = bridge.dispatch("install", {"archive": "Simple-1.7z"})
    sched.flush()
    assert d.ok, d.value
    assert org.silent_seen == [True]
    assert org.pluginSetting("Simple Installer", "silent") is False


def test_install_keeps_users_silent_setting(bridge, org, sched):
    org.add_download("Simple-1.7z")
    org.install_result = "Simple"
    org.setPluginSetting("Simple Installer", "silent", "true")  # as a string, like an ini value
    d = bridge.dispatch("install", {"archive": "Simple-1.7z"})
    sched.flush()
    assert d.ok and org.pluginSetting("Simple Installer", "silent") is True


def test_install_restores_silent_when_cancelled_or_raising(bridge, org, sched):
    org.add_download("Simple-1.7z")
    d = bridge.dispatch("install", {"archive": "Simple-1.7z"})  # install_result None: cancelled
    sched.flush()
    assert not d.ok and org.silent_seen == [True]
    assert org.pluginSetting("Simple Installer", "silent") is False

    def boom(f, n=""):
        raise RuntimeError("boom")

    org.installMod = boom
    d = bridge.dispatch("install", {"archive": "Simple-1.7z"})
    sched.flush()
    assert not d.ok and "boom" in d.value
    assert org.pluginSetting("Simple Installer", "silent") is False


def test_install_interactive_shows_quick_install(bridge, org, sched):
    org.add_download("Simple-1.7z")
    org.install_result = "Simple"
    d = bridge.dispatch("install", {"archive": "Simple-1.7z", "interactive": True})
    sched.flush()
    assert d.ok and org.silent_seen == [False]


def test_download_event_never_raises_into_mo2(bridge, org, monkeypatch):
    def boom(_path):
        raise RuntimeError("boom")

    monkeypatch.setattr(bridge, "_download_record", boom)
    monkeypatch.setattr(org.downloadManager(), "downloadPath", lambda i: "x.7z", raising=False)
    bridge.on_download_event(1, "complete")  # must not raise


def test_vfs(bridge, org):
    org.add_mod("Base", {"textures\\a.dds": ""})
    org.add_mod("Retex", {"textures\\a.dds": "", "textures\\b.dds": ""})
    org.vfs = {
        "textures\\a.dds": ["Retex", "Base"],
        "textures\\b.dds": ["Retex"],
        "skyui_se.esp": ["SkyUI"],
    }
    o = bridge.dispatch("vfs.origin", {"path": "textures/a.dds"})
    assert o["winner"] == "Retex" and o["origins"] == ["Retex", "Base"]
    ls = bridge.dispatch("vfs.ls", {"path": ""})
    assert ls["directories"] == ["textures"]
    assert [f["name"] for f in ls["files"]] == ["skyui_se.esp"]
    c = bridge.dispatch("vfs.conflicts", {"name": "Base"})
    assert c["losing_count"] == 1 and c["losing"][0]["winner"] == "Retex"
    c2 = bridge.dispatch("vfs.conflicts", {"name": "Retex"})
    assert c2["winning_count"] == 1 and c2["files_scanned"] == 2


def test_executables_parse_ini(bridge, org):
    with open(org.root + "/ModOrganizer.ini", "w") as fh:
        fh.write(
            "[General]\ngameName=Skyrim VR\n\n[customExecutables]\nsize=2\n"
            "1\\title=SKSE\n1\\binary=C:/Games/SkyrimVR/sksevr_loader.exe\n1\\arguments=\n"
            "2\\title=LOOT\n2\\binary=@ByteArray(C:/Modding/MO2/loot/loot.exe)\n2\\arguments=--game=\"Skyrim VR\"\n"
        )
    exes = bridge.dispatch("executables.list", {})
    assert [e["title"] for e in exes] == ["SKSE", "LOOT"]
    assert exes[1]["binary"] == "C:/Modding/MO2/loot/loot.exe"


def test_run(bridge, sched):
    assert bridge.dispatch("run", {"executable": "SKSE"}) == {"started": "SKSE", "handle": 42}
    d = bridge.dispatch("run", {"executable": "SKSE", "wait": True})
    sched.flush()
    assert d.ok and d.value["exit_code"] == 0


def test_nexus_domain_fallback_for_vr():
    from claude_bridge.handlers import nexus_domain

    class VR:
        def gameNexusName(self):
            return ""

        def gameShortName(self):
            return "SkyrimVR"

    assert nexus_domain(VR()) == "skyrimspecialedition"


def test_executable_arguments_unescaped(bridge, org):
    with open(org.root + "/ModOrganizer.ini", "w") as fh:
        fh.write('[customExecutables]\nsize=1\n1\\title=Explore\n1\\arguments=\\"C:\\\\Games\\\\data\\"\n')
    assert bridge.dispatch("executables.list", {})[0]["arguments"] == '"C:\\Games\\data"'


def test_mods_list_survives_stale_priority_index(bridge, org):
    org.add_mod("A")
    org.add_mod("B")

    def boom(profile=None):
        raise RuntimeError("invalid mod index: 4")

    org.modList().allModsByProfilePriority = boom
    assert [m["name"] for m in bridge.dispatch("mods.list", {})] == ["A", "B"]


def _write_plugins_txt(org, lines, newline="\r\n"):
    import os

    os.makedirs(org.profilePath(), exist_ok=True)
    path = os.path.join(org.profilePath(), "plugins.txt")
    with open(path, "wb") as fh:
        fh.write(newline.join(lines + [""]).encode("utf-8"))
    return path


def test_plugins_enable_is_saved_and_survives_refresh(bridge, org):
    _setup_plugins(org)
    org.pluginList().plugins.append("New.esp")
    org.pluginList().states["New.esp"] = PluginState.INACTIVE
    path = _write_plugins_txt(org, ["# This file was automatically generated by Mod Organizer.", "*SkyUI_SE.esp", "*Patch.esp", "Off.esp"])
    res = bridge.dispatch("plugins.set_active", {"names": ["off.esp", "new.esp", "skyrim.esm"], "active": True})
    assert res["saved"] is True
    raw = open(path, "rb").read()
    assert raw == (
        b"# This file was automatically generated by Mod Organizer.\r\n*SkyUI_SE.esp\r\n*Patch.esp\r\n*Off.esp\r\n*New.esp\r\n"
    )  # header and CRLF kept; game masters (Skyrim.esm) are not added
    bridge.dispatch("plugins.set_active", {"names": ["Patch.esp"], "active": False})
    org.refresh(True)  # MO2 reloads plugins.txt on refresh
    states = org.pluginList().states
    assert states["Off.esp"] == states["New.esp"] == PluginState.ACTIVE
    assert states["Patch.esp"] == PluginState.INACTIVE


def test_plugins_enable_without_plugins_txt_reports_unsaved(bridge, org):
    _setup_plugins(org)
    assert bridge.dispatch("plugins.set_active", {"names": ["Off.esp"]})["saved"] is False


def test_install_enables_new_plugins_after_refresh(bridge, org, sched):
    path = _write_plugins_txt(org, ["*Skyrim.esm"])
    org.add_download("Embers-1.7z")
    org.install_result = "Embers"
    d = bridge.dispatch("install", {"archive": "Embers"})
    sched.flush()
    assert d.ok, d.value
    assert d.value["plugins_enabled"] == ["Plugin.esp"] and d.value["plugins_not_found"] == []
    assert org.pluginList().states["Plugin.esp"] == PluginState.ACTIVE
    assert b"*Plugin.esp" in open(path, "rb").read()
    assert bridge.busy is None


def test_reinstall_keeps_existing_plugin_state(bridge, org, sched):
    _write_plugins_txt(org, ["Plugin.esp"])
    org.add_mod("Embers", {"Plugin.esp": ""})
    org.refresh(True)
    assert org.pluginList().states["Plugin.esp"] == PluginState.INACTIVE
    org.add_download("Embers-2.7z")
    org.install_result = "Embers"
    d = bridge.dispatch("install", {"archive": "Embers-2"})
    sched.flush()
    assert d.ok and d.value["new"] is False and d.value["plugins_enabled"] == []
    assert org.pluginList().states["Plugin.esp"] == PluginState.INACTIVE


def test_install_reports_plugins_mo2_never_lists(bridge, org, sched):
    org.add_download("Ghost-1.7z")
    org.install_result = "Ghost"
    # a refresh that completes but never lists the mod's plugin
    org.refresh = lambda save=True: [cb() for cb in org.__dict__.pop("_next_refresh", [])]
    d = bridge.dispatch("install", {"archive": "Ghost"})
    sched.flush()
    assert d.ok and d.value["plugins_not_found"] == ["Plugin.esp"] and d.value["plugins_enabled"] == []


def test_install_timeout_still_resolves(bridge, org, sched):
    org.add_download("Slow-1.7z")
    org.install_result = "Slow"
    org.onNextRefresh = lambda cb, immediate=True: True  # MO2 never finishes refreshing
    d = bridge.dispatch("install", {"archive": "Slow"})
    sched.flush()
    assert not d.done and bridge.busy
    sched.fire_timeouts()
    assert d.ok and "warning" in d.value and d.value["plugins_not_found"] == ["Plugin.esp"]
    assert bridge.busy is None


def test_install_cancel_mentions_category_prompt(bridge, org, sched):
    org.add_download("X-1.7z")
    d = bridge.dispatch("install", {"archive": "X-1"})
    sched.flush()
    assert not d.ok and "No category found" in d.value


def test_vfs_refreshes_after_priority_change(bridge, org):
    org.add_mod("Base", {"textures\\a.dds": ""})
    org.add_mod("Retex", {"textures\\a.dds": ""})
    org.vfs = {"textures\\a.dds": ["Retex", "Base"]}
    assert isinstance(bridge.dispatch("vfs.conflicts", {"name": "Base"}), dict)  # fresh: answers at once
    bridge.dispatch("mods.set_priority", {"name": "Base", "priority": 1})
    org.onNextRefresh(lambda: org.vfs.update({"textures\\a.dds": ["Base", "Retex"]}), False)  # MO2 recomputes origins
    before = org.refreshed
    d = bridge.dispatch("vfs.conflicts", {"name": "Base"})
    assert isinstance(d, Deferred) and d.ok and org.refreshed == before + 1
    assert d.value["winning_count"] == 1
    assert isinstance(bridge.dispatch("vfs.origin", {"path": "textures/a.dds"}), dict)  # fresh again


def test_refresh_without_save(bridge, org):
    assert bridge.dispatch("refresh", {"save": False}) == {"refreshed": True, "saved": False}


def test_rename_reads_name_before_refresh(bridge, org):
    mod = org.add_mod("Old")
    real_refresh = org.refresh

    def refresh_frees_mod(save=True):
        real_refresh(save)
        mod.name = lambda: (_ for _ in ()).throw(RuntimeError("mod object freed by refresh"))

    org.refresh = refresh_frees_mod
    assert bridge.dispatch("mods.rename", {"name": "Old", "new_name": "New"}) == {"old_name": "Old", "name": "New"}


def test_install_activates_mod_only_after_refresh_finishes(bridge, org, sched):
    org.add_download("Archery-1.7z")
    org.install_result = "Archery"
    real_refresh = org.refresh
    org.refresh = lambda save=True: None  # MO2's refresh is still running
    d = bridge.dispatch("install", {"archive": "Archery"})
    sched.flush()
    assert not d.done and "Archery" not in org.modList().active  # activating now would make MO2 error
    org.refresh = real_refresh
    org.refresh(True)  # MO2 finishes: the bridge activates the mod...
    sched.flush()  # ...then, outside MO2's callback, refreshes again and enables the plugin
    assert d.ok and "Archery" in org.modList().active
    assert d.value["plugins_enabled"] == ["Plugin.esp"]


def test_install_without_plugins_still_activates_after_refresh(bridge, org, sched):
    org.add_download("Tex-1.7z")
    org.install_result = "Tex"
    org.installMod = lambda f, n="": org.add_mod(n or "Tex", {"textures/a.dds": ""}, active=False)
    d = bridge.dispatch("install", {"archive": "Tex"})
    sched.flush()
    assert d.ok and d.value["enabled"] and "Tex" in org.modList().active
