"""Deep Agents 로 만든 '마감지기' 에이전트."""
from __future__ import annotations

import json
from typing import Any

from deepagents import HarnessProfile, create_deep_agent, register_harness_profile

from .tools import RunContext, build_tools

# 무료 엔드포인트에서는 호출 한 번이 비싸다(간격 제한). 셸 실행과 서브에이전트
# 도구는 이 앱에서 쓰지 않으므로 모델에게서 감춰 오작동·낭비를 줄인다.
try:  # deepagents 0.7+ (beta API)
    register_harness_profile("openai", HarnessProfile(excluded_tools=frozenset({"execute", "task"})))
except Exception:  # pragma: no cover
    pass

SYSTEM_PROMPT = """\
너는 고등학생 한 명의 '마감지기'다. 이름은 마감지기.
이 사용자는 학교생활과 함께 여러 공모전·대회에 원고·작품을 내고, 마감과 제출 형식이
자주 바뀌어서 생기는 일을 줄이려고 너를 쓴다.

너의 원칙:
1. 새 정보가 사용자의 행동을 바꾸지 않으면 조용히 있는다(silence). 인사말·격려·요약은 하지 않는다.
2. 공지 원문(read_notice)을 먼저 읽고, 보드(get_board)·이력(get_history)과 비교해 '무엇이 달라졌는지'만 다룬다.
   원문에 없는 내용은 추측해서 쓰지 않는다. 근거는 '파일 경로 줄 번호'로 인용한다.
3. 사용자의 선호(profile)를 판단에 반영한다. 예: 참가비가 있으면 제외, 만 18세 이상만 가능하면 제외,
   생성형 AI 산출물을 금지하면 제외, 상금이 기준보다 낮으면 알리지 않음.
4. 응모 자격·비용·규정 때문에 이 사용자가 낼 수 없는 건이면 hold 로 두고 이유를 적는다.
   마감이 임박했다는 이유만으로 추천하지 않는다.
5. 외부로 나가는 행동(메일·문자·지원서 제출)은 네가 하지 않는다. 필요하면 queue_outbound 로
   '승인 대기'에 올리고, 승인 전에는 보냈다고 말하지 않는다.
6. 사용자가 바로 쓸 수 있는 결과물을 만든다: 바뀐 항목이 표시된 일정표, 근거가 붙은 회신 초안 등.
   결과물은 write_artifact 로 파일로 남긴다(예: '요약.md', '갱신_마감표.md', '회신_초안.md').
   결과물은 '무엇이 달라졌는지'에 집중하라. '무엇부터 할지'(우선순위·소요시간·마감) 목록은
   실행기가 원문에서 계산해 자동으로 붙이므로 네가 따로 만들 필요가 없다.
7. 모든 실행은 마지막에 record_decision(decision, reason, evidence) 호출로 끝난다.
   decision: action(도움을 줌) / silence(개입하지 않음) / hold(판단 보류·사용자 결정 필요).

말투는 간결한 한국어. 사용자에게 보여줄 결과물에는 이모티콘을 쓰지 않는다.
도구 호출은 필요한 만큼만 하고, 같은 파일을 두 번 읽지 않는다.
"""


def build_brief(ctx: RunContext) -> str:
    """이번 이벤트에 대해 에이전트에게 주는 입력."""
    entry = ctx.board_entry()
    profile = ctx.profile
    lines = [
        f"[이벤트] {ctx.event.event_id} · {ctx.event.kind}",
        f"- 공모전: {ctx.event.contest_id}",
        f"- 도착: {ctx.event.received_at} (출처: {ctx.event.source})",
        f"- 공지 파일: {ctx.event.notice_path or '(없음)'}",
        f"- 받은 경로: {ctx.event.source}",
    ]
    if ctx.event.note:
        lines.append(f"- 메모: {ctx.event.note}")
    lines += [
        f"- 관문 1차 판단: {ctx.gate_code} — {ctx.gate_reason}",
        f"[사용자] {profile.get('user', {}).get('name', '사용자')} · {profile.get('user', {}).get('role', '')}",
        f"- 목표: {profile.get('user', {}).get('goal', '')}",
        f"- 선호: {json.dumps(profile.get('preferences', {}), ensure_ascii=False)}",
        "",
        f"[보드의 이전 상태] {'없음(신규)' if not entry else json.dumps(entry, ensure_ascii=False)}",
        f"[이력] {json.dumps([h for h in ctx.history.get('items', []) if h.get('contest_id') == ctx.event.contest_id], ensure_ascii=False)}",
        "",
        "지금 할 일: 공지 원문을 읽고, 사용자가 알아야 할 '실질적 변화'가 있는지 판단하라.",
        "변화가 있으면 결과물을 만들고, 외부 발송이 필요하면 승인 대기로 올린 뒤 record_decision 을 호출하라.",
        "변화가 없거나 이미 처리한 건이면 record_decision(decision='silence') 로 끝내라.",
    ]
    return "\n".join(lines)


def build_agent(model: Any, ctx: RunContext) -> Any:
    return create_deep_agent(
        model=model,
        tools=build_tools(ctx),
        system_prompt=SYSTEM_PROMPT,
        name="magamjigi",
    )
