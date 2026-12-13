"""`mo2` command line: drive Mod Organizer 2 through the Claude Bridge plugin.

Every command takes --json for machine-readable output (what Claude uses).
Exit codes: 0 ok, 1 error from MO2/Nexus or bad input, 2 MO2 not reachable.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from typing import Any, Callable

from . import __version__, nexus
from .client import BridgeError, Client, NotRunning, find_bridges

EXIT_OK, EXIT_ERROR, EXIT_NOT_RUNNING = 0, 1, 2


# --------------------------------------------------------------------------- output helpers


def table(rows: list[dict[str, Any]], columns: list[tuple[str, str]], max_width: int = 60) -> str:
    if not rows:
        return "(none)"

    def cell(row: dict[str, Any], key: str) -> str:
        v = row.get(key, "")
        if isinstance(v, bool):
            v = "yes" if v else ""
        elif isinstance(v, (list, tuple)):
            v = ", ".join(str(x) for x in v)
        s = "" if v is None else str(v)
        return s if len(s) <= max_width else s[: max_width - 1] + "â€¦"

    cells = [[cell(r, k) for k, _ in columns] for r in rows]
    widths = [max(len(h), *(len(c[i]) for c in cells)) for i, (_, h) in enumerate(columns)]
    lines = ["  ".join(h.ljust(w) for (_, h), w in zip(columns, widths))]
    lines.append("  ".join("-" * w for w in widths))
    lines += ["  ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip() for row in cells]
    return "\n".join(lines)


def kv(pairs: list[tuple[str, Any]]) -> str:
    width = max(len(k) for k, _ in pairs)
    out = []
    for k, v in pairs:
        if isinstance(v, (list, tuple)):
            v = ", ".join(str(x) for x in v) or "-"
        out.append(f"{k.ljust(width)}  {v}")
    return "\n".join(out)


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return str(n)


def fmt_time(ts: Any) -> str:
    try:
        return _dt.datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError):
        return str(ts or "")


# --------------------------------------------------------------------------- command plumbing


class Ctx:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self._client: Client | None = None

    @property
    def client(self) -> Client:
        if self._client is None:
            self._client = Client(instance=self.args.instance)
        return self._client

    def call(self, method: str, params: dict[str, Any] | None = None, timeout: float | None = 60.0) -> Any:
        return self.client.call(method, params, timeout=timeout)

    def nexus_domain(self) -> str:
        if self.args.game:
            return self.args.game
        try:
            bridges = find_bridges()
        except Exception:
            bridges = []
        for b in bridges:
            if b.get("nexus_domain"):
                return str(b["nexus_domain"])
        return nexus.DEFAULT_DOMAIN


Renderer = Callable[[Any, argparse.Namespace], str]


def _emit(result: Any, args: argparse.Namespace, render: Renderer | None) -> None:
    if args.json or render is None:
        print(json.dumps(result, indent=2, default=str, ensure_ascii=False))
    else:
        text = render(result, args)
        if text:
            print(text)


# --------------------------------------------------------------------------- renderers


def r_status(s: dict[str, Any], _a: argparse.Namespace) -> str:
    g, p, c = s["game"], s["paths"], s["counts"]
    return kv(
        [
            ("MO2", s["mo2_version"]),
            ("Bridge", s["bridge_version"]),
            ("Instance", f"{s['instance']}  ({s['base_path']})"),
            ("Profile", s["profile"]),
            ("Game", f"{g['name']} {g['version']}  (nexus: {g['nexus_domain']})"),
            ("Game dir", g["directory"]),
            ("Mods", f"{c['mods_active']} active / {c['mods']}"),
            ("Plugins", f"{c['plugins_active']} active / {c['plugins']}"),
            ("Mods dir", p["mods"]),
            ("Downloads dir", p["downloads"]),
            ("Overwrite dir", p["overwrite"]),
            ("Busy", s.get("busy") or "no"),
        ]
    )


def r_mods(rows: list[dict[str, Any]], _a: argparse.Namespace) -> str:
    view = []
    for r in rows:
        name = f"== {r['display_name']} ==" if r["separator"] else r["name"]
        on = "" if r["separator"] else "*" if r.get("foreign") else "+" if r["active"] else "-"
        view.append(dict(r, name=name, on=on, nexus_id=r["nexus_id"] if r["nexus_id"] and r["nexus_id"] > 0 else ""))
    out = table(view, [("priority", "PRI"), ("on", "ON"), ("name", "MOD"), ("version", "VERSION"), ("nexus_id", "NEXUS")])
    return out + ("\n(* = DLC/unmanaged, always loaded)" if any(r.get("foreign") for r in rows) else "")


def r_mod_info(m: dict[str, Any], _a: argparse.Namespace) -> str:
    return kv(
        [
            ("Name", m["name"]),
            ("Active", m["active"]),
            ("Priority", m["priority"]),
            ("Version", f"{m['version']} (newest {m['newest_version'] or '?'})"),
            ("Nexus ID", m["nexus_id"]),
            ("Plugins", m["plugins"]),
            ("Files", m["file_count"]),
            ("Categories", m["categories"]),
            ("Path", m["path"]),
            ("Archive", m["installation_file"]),
            ("URL", m["url"]),
            ("Notes", m["notes"] or "-"),
        ]
    )


def r_plugins(rows: list[dict[str, Any]], _a: argparse.Namespace) -> str:
    view = []
    for r in rows:
        flags = "M" if r["master_flag"] else ""
        flags += "L" if r["light_flag"] else ""
        problems = []
        if r["missing_masters"]:
            problems.append("missing: " + ", ".join(r["missing_masters"]))
        if r["inactive_masters"]:
            problems.append("inactive: " + ", ".join(r["inactive_masters"]))
        view.append(
            dict(
                r,
                on="+" if r["state"] == "active" else "-",
                lo="" if r["load_order"] < 0 else f"{r['load_order']:02X}",
                flags=flags,
                problems="; ".join(problems),
            )
        )
    return table(
        view,
        [("priority", "PRI"), ("lo", "LO"), ("on", "ON"), ("name", "PLUGIN"), ("flags", "FLAGS"), ("origin", "ORIGIN"), ("problems", "PROBLEMS")],
    )


def r_missing(rows: list[dict[str, Any]], _a: argparse.Namespace) -> str:
    if not rows:
        return "No active plugin is missing a master."
    return table(rows, [("plugin", "PLUGIN"), ("origin", "MOD"), ("missing_masters", "MISSING"), ("inactive_masters", "INACTIVE")])


def r_downloads(res: dict[str, Any], _a: argparse.Namespace) -> str:
    rows = [
        dict(r, size_h=human_size(r["size"]), when=fmt_time(r["modified"]), inst="yes" if r["installed"] else "")
        for r in res["downloads"]
    ]
    return table(rows, [("file", "FILE"), ("mod_name", "MOD"), ("nexus_id", "NEXUS"), ("file_id", "FILE ID"), ("size_h", "SIZE"), ("when", "DOWNLOADED"), ("inst", "INSTALLED")])


def r_download_event(ev: dict[str, Any], _a: argparse.Namespace) -> str:
    extra = " (was already downloaded)" if ev.get("already_present") else ""
    return f"Download {ev.get('status', 'complete')}: {ev.get('file') or ev.get('path')}{extra}"


def r_install(res: dict[str, Any], _a: argparse.Namespace) -> str:
    verb = "Installed" if res["new"] else "Reinstalled/merged"
    lines = [f"{verb} '{res['mod']}' (priority {res['priority']}, {'enabled' if res['enabled'] else 'disabled'})"]
    if res["plugins"]:
        lines.append("Plugins: " + ", ".join(res["plugins"]))
    if res.get("plugins_enabled"):
        lines.append("Enabled plugins: " + ", ".join(res["plugins_enabled"]))
    if res.get("plugins_not_found"):
        lines.append("Not in the plugin list yet: " + ", ".join(res["plugins_not_found"]))
    if res.get("warning"):
        lines.append("Warning: " + res["warning"])
    return "\n".join(lines)


def r_origin(res: dict[str, Any], _a: argparse.Namespace) -> str:
    if not res["origins"]:
        return f"{res['path']}: not in the virtual Data folder"
    lines = [f"{res['path']}", f"  wins:   {res['winner']}"]
    for o in res["origins"][1:]:
        lines.append(f"  loses:  {o}")
    if res["real_path"]:
        lines.append(f"  file:   {res['real_path']}")
    return "\n".join(lines)


def r_ls(res: dict[str, Any], _a: argparse.Namespace) -> str:
    lines = [f"Data\\{res['path']}" if res["path"] else "Data"]
    lines += [f"  {d}\\" for d in res["directories"]]
    lines += [f"  {f['name']}  [{f['origin']}]" for f in res["files"]]
    return "\n".join(lines)


def r_conflicts(res: dict[str, Any], _a: argparse.Namespace) -> str:
    lines = [
        f"{res['mod']}: {res['files_scanned']} files, wins {res['winning_count']}, loses {res['losing_count']}"
        + (" (scan truncated)" if res["truncated"] else "")
    ]
    for e in res["winning"]:
        lines.append(f"  WIN   {e['file']}  over {', '.join(e['others'])}")
    for e in res["losing"]:
        lines.append(f"  LOSE  {e['file']}  to {e['winner']}")
    lines.append(res["note"])
    return "\n".join(lines)


def r_executables(rows: list[dict[str, Any]], _a: argparse.Namespace) -> str:
    return table(rows, [("title", "TITLE"), ("binary", "BINARY"), ("arguments", "ARGS")], max_width=80)


def r_nexus_search(res: dict[str, Any], _a: argparse.Namespace) -> str:
    rows = [dict(m, updated=(m.get("updatedAt") or "")[:10]) for m in res["mods"]]
    head = f"{res['total']} matches on {res['domain']} (showing {len(rows)})"
    return head + "\n" + table(rows, [("modId", "ID"), ("name", "NAME"), ("author", "AUTHOR"), ("version", "VER"), ("endorsements", "ENDORSE"), ("updated", "UPDATED")])


def r_nexus_mod(m: dict[str, Any], _a: argparse.Namespace) -> str:
    reqs = [f"{r['name']} ({r['mod_id'] or r['url']})" + (f" - {r['notes']}" if r["notes"] else "") for r in m["requirements"]]
    out = kv(
        [
            ("Mod", f"{m['name']} [{m['modId']}]  v{m.get('version', '')}"),
            ("Author", m.get("author")),
            ("Updated", (m.get("updatedAt") or "")[:10]),
            ("Endorsements", m.get("endorsements")),
            ("URL", m["url"]),
            ("Summary", m.get("summary")),
            ("Requires", reqs or "-"),
            ("DLC", m["dlc_requirements"] or "-"),
        ]
    )
    return out + "\n\n" + m["description"]


def r_nexus_files(rows: list[dict[str, Any]], _a: argparse.Namespace) -> str:
    view = [dict(f, size=human_size(f["size_bytes"]), when=fmt_time(f["uploaded"])[:10]) for f in rows]
    return table(view, [("file_id", "FILE ID"), ("category", "CATEGORY"), ("name", "NAME"), ("version", "VER"), ("size", "SIZE"), ("when", "UPLOADED")])


def r_message(key: str) -> Renderer:
    return lambda res, _a: str(res.get(key, res)) if isinstance(res, dict) else str(res)


# --------------------------------------------------------------------------- command functions


def c_status(ctx: Ctx) -> Any:
    return ctx.call("status")


def c_refresh(ctx: Ctx) -> Any:
    return ctx.call("refresh", {"save": not ctx.args.no_save})


def _state(a: argparse.Namespace) -> str:
    return "active" if a.active else "inactive" if a.inactive else a.state or "all"


def c_mods_list(ctx: Ctx) -> Any:
    a = ctx.args
    return ctx.call("mods.list", {"filter": a.filter, "state": _state(a), "separators": not a.no_separators})


def c_mods_info(ctx: Ctx) -> Any:
    return ctx.call("mods.info", {"name": ctx.args.name})


def c_mods_enable(ctx: Ctx) -> Any:
    return ctx.call("mods.set_active", {"names": ctx.args.names, "active": True})


def c_mods_disable(ctx: Ctx) -> Any:
    return ctx.call("mods.set_active", {"names": ctx.args.names, "active": False})


def c_mods_priority(ctx: Ctx) -> Any:
    return ctx.call("mods.set_priority", {"name": ctx.args.name, "priority": ctx.args.priority})


def c_mods_rename(ctx: Ctx) -> Any:
    return ctx.call("mods.rename", {"name": ctx.args.name, "new_name": ctx.args.new_name})


def c_mods_remove(ctx: Ctx) -> Any:
    if not ctx.args.yes:
        raise UsageError("removing a mod deletes its folder; re-run with --yes to confirm")
    # MO2 deletes the folder on its GUI thread; a large mod takes minutes.
    return ctx.call("mods.remove", {"name": ctx.args.name}, timeout=900)


def c_mods_separator(ctx: Ctx) -> Any:
    return ctx.call("mods.create_separator", {"name": ctx.args.name, "priority": ctx.args.priority})


def c_plugins_list(ctx: Ctx) -> Any:
    a = ctx.args
    return ctx.call("plugins.list", {"filter": a.filter, "state": _state(a)})


def c_plugins_enable(ctx: Ctx) -> Any:
    return ctx.call("plugins.set_active", {"names": ctx.args.names, "active": True})


def c_plugins_disable(ctx: Ctx) -> Any:
    return ctx.call("plugins.set_active", {"names": ctx.args.names, "active": False})


def c_plugins_move(ctx: Ctx) -> Any:
    return ctx.call("plugins.set_priority", {"name": ctx.args.name, "priority": ctx.args.priority})


def c_plugins_missing(ctx: Ctx) -> Any:
    return ctx.call("plugins.missing_masters")


def c_downloads_list(ctx: Ctx) -> Any:
    return ctx.call("downloads.list", {"filter": ctx.args.filter, "not_installed": ctx.args.not_installed})


def c_downloads_url(ctx: Ctx) -> Any:
    res = ctx.call("downloads.start", {"urls": ctx.args.urls})
    if ctx.args.wait:
        return ctx.call("downloads.wait", {"id": res["id"], "timeout": ctx.args.timeout}, timeout=ctx.args.timeout + 15)
    return res


def c_downloads_wait(ctx: Ctx) -> Any:
    a = ctx.args
    params: dict[str, Any] = {"timeout": a.timeout}
    if a.id is not None:
        params["id"] = a.id
    elif a.nexus_id:
        params.update({"nexus_id": a.nexus_id, "file_id": a.file_id, "fresh": a.fresh})
    elif a.since is not None:
        params["since"] = a.since
    return ctx.call("downloads.wait", params, timeout=a.timeout + 15)


def c_install(ctx: Ctx) -> Any:
    a = ctx.args
    return ctx.call(
        "install",
        {"archive": a.archive, "name": a.name, "enable": not a.no_enable, "interactive": a.interactive},
        timeout=a.timeout,
    )


def c_vfs_origin(ctx: Ctx) -> Any:
    return ctx.call("vfs.origin", {"path": ctx.args.path})


def c_vfs_ls(ctx: Ctx) -> Any:
    return ctx.call("vfs.ls", {"path": ctx.args.path})


def c_vfs_conflicts(ctx: Ctx) -> Any:
    return ctx.call("vfs.conflicts", {"name": ctx.args.name, "limit": ctx.args.limit}, timeout=300)


def c_executables(ctx: Ctx) -> Any:
    return ctx.call("executables.list")


def c_run(ctx: Ctx) -> Any:
    a = ctx.args
    params = {"executable": a.executable, "args": a.args, "cwd": a.cwd, "wait": a.wait}
    return ctx.call("run", params, timeout=None if a.wait else 60)


def c_nexus_search(ctx: Ctx) -> Any:
    a = ctx.args
    return nexus.search(" ".join(a.query), ctx.nexus_domain(), count=a.count, adult=a.adult)


def c_nexus_mod(ctx: Ctx) -> Any:
    a = ctx.args
    return nexus.mod_details(a.mod_id, ctx.nexus_domain(), description_chars=None if a.full else 4000)


def c_nexus_files(ctx: Ctx) -> Any:
    a = ctx.args
    return nexus.mod_files(a.mod_id, ctx.nexus_domain(), include_old=a.all)


def c_nexus_open(ctx: Ctx) -> Any:
    a = ctx.args
    domain = ctx.nexus_domain()
    url = nexus.open_download_page(a.mod_id, a.file, domain, launch=not a.print_only)
    return {
        "url": url,
        "opened": not a.print_only,
        "next": f"Click 'Slow download' on the page (with Claude in Chrome, or ask the user), then run: "
        f"mo2 downloads wait --nexus-id {a.mod_id}" + (f" --file-id {a.file}" if a.file else ""),
    }


class UsageError(Exception):
    pass


# --------------------------------------------------------------------------- parser


def build_parser() -> argparse.ArgumentParser:
    def common_options(top: bool) -> argparse.ArgumentParser:
        # Separate parsers for top level and subcommands: argparse shares
        # Action objects between parents, and the subcommand copies must
        # default to SUPPRESS so they don't overwrite a value given earlier.
        c = argparse.ArgumentParser(add_help=False)
        dflt = (lambda v: v) if top else (lambda _v: argparse.SUPPRESS)
        c.add_argument("--json", action="store_true", default=dflt(False), help="print JSON (for scripts and Claude)")
        c.add_argument("--instance", default=dflt(None), help="MO2 instance to use when several are running")
        c.add_argument("--game", default=dflt(None), help="Nexus game domain (default: from MO2, else skyrimspecialedition)")
        return c

    common = common_options(top=False)
    parser = argparse.ArgumentParser(
        prog="mo2",
        description="Control Mod Organizer 2 through the Claude Bridge plugin.",
        parents=[common_options(top=True)],
    )
    parser.add_argument("--version", action="version", version=f"mo2cli {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    def cmd(parent: Any, name: str, fn: Callable[[Ctx], Any], render: Renderer | None, help: str) -> argparse.ArgumentParser:
        p = parent.add_parser(name, parents=[common], help=help, description=help)
        p.set_defaults(fn=fn, render=render)
        return p

    def group(name: str, help: str) -> Any:
        g = sub.add_parser(name, help=help, description=help)
        return g.add_subparsers(dest="action", metavar="ACTION", required=True)

    cmd(sub, "status", c_status, r_status, "show MO2, instance, profile and game details")
    p = cmd(sub, "refresh", c_refresh, lambda r, _a: "refreshed" + ("" if r.get("saved", True) else " (unsaved changes discarded)"), "make MO2 rescan mods and plugins")
    p.add_argument("--no-save", action="store_true", help="don't save the mod list first (discards unsaved changes)")

    mods = group("mods", "list and change mods (left pane)")
    p = cmd(mods, "list", c_mods_list, r_mods, "list mods in priority order")
    p.add_argument("--filter", help="substring or glob on the mod name")
    st = p.add_mutually_exclusive_group()
    st.add_argument("--active", action="store_true", help="only enabled mods")
    st.add_argument("--inactive", action="store_true", help="only disabled mods")
    st.add_argument("--state", choices=("all", "active", "inactive"), help="same as --active / --inactive")
    p.add_argument("--no-separators", action="store_true", help="hide separators")
    p = cmd(mods, "info", c_mods_info, r_mod_info, "details of one mod")
    p.add_argument("name")
    for action, fn, verb in (("enable", c_mods_enable, "enable"), ("disable", c_mods_disable, "disable")):
        p = cmd(mods, action, fn, lambda r, _a, v=verb: f"{v}d: {', '.join(r['names'])}", f"{verb} one or more mods")
        p.add_argument("names", nargs="+")
    p = cmd(mods, "priority", c_mods_priority, lambda r, _a: f"{r['name']} -> priority {r['priority']}", "move a mod to a priority (higher wins conflicts)")
    p.add_argument("name")
    p.add_argument("priority", type=int)
    p = cmd(mods, "rename", c_mods_rename, lambda r, _a: f"renamed {r['old_name']} -> {r['name']}", "rename a mod")
    p.add_argument("name")
    p.add_argument("new_name")
    p = cmd(mods, "remove", c_mods_remove, lambda r, _a: f"removed {r['removed']}", "delete a mod from disk (needs --yes)")
    p.add_argument("name")
    p.add_argument("--yes", action="store_true", help="confirm deletion")
    p = cmd(mods, "separator", c_mods_separator, lambda r, _a: f"created separator {r['name']} at {r['priority']}", "create a separator")
    p.add_argument("name")
    p.add_argument("--priority", type=int)

    plugins = group("plugins", "list and change plugins / load order (right pane)")
    p = cmd(plugins, "list", c_plugins_list, r_plugins, "list plugins in load order")
    p.add_argument("--filter")
    st = p.add_mutually_exclusive_group()
    st.add_argument("--active", action="store_true", help="only enabled plugins")
    st.add_argument("--inactive", action="store_true", help="only disabled plugins")
    st.add_argument("--state", choices=("all", "active", "inactive"), help="same as --active / --inactive")
    for action, fn, verb in (("enable", c_plugins_enable, "enable"), ("disable", c_plugins_disable, "disable")):
        p = cmd(plugins, action, fn, lambda r, _a, v=verb: f"{v}d: {', '.join(r['names'])}", f"{verb} plugins")
        p.add_argument("names", nargs="+")
    p = cmd(plugins, "move", c_plugins_move, lambda r, _a: f"{r['name']} -> priority {r['priority']}", "move a plugin in the load order")
    p.add_argument("name")
    p.add_argument("priority", type=int)
    cmd(plugins, "missing-masters", c_plugins_missing, r_missing, "active plugins whose masters are missing or disabled")

    dls = group("downloads", "MO2's downloads folder")
    p = cmd(dls, "list", c_downloads_list, r_downloads, "list downloaded archives")
    p.add_argument("--filter")
    p.add_argument("--not-installed", action="store_true")
    p = cmd(dls, "url", c_downloads_url, lambda r, _a: r_download_event(r, _a) if "file" in r else f"download id {r['id']}", "download direct URLs through MO2")
    p.add_argument("urls", nargs="+")
    p.add_argument("--wait", action="store_true")
    p.add_argument("--timeout", type=float, default=600)
    p = cmd(dls, "wait", c_downloads_wait, r_download_event, "wait for a download to finish")
    sel = p.add_mutually_exclusive_group()
    sel.add_argument("--id", type=int, help="id from `downloads url`")
    sel.add_argument("--nexus-id", type=int, help="Nexus mod id (returns at once if already downloaded)")
    sel.add_argument("--since", type=int, help="any download after this event seq (from status)")
    p.add_argument("--file-id", type=int, help="with --nexus-id: a specific file")
    p.add_argument("--fresh", action="store_true", help="with --nexus-id: ignore archives already downloaded")
    p.add_argument("--timeout", type=float, default=600)

    p = cmd(sub, "install", c_install, r_install, "install an archive as a mod (FOMOD dialogs appear in MO2)")
    p.add_argument("archive", help="file name in the downloads folder (or part of it), or a full path")
    p.add_argument("--name", help="suggested mod name")
    p.add_argument("--no-enable", action="store_true", help="leave the new mod disabled")
    p.add_argument("--interactive", action="store_true", help="show MO2's Quick Install dialog for simple archives (skipped by default)")
    p.add_argument("--timeout", type=float, default=3600, help="seconds to wait for the user to finish installer dialogs")

    vfs = group("vfs", "the virtual Data folder MO2 builds")
    p = cmd(vfs, "origin", c_vfs_origin, r_origin, "which mod provides a file (path relative to Data)")
    p.add_argument("path")
    p = cmd(vfs, "ls", c_vfs_ls, r_ls, "list a virtual Data directory")
    p.add_argument("path", nargs="?", default="")
    p = cmd(vfs, "conflicts", c_vfs_conflicts, r_conflicts, "loose-file conflicts of a mod")
    p.add_argument("name")
    p.add_argument("--limit", type=int, default=200)

    cmd(sub, "executables", c_executables, r_executables, "programs configured in MO2")
    p = cmd(sub, "run", c_run, lambda r, _a: json.dumps(r), "run a program through MO2's virtual filesystem")
    p.add_argument("executable", help="title from `executables`, or a path")
    p.add_argument("args", nargs=argparse.REMAINDER, help="arguments for the program")
    p.add_argument("--cwd", default="")
    p.add_argument("--wait", action="store_true", help="wait for it to exit (MO2 shows its lock overlay)")

    nx = group("nexus", "look up mods on Nexus Mods")
    p = cmd(nx, "search", c_nexus_search, r_nexus_search, "search mods by name")
    p.add_argument("query", nargs="+")
    p.add_argument("--count", type=int, default=10)
    p.add_argument("--adult", action="store_true", help="include adult mods")
    p = cmd(nx, "mod", c_nexus_mod, r_nexus_mod, "mod details, requirements and description")
    p.add_argument("mod_id", type=int)
    p.add_argument("--full", action="store_true", help="full description")
    p = cmd(nx, "files", c_nexus_files, r_nexus_files, "files of a mod (main/update/optional)")
    p.add_argument("mod_id", type=int)
    p.add_argument("--all", action="store_true", help="include old and archived files")
    p = cmd(nx, "open", c_nexus_open, lambda r, _a: f"{'Opened' if r['opened'] else 'URL'}: {r['url']}\n{r['next']}", "open a file's Mod Manager Download page in the browser")
    p.add_argument("mod_id", type=int)
    p.add_argument("--file", type=int, help="file id from `nexus files`")
    p.add_argument("--print-only", action="store_true", help="print the URL without opening it")

    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    ctx = Ctx(args)

    def fail(message: str, code: int) -> int:
        if args.json:
            print(json.dumps({"ok": False, "error": message, "exit_code": code}))
        else:
            print(f"error: {message}", file=sys.stderr)
        return code

    try:
        result = args.fn(ctx)
    except NotRunning as exc:
        return fail(str(exc), EXIT_NOT_RUNNING)
    except (BridgeError, nexus.NexusError, UsageError) as exc:
        return fail(str(exc), EXIT_ERROR)
    except KeyboardInterrupt:
        return fail("interrupted", EXIT_ERROR)
    _emit(result, args, args.render)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
