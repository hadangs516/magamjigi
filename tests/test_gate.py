import json
import shutil
from pathlib import Path

import pytest

from magamjigi.config import Workspace
from magamjigi.gate import Event, decide, notice_hash

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def ws(tmp_path):
    for name in ("data",):
        shutil.copytree(ROOT / name, tmp_path / name)
    return Workspace(tmp_path)


def ev(contest_id: str, notice: str, kind: str = "notice_update") -> Event:
    return Event(event_id="T", kind=kind, contest_id=contest_id, notice_path=notice)


def test_new_contest_passes(ws):
    gate = decide(ev("C-104", "data/inbox/C-104_notice.md"), ws.root, ws.load_board(), ws.load_history(), {})
    assert gate.should_agent
    assert gate.code == "new-contest"


def test_changed_notice_passes(ws):
    gate = decide(
        ev("C-101", "data/inbox/C-101_notice_v2.md"), ws.root, ws.load_board(), ws.load_history(), {"hashes": []}
    )
    assert gate.should_agent
    assert gate.code == "notice-changed"


def test_same_notice_as_board_is_silent(ws):
    gate = decide(
        ev("C-101", "data/inbox/C-101_notice_v1.md"), ws.root, ws.load_board(), ws.load_history(), {"hashes": []}
    )
    assert not gate.should_agent
    assert gate.code == "no-change"


def test_duplicate_content_is_silent(ws):
    digest = notice_hash(ws.root, "data/inbox/C-101_notice_v2.md")
    gate = decide(
        ev("C-101", "data/inbox/C-101_notice_v2.md"),
        ws.root,
        ws.load_board(),
        ws.load_history(),
        {"hashes": [digest]},
    )
    assert not gate.should_agent
    assert gate.code == "duplicate-content"


def test_closed_contest_is_silent(ws):
    gate = decide(ev("C-102", "data/inbox/C-102_notice.md"), ws.root, ws.load_board(), ws.load_history(), {})
    assert not gate.should_agent
    assert gate.code == "already-closed"


def test_personalization_replay_passes_even_if_seen(ws):
    digest = notice_hash(ws.root, "data/inbox/C-105_notice.md")
    gate = decide(
        ev("C-105", "data/inbox/C-105_notice.md", kind="personalization_replay"),
        ws.root,
        ws.load_board(),
        ws.load_history(),
        {"hashes": [digest]},
    )
    assert gate.should_agent
    assert gate.code == "personalization-replay"
