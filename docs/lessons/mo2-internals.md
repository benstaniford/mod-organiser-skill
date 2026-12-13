# MO2 internals that shape the bridge

These are lessons from building and live-testing the bridge against MO2 2.5.2. Where a point
came from reading MO2's source, the function is named.

## Plugin state and load order

- **`IPluginList.setState` only changes memory.** It sends no signal and saves nothing, and
  the next refresh reloads `plugins.txt` and undoes it. This is why
  `Bridge._set_plugin_states` rewrites the profile's `plugins.txt` itself: it keeps CRLF and
  the header, toggles `*`, and appends new plugins.
- **Activating a mod makes MO2 enable that mod's plugins itself** (`modStatusChanged`).
- **`IPluginList.setPriority(name, n)` persists**, and it moves only that plugin: the plugins
  between the old and new slots shift by one. It returns `False` if `n` is out of range.
  `setPluginPriority` applies these clamps:
  - a plugin is never moved above one of its masters;
  - a master is never moved below a plugin that depends on it;
  - ESPs stay below ESMs and ESLs, and ESMs stay below the force-loaded primary plugins.
- **The reversal rule.** Moving several plugins, one after another, to the same target slot
  reverses them if the slot is above them, and keeps their order if it is below. A buggy loop
  that sent every plugin to "just above DynDOLOD.esp" produced this signature:
  - plugins that other plugins depend on stayed in order near the top, because MO2 refused to
    move them below their dependants;
  - everything else came out reversed.
- **Where a refresh reads the order from** (`GamebryoGamePlugins::readPluginLists`):
  - normally `loadorder.txt`;
  - `plugins.txt` (its line order) only when `plugins.txt` is newer than MO2's last read and
    `loadorder.txt` is not.

  `PluginList::setLoadOrder` puts plugins missing from the list at the end, in an unspecified
  order.
- `fixPriorities` only renumbers. `fixPluginRelationships` is the only step that pushes
  masters up and dependants down after a refresh.
- **The primary game masters** (`Skyrim.esm` … `SkyrimVR.esm`) are not written to
  `plugins.txt`. The game loads them in its own fixed order, so how MO2 orders them is
  cosmetic.

## Refreshes and installs

- **`OrganizerCore.refresh(saveChanges)`** saves only the mod list, then reloads
  `plugins.txt`. `refresh(True)` rebuilds the plugin list from disk, so unsaved in-memory
  plugin changes are lost.
- **`installMod` starts an asynchronous refresh.** Calling `setActive` on the new mod during
  that refresh pops up "Plugin not found" and "invalid origin name: <mod>" error dialogs. Wait
  for `onNextRefresh`, then activate.
- **A refresh requested from inside an `onNextRefresh` callback is dropped**, so the next
  callback never comes. Leave the callback with `call_later(0, ...)` first. `tests/fakes.py`
  models this.
- **The Quick Install dialog has an off switch.** MO2's Simple Installer reads its `silent`
  plugin setting (`Simple%20Installer\silent` under `[Plugins]` in `ModOrganizer.ini`). When it
  is true, plain archives install under the guessed name without a dialog. Archives that aren't
  simple still go to the FOMOD or BAIN wizard. The bridge turns it on only around its own
  `installMod` call and then restores the user's value.
- **"No category found" prompt.** MO2 asks this after some installs. Answering No cancels the
  install, so `installMod` returns `None`.

## Object lifetimes and Qt

- **`IModList.removeMod` leaves the profile's index table stale.** It deletes the folder
  (synchronously, on MO2's GUI thread: about a minute per GB), then erases the mod from
  `ModInfo`'s collection. MO2's own Remove button also disables the mod, cancels the pending
  mod-list write and rebuilds the profile's status. The API does none of that. Calling
  `refresh(True)` next saved the mod list through the stale indices: the log showed "failed to
  write mod list: invalid mod index: 70", `mods list` came back scrambled (Overwrite listed
  as a mod, priorities missing), and MO2 crashed on the fourth removal (2026-12-13). MO2 also
  saves the mod list ~200 ms after any change (enable, move), and a save that lands while the
  indices are stale fails the same way: live tests showed it when removing a mod that had just
  been active. So `mods.remove` disables the mod, waits 1.5 s for pending saves, then removes
  and calls `refresh(False)`. modlist.txt on disk stayed correct throughout.
- **A refresh frees `IModInterface` objects.** Read `mod.name()` before
  `org.refresh(True)`; using the object afterwards crashed MO2 (the `mods rename` bug).
- **An exception escaping a PyQt slot aborts MO2.** Every slot goes through `_guard` in
  `server.py`.

## Files MO2 writes late

- **`ModOrganizer.ini` `[customExecutables]` is written only when MO2 exits.** So
  `executables` doesn't see tools the user just added until MO2 has been restarted. This is a
  known gap.
- **`enableESP` shows MO2's "Plugin not found" dialog** for unknown names. Resolve names
  first.
