"""Wire protocol: one JSON object per line, in each direction.

Request:  {"id": 1, "token": "...", "method": "mods.list", "params": {...}}
Response: {"id": 1, "ok": true, "result": ...}  or  {"id": 1, "ok": false, "error": "..."}

Qt-free so the same code serves MO2 (server.py) and the test fake server.
"""

from __future__ import annotations

import hmac
import json
import traceback
from typing import Any, Callable

from .handlers import Bridge, BridgeError, Deferred

MAX_LINE_BYTES = 1 << 20


def encode(obj: dict[str, Any]) -> bytes:
    return (json.dumps(obj, default=str) + "\n").encode("utf-8")


def handle_line(
    bridge: Bridge,
    token: str,
    line: bytes,
    send: Callable[[bytes], None],
    log: Callable[[str], None] = lambda _m: None,
) -> None:
    """Process one request line. `send` is called exactly once with the reply,
    either now or later (for deferred operations)."""
    req_id: Any = None
    try:
        req = json.loads(line.decode("utf-8"))
        if not isinstance(req, dict):
            raise BridgeError("request must be a JSON object")
        req_id = req.get("id")
        if not hmac.compare_digest(str(req.get("token", "")), token):
            raise BridgeError("bad token (restart the CLI; MO2 may have been restarted)")
        method = req.get("method")
        if not isinstance(method, str):
            raise BridgeError("method is required")
        params = req.get("params") or {}
        if not isinstance(params, dict):
            raise BridgeError("params must be an object")
        result = bridge.dispatch(method, params)
    except BridgeError as exc:
        send(encode({"id": req_id, "ok": False, "error": str(exc)}))
        return
    except (ValueError, KeyError, TypeError) as exc:
        send(encode({"id": req_id, "ok": False, "error": f"bad request: {exc!r}"}))
        return
    except Exception as exc:
        log(f"claude_bridge: handler error: {traceback.format_exc()}")
        send(encode({"id": req_id, "ok": False, "error": f"internal error: {exc!r}"}))
        return

    if isinstance(result, Deferred):

        def finish(d: Deferred) -> None:
            if d.ok:
                send(encode({"id": req_id, "ok": True, "result": d.value}))
            else:
                send(encode({"id": req_id, "ok": False, "error": str(d.value)}))

        result.add_callback(finish)
    else:
        send(encode({"id": req_id, "ok": True, "result": result}))
