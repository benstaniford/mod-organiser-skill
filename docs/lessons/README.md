# Lessons learned

These are notes from the first real use of the bridge, CLI and skill: building a Skyrim VR
setup from empty in December 2026.

| File | What it covers |
|---|---|
| [mo2-internals.md](mo2-internals.md) | How MO2 2.5.2 handles plugin state, load order, refreshes, installs and object lifetimes. Read before changing `handlers.py`. |
| [skyrim-vr-modding.md](skyrim-vr-modding.md) | VR foundations, graphics limits, DynDOLOD 3 in VR, and awkward installs (update files, empty FOMODs, patch hubs). |
| [agent-workflow.md](agent-workflow.md) | Running a session with the user: downloads, reading FOMODs ahead, checking after installs, reordering safely. |
| [windows-shell.md](windows-shell.md) | Windows PowerShell 5.1 traps, including the `ConvertFrom-Json` one that scrambled a load order. |

When a lesson changes what the skill should tell Claude, also update `skills/mo2/`.
