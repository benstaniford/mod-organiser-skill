from __future__ import annotations

import os
import sys
from typing import Any, Callable

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "cli"))
sys.path.insert(0, os.path.join(ROOT, "mo2_plugin"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import the Qt-free plugin modules directly; claude_bridge/__init__.py needs
# mobase + PyQt6, which only exist inside MO2.
import importlib.util  # noqa: E402

_pkg_dir = os.path.join(ROOT, "mo2_plugin", "claude_bridge")
_spec = importlib.util.spec_from_file_location(
    "claude_bridge", os.path.join(_pkg_dir, "__init__.py"), submodule_search_locations=[_pkg_dir]
)
_pkg = importlib.util.module_from_spec(_spec)
sys.modules["claude_bridge"] = _pkg  # registered but never executed

from claude_bridge.handlers import Bridge  # noqa: E402

from fakes import FakeOrganizer, fake_mobase  # noqa: E402


class ManualScheduler:
    """call_later stand-in: runs ms==0 tasks on flush(), timeouts only on fire_timeouts()."""

    def __init__(self) -> None:
        self.soon: list[Callable[[], None]] = []
        self.timeouts: list[Callable[[], None]] = []

    def __call__(self, ms: int, fn: Callable[[], None]) -> None:
        (self.soon if ms == 0 else self.timeouts).append(fn)

    def flush(self) -> None:
        while self.soon:
            self.soon.pop(0)()

    def fire_timeouts(self) -> None:
        while self.timeouts:
            self.timeouts.pop(0)()


@pytest.fixture
def org(tmp_path: Any) -> FakeOrganizer:
    return FakeOrganizer(str(tmp_path / "instance"))


@pytest.fixture
def sched() -> ManualScheduler:
    return ManualScheduler()


@pytest.fixture
def bridge(org: FakeOrganizer, sched: ManualScheduler) -> Bridge:
    b = Bridge(org, fake_mobase, sched)
    b.attach_signals()
    return b
