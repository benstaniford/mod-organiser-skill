# Working with the user through the skill

These are lessons on running a long modding session with a person in the loop.

## Downloads and installs

- **One install at a time.** Downloading several files at once is fine: click (or have the user
  click) each **Slow download**, and the `downloads wait` calls can queue up in a background
  job.
- **Claude can click Slow download through Claude in Chrome.** It's the user's own browser and
  Nexus login, and the same click the user would make. Chrome then shows a native "Open Mod
  Organizer?" prompt that the extension can't click. Have the user tick **Always allow** once.
  Don't go further than that click: no logging in, no Premium offers, no fetching the link.
- **A cancelled download blocks the retry.** On a patchy connection MO2 can stall a download.
  When the user cancelled one and Claude clicked Slow download again, the retry wrote into the
  same `.unfinished` file. MO2 hung as it finished (2026-12-13), and after the restart it said
  "Already Started", and **Resume** did nothing. The file was complete: `7z t` passed.
  Fix: copy `<file>.unfinished` and its `.meta` to a scratch folder under the real name and
  `install <full path>`. To avoid it, have the user remove a cancelled entry from MO2's
  Downloads tab before downloading the file again.
- **Read the FOMOD before the user clicks through.** Pull `fomod/ModuleConfig.xml` out of the
  archive with 7-Zip into its own scratch folder, then summarise the steps and options with a
  script run under `python -I`, kept outside that folder. That way the user gets a
  step-by-step list of what to pick before the dialog opens.
- **Match a patch hub's conditions against `plugins list`** before the install, to say which
  patches it will tick by itself.
- **After every install, check the result and the full order.** The checks:
  - `plugins_enabled` and `plugins_not_found` in the install result;
  - `plugins missing-masters` must return `[]`;
  - the tail of `plugins list`.

  New plugins land after `DynDOLOD.esp`; move them above it.
- **Check archives before installing.** List them with 7-Zip: a plugin-only "update" and a
  `Data\` root folder both change how to install.

## Reordering safely

- Moving one plugin at a time with `plugins move <file> <n>` from top to bottom gives an exact
  order. Write the target list to a file, apply it, then compare the saved `plugins.txt`
  against it.
- Before any loop that changes state, print how many items it will touch (see
  [windows-shell.md](windows-shell.md)).
- **Back up before a repair:** copy `plugins.txt` and `loadorder.txt` next to themselves with
  a dated suffix.

## Talking to the user

- Give installer picks as a short list per page. Explain only the choices that matter (VR,
  ENB, parallax, the mods they already have).
- When the user asks about a mod they already have (SMIM), say so and show its state.
- When a mod they ask about conflicts with the setup (ELFX against Lux Orbis), explain why and
  offer the alternative that fits.
- When something breaks, say so plainly, repair it, verify it, then find the cause and report
  it honestly, even when it was the agent's own mistake.
