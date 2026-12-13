# mod-organiser-skill

Lets Claude (or you) drive **Mod Organizer 2** from the command line: list, install, enable
and reorder mods and plugins, inspect conflicts, and look up mods on Nexus.

```
mo2 CLI ──TCP 127.0.0.1 (JSON lines + token)──▶ Claude Bridge plugin (inside MO2) ──▶ mobase API
   └──HTTPS──▶ Nexus Mods v2 GraphQL API (search, mod details, file lists)
```

| Part | Where | What |
|---|---|---|
| MO2 plugin | `mo2_plugin/claude_bridge/` | A Python `IPluginTool` running a local socket server on MO2's Qt main thread. |
| CLI | `cli/mo2cli/` | `mo2` / `python -m mo2cli`. Standard library only. Human tables, or `--json`. |
| Skill | `skills/mo2/` | Teaches Claude the workflows: find, download, install, verify. |

## Install

Requires MO2 2.5+ with its Python plugin support, and Python 3.10+ on PATH.

```powershell
.\scripts\install.ps1 -MO2Path C:\Modding\MO2
```

This links the plugin into `<MO2>\plugins\claude_bridge`, installs the CLI for your user
(editable) and links the skill into `~\.claude\skills\mo2`. Restart MO2 afterwards. Check
**Tools > Claude Bridge**, then run:

```powershell
python -m mo2cli status
```

`.\scripts\install.ps1 -Uninstall` reverses all three steps.

## Use

Ask Claude, for example "install SkyUI VR in MO2". The skill:

1. Searches Nexus and checks the mod's requirements.
2. Picks the right file.
3. Opens its download page and clicks **Slow download** for you in Chrome (with the Claude in
   Chrome extension). Without the extension, it opens the page and you click.
4. Waits for MO2 to finish the download.
5. Installs and enables the mod. MO2's Quick Install dialog is skipped; you click through
   any FOMOD or BAIN wizard.
6. Checks for missing masters.

Downloading goes through the website because, without Nexus Premium, Nexus only gives out
download links there. The first time, Chrome asks whether nexusmods.com may open Mod
Organizer: tick **Always allow** and click **Open**.

Or use the CLI yourself:

```powershell
python -m mo2cli mods list --active
python -m mo2cli plugins missing-masters
python -m mo2cli nexus search "address library"
python -m mo2cli install "SkyUI_5_2_SE.7z"
```

See `skills/mo2/references/commands.md` for every command.

## Security

- The server binds only to `127.0.0.1`.
- Each MO2 session creates a random token. It's written, with the port, to
  `%LOCALAPPDATA%\ModOrganizer\claude-bridge\<pid>.json`.
- Any process running as your Windows user can read that file and drive MO2. Nothing else
  can.

## Develop

```powershell
python -m pip install --user -e .[dev]
python -m pytest
```

The handlers (`handlers.py`) and the wire protocol (`protocol.py`) are Qt-free and tested
against a fake organizer (`tests/fakes.py`). Only `server.py` and `__init__.py` need MO2.
After editing plugin code, restart MO2.
