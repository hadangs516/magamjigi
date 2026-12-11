"""행동 우선순위 Top 1~3 계산기.

대조표가 '무엇이 바뀌었나'까지만 말한다면, 사용자가 실제로 필요한 것은
'그래서 지금 무엇을, 얼마나 걸려서, 언제까지'다. 이 모듈은 공지 원문(정정 전/후)과
보드·선호에서 **결정적으로** 할 일 목록을 계산한다. 모델이 문장을 만들어내는 것이
아니라 같은 입력이면 같은 결과가 나오므로, 실행 기록에서 검증할 수 있다.

계산에 쓰는 값
  - 남은 일수(긴급도), 제출을 막는 항목인지(차단성), 반드시 필요한 산출물인지(필수성),
    예상 소요(분) — 각 할 일의 점수 = 2.0*차단 + 1.5*필수 + 긴급도 + 0.5*(소요/60)
  - 긴급도: D-2 이하 10, D-4 이하 8, D-7 이하 6, D-14 이하 4, 그 밖 2
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------- 원문 파싱

_DEADLINE = re.compile(
    r"(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일(?:\([^)]*\))?\s*(?:(\d{1,2}):(\d{2}))?"
)
_EMAIL = re.compile(r"[0-9A-Za-z._%+-]+@[0-9A-Za-z.-]+\.[A-Za-z]{2,}")
_FEE = re.compile(r"참가비[^0-9]{0,10}([\d,]{3,})\s*원")

# 산출물 종류 → (예상 소요 분, 사람이 읽는 이름)
EFFORT = {
    "포스터": (90, "포스터"),
    "기획서": (60, "기획서"),
    "원고": (120, "원고"),
    "영상": (150, "영상"),
    "보고서": (90, "보고서"),
    "기사": (90, "기사형 보고서"),
    "출처": (30, "데이터 출처 표"),
    "에세이": (120, "에세이"),
    "작품": (120, "작품"),
}


@dataclass
class Parsed:
    """공지 원문에서 규칙으로 뽑아낸 값."""

    deadline: datetime | None = None
    deadline_line: int = 0
    deadline_text: str = ""
    requirements: list[str] = field(default_factory=list)
    req_lines: dict[str, int] = field(default_factory=dict)
    emails: list[str] = field(default_factory=list)
    email_lines: dict[str, int] = field(default_factory=dict)
    fee_krw: int = 0
    fee_line: int = 0
    fee_note: str = ""
    eligibility: str = ""
    eligibility_line: int = 0
    ai_line: int = 0
    ai_required: bool = False
    ai_banned: bool = False
    notice_lines: int = 0


def _lines(text: str) -> list[str]:
    return text.replace("\r\n", "\n").split("\n")


def _find_line(lines: list[str], *needles: str) -> int:
    """needle 이 모두 들어 있는 첫 줄 번호(1부터). 없으면 0."""
    for i, line in enumerate(lines, start=1):
        if all(n in line for n in needles):
            return i
    return 0


def _split_items(value: str) -> list[str]:
    value = value.strip().rstrip(".")
    parts = re.split(r"\s*(?:\+|,|·|및)\s*", value)
    return [p for p in (x.strip() for x in parts) if p and len(p) > 1]


def parse_notice(text: str) -> Parsed:
    lines = _lines(text)
    p = Parsed(notice_lines=len(lines))

    # 마감: '마감'이 들어간 줄의 첫 날짜. 없으면 공지 전체의 첫 날짜.
    for i, line in enumerate(lines, start=1):
        if "마감" in line:
            m = _DEADLINE.search(line)
            if m:
                y, mo, d, hh, mm = m.groups()
                try:
                    p.deadline = datetime(int(y), int(mo), int(d), int(hh or 23), int(mm or 59))
                except ValueError:
                    p.deadline = None
                p.deadline_line = i
                p.deadline_text = m.group(0).strip()
                break

    # 제출 서류 / 출품 규격
    for i, line in enumerate(lines, start=1):
        if "제출 서류" in line or "출품 규격" in line:
            body = re.sub(r"^[\d.\-\s]*", "", line)
            body = re.sub(r"^(제출 서류|출품 규격)\s*[:：]?\s*", "", body)
            for item in _split_items(body):
                if item not in p.requirements:
                    p.requirements.append(item)
                    p.req_lines[item] = i

    # 제출처 — 주소마다 처음 나온 줄을 기억한다(모순 인용에 둘 다 필요).
    for i, line in enumerate(lines, start=1):
        for addr in _EMAIL.findall(line):
            if addr.lower() not in {e.lower() for e in p.emails}:
                p.emails.append(addr)
                p.email_lines[addr] = i

    # 참가비
    for i, line in enumerate(lines, start=1):
        m = _FEE.search(line)
        if m:
            p.fee_krw = int(m.group(1).replace(",", ""))
            p.fee_line = i
            p.fee_note = line.strip()
            break

    # 자격
    p.eligibility_line = _find_line(lines, "참가 자격") or _find_line(lines, "자격")
    if p.eligibility_line:
        p.eligibility = lines[p.eligibility_line - 1].strip()

    # 생성형 AI
    p.ai_line = _find_line(lines, "생성형 AI") or _find_line(lines, "AI 활용")
    if p.ai_line:
        line = lines[p.ai_line - 1]
        p.ai_banned = any(k in line for k in ("금지", "불가", "사용할 수 없"))
        p.ai_required = any(k in line for k in ("기재", "명시", "밝혀"))
    return p


# ---------------------------------------------------------------- 할 일 모델


@dataclass
class Action:
    title: str
    why: str
    minutes: int
    due: str
    evidence: str
    score: float = 0.0
    blocking: bool = False
    required: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "why": self.why,
            "est_minutes": self.minutes,
            "due": self.due,
            "evidence": self.evidence,
            "score": round(self.score, 2),
            "blocking": self.blocking,
            "required": self.required,
        }


def _urgency(deadline: datetime | None, now: datetime) -> int:
    if not deadline:
        return 2
    days = (deadline - now).total_seconds() / 86400
    if days <= 2:
        return 10
    if days <= 4:
        return 8
    if days <= 7:
        return 6
    if days <= 14:
        return 4
    return 2


def _kind(item: str) -> tuple[int, str]:
    for key, (minutes, label) in EFFORT.items():
        if key in item:
            return minutes, label
    return 30, item


def _clean_item(item: str) -> str:
    """괄호 설명·'로 변경' 같은 군더더기를 빼서 할 일 제목으로 쓸 수 있게 만든다."""
    text = re.sub(r"\([^)]*\)", "", item)
    text = re.sub(r"(분량으로|분량|으로|로)\s*변경$", "", text).strip()
    text = re.sub(r"\s+", " ", text).strip(" .·-")
    return text


def _task_title(item: str) -> str:
    clean = _clean_item(item)
    if len(clean) > 34:
        clean = clean[:33] + "…"
    if "원고" in clean:
        m = re.search(r"(\d+)\s*매", item)
        if m:
            return f"원고를 원고지 {m.group(1)}매 분량으로 맞추기"
    if "영상" in clean:
        return f"{clean} 제작"
    if any(k in clean for k in ("포스터", "작품")):
        return f"{clean} 만들기"
    if any(k in clean for k in ("보고서", "기사", "기획서", "에세이", "산문", "논술")):
        return f"{clean} 작성"
    return f"{clean} 준비"


def plan(
    notice_text: str,
    *,
    notice_path: str,
    board_entry: dict[str, Any] | None = None,
    profile: dict[str, Any] | None = None,
    prev_notice_text: str | None = None,
    now: datetime | None = None,
    max_items: int = 3,
) -> list[Action]:
    """이 공지에서 사용자가 지금 해야 할 일을 우선순위 순으로 돌려준다."""
    now = now or datetime.now()
    profile = profile or {}
    cur = parse_notice(notice_text)
    prev = parse_notice(prev_notice_text) if prev_notice_text else None
    excluded = " ".join((profile.get("preferences", {}) or {}).get("exclude_if", []) or [])
    acts: list[Action] = []

    def due_text(offset_hours: int = 0) -> str:
        if not cur.deadline:
            return "제출 전"
        target = cur.deadline - timedelta(hours=offset_hours)
        days = max(0, int((target - now).total_seconds() // 86400))
        return f"{target.strftime('%m-%d %H:%M')} (D-{days})"

    # 1) 제출처가 바뀌었거나 본문·별첨이 서로 다르면 — 제출 자체가 막힌다.
    contradiction = len({e.lower() for e in cur.emails}) > 1
    address_changed = prev is not None and cur.emails and {e.lower() for e in cur.emails} != {e.lower() for e in prev.emails}
    if contradiction:
        cited = ", ".join(str(n) for n in sorted(set(cur.email_lines.values())))
        acts.append(
            Action(
                title="주최에 제출처 확인하고 최종 주소 확정",
                why=f"공고 안에 제출 주소가 {len(cur.emails)}개로 다르게 적혀 있어 그대로 내면 접수되지 않을 수 있습니다.",
                minutes=10,
                due=due_text(48),
                evidence=f"{notice_path} 줄 {cited}",
                blocking=True,
            )
        )
    elif address_changed:
        acts.append(
            Action(
                title=f"제출 주소를 {cur.emails[0]} 로 바꿔 메일 보내기",
                why="정정으로 제출 주소가 바뀌었습니다. 이전 주소로 보내면 접수되지 않습니다.",
                minutes=10,
                due=due_text(),
                evidence=f"{notice_path} 줄 {cur.email_lines.get(cur.emails[0], 0)}",
                blocking=True,
            )
        )

    # 2) 제출 서류 — 정정으로 새로 생기거나 분량이 바뀐 것.
    prev_reqs = set(prev.requirements) if prev else set()
    changed_reqs: list[str] = []
    for item in cur.requirements:
        if item not in prev_reqs:
            changed_reqs.append(item)
    # 분량 변경(15매→20매)은 문구가 달라 새 항목으로 잡힌다.
    for item in changed_reqs:
        minutes, label = _kind(item)
        m = re.search(r"(\d+)\s*매", item)
        if m and "원고" in item:
            minutes = max(60, min(180, 5 * int(m.group(1))))
        acts.append(
            Action(
                title=_task_title(item),
                why=("정정으로 새로 추가된 제출물입니다." if prev else "이 공모전이 요구하는 제출물입니다."),
                minutes=minutes,
                due=due_text(),
                evidence=f"{notice_path} 줄 {cur.req_lines.get(item, 0)}",
                required=True,
            )
        )

    # 3) 참가비 — 미입금이면 심사 제외인 경우가 많다. 선호가 허용할 때만 할 일로 만든다.
    if cur.fee_krw and "참가비" not in excluded:
        acts.append(
            Action(
                title=f"참가비 {cur.fee_krw:,}원 입금",
                why="참가비가 있는 공모전이고, 미입금이면 심사에서 제외될 수 있습니다.",
                minutes=10,
                due=due_text(24),
                evidence=f"{notice_path} 줄 {cur.fee_line}",
                blocking=True,
            )
        )

    # 4) 생성형 AI 활용 기재 요건(정정으로 새로 생긴 경우만).
    if cur.ai_required and not (prev and prev.ai_required):
        acts.append(
            Action(
                title="결과물에 AI 활용 도구·범위 기재",
                why="공고가 AI 활용 여부와 도구 기재를 요구합니다.",
                minutes=15,
                due=due_text(),
                evidence=f"{notice_path} 줄 {cur.ai_line}",
                required=True,
            )
        )

    # 5) 마감이 바뀌면 일정부터 다시 잡는다.
    if prev and cur.deadline and prev.deadline and cur.deadline.date() != prev.deadline.date():
        moved = (cur.deadline.date() - prev.deadline.date()).days
        acts.append(
            Action(
                title=f"달력의 마감을 {cur.deadline.strftime('%m-%d %H:%M')} 로 고치기",
                why=f"마감이 {abs(moved)}일 {'미뤄졌습니다' if moved > 0 else '앞당겨졌습니다'}. 예전 날짜로 준비하면 하루를 잃습니다.",
                minutes=5,
                due=due_text(),
                evidence=f"{notice_path} 줄 {cur.deadline_line}",
            )
        )

    # 6) 아무것도 못 뽑았으면 최소한 원문 요건 확인은 남긴다.
    if not acts and board_entry is None:
        acts.append(
            Action(
                title="공지 원문의 자격·마감·제출물 다시 확인",
                why="규칙으로 뽑아낼 항목이 없어 원문 확인이 필요합니다.",
                minutes=10,
                due=due_text(),
                evidence=f"{notice_path} 줄 1-{cur.notice_lines}",
            )
        )

    # 점수 계산
    urgency = _urgency(cur.deadline, now)
    for a in acts:
        a.score = 2.0 * (1 if a.blocking else 0) + 1.5 * (1 if a.required else 0) + urgency + 0.5 * (a.minutes / 60)
        if contradiction and a.blocking and "제출처" in a.title:
            a.score += 1.0  # 모순은 그 자체로 위험 신호

    acts.sort(key=lambda a: (-a.score, -a.minutes, a.title))
    return acts[:max_items]


# ---------------------------------------------------------------- 출력


def render_markdown(actions: list[Action], *, deadline: datetime | None = None) -> str:
    """결과물에 붙일 '지금 할 일 Top N' 블록."""
    if not actions:
        return ""
    total = sum(a.minutes for a in actions)
    hours, minutes = divmod(total, 60)
    total_text = (f"{hours}시간 " if hours else "") + (f"{minutes}분" if minutes else "")
    lines = [
        "## 지금 할 일 Top %d" % len(actions),
        "",
        "| 순위 | 할 일 | 예상 소요 | 마감 | 왜 지금인가 · 근거 |",
        "|---|---|---|---|---|",
    ]
    for i, a in enumerate(actions, start=1):
        why = f"{a.why} ({a.evidence})"
        lines.append(f"| {i} | {a.title} | {a.minutes}분 | {a.due} | {why} |")
    lines += ["", f"합계 예상 소요 {total_text}. 위에서부터 하면 마감 전에 끝납니다."]
    return "\n".join(lines)


def insert_block(artifact_text: str, block: str) -> str:
    """결과물 끝(있으면 '## 근거' 앞)에 블록을 넣는다. 이미 있으면 그대로 둔다."""
    if not block or "## 지금 할 일" in artifact_text:
        return artifact_text
    marker = "\n## 근거"
    if marker in artifact_text:
        head, tail = artifact_text.split(marker, 1)
        return head.rstrip() + "\n\n" + block + "\n" + marker + tail
    return artifact_text.rstrip() + "\n\n" + block + "\n"


def previous_notice_text(board_entry: dict[str, Any] | None, root: Path) -> str | None:
    """보드가 반영 중인 이전 공지 원문(있으면)."""
    if not board_entry:
        return None
    rel = board_entry.get("source_notice")
    if not rel:
        return None
    path = root / rel
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8")
