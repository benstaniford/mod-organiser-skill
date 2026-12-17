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

- **Post-processing:** ENB doesn't work in VR, and official Community Shaders dropped VR in
  2.x. The VR fork CSX (see below) is installed, so:
  - **Pick "(parallax)" options in installers.** CSX's Extended Materials renders parallax,
    and `Extended Materials.EnableParallax` is 1 in the CSX Balanced preset. Before CSX, the
    rule was never to pick parallax; mods installed then use their no-parallax files, and
    mixing the two is harmless. If CSX is ever removed, go back to no-parallax.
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

- **Lanterns of Skyrim II clashes with Lux Orbis.** Its own page says so: both overhaul
  exterior lighting. With Lux Orbis installed, skip it.
- **Majestic Mountains works alongside Cathedral Landscapes and 202X.** Load MM's mod and
  plugins before Cathedral Landscapes (Cathedral's page says so), let MM override SMIM's rock
  meshes, and skip MM's Effect Meshes when Realistic Water Two is installed. With SE 1.7
  masters, pick the "AE version" landscape ESM. Install its DynDOLOD 3 LOD pack and rerun
  TexGen and DynDOLOD.

## Audio

- **Sound Record Distributor 1.5.4 works in VR** (headset-tested 2026-12-13), although its
  page doesn't say so. Its DLL is built with CommonLibSSE-NG and has VR address-library
  support. To check a DLL whose page is silent, search its strings for "VR Address Library"
  or `version-{}.csv`. That makes Audio Overhaul for Skyrim 4.x usable in VR: install SRD,
  then AOS with no addons, then AOS–ISC Integration, in plugin order AOS > Immersive Sounds
  Compendium > integration. SRD distributes the region sounds at runtime, so AOS needs no
  Cathedral Weathers patch.

## DynDOLOD 3 in VR

- **Setup:**
  - Run TexGen and DynDOLOD from MO2 with the `-tes5vr` argument.
  - With `uLargeRefLODGridSize=5`, set `IgnoreLargeReferences=1` in `DynDOLOD_SSE.ini`.
  - There's no VR DLL, so click Ignore on the "DynDOLOD.DLL not found" warning. Then use
    Advanced → Medium and untick **Generate dynamic LOD**.
- **Output:**
  - Install TexGen's output and then DynDOLOD's output as top-priority mods.
  - `DynDOLOD.esp` and `Occlusion.esp` load last; keep new plugins above them.
  - Enabling a mod appends its plugin at the very bottom, below them. For a patch the user
    will switch on and off, place the plugin once, then toggle the plugin's tick box, not the
    mod: an unticked plugin keeps its place (2026-12-14, JK's Statics to Items).
  - DynDOLOD writes its log to `C:\Modding\DynDOLOD\Logs`, not always to the output folder.
- **Regenerate after adding mods that change the world** (trees, LOD, new exterior
  objects):
  1. Make a save inside a building.
  2. Disable the old outputs, renamed "... (old)". Keep them until the new ones are confirmed.
     The agent does this before handing the rerun to the user. With `IgnoreLargeReferences=1`
     no DynDOLOD.esm is made, so a still-active old DynDOLOD.esp stops DynDOLOD with "Found
     DynDOLOD.esp without DynDOLOD.esm. Activate or remove both." (2026-12-14).
     Do it **before TexGen** too: TexGen warns when earlier stitched LOD textures are still
     installed. Never rename or disable mods while TexGen or DynDOLOD is running through MO2:
     renaming DynDOLOD Output under a running DynDOLOD closed MO2 (2026-12-17). Ask the user
     to exit the tool first.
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
- **Adding patches to an existing hub mod without rerunning it:** extract
  `fomod/ModuleConfig.xml` and read each `<plugin>`'s `fileDependency` conditions against
  `plugins list`. If the matching entries are plugin-only (as all the JK entries in the Lux
  and Lux Orbis hubs are), extract those ESPs into the hub's mod with 7-Zip. This avoids MO2's
  merge/replace prompt. It also showed that a patch was missing: Lux Orbis's CC Fish patch.
- **JK's Skyrim needs its patches hand-picked.** The all-in-one archive (6289) is a plain
  ESP + 2 BSAs. JK's Skyrim Patch Collection (154077) is flat ESPs behind a FOMOD. For this
  list the matching ones were USSEP, CC Fishing, RWT and Immersive Citizens. JK's interiors
  have Immersive Citizens/USSEP patches in JK's Interiors Patch Collection, and Lux and Lux
  Orbis patches in their hubs. Load order: mains, then JK patches, then Lux Orbis patches,
  then Lux patches, then DynDOLOD.esp.
- **Picking patches from big JK collections (2026-12-14, 43 JK mods + 6 collections):**
  - The Lux and Lux Orbis hubs select by `fileDependency` patterns. Evaluate those against
    the load order, and treat flag conditions as unmet.
  - JK's own collections (Interiors, Guild HQ, Player Homes, Outskirts) hide their patch
    pages behind flags set on earlier pages, so their FOMODs can't be read like that. Read
    each patch's MAST list instead: keep patches whose masters are all active and include a
    JK plugin. Then drop the single-master patches for mods that aren't installed (SPO,
    Rugnarok, Ulvenwald, Thrones, LAWF and the like).
  - Run a second pass after enabling, for consistency patches that depend on other patches.
  - The hubs also hold orphan files that their FOMOD never offers (Lux Orbis - JK's Pawned
    Prawn.esp). Skip those.
- **Many plugins above DynDOLOD in one go:** read DynDOLOD.esp's slot once, then move each
  plugin to `slot + i` in the intended order. Each move pushes DynDOLOD down one place.
  Masters must come first in the list. 176 moves took a few minutes; verify afterwards.
- **Nexus's Slow download button is inside shadow DOM.** `querySelectorAll` from the
  document doesn't find it: walk the `shadowRoot`s for a BUTTON whose text is exactly "Slow
  download". In `browser_batch` (navigate, wait 3, click, wait 8), 43 files downloaded with
  no misses.
- **Windows Python writes CRLF.** File lists written by Python and read in Git Bash
  `while read` loops need `tr -d '\r'`. `python -I` ignores PYTHONIOENCODING, so call
  `sys.stdout.reconfigure(encoding='utf-8')` when printing FOMOD text (it contains emoji).
- **"Supports VR" mods can still bundle SE DLLs.** Campfire 1.12.1SEVR ships the 2018 SE
  `PapyrusUtil.dll`, which refuses the VR runtime. List every archive's `SKSE\Plugins` before
  installing. The fix was PapyrusUtil VR 3.6b, a MISCELLANEOUS file on the PapyrusUtil SE page
  (`nexus files 13048 --all`), installed as its own mod above Campfire so that its DLL and
  scripts win.
- **Pandora 5 doesn't know Skyrim VR or see MO2 when started by `mo2 run`.** It logs "Not
  launched from a known Mod Manager" (its parent-process check fails), defaults to the
  Skyrim SE install if one exists, and writes its output straight into SE's real Data folder
  with no mods ticked. `--tesv:`/`--output:` arguments were ignored. What works: its
  `Settings.json` (which MO2 redirects to Overwrite) under `games.SkyrimSE`, set
  `gameDataPath` to the VR Data folder (the VFS then shows mods' `Nemesis_Engine` folders) and
  `outputPath` to an empty "Pandora Output" mod at top priority. After a run, check
  `Pandora_Engine\ActiveMods.json` and `Engine.log` in the output for the expected mods and
  FAILED patch lines. If it already ran against SE, everything it wrote there is newly created
  (check CreationTime) and can be moved out.
- **DLL-only VR ports go above their SE originals.** Combat Pathing Revolution VR (87895) is a
  bare DLL. It needs the original CPR (86950) for its BDI JSON and ini, plus Behavior Data
  Injector (78146) overridden by BDI Universal Support (78159), which has the VR DLL. Install
  the four as separate mods in that order, then check with `vfs origin` that both
  `SKSE\Plugins\*.dll` come from the VR mods. No Nemesis or Pandora run is needed: BDI injects
  at runtime.
- **Check what a face mod already covers before adding eye mods.** Nordic Faces ships
  1024px eye textures for 70 vanilla eyes, including Argonian eyes. The Eyes of Beauty SSE only
  adds new chargen eyes (283 new HDPT records, no vanilla textures), so NPCs never use it.
  Fia's Eyes' default retexture is 512px, so letting it win would lower NPC eye resolution.
  Compare `vfs conflicts` and the DDS sizes before you recommend an overlapping texture mod.
- **Verify FOMOD results by checksum, not by file names.** Large installers such as Embers XD
  pick variants through conditional patterns, so the same file names appear whatever you
  choose. Two Embers XD reruns silently kept the default particle lights and then installed
  "ESP only". To check: list the archive with `7z l -slt` (it has CRCs), map each `pattern` in
  ModuleConfig.xml to its target paths, and compare against CRCs of the installed files.
  The same method recovers an old install's choices before you reinstall it.
- **Reinstall into a new mod name** ("Embers XD (CS)") and keep the old mod disabled until
  the new one checks out. Plugins with the same names keep their load-order slots when the
  origin changes.
- **Community Shaders forks for VR (late 2026):** CSX (166950) and Open Shaders (180419) both
  support VR. CSX was chosen for its VR tooling (foveated rendering, live render scale,
  presets). With Lux and Lux Orbis, set Embers XD particle lights to "None (CS/OS)" so fires
  aren't lit twice.
- **MO2 won't move a plugin above its master.** When reordering a block, move the masters
  first, then their patches.
- **LE-only mods (the `skyrim` Nexus domain) download fine into the VR instance:** use
  `nexus mod|files|open --game skyrim`; MO2 accepts the nxm link. Texture-only LE mods work
  as-is, but LE meshes must be replaced by SE conversions. Ancient Dwemer Metal (LE 75610)
  needs Xtudo's "Converted meshes to SE and AE" (SE 38845) above it. Check that every LE
  `.nif` has a converted twin (`comm -23` of the two sorted mesh lists) before calling it done.
- **Dungeon/city texture stack (2026-12-17), low to high:** 202X Downscale, Rudy HQ Nordic
  Ruins, Majestic Mountains, ADM 2K, Ancient Automatons 2K, ADM converted meshes, Xtudo FINAL
  SE, Xtudo Update 7, Markarth Fixed AF (MM parallax), Stony AF 2K, Stony AF ADM recolor, then
  Lux. Stony AF sits above Markarth Fixed AF because MFAF bundles stock SMIM metal and `_m`
  masks that Stony retextures; MFAF's meshes are unaffected. Lux keeps its lighting meshes.
- **Lux's "Lux optimized meshes: Parallax" preselects parallax for every area** on the
  vanilla, SMIM and CC mesh pages, and the rerun also ticked the Beams and Mists PARTICLE
  effects. Tell the user exactly which areas to set back to plain (those with no `_p.dds` in
  the VFS), and verify by CRC afterwards. As of 2026-12-17 Lux is all-parallax plus those two
  effects, left that way on purpose to see how it looks in game. Lux Orbis: parallax meshes,
  everything else unchanged.
- **Before switching to parallax, count `_p.dds` per texture area** with `vfs ls`. A
  parallax mesh only pays off where some mod supplies parallax maps (here 202X for cities,
  caves, mines, forts and the Ratway; Stony AF for Markarth and Dwemer ruins; Rudy's Nordic
  ruins have none).
- **Generated plugins must use a 1.71 header when a light master does** (2026-12-17). TexGen
  stopped on `JK's Statics to Items.esp` ("REFR overrides Skyrim.esm MGEF", "Duplicate
  FormID"). JK's Nightingale Hall is a 1.71 ESL whose references have object ids below 0x800;
  a 1.70 patch overriding them gets those ids read as Skyrim.esm's hardcoded forms. The
  generator (`~/Code/jk-de-static`) also wrote a cell once per source plugin. Both fixed, and
  `verify` now checks for them. xEdit-based tools (TexGen, DynDOLOD) are the first to notice.
