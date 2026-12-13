# Skyrim VR modding lessons

These come from building a vanilla-plus Skyrim VR setup from an empty instance with the skill:
a Quest 2 over Virtual Desktop and an RTX 5060 Ti. The skill's own rules are in
`skills/mo2/references/skyrim-vr.md`; this file records why they exist and what else we found.

## Foundations

- **SKSEVR** comes from the SKSE website. Its loader and DLLs go in the game folder by hand;
  its scripts can go into MO2 as a mod. Launch it by picking **SKSE** next to MO2's Run button.
  The default "Skyrim VR" entry skips SKSE.
- **The SteamVR executables must be in MO2's usvfs blacklist**, or MO2 hangs when the game
  launches or exits.
- **The latest USSEP on VR:** copy the SSE 1.7 masters and the four free CC files from an owned
  SSE install into hand-made mods ("SE Master Files", "CC Content"), then add USSEP and
  "Skyrim VR Fixes for Latest USSEP". The community hasn't widely validated this combination;
  if text or names break, suspect it first.
- **Skyrim VR ESL Support** also lets mods saved with the 1.6.1130+ plugin format load
  (Immersive Patrols 3.0 needs it).
- **Old builds for old frameworks:** VR's SKSE plugins lag behind SE's. MCM Helper 1.6.x needs
  SkyUI 6, but SkyUI VR is 5.2, so use MCM Helper 1.5.0. Find old builds with
  `nexus files --all`.

## Graphics

- **No post-processing frameworks:** ENB doesn't work in VR, and Community Shaders dropped VR
  in 2.x. That means:
  - **Never pick "(parallax)" options in installers.** Parallax needs ENB or Community
    Shaders.
  - **Prefer ENB-free options.** Lux, Lux Orbis and Lux Resources are tuned for ENB, so use
    their non-ENB / "brighter templates" options; in VR, dark interiors look murky rather than
    moody.
- **INI tuning goes in `Documents\My Games\Skyrim VR\SkyrimPrefs.ini`**, because this MO2
  instance has `LocalSettings=false`. Back the file up before editing.
- **ELFX is a poor fit:**
  - its exterior module clashes with Lux Orbis;
  - it darkens interiors;
  - it was last updated in 2017.

  Lux plus Lux Orbis gives consistent lighting inside and out.
- **Tree overhauls:** Happy Little Trees plus Aspens Ablaze is the vanilla-plus, low-cost
  choice; SFO changes the look more. Both have DynDOLOD 3 LOD add-ons. Pick the add-on's
  "Performance" variant and match its colour/size options to the main mod's.

## DynDOLOD 3 in VR

- **Setup:**
  - Run TexGen and DynDOLOD from MO2 with the `-tes5vr` argument.
  - With `uLargeRefLODGridSize=5`, set `IgnoreLargeReferences=1` in `DynDOLOD_SSE.ini`.
  - There's no VR DLL, so click Ignore on the "DynDOLOD.DLL not found" warning. Then use
    Advanced → Medium and untick **Generate dynamic LOD**.
- **Output:**
  - Install TexGen's output and then DynDOLOD's output as top-priority mods.
  - `DynDOLOD.esp` and `Occlusion.esp` load last; keep new plugins above them.
  - DynDOLOD writes its log to `C:\Modding\DynDOLOD\Logs`, not always to the output folder.
- **Regenerate after adding mods that change the world** (trees, LOD, new exterior
  objects):
  1. Make a save inside a building.
  2. Disable the old outputs, renamed "... (old)". Keep them until the new ones are confirmed.
  3. Run TexGen, install its output, then run DynDOLOD.

  Interior-only mods (lighting, inns), followers and NPC mods don't need a rerun.
- **DynDOLOD Resources goes below SMIM**, or it overrides the mesh and texture fixes.

## Installing awkward mods

- **Update files go in a separate, higher-priority mod.** An "UPDATE" file that contains only
  a plugin, installed into the main mod with Replace, wiped the main mod's assets (Lux
  Resources). Give updates their own name, for example "Lux - Plugin Update 7.1".
- **Some FOMODs install nothing** (JK's Interiors Patch Collection). Extract the needed
  patches with 7-Zip into a hand-made mod.
- **Patch hubs whose FOMOD checks which plugins exist** (the Lux Patch Hub) pick the right
  patches by themselves. Check beforehand what they will tick, and leave the "non automated"
  pages empty.
- **MO2 won't move a plugin above its master.** When reordering a block, move the masters
  first, then their patches.
