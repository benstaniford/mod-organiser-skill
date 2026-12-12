# Skyrim VR specifics

Skyrim VR runs on a branch of the Skyrim SE engine from the 1.5.x era. Most Skyrim Special
Edition mods are hosted in the `skyrimspecialedition` Nexus domain and mostly work in VR,
with these exceptions:

## What works and what doesn't

- **Assets and plain plugins** (meshes, textures, `.esp/.esm` with no scripts or only Papyrus
  scripts) from SE usually work unchanged.
- **SKSE plugins** (any `.dll` under `SKSE\Plugins`) need a **VR build**. An SE or AE DLL either
  won't load or will crash the game.
  - Look for a "VR" file in `nexus files`, a separate "... VR" mod page, or a note in the
    description.
  - If the mod page says it doesn't support VR and no VR port exists, tell the user. Don't
    install it.
- **Address Library:** VR needs "VR Address Library for SKSEVR", not the SE/AE Address
  Library. Many DLL mods require it.
- **SKSE itself:** Skyrim VR uses **SKSEVR** from the SKSE website, not from Nexus.
  - Its loader and DLLs go in the game folder by hand (`game.directory` from `status`).
  - Its scripts can go into MO2 as a mod.
  - Claude can't download it; walk the user through it.
  - The game should be launched from MO2 through the SKSEVR loader (`sksevr_loader.exe`).
    Check `executables`.
- **UI mods:** SkyUI has a separate VR version ("SkyUI VR"). Don't install the SE SkyUI on VR.
  Search for the VR one.
- **ESL / light plugins:** Skyrim VR doesn't support light plugins without the
  "Skyrim VR ESL Support" SKSE plugin.
  - If `plugins list` shows `light_flag: true` plugins and that mod isn't installed, warn the
    user.
  - Keep an eye on the full-plugin limit (about 254 active full plugins).
- **Anniversary Edition / Creation Club content and AE-only mods** (1.6.x requirements) don't
  apply to VR.

## Choosing a file

1. Prefer a file whose name or description says VR.
2. Next, a file for SE 1.5.97 ("SE", "1.5.97", "pre-AE"). Its plugins and assets are usually
   right for VR, but DLLs still need a VR build.
3. Avoid files labelled "AE only" or "1.6.x" when they contain DLLs.

If unsure, show the user the candidate files with their descriptions and ask.

## Load order basics

- Masters first: `Skyrim.esm`, `Update.esm`, `Dawnguard.esm`, `HearthFires.esm`,
  `Dragonborn.esm`, `SkyrimVR.esm`. Then the unofficial patch (if used), then everything else.
- Patches load after everything they patch. A plugin must load after all its masters.
  `plugins missing-masters` catches missing or disabled ones, but not wrong order.
- To fix a plugin that loads before one of its masters, `plugins move` it below the master.
  Compare `priority` against its `masters` in `plugins list`.
- MO2's built-in LOOT sort isn't exposed through the bridge. For a large list, suggest the user
  clicks **Sort** in MO2, then re-check with `plugins list`.
