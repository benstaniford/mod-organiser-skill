# CLAUDE.md

MO2 bridge: a Python plugin for Mod Organizer 2 (`mo2_plugin/claude_bridge`), a stdlib-only CLI
(`cli/mo2cli`), and a Claude skill (`skills/mo2`).

## Layout
- `mo2_plugin/claude_bridge/handlers.py`: every bridge method (`Bridge.methods`). It's Qt-free:
  it takes the organizer, the `mobase` module and a `call_later` scheduler. Operations that
  finish later return a `Deferred`.
- `mo2_plugin/claude_bridge/protocol.py`: newline-delimited JSON plus a token check. Qt-free.
- `mo2_plugin/claude_bridge/server.py`: the `QTcpServer` glue and the discovery file. Every
  Qt slot goes through `_guard`, because an exception escaping a PyQt slot aborts MO2.
- `mo2_plugin/claude_bridge/__init__.py`: the `IPluginTool` (Tools > Claude Bridge) and its
  start/stop lifecycle.
- `cli/mo2cli/cli.py`: argparse commands. Each pairs a function that calls a bridge method
  with a human renderer. `--json` prints the raw result.
- `cli/mo2cli/nexus.py`: Nexus v2 GraphQL. No API key is needed.

- `docs/lessons/`: lessons from real use, in four categories:
  - MO2 internals (read these before changing `handlers.py`);
  - Skyrim VR modding;
  - agent workflow;
  - Windows PowerShell pitfalls.

  Add new lessons there, and mirror any that change the skill's rules in `skills/mo2/`.

## Conventions
- Adding a bridge method:
  1. Add a method to `Bridge` and register it in `self.methods`.
  2. Add a CLI command in `build_parser`.
  3. Add a test in `tests/test_handlers.py`.
  4. Document it in `skills/mo2/references/commands.md`.
- MO2's embedded Python is 3.12 with PyQt6. Plugin code may use only the standard library,
  PyQt6 and mobase. The CLI may use only the standard library.
- Type reference for mobase: the `mobase-stubs` 2.5.x package (dev extra).

## Test
`python -m pytest`. For a live test, restart MO2 (the plugin is junction-linked from this repo),
then run `python -m mo2cli status`.
