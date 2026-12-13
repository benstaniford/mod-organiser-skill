# Troubleshooting the bridge

| Symptom | Fix |
|---|---|
| `status` exits 2: "not running" | MO2 isn't open, or the plugin didn't load. Ask the user to start MO2 and check that **Tools > Claude Bridge** exists. If it doesn't, check MO2's log (`<instance>\logs\mo_interface.log`) for `claude_bridge` errors, and check that `<MO2>\plugins\claude_bridge` links to this repo (`scripts\install.ps1`). |
| "bad token" | MO2 restarted while an old discovery file was cached. Run the command again. |
| "could not connect" | The plugin was stopped (Tools > Claude Bridge > Start server), or MO2 crashed and left a stale discovery file in `%LOCALAPPDATA%\ModOrganizer\claude-bridge`. |
| `install` times out | The user hasn't finished the installer dialog. Ask, then retry with a longer `--timeout`. |
| "busy (installing ...)" | Another install is still open in MO2. Wait for it. |
| `install`: "cancelled or failed" | The user cancelled a dialog. Usually it's MO2's "No category found" prompt: run the install again and have the user answer **Yes**. |
| `mods list` looks scrambled after a removal (Overwrite listed as a mod, priority gaps), or MO2's log says "invalid mod index" | Bridge bug fixed in `mods.remove`, which used to refresh with saving. Change nothing. Snapshot the profile folder, compare `modlist.txt` with `mods list`, and have the user restart MO2: modlist.txt on disk has been correct each time. |
| "lost the connection to MO2" | MO2 closed, crashed or hung mid-request. Ask the user whether MO2 is responding. For Skyrim VR hangs, see the SteamVR note in skyrim-vr.md. |
| Plugin states revert after a refresh | Fixed in the bridge: `plugins enable/disable` now writes `plugins.txt`. If `saved` is `false`, the profile has no `plugins.txt`; ask the user to tick the plugin in MO2. |
| `downloads wait` times out | The click didn't happen, the nxm link went to another program (Vortex), or the download failed. If Claude clicked in Chrome, screenshot the tab first. Otherwise ask what happened; `downloads list` shows what's on disk. |
| MO2 says "Already Started" for a file, or a download sits in `.unfinished` and Resume does nothing | Run `7z t` on `<downloads>\<file>.unfinished`. If it passes, copy it and its `.meta` to a scratch folder under the real name and `install <full path>`. Otherwise have the user remove the entry in MO2's Downloads tab, then download again. |
| Chrome: Nexus page asks to log in | Don't log in for the user. Ask them to log in to Nexus in Chrome, then click again. |
| Chrome: "Open Mod Organizer?" prompt after Slow download | A native Chrome prompt the extension can't click. Ask the user to tick **Always allow www.nexusmods.com to open links of this type** and click **Open**; it won't come back. |
| Nexus download opens Vortex instead of MO2 | MO2's nxm handler (`%LOCALAPPDATA%\ModOrganizer\nxmhandler.ini`) maps games to programs. Ask the user to re-register MO2 for this game (MO2 Settings > Nexus > Associate with "Download with manager" links). |
| "Nexus API HTTP 429" | Rate limited. Wait a minute, or set `NEXUS_API_KEY`. |
| Several MO2 instances running | Pass `--instance "<name>"` (shown in the warning). Stale discovery files (dead MO2, or a PID Windows reused) are deleted automatically, so the warning means two copies of MO2 really are open. Check Task Manager; launches through MO2 can time out while a second copy is open. |
| A loop over filtered `--json` output acts on every plugin or mod | Windows PowerShell 5.1 trap: `ConvertFrom-Json` passes a JSON array down the pipeline as **one** object, so `cmd --json \| ConvertFrom-Json \| Where-Object {...}` lets the whole list through. Wrap it in parentheses: `((cmd --json \| ConvertFrom-Json) \| Where-Object {...})`. Before any loop that moves, enables or renames, print how many items it will touch. Once, this moved every plugin to one slot and reversed most of the load order. |
