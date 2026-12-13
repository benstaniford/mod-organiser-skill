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
    Check `executables`. When the user launches it themselves, tell them to pick **SKSE** in
    the drop-down next to MO2's **Run** button: the default "Skyrim VR" entry starts the game
    without SKSE, so no DLL mods load. Check with `Documents\My Games\Skyrim VR\SKSE\sksevr.log`.
  - SKSE plugins built for SE/AE fail with "Failed to find the id within the address library"
    or a crash at load. Look for a VR build, or an older version: run `nexus files <id> --all`.
    Example: MCM Helper 1.6.x needs SkyUI 6, but SkyUI VR is based on 5.2, so VR needs
    MCM Helper 1.5.0.
  - Mods marked "SE/VR" can still bundle an SE-only DLL (Campfire bundles PapyrusUtil SE).
    List the archive's `SKSE\Plugins` before installing, and add the VR build of the DLL as a
    higher-priority mod. Check `nexus files <id> --all` for VR builds hidden among the
    MISCELLANEOUS files.
  - If the page says nothing about VR, check the DLL itself: extract it and search its strings
    for "VR Address Library" or `version-{}.csv`. CommonLibSSE-NG builds that contain them
    support VR. Sound Record Distributor (needed by Audio Overhaul for Skyrim) is like this
    and is headset-tested. Tell the user the support is unconfirmed by the author.
- **UI mods:** SkyUI has a separate VR version ("SkyUI VR"). Don't install the SE SkyUI on VR.
  Search for the VR one.
- **ESL / light plugins:** Skyrim VR doesn't support light plugins without the
  "Skyrim VR ESL Support" SKSE plugin.
  - If `plugins list` shows `light_flag: true` plugins and that mod isn't installed, warn the
    user.
  - Keep an eye on the full-plugin limit (about 254 active full plugins).
- **Anniversary Edition / Creation Club content and AE-only mods** (1.6.x requirements) don't
  apply to VR.
- **Graphics:** ENB doesn't work in VR. Community Shaders dropped VR support in 2.x; 1.6.x was
  the last VR build. Before suggesting a shader framework, check the mod page for current VR
  support. Texture, mesh, weather, water and lighting-plugin mods are the safe route.

## MO2 with SteamVR

usvfs (MO2's virtual file system) hooks every program the game starts. If it hooks SteamVR's
own programs, `vrdashboard.exe` can hold the VFS lock, and MO2 hangs ("not responding")
while launching or after the game closes. Fix: add `vrdashboard.exe`, `vrserver.exe`,
`vrmonitor.exe`, `vrcompositor.exe`, `vrwebhelper.exe` and `vrstartup.exe` to
**Settings > Workarounds > Executables Blacklist**, and start SteamVR (or Virtual Desktop's
SteamVR) before clicking Run in MO2. MO2 must be restarted for the change to apply.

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
