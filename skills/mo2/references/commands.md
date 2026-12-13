# `mo2` command reference

Invoke as `python -m mo2cli <command> [options] --json`. The global options work before or
after the command:

- `--json`: machine-readable output.
- `--instance NAME`: choose an instance when several copies of MO2 are running.
- `--game DOMAIN`: Nexus game domain. The default comes from MO2's managed game, else
  `skyrimspecialedition`.

Exit codes:
- 0: OK.
- 1: error. With `--json`, the output is `{"ok": false, "error": "..."}`.
- 2: MO2 or the bridge is not reachable.

## MO2 state

| Command | Result (JSON) |
|---|---|
| `status` | `mo2_version`, `instance`, `profile`, `game{name, nexus_domain, directory, version}`, `paths{mods, downloads, overwrite}`, `counts`, `busy`, `download_event_seq` |
| `refresh [--no-save]` | `{refreshed, saved}`. Rescans mods and plugins. By default MO2 saves the mod list first; `--no-save` discards unsaved mod-list changes. |
| `executables` | `[{title, binary, arguments, custom}]`. Read from `ModOrganizer.ini`, which MO2 writes only when it closes: executables the user has just added in MO2's window don't appear until then. `run` with the program's full path works regardless. |
| `run TITLE_OR_PATH [args...] [--cwd D] [--wait]` | `{started, handle}`; with `--wait`, `{finished, exit_code}`. |

## Mods (left pane)

| Command | Notes |
|---|---|
| `mods list [--filter TEXT] [--active\|--inactive\|--state S] [--no-separators]` | Priority order, lowest first. Each item: `name, display_name, priority, active, separator, foreign, version, nexus_id`. `--filter` takes a substring or glob. |
| `mods info NAME` | Adds `path, plugins[], file_count, newest_version, categories, url, installation_file, notes`. |
| `mods enable NAME...` / `mods disable NAME...` | |
| `mods priority NAME N` | Higher priority overwrites lower in file conflicts. |
| `mods rename NAME NEW` | |
| `mods separator LABEL [--priority N]` | Creates `LABEL_separator`. |
| `mods remove NAME --yes` | **Deletes the mod folder.** Needs the user's consent. One mod per call. MO2 is blocked while it deletes (about a minute per GB); the CLI waits up to 15 minutes. |

## Plugins (right pane)

| Command | Notes |
|---|---|
| `plugins list [--filter] [--active\|--inactive\|--state S]` | Sorted by priority. Each item: `name, state (active/inactive/missing), priority, load_order (-1 if inactive), master_flag, light_flag, origin (mod), masters, missing_masters, inactive_masters`. |
| `plugins enable FILE...` / `plugins disable FILE...` | `{names, active, saved}`. The change is written to the profile's `plugins.txt`, so it survives a refresh. `saved: false` means there was no `plugins.txt` to update. |
| `plugins move FILE N` | Sets the plugin's priority (load order position). |
| `plugins missing-masters` | `[{plugin, origin, missing_masters, inactive_masters}]` for active plugins. Empty means healthy. |

## Downloads and install

| Command | Notes |
|---|---|
| `downloads list [--filter] [--not-installed]` | `downloads[]`, newest first: `file, path, size, mod_name, nexus_id, file_id, installed`. Also `recent_events`. |
| `downloads wait --nexus-id ID [--file-id F] [--fresh] [--timeout S]` | Returns as soon as a matching archive exists. Otherwise it waits for MO2 to finish one, including downloads started by an nxm link in the browser. `--fresh` ignores archives already on disk. |
| `downloads wait --id N` / `--since SEQ` / (no selector) | Waits by download id, for any download after an event seq, or for the next download to complete. |
| `downloads url URL... [--wait]` | Direct (non-Nexus) URLs only. |
| `install ARCHIVE [--name NAME] [--no-enable] [--interactive] [--timeout S]` | ARCHIVE is a downloads-folder file name, a unique part of one, or a full path. A simple archive installs without MO2's Quick Install dialog (as `--name`, or MO2's guessed name); `--interactive` shows that dialog. FOMOD and BAIN wizards always show; the command blocks while the user goes through them. Returns `mod, new, enabled, priority, path, plugins[], version, plugins_enabled[], plugins_not_found[]`. Unless `--no-enable`, it waits for MO2's post-install refresh, then enables the mod, then enables and saves the plugins the install added (a reinstall leaves existing plugins as they were). `plugins_not_found` lists plugins MO2 hadn't picked up; enable those with `plugins enable`. A `warning` appears if MO2 didn't finish refreshing within 60 s (for example while an error dialog is open); then check `enabled` and use `mods enable` / `plugins enable`. |

## Virtual file system

| Command | Notes |
|---|---|
| `vfs origin PATH` | `PATH` is relative to Data (`textures/x.dds`). Returns `winner, origins[], real_path`. `origins[0]` wins. |
| `vfs ls [DIR]` | `directories[]`, `files[{name, origin}]` |
| `vfs conflicts MOD [--limit N]` | `winning[]` (this mod overrides others) and `losing[]` (overridden), plus counts. Loose files only; BSAs aren't included. |

MO2 recalculates file origins only on a refresh. After `mods priority` or `mods enable/disable`, the next `vfs` command refreshes first (it takes a few seconds longer), so its answer reflects the change.

## Nexus Mods (no MO2 needed)

| Command | Notes |
|---|---|
| `nexus search QUERY [--count N] [--adult]` | Name search sorted by endorsements: `mods[{modId, name, summary, author, version, endorsements, downloads, updatedAt, url}]`. |
| `nexus mod ID [--full]` | `name, summary, version, author, description` (plain text, truncated unless `--full`), `requirements[{mod_id, name, notes, external, url}]`, `dlc_requirements`. |
| `nexus files ID [--all]` | Current files: `[{file_id, name, version, category (MAIN/UPDATE/OPTIONAL/MISCELLANEOUS), size_bytes, uploaded, file_name, description, download_page}]`. `--all` adds old and archived files: use it when an older build is the one that works (e.g. the last VR-compatible version). |
| `nexus open ID [--file FILE_ID] [--print-only]` | Opens the Mod Manager Download page in the default browser. The user clicks "Slow download" and MO2 receives the nxm link. |

`NEXUS_API_KEY` (optional) is sent if set; it raises rate limits.
