"""실행기: 관문 → Deep Agents → 결과물 → 기록."""
from __future__ import annotations

import json
import time
import traceback
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage, ToolMessage

from .agent import build_agent, build_brief
from .config import Workspace
from .gate import Event, GateResult, decide, notice_hash
from .model import build_model
from .priority import insert_block, plan, previous_notice_text, render_markdown
from .tools import RunContext


@dataclass
class RunResult:
    run_id: str
    event_id: str
    contest_id: str
    gate_code: str
    gate_reason: str
    decision: str
    reason: str
    artifacts: list[str] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)
    error: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _new_run_dir(ws: Workspace, event: Event, tag: str) -> tuple[str, Path]:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    run_id = f"{stamp}-{event.event_id}{('-' + tag) if tag else ''}"
    path = ws.runs / run_id
    path.mkdir(parents=True, exist_ok=True)
    return run_id, path


def _stream_agent(agent: Any, brief: str, trace_path: Path) -> list[dict[str, Any]]:
    """에이전트 실행을 한 줄씩 trace.jsonl 로 남긴다."""
    steps: list[dict[str, Any]] = []
    n = 0
    done = False
    for chunk in agent.stream(
        {"messages": [{"role": "user", "content": brief}]},
        stream_mode="updates",
        config={"recursion_limit": 40},
    ):
        if done:
            break
        for node, payload in chunk.items():
            messages = []
            if isinstance(payload, dict):
                messages = payload.get("messages") or []
            for msg in messages:
                n += 1
                row: dict[str, Any] = {"step": n, "node": node, "type": type(msg).__name__}
                if isinstance(msg, AIMessage):
                    row["content"] = (msg.content or "") if isinstance(msg.content, str) else str(msg.content)
                    if msg.tool_calls:
                        row["tool_calls"] = [
                            {"name": tc.get("name"), "args": tc.get("args")} for tc in msg.tool_calls
                        ]
                elif isinstance(msg, ToolMessage):
                    row["tool"] = getattr(msg, "name", "")
                    row["content"] = str(msg.content)[:2000]
                    if row["tool"] == "record_decision":
                        done = True
                else:
                    row["content"] = str(getattr(msg, "content", ""))[:500]
                steps.append(row)
                with trace_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return steps


def run_event(
    event_path: str | Path,
    ws: Workspace | None = None,
    profile_path: str | Path | None = None,
    model_spec: str | None = None,
    tag: str = "",
) -> RunResult:
    ws = ws or Workspace.discover()
    event = Event.load(event_path)
    board = ws.load_board()
    history = ws.load_history()
    seen = ws.load_seen()
    profile = ws.load_profile(profile_path)

    gate: GateResult = decide(event, ws.root, board, history, seen)
    run_id, run_dir = _new_run_dir(ws, event, tag)

    (run_dir / "event.json").write_text(
        json.dumps(
            {
                "event": asdict(event),
                "gate": asdict(gate),
                "profile": str(profile_path or ws.profile),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    result = RunResult(
        run_id=run_id,
        event_id=event.event_id,
        contest_id=event.contest_id,
        gate_code=gate.code,
        gate_reason=gate.reason,
        decision="silence" if not gate.should_agent else "hold",
        reason=gate.reason,
    )

    if gate.should_agent:
        ctx = RunContext(
            root=ws.root,
            run_dir=run_dir,
            event=event,
            board=board,
            history=history,
            profile=profile,
            gate_code=gate.code,
            gate_reason=gate.reason,
        )
        agent = build_agent(build_model(model_spec), ctx)
        brief = build_brief(ctx)
        (run_dir / "brief.txt").write_text(brief, encoding="utf-8")
        try:
            _stream_agent(agent, brief, run_dir / "trace.jsonl")
        except Exception as exc:  # noqa: BLE001
            result.error = f"{type(exc).__name__}: {exc}"
            (run_dir / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")

        decision_file = run_dir / "decision.json"
        if decision_file.exists():
            data = json.loads(decision_file.read_text(encoding="utf-8"))
            result.decision = data.get("decision", "hold")
            result.reason = data.get("reason", "")
        else:
            result.decision = "hold"
            reason = "에이전트가 판단을 기록하지 못했습니다."
            if result.error:
                reason = f"{reason} ({result.error[:160]})"
            result.reason = reason
            decision_file.write_text(
                json.dumps(
                    {"decision": "hold", "reason": reason, "evidence": gate.evidence, "tool_calls": ctx.tool_calls},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        _attach_priority(ws, run_dir, event, board, profile, result)
        result.artifacts = sorted(p.name for p in (run_dir / "artifacts").glob("*")) if (run_dir / "artifacts").exists() else []
        result.pending = sorted(p.stem for p in (run_dir / "pending").glob("*.json")) if (run_dir / "pending").exists() else []
    else:
        (run_dir / "decision.json").write_text(
            json.dumps(
                {"decision": "silence", "reason": gate.reason, "evidence": gate.evidence, "tool_calls": []},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    # 처리 이력에 원문 해시를 남긴다(다음에 같은 내용이 오면 침묵).
    if event.notice_path:
        try:
            digest = notice_hash(ws.root, event.notice_path)
        except FileNotFoundError:
            digest = ""
        if digest and digest not in seen.setdefault("hashes", []):
            seen["hashes"].append(digest)
            seen.setdefault("contest_updates", []).append(
                {"contest_id": event.contest_id, "event_id": event.event_id, "hash": digest, "run_id": run_id}
            )
            ws.save_seen(seen)

    record = result.as_dict() | {"artifacts": result.artifacts, "pending": result.pending}
    (run_dir / "record.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    with (ws.runs / "index.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return result


def finish_run(ws: Workspace, run_id: str) -> RunResult:
    """모델 실행은 끝났지만 기록 마무리가 끊긴 실행을 마무리한다.

    실행 폴더에 `event.json`·`decision.json` 이 있으면 그 내용으로 우선순위 블록을 붙이고
    `record.json`·`index.jsonl` 을 남긴다. 이미 마무리된 실행에는 아무것도 하지 않는다.
    """
    run_dir = ws.runs / run_id
    event_data = json.loads((run_dir / "event.json").read_text(encoding="utf-8"))
    event = Event(**event_data["event"])
    gate = event_data.get("gate", {})
    decision = json.loads((run_dir / "decision.json").read_text(encoding="utf-8"))
    result = RunResult(
        run_id=run_id,
        event_id=event.event_id,
        contest_id=event.contest_id,
        gate_code=gate.get("code", ""),
        gate_reason=gate.get("reason", ""),
        decision=decision.get("decision", "hold"),
        reason=decision.get("reason", ""),
    )
    if (run_dir / "record.json").exists():
        data = json.loads((run_dir / "record.json").read_text(encoding="utf-8"))
        result.artifacts = data.get("artifacts", [])
        result.pending = data.get("pending", [])
        return result

    _attach_priority(ws, run_dir, event, ws.load_board(), ws.load_profile(), result)
    result.artifacts = sorted(p.name for p in (run_dir / "artifacts").glob("*")) if (run_dir / "artifacts").exists() else []
    result.pending = sorted(p.stem for p in (run_dir / "pending").glob("*.json")) if (run_dir / "pending").exists() else []
    record = result.as_dict() | {"artifacts": result.artifacts, "pending": result.pending}
    (run_dir / "record.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    with (ws.runs / "index.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return result


def _attach_priority(
    ws: Workspace,
    run_dir: Path,
    event: Event,
    board: dict[str, Any],
    profile: dict[str, Any],
    result: RunResult,
) -> None:
    """판단이 action 이면 '지금 할 일 Top 1~3' 블록을 결과물에 붙이고 기록한다.

    대조표만으로는 '그래서 무엇부터'가 남지 않는다. 이 단계는 모델 호출 없이
    원문·이전 공지·보드·선호에서 결정적으로 계산하므로, 같은 입력이면 같은 목록이 나온다.
    """
    if result.decision != "action" or not event.notice_path:
        return
    notice_file = ws.root / event.notice_path
    if not notice_file.exists():
        return
    entry = next((c for c in board.get("contests", []) if c.get("contest_id") == event.contest_id), None)
    actions = plan(
        notice_file.read_text(encoding="utf-8"),
        notice_path=event.notice_path,
        board_entry=entry,
        profile=profile,
        prev_notice_text=previous_notice_text(entry, ws.root),
    )
    if not actions:
        return
    block = render_markdown(actions)
    (run_dir / "priority.json").write_text(
        json.dumps([a.as_dict() for a in actions], ensure_ascii=False, indent=2), encoding="utf-8"
    )

    artifacts_dir = run_dir / "artifacts"
    artifacts_dir.mkdir(exist_ok=True)
    artifacts = sorted(p for p in artifacts_dir.glob("*") if p.is_file())
    if not artifacts:
        (artifacts_dir / "지금_할_일_Top3.md").write_text(
            f"# {event.contest_id} 지금 할 일\n\n" + block + "\n", encoding="utf-8"
        )
        artifacts = sorted(artifacts_dir.glob("*"))
    for path in artifacts:
        text = path.read_text(encoding="utf-8")
        new = insert_block(text, block)
        if new != text:
            path.write_text(new, encoding="utf-8")

    decision_file = run_dir / "decision.json"
    if decision_file.exists():
        data = json.loads(decision_file.read_text(encoding="utf-8"))
        data["priority"] = [a.as_dict() for a in actions]
        decision_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def resolve_pending(ws: Workspace, run_id: str, ticket: str, approve: bool, note: str = "") -> dict[str, Any]:
    """승인/거절을 기록한다. 승인일 때만 '발송' 자리에 남긴다(실제 외부 전송은 하지 않는 데모)."""
    run_dir = ws.runs / run_id
    pending_file = run_dir / "pending" / f"{ticket}.json"
    if not pending_file.exists():
        raise FileNotFoundError(f"승인 대기 항목을 찾지 못했습니다: {ticket}")
    payload = json.loads(pending_file.read_text(encoding="utf-8"))
    payload["status"] = "approved" if approve else "rejected"
    payload["resolved_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    payload["note"] = note
    pending_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    if approve:
        sent = run_dir / "sent"
        sent.mkdir(exist_ok=True)
        (sent / f"{ticket}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        outcome = "발송 대기열에 올림(데모: 실제 전송 없음)"
    else:
        outcome = "거절 — 아무 것도 보내지 않음"

    row = {
        "ticket": ticket,
        "run_id": run_id,
        "decision": "approved" if approve else "rejected",
        "note": note,
        "outcome": outcome,
        "at": payload["resolved_at"],
    }
    with (run_dir / "approvals.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row
