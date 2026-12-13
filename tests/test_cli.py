"""CLI end to end against a fake bridge server that runs the real protocol code
and real handlers over a real socket (only the Qt layer is replaced)."""

from __future__ import annotations

import json
import os
import socket
import threading
from typing import Any

import pytest

from claude_bridge.handlers import Bridge
from claude_bridge.protocol import handle_line
from fakes import FakeOrganizer, fake_mobase
from mo2cli import cli, nexus

TOKEN = "t0ken"


class FakeServer:
    def __init__(self, bridge: Bridge):
        self.bridge = bridge
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen()
        self.port = self.sock.getsockname()[1]
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                buf = b""
                while b"\n" not in buf:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    buf += chunk
                done = threading.Event()

                def send(data: bytes) -> None:
                    conn.sendall(data)
                    done.set()

                with self.lock:
                    handle_line(self.bridge, TOKEN, buf.split(b"\n")[0], send)
                    # run deferred work queued with call_later(0, ...)
                    while self.bridge.call_later.soon:
                        self.bridge.call_later.soon.pop(0)()
                done.wait(5)

    def close(self) -> None:
        self.sock.close()


class Sched:
    def __init__(self) -> None:
        self.soon: list[Any] = []

    def __call__(self, ms: int, fn: Any) -> None:
        # Run short settle delays (e.g. REMOVE_SETTLE_MS) at once; drop long timeouts.
        if ms <= 5000:
            self.soon.append(fn)


@pytest.fixture
def env(tmp_path, monkeypatch):
    org = FakeOrganizer(str(tmp_path / "instance"))
    bridge = Bridge(org, fake_mobase, Sched())
    bridge.attach_signals()
    server = FakeServer(bridge)
    disc = tmp_path / "disc"
    disc.mkdir()
    (disc / "1.json").write_text(
        json.dumps({"port": server.port, "token": TOKEN, "pid": 1, "instance": "Skyrim VR", "nexus_domain": "skyrimspecialedition"})
    )
    monkeypatch.setenv("MO2_BRIDGE_DIR", str(disc))
    monkeypatch.setenv("MO2_BRIDGE_SKIP_PID_CHECK", "1")
    yield org
    server.close()


def run(capsys, *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_status_json(env, capsys):
    code, out, _ = run(capsys, "status", "--json")
    assert code == 0
    assert json.loads(out)["game"]["name"] == "Skyrim VR"


def test_status_human(env, capsys):
    code, out, _ = run(capsys, "status")
    assert code == 0 and "Skyrim VR" in out and "Profile" in out


def test_json_flag_before_command(env, capsys):
    code, out, _ = run(capsys, "--json", "mods", "list")
    assert code == 0 and json.loads(out) == []


def test_mods_flow(env, capsys):
    env.add_mod("SkyUI", active=False)
    assert run(capsys, "mods", "enable", "skyui")[0] == 0
    code, out, _ = run(capsys, "mods", "list")
    assert "SkyUI" in out and "+" in out
    code, out, err = run(capsys, "mods", "remove", "SkyUI")
    assert code == 1 and "--yes" in err
    assert run(capsys, "mods", "remove", "SkyUI", "--yes")[0] == 0
    assert env.mods == {}


def test_error_json(env, capsys):
    code, out, _ = run(capsys, "mods", "info", "nothing", "--json")
    assert code == 1
    body = json.loads(out)
    assert body["ok"] is False and "no mod named" in body["error"]


def test_install_via_cli(env, capsys):
    env.add_download("Thing-1-0.7z")
    env.install_result = "Thing"
    code, out, _ = run(capsys, "install", "Thing", "--json")
    assert code == 0, out
    assert json.loads(out)["mod"] == "Thing"


def test_downloads_wait_already_present(env, capsys):
    env.add_download("SkyUI.zip", {"modID": "12604", "fileID": "1"})
    code, out, _ = run(capsys, "downloads", "wait", "--nexus-id", "12604", "--json")
    assert code == 0 and json.loads(out)["already_present"] is True


def test_not_running(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("MO2_BRIDGE_DIR", str(tmp_path / "empty"))
    code, out, _ = run(capsys, "status", "--json")
    assert code == 2 and json.loads(out)["ok"] is False


def test_bad_token(env, capsys, monkeypatch):
    disc = os.environ["MO2_BRIDGE_DIR"]
    path = os.path.join(disc, "1.json")
    info = json.load(open(path))
    info["token"] = "wrong"
    open(path, "w").write(json.dumps(info))
    code, _out, err = run(capsys, "status")
    assert code == 1 and "bad token" in err


def test_nexus_open_print_only(env, capsys):
    code, out, _ = run(capsys, "nexus", "open", "12604", "--file", "99", "--print-only", "--json")
    body = json.loads(out)
    assert code == 0
    assert body["url"] == "https://www.nexusmods.com/skyrimspecialedition/mods/12604?tab=files&file_id=99&nmm=1"
    assert "downloads wait --nexus-id 12604 --file-id 99" in body["next"]


def test_nexus_files_sorting(monkeypatch):
    fake = {
        "modFiles": [
            {"fileId": 1, "name": "Old", "category": "OLD_VERSION", "date": 1, "sizeInBytes": "10"},
            {"fileId": 2, "name": "Opt", "category": "OPTIONAL", "date": 5, "sizeInBytes": "10"},
            {"fileId": 3, "name": "Main", "category": "MAIN", "date": 2, "sizeInBytes": "10"},
        ]
    }
    monkeypatch.setattr(nexus, "_post", lambda q, v=None, timeout=30: fake)
    files = nexus.mod_files(5, "skyrimspecialedition")
    assert [f["file_id"] for f in files] == [3, 2]
    assert [f["file_id"] for f in nexus.mod_files(5, "skyrimspecialedition", include_old=True)] == [3, 2, 1]


def test_bbcode_to_text():
    text = nexus.bbcode_to_text("[b]Hi[/b]<br />[list][*]one[/*][/list][url=https://x]link[/url][img]a.png[/img]")
    assert text == "Hi\n- one\nlink (https://x)"


def test_list_state_option(env, capsys):
    env.add_mod("On")
    env.add_mod("Off", active=False)
    code, out, _ = run(capsys, "mods", "list", "--state", "inactive", "--json")
    assert code == 0 and [m["name"] for m in json.loads(out)] == ["Off"]
    code, out, _ = run(capsys, "plugins", "list", "--state", "active", "--json")
    assert code == 0 and json.loads(out) == []


def test_refresh_no_save(env, capsys):
    code, out, _ = run(capsys, "refresh", "--no-save", "--json")
    assert code == 0 and json.loads(out)["saved"] is False


def test_connection_reset_is_a_clean_error(monkeypatch, tmp_path, capsys):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()

    def reset_once() -> None:
        conn, _ = srv.accept()
        conn.recv(4096)
        conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\x01\x00\x00\x00\x00\x00\x00\x00")
        conn.close()  # linger 0 sends RST: the client sees ConnectionResetError

    t = threading.Thread(target=reset_once, daemon=True)
    t.start()
    disc = tmp_path / "disc"
    disc.mkdir()
    (disc / "1.json").write_text(json.dumps({"port": srv.getsockname()[1], "token": TOKEN, "pid": 1, "instance": "X"}))
    monkeypatch.setenv("MO2_BRIDGE_DIR", str(disc))
    monkeypatch.setenv("MO2_BRIDGE_SKIP_PID_CHECK", "1")
    code, out, _ = run(capsys, "status", "--json")
    srv.close()
    body = json.loads(out)
    assert code == 1 and body["ok"] is False
    assert "lost the connection" in body["error"] or "closed the connection" in body["error"]


def test_find_bridges_prunes_dead_and_foreign_pids(tmp_path, monkeypatch):
    import subprocess
    import sys

    from mo2cli import client

    monkeypatch.setenv("MO2_BRIDGE_DIR", str(tmp_path))
    monkeypatch.delenv("MO2_BRIDGE_SKIP_PID_CHECK", raising=False)
    done = subprocess.Popen([sys.executable, "-c", "pass"])
    done.wait()
    (tmp_path / f"{done.pid}.json").write_text(json.dumps({"pid": done.pid, "port": 1}))
    # A live process that is not MO2 (as when Windows reuses a dead MO2's PID).
    (tmp_path / f"{os.getpid()}.json").write_text(json.dumps({"pid": os.getpid(), "port": 1}))
    assert client.find_bridges() == []
    assert not (tmp_path / f"{done.pid}.json").exists()  # dead: file removed
    if sys.platform == "win32":  # alive but not MO2: its MO2 is gone too
        assert not (tmp_path / f"{os.getpid()}.json").exists()
