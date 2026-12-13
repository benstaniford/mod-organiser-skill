"""Find a running MO2 bridge and talk to it."""

from __future__ import annotations

import ctypes
import itertools
import json
import os
import socket
import sys
from typing import Any


class BridgeError(Exception):
    """The bridge answered with an error."""


class NotRunning(Exception):
    """No reachable MO2 bridge."""


def discovery_dir() -> str:
    base = os.environ.get("MO2_BRIDGE_DIR")
    if base:
        return base
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(local, "ModOrganizer", "claude-bridge")


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            if code.value != 259:  # STILL_ACTIVE
                return False
            # Windows reuses PIDs: a stale discovery file can name some other program.
            buf = ctypes.create_unicode_buffer(1024)
            size = ctypes.c_ulong(len(buf))
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower() == "modorganizer.exe"
            return True
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def find_bridges() -> list[dict[str, Any]]:
    root = discovery_dir()
    if not os.path.isdir(root):
        return []
    found = []
    for f in os.listdir(root):
        if not f.endswith(".json"):
            continue
        try:
            with open(os.path.join(root, f), encoding="utf-8") as fh:
                info = json.load(fh)
        except (OSError, ValueError):
            continue
        if not os.environ.get("MO2_BRIDGE_SKIP_PID_CHECK") and not _pid_alive(int(info.get("pid", 0))):
            # Left behind by an MO2 that crashed or was killed: tidy it away.
            try:
                os.remove(os.path.join(root, f))
            except OSError:
                pass
            continue
        found.append(info)
    found.sort(key=lambda i: i.get("started", 0), reverse=True)
    return found


def select_bridge(instance: str | None = None) -> dict[str, Any]:
    bridges = find_bridges()
    if not bridges:
        raise NotRunning(
            "Mod Organizer 2 is not running, or the Claude Bridge plugin is not loaded. "
            "Start MO2 (and check Tools > Claude Bridge)."
        )
    if instance:
        want = instance.lower()
        matches = [
            b for b in bridges
            if want == str(b.get("instance", "")).lower() or want in str(b.get("base_path", "")).lower()
        ]
        if not matches:
            names = ", ".join(str(b.get("instance")) for b in bridges)
            raise NotRunning(f"no running MO2 instance matches '{instance}'. Running: {names}")
        return matches[0]
    if len(bridges) > 1:
        names = ", ".join(str(b.get("instance")) for b in bridges)
        print(f"warning: several MO2 instances running ({names}); using the newest. Pass --instance.", file=sys.stderr)
    return bridges[0]


_ids = itertools.count(1)


class Client:
    def __init__(self, instance: str | None = None, info: dict[str, Any] | None = None):
        self.info = info or select_bridge(instance)

    def call(self, method: str, params: dict[str, Any] | None = None, timeout: float | None = 60.0) -> Any:
        req_id = next(_ids)
        payload = {"id": req_id, "token": self.info["token"], "method": method, "params": params or {}}
        try:
            sock = socket.create_connection(("127.0.0.1", int(self.info["port"])), timeout=5)
        except OSError as exc:
            raise NotRunning(f"could not connect to MO2 bridge on port {self.info.get('port')}: {exc}") from exc
        with sock:
            sock.settimeout(timeout)
            buf = bytearray()
            try:
                sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
                while b"\n" not in buf:
                    chunk = sock.recv(65536)
                    if not chunk:
                        break
                    buf.extend(chunk)
            except socket.timeout as exc:
                raise BridgeError(f"timed out after {timeout:.0f}s waiting for MO2 ({method})") from exc
            except OSError as exc:  # e.g. ConnectionResetError when MO2 closes or crashes
                raise BridgeError(
                    f"lost the connection to MO2 during '{method}' ({exc}). MO2 may have closed, "
                    "crashed or hung; check that it is still running, then retry"
                ) from exc
        if not buf:
            raise BridgeError(f"MO2 closed the connection without replying ({method})")
        try:
            reply = json.loads(bytes(buf).split(b"\n", 1)[0].decode("utf-8"))
        except ValueError as exc:
            raise BridgeError(f"MO2 sent a reply that is not valid JSON ({method}): {exc}") from exc
        if not reply.get("ok"):
            raise BridgeError(reply.get("error") or "unknown error")
        return reply.get("result")
