import json
from datetime import datetime
from pathlib import Path

from magamjigi.config import Workspace
from magamjigi.gate import Event
from magamjigi.priority import insert_block, plan, render_markdown
from magamjigi.runner import RunResult, _attach_priority

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 11, 22, 0)


def demo():
    return json.loads((ROOT / "data" / "board.json").read_text(encoding="utf-8"))


def entry(cid: str):
    return next((c for c in demo()["contests"] if c["contest_id"] == cid), None)


def test_plan_c101_puts_poster_first():
    actions = plan(
        (ROOT / "data/inbox/C-101_notice_v2.md").read_text(encoding="utf-8"),
        notice_path="data/inbox/C-101_notice_v2.md",
        board_entry=entry("C-101"),
        prev_notice_text=(ROOT / "data/inbox/C-101_notice_v1.md").read_text(encoding="utf-8"),
        now=NOW,
    )
    assert len(actions) == 3
    assert "포스터" in actions[0].title
    assert actions[0].minutes == 90
    assert actions[0].due.startswith("12-18")
    assert "줄 8" in actions[0].evidence
    # 정정으로 바뀐 주소와 마감도 할 일에 남는다
    assert any("dataidea2026@" in a.title for a in actions)
    assert any("달력" in a.title for a in actions)


def test_plan_c106_fixes_manuscript_length():
    actions = plan(
        (ROOT / "data/inbox/C-106_notice_v2.md").read_text(encoding="utf-8"),
        notice_path="data/inbox/C-106_notice_v2.md",
        board_entry=entry("C-106"),
        prev_notice_text=(ROOT / "data/inbox/C-106_notice_v1.md").read_text(encoding="utf-8"),
        now=NOW,
    )
    assert "원고" in actions[0].title
    assert "20매" in actions[0].title
    assert actions[0].minutes >= 60


def test_plan_fee_only_when_profile_allows():
    text = (ROOT / "data/inbox/C-105_notice.md").read_text(encoding="utf-8")
    allowed = plan(text, notice_path="data/inbox/C-105_notice.md", board_entry=None, profile={"preferences": {"exclude_if": []}}, now=NOW)
    assert any("참가비" in a.title for a in allowed)
    blocked = plan(
        text,
        notice_path="data/inbox/C-105_notice.md",
        board_entry=None,
        profile={"preferences": {"exclude_if": ["참가비가 있는 공모전"]}},
        now=NOW,
    )
    assert not any("참가비" in a.title for a in blocked)


def test_plan_contradictory_address_cites_both_lines():
    actions = plan(
        (ROOT / "data/inbox/C-107_notice.md").read_text(encoding="utf-8"),
        notice_path="data/inbox/C-107_notice.md",
        board_entry=None,
        now=NOW,
    )
    assert "제출처" in actions[0].title
    assert "9, 11" in actions[0].evidence


def test_block_inserted_before_evidence_section():
    actions = plan(
        (ROOT / "data/inbox/C-101_notice_v2.md").read_text(encoding="utf-8"),
        notice_path="data/inbox/C-101_notice_v2.md",
        board_entry=entry("C-101"),
        prev_notice_text=(ROOT / "data/inbox/C-101_notice_v1.md").read_text(encoding="utf-8"),
        now=NOW,
    )
    block = render_markdown(actions)
    text = "## 변경\n\n표\n\n## 근거\n- 줄 7\n"
    out = insert_block(text, block)
    assert out.index("## 지금 할 일") < out.index("## 근거")
    assert "| 1 |" in out
    # 두 번 넣어도 하나만
    assert insert_block(out, block).count("## 지금 할 일") == 1


def test_attach_priority_appends_and_records(tmp_path):
    run_dir = tmp_path / "20261211-220000-E1"
    (run_dir / "artifacts").mkdir(parents=True)
    (run_dir / "artifacts" / "마감표.md").write_text("# 변경\n\n| 항목 |\n", encoding="utf-8")
    (run_dir / "decision.json").write_text(json.dumps({"decision": "action", "reason": "바뀐 항목이 있습니다."}), encoding="utf-8")
    result = RunResult("20261211-220000-E1", "E1", "C-101", "notice-changed", "", "action", "바뀐 항목이 있습니다.")
    event = Event("E1", "notice_update", "C-101", "data/inbox/C-101_notice_v2.md")
    _attach_priority(Workspace(ROOT), run_dir, event, demo(), {}, result)

    text = (run_dir / "artifacts" / "마감표.md").read_text(encoding="utf-8")
    assert "## 지금 할 일 Top 3" in text
    actions = json.loads((run_dir / "priority.json").read_text(encoding="utf-8"))
    assert actions[0]["est_minutes"] == 90
    decision = json.loads((run_dir / "decision.json").read_text(encoding="utf-8"))
    assert decision["priority"][0]["title"] == actions[0]["title"]


def test_attach_priority_skips_silence(tmp_path):
    run_dir = tmp_path / "run"
    (run_dir / "artifacts").mkdir(parents=True)
    (run_dir / "artifacts" / "메모.md").write_text("# 메모\n", encoding="utf-8")
    result = RunResult("run", "E2", "C-101", "duplicate-content", "", "silence", "같은 공지")
    event = Event("E2", "notice_update", "C-101", "data/inbox/C-101_notice_v2.md")
    _attach_priority(Workspace(ROOT), run_dir, event, demo(), {}, result)
    assert not (run_dir / "priority.json").exists()
