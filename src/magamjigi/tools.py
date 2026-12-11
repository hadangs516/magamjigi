"""에이전트가 쓰는 도구들.

읽기 도구는 원문·보드·이력을 그대로 돌려준다(에이전트가 근거를 인용할 수 있게).
쓰기 도구는 두 종류로 나뉜다.
  - write_artifact: 이 로컬 작업 폴더에 결과물을 쓴다(되돌릴 수 있음).
  - queue_outbound: 외부로 나가는 행동. 절대 바로 보내지 않고 '승인 대기'로만 남긴다.
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_core.tools import tool

from .gate import Event

DECISIONS = {"action": "행동", "silence": "침묵", "hold": "보류"}
SAFE_NAME = re.compile(r"^[0-9A-Za-z가-힣][0-9A-Za-z가-힣._-]{0,60}$")


@dataclass
class RunContext:
    root: Path
    run_dir: Path
    event: Event
    board: dict[str, Any]
    history: dict[str, Any]
    profile: dict[str, Any]
    gate_code: str
    gate_reason: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    @property
    def artifacts(self) -> Path:
        path = self.run_dir / "artifacts"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def pending(self) -> Path:
        path = self.run_dir / "pending"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def board_entry(self, contest_id: str | None = None) -> dict[str, Any] | None:
        cid = contest_id or self.event.contest_id
        return next((c for c in self.board.get("contests", []) if c.get("contest_id") == cid), None)


def _numbered(text: str) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    return "\n".join(f"{i:>3}| {line}" for i, line in enumerate(lines, start=1))


def build_tools(ctx: RunContext) -> list[Any]:
    """이 실행에 묶인 도구 목록을 만든다."""

    @tool
    def read_notice(contest_id: str = "") -> str:
        """공모전 공지 원문을 줄 번호와 함께 읽는다. 인용할 때 '줄 12' 처럼 쓴다."""
        cid = contest_id or ctx.event.contest_id
        candidates = [ctx.event.notice_path]
        inbox = ctx.root / "data" / "inbox"
        if inbox.exists():
            candidates += [str(p.relative_to(ctx.root)) for p in sorted(inbox.glob(f"*{cid}*"))]
        for rel in candidates:
            path = (ctx.root / rel) if rel else None
            if path and path.exists():
                ctx.tool_calls.append({"tool": "read_notice", "arg": rel})
                return f"[{rel}]\n{_numbered(path.read_text(encoding='utf-8'))}"
        ctx.tool_calls.append({"tool": "read_notice", "arg": cid, "result": "없음"})
        return f"{cid} 공지 원문을 찾지 못했습니다. data/inbox 를 확인하세요."

    @tool
    def get_board(contest_id: str = "") -> str:
        """지금 마감 보드에 기록된 상태(이전 상태)를 읽는다."""
        entry = ctx.board_entry(contest_id)
        ctx.tool_calls.append({"tool": "get_board", "arg": contest_id or ctx.event.contest_id})
        if not entry:
            return "보드에 없는 공모전입니다(신규)."
        return json.dumps(entry, ensure_ascii=False, indent=2)

    @tool
    def get_history(contest_id: str = "") -> str:
        """이 공모전에 대해 내가 이미 한 일(제출·보류·수상)을 읽는다."""
        cid = contest_id or ctx.event.contest_id
        items = [h for h in ctx.history.get("items", []) if h.get("contest_id") == cid]
        ctx.tool_calls.append({"tool": "get_history", "arg": cid})
        if not items:
            return f"{cid} 처리 이력 없음."
        return json.dumps(items, ensure_ascii=False, indent=2)

    @tool
    def get_profile() -> str:
        """사용자의 목표와 선호(제외 조건·알림 시간 등)를 읽는다."""
        ctx.tool_calls.append({"tool": "get_profile"})
        return json.dumps(ctx.profile, ensure_ascii=False, indent=2)

    @tool
    def list_inbox() -> str:
        """보관함에 들어온 공지 파일 목록을 본다."""
        inbox = ctx.root / "data" / "inbox"
        files = sorted(p.name for p in inbox.glob("*.md")) if inbox.exists() else []
        ctx.tool_calls.append({"tool": "list_inbox"})
        return "\n".join(files) if files else "(비어 있음)"

    @tool
    def write_artifact(name: str, content: str) -> str:
        """이번 실행의 결과물을 파일로 쓴다(예: '요약.md', '회신_초안.md'). 로컬 폴더에만 저장된다."""
        if not SAFE_NAME.match(name):
            return "파일 이름에는 경로·슬래시를 쓸 수 없습니다. '요약.md' 처럼 쓰세요."
        path = ctx.artifacts / name
        path.write_text(content, encoding="utf-8")
        ctx.tool_calls.append({"tool": "write_artifact", "arg": name, "bytes": len(content.encode())})
        return f"저장됨: artifacts/{name} ({len(content)}자)"

    @tool
    def queue_outbound(channel: str, to: str, subject: str, body: str, evidence: list[str] | None = None) -> str:
        """외부로 나가는 행동(메일·문자·지원서 제출)을 '승인 대기'로 올린다. 바로 보내지 않는다."""
        ticket = "AP-" + uuid.uuid4().hex[:8]
        payload = {
            "id": ticket,
            "channel": channel,
            "to": to,
            "subject": subject,
            "body": body,
            "evidence": evidence or [],
            "status": "pending",
            "created_at": ctx.event.received_at,
        }
        (ctx.pending / f"{ticket}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        ctx.tool_calls.append({"tool": "queue_outbound", "arg": ticket, "channel": channel})
        return f"{ticket} 승인 대기로 등록했습니다. 사용자가 승인해야 발송됩니다."

    @tool
    def record_decision(decision: str, reason: str, evidence: list[str] | None = None) -> str:
        """최종 판단을 기록한다. decision 은 action(도움), silence(침묵), hold(보류) 중 하나."""
        if decision not in DECISIONS:
            return "decision 은 action, silence, hold 중 하나여야 합니다."
        if not reason or len(reason.strip()) < 10:
            return "reason 에 판단 근거를 10자 이상 적어 주세요."
        payload = {
            "decision": decision,
            "reason": reason.strip(),
            "evidence": evidence or [],
            "tool_calls": ctx.tool_calls,
        }
        (ctx.run_dir / "decision.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        ctx.tool_calls.append({"tool": "record_decision", "arg": decision})
        return f"판단 기록 완료: {DECISIONS[decision]}"

    return [read_notice, get_board, get_history, get_profile, list_inbox, write_artifact, queue_outbound, record_decision]
