---
name: mo2
description: Install, enable, disable, reorder and inspect Skyrim (and other Bethesda game) mods in Mod Organizer 2 through the `mo2` CLI and its Claude Bridge plugin. Use whenever the user asks to install or find a mod, set up a mod list, fix load order or missing masters, check what mods or plugins they have, look up a mod on Nexus Mods, resolve file conflicts, or launch the game/SKSE through MO2 ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â even if they just say "add X to my Skyrim" or "what's in my mod list".
---

# Mod Organizer 2 via the `mo2` CLI

A plugin inside MO2 (Claude Bridge) serves a local socket. The `mo2` CLI talks to it
and to the public Nexus Mods API. MO2 must be running.

## Rules

- Invoke as `python -m mo2cli <command> --json`. (`mo2` works too if it's on PATH.) Always
  use `--json` and read the JSON; human output is for the user's own terminal.
- Start every session with `python -m mo2cli status --json`.
  - Exit code 2 means MO2 isn't running or the plugin isn't loaded: ask the user to start MO2.
  - Note `game.name`: the user's main instance is **Skyrim VR**, and that changes which files
    to pick (see [references/skyrim-vr.md](references/skyrim-vr.md)).
- Exit code 1 means MO2 or Nexus returned an error. The message is in `error`. Mod and plugin
  names are matched case-insensitively, and errors suggest close names.
- Never run `mods remove` (it deletes the folder) or disable large parts of a mod list without
  the user's explicit go-ahead. Prefer `mods disable` when in doubt.
- Do one install at a time. While an install is in progress, the bridge reports `busy`.
- Nexus downloads go through the website (no Nexus Premium). Claude may click **Slow
  download** itself in the user's Chrome with Claude in Chrome (see the workflow below).
  Only that click: never click Fast download or Premium offers, never log in for the user,
  and never fetch or scrape the download link yourself. If the Chrome tools aren't available,
  permission is refused, or the user isn't logged in to Nexus, open the page with `nexus open`
  and ask the user to click.
- Don't run the game unless asked.

## Install a mod by name

1. **Find it:** `nexus search "<name>" --json`. Pick by name, author and endorsements. If
   several are plausible, ask.
2. **Check it:** `nexus mod <id> --json`.
   - Read `requirements`, the description (look for VR/SE/AE compatibility notes) and
     `dlc_requirements`.
   - For each requirement, check whether it's already installed: `mods list --filter <name>`
     or `plugins list --filter <name>`.
   - Plan to install missing requirements first. SKSE itself is a manual install; see
     skyrim-vr.md.
3. **Pick the file:** `nexus files <id> --json`. Choose the right MAIN file (VR build if one
   exists; otherwise SE 1.5.97 builds are usually the compatible ones for VR). Note the
   `file_id`.
4. **Download:** first check `downloads list --filter <name> --json`; skip this step if the
   archive is already there.
   - **With Claude in Chrome** (preferred; follow the `claude-in-chrome` skill to load its
     tools):
     1. `nexus open <id> --file <file_id> --print-only --json` gives the "Mod Manager Download"
        page `url` without opening the default browser.
     2. Open that URL in a new Chrome tab, find the **Slow download** button and click it.
        Nexus counts down for a few seconds, then hands an `nxm://` link to MO2.
     3. The first time, Chrome shows its own "Open Mod Organizer?" prompt, which the extension
        can't click. Ask the user to tick **Always allow www.nexusmods.com…** and click
        **Open**. It won't come back.
     4. Run `downloads wait --nexus-id <id> --file-id <file_id> --timeout 120 --json`. On a
        timeout, screenshot the tab to see why (login wall, button not found, prompt still
        open).
   - **Without it:** `nexus open <id> --file <file_id> --json` opens the page in the user's
     browser. Tell them: *"Click **Slow download** on the page that just opened; MO2 will pick
     it up."* Then run `downloads wait --nexus-id <id> --file-id <file_id> --json` (default
     timeout 600 s; use a long Bash timeout, or run it in the background). For an old file
     (`nexus files --all`) the user needs longer to find the button; pass `--timeout 3600`.
   - If the archive is already downloaded, `downloads wait` returns at once with
     `already_present: true`.
5. **Install:** `install "<file name from the wait result>" --json`.
   - A simple archive installs without MO2's Quick Install dialog; pass `--name` to choose
     the mod name. (`--interactive` brings the dialog back.)
   - If the archive is a FOMOD or BAIN installer, MO2 shows its wizard. Tell the user before
     you run it, and suggest the options they should pick, based on the mod page.
   - The command blocks until they finish (`--timeout` defaults to 3600 s; set the Bash
     timeout to match or run it in the background).
   - MO2 may ask *"No category found ... proceed without setting a category?"*. Tell the user
     to answer **Yes**: answering No cancels the install.
   - The result gives `mod`, `priority` and `plugins`. Unless you pass `--no-enable`, the mod
     is enabled and the plugins the install added are enabled and saved (`plugins_enabled`).
6. **Verify:**
   - If an installer (FOMOD) result has empty `plugins` when patches were expected, the user's
     selections didn't install. List the archive with 7-Zip and either re-run the install or
     extract the specific patch plugins into the mod folder, then `refresh` and `plugins enable`.
   - Enable anything in `plugins_not_found` with `plugins enable`, then check it with
     `plugins list --filter <plugin> --json`. For a reinstall, existing plugins keep their
     state.
   - `plugins missing-masters --json` must return `[]`.
7. **Summarise** for the user: what was installed, from which file, and anything they need to
   do in-game (MCM setup, new save, etc.).

## Other common tasks

- **What do I have?** Use `mods list --json` (priority order, `active`, `separator`) and
  `plugins list --json` (load order, flags, missing masters).
- **Enable/disable:** `mods enable|disable <name>...`, `plugins enable|disable <file>...`.
- **Order:**
  - `mods priority <name> <n>`: a higher number wins file conflicts.
  - `plugins move <file> <n>`: priority in the load order. ESMs stay at the top, and MO2 won't
    move a plugin above one of its masters: to move a mod's plugin and its patches, move the
    master first, then each patch.
  - With DynDOLOD installed, keep `DynDOLOD.esp` and `Occlusion.esp` last: move new plugins
    to the priority `DynDOLOD.esp` has.
  - Re-check `plugins missing-masters` after reordering.
- **Organise:** `mods separator "<label>" --priority <n>`.
- **Conflicts:**
  - `vfs conflicts <mod> --json`: loose files this mod wins or loses.
  - `vfs origin <path>`: which mod provides a file in Data.
  - `vfs ls <dir>`: list a folder of the virtual Data.
- **Patch-style updates** (an UPDATE file holding only a few files, e.g. one plugin): install
  it as its own mod (`install <archive> --name "<Mod> - Update"`) and give it a higher priority
  than the main mod. Don't install it into the main mod: if the user picks **Replace** in
  MO2's merge prompt, the main mod's files are deleted.
- **Reinstall/update:** download the new file the same way, then `install` it. MO2 asks the
  user whether to merge or replace.
- **Run tools:** `executables --json`, then `run "<title>"`. Add `--wait` only for short tools.
  MO2 shows a lock overlay while it waits.
- **After external changes** (the user edited files by hand): `refresh`. If the user changed
  things in MO2's window, a plain `refresh` keeps them; `--no-save` would discard mod-list
  changes.

Full command reference: [references/commands.md](references/commands.md).
Skyrim VR specifics: [references/skyrim-vr.md](references/skyrim-vr.md).
Troubleshooting the bridge: [references/troubleshooting.md](references/troubleshooting.md).
