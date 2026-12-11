import json
from pathlib import Path

import pytest

from magamjigi.config import Workspace
from magamjigi.gate import Event
from magamjigi.tools import RunContext, build_tools

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def ctx(tmp_path):
    ws = Workspace.discover(ROOT)
    event = Event.load(ROOT / "data/events/E1_C101_notice_update.json")
    return RunContext(
        root=ws.root,
        run_dir=tmp_path,
        event=event,
        board=ws.load_board(),
        history=ws.load_history(),
        profile=ws.load_profile(),
        gate_code="notice-changed",
        gate_reason="test",
    )


def tool(ctx, name):
    return next(t for t in build_tools(ctx) if t.name == name)


def test_read_notice_numbers_lines(ctx):
    out = tool(ctx, "read_notice").invoke({})
    assert "  1| # 제3회" in out
    assert "연기" in out


def test_write_artifact_blocks_paths(ctx):
    out = tool(ctx, "write_artifact").invoke({"name": "../escape.md", "content": "x"})
    assert "경로" in out
    assert not (ctx.run_dir.parent / "escape.md").exists()


def test_write_artifact_saves(ctx):
    out = tool(ctx, "write_artifact").invoke({"name": "요약.md", "content": "내용"})
    assert "저장됨" in out
    assert (ctx.run_dir / "artifacts" / "요약.md").read_text(encoding="utf-8") == "내용"


def test_queue_outbound_creates_pending_only(ctx):
    out = tool(ctx, "queue_outbound").invoke(
        {"channel": "email", "to": "a@b.kr", "subject": "s", "body": "b", "evidence": ["x"]}
    )
    assert "승인 대기" in out
    files = list((ctx.run_dir / "pending").glob("AP-*.json"))
    assert len(files) == 1
    data = json.loads(files[0].read_text(encoding="utf-8"))
    assert data["status"] == "pending"
    assert not (ctx.run_dir / "sent").exists()


def test_record_decision_validation(ctx):
    bad = tool(ctx, "record_decision").invoke({"decision": "maybe", "reason": "충분히 긴 이유입니다"})
    assert "action" in bad
    short = tool(ctx, "record_decision").invoke({"decision": "hold", "reason": "짧음"})
    assert "10자" in short
    ok = tool(ctx, "record_decision").invoke({"decision": "hold", "reason": "자격 요건이 맞지 않습니다."})
    assert "기록 완료" in ok
    data = json.loads((ctx.run_dir / "decision.json").read_text(encoding="utf-8"))
    assert data["decision"] == "hold"
