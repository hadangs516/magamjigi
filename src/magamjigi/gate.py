"""판단 관문(gate).

에이전트를 부르기 전에, 부를 이유가 있는지부터 본다. 여기서 걸러지는 이벤트는
모델 호출 없이 '침묵'으로 기록된다 — 이것이 '중복·해결된 건에는 개입하지 않음'의
1차 구현이다.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TERMINAL_STATUSES = {"제출완료", "수상", "종료", "취소"}


@dataclass
class Event:
    event_id: str
    kind: str
    contest_id: str
    notice_path: str
    received_at: str = ""
    source: str = ""
    note: str = ""

    @classmethod
    def load(cls, path: str | Path) -> "Event":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class GateResult:
    should_agent: bool
    code: str
    reason: str
    evidence: list[str] = field(default_factory=list)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]


def notice_hash(root: Path, rel_path: str) -> str:
    path = (root / rel_path).resolve()
    return sha256_text(path.read_text(encoding="utf-8").replace("\r\n", "\n"))


def decide(event: Event, root: Path, board: dict[str, Any], history: dict[str, Any], seen: dict[str, Any]) -> GateResult:
    """이벤트를 에이전트에 넘길지 결정한다."""
    contest_id = event.contest_id
    entry = next((c for c in board.get("contests", []) if c.get("contest_id") == contest_id), None)

    # 1) 이미 해결된 건 — 제출·수상·종료된 공모전의 안내는 다시 다루지 않는다.
    done = next((h for h in history.get("items", []) if h.get("contest_id") == contest_id), None)
    if done and done.get("status") in TERMINAL_STATUSES:
        return GateResult(
            False,
            "already-closed",
            f"{contest_id} 는 '{done.get('status')}' 상태입니다(이력: {done.get('submitted_at', '기록 있음')}).",
            [f"data/history.json#{contest_id}"],
        )

    # 1-1) 개인화 비교용 재생은 같은 이벤트를 프로필만 바꿔 다시 돌린다.
    if event.kind == "personalization_replay":
        return GateResult(
            True,
            "personalization-replay",
            "선호 변경에 따른 판단 차이를 확인하기 위한 재생입니다.",
            [event.notice_path],
        )

    # 2) 같은 내용이 다시 온 경우 — 원문 해시가 처리 이력에 있으면 침묵.
    if event.notice_path:
        digest = notice_hash(root, event.notice_path)
        if digest in seen.get("hashes", []):
            return GateResult(
                False,
                "duplicate-content",
                f"같은 내용의 공지가 이미 처리되었습니다(해시 {digest[:8]}).",
                [event.notice_path],
            )
        # 3) 보드가 이미 그 원문을 반영하고 있는 경우 — 바뀐 것이 없다.
        if entry and entry.get("notice_hash") == digest:
            return GateResult(
                False,
                "no-change",
                "보드가 이미 이 원문을 반영하고 있고 달라진 항목이 없습니다.",
                [event.notice_path, "data/board.json"],
            )

    # 4) 새 공지이거나 원문이 바뀐 경우 — 에이전트가 원문을 확인해야 한다.
    if entry is None:
        return GateResult(True, "new-contest", f"{contest_id} 는 보드에 없는 새 공지입니다.", [event.notice_path])
    return GateResult(
        True,
        "notice-changed",
        f"{contest_id} 공지 원문이 보드 반영본과 다릅니다.",
        [event.notice_path, "data/board.json"],
    )
