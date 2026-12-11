"""명령줄: 마감지기 실행·확인·승인."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .config import Workspace
from .model import build_model  # noqa: F401  (doctor 에서 확인)
from .priority import plan, previous_notice_text, render_markdown
from .runner import finish_run, resolve_pending, run_event


def _events(ws: Workspace) -> list[Path]:
    path = ws.data / "events"
    return sorted(path.glob("*.json")) if path.exists() else []


def _print_result(result) -> None:
    icon = {"action": "행동", "silence": "침묵", "hold": "보류"}.get(result.decision, result.decision)
    print(f"[{result.run_id}] {result.event_id} {result.contest_id} → {icon}")
    print(f"  관문: {result.gate_code} ({result.gate_reason})")
    print(f"  판단: {result.reason}")
    if result.artifacts:
        print(f"  결과물: {', '.join(result.artifacts)}")
    if result.pending:
        print(f"  승인 대기: {', '.join(result.pending)}")
    if result.error:
        print(f"  오류: {result.error}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="magamjigi", description="마감지기 — 마감 감시 퍼스널 에이전트")
    parser.add_argument("--home", default=os.environ.get("MAGAM_HOME"), help="프로젝트 폴더(기본: 자동 탐색)")
    parser.add_argument("--model", default=os.environ.get("MAGAM_MODEL"), help="모델 지정(예: openai:gpt-4o-mini, fake)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    replay = sub.add_parser("replay", help="이벤트를 재생한다")
    replay.add_argument("event", nargs="?", help="이벤트 파일(없으면 --all)")
    replay.add_argument("--all", action="store_true", help="data/events 전체")
    replay.add_argument("--profile", default=None, help="프로필 파일(기본 data/profile.yaml)")
    replay.add_argument("--tag", default="", help="실행 폴더에 붙일 꼬리표")

    resolve = sub.add_parser("resolve", help="승인 대기 항목을 승인/거절한다")
    resolve.add_argument("run_id")
    resolve.add_argument("ticket")
    group = resolve.add_mutually_exclusive_group(required=True)
    group.add_argument("--approve", action="store_true")
    group.add_argument("--reject", action="store_true")
    resolve.add_argument("--note", default="")

    finish = sub.add_parser("finish", help="모델 실행은 끝났는데 기록이 끊긴 실행을 마무리한다")
    finish.add_argument("run_id")

    sub.add_parser("list", help="실행 목록")
    sub.add_parser("doctor", help="환경 점검")

    plan_cmd = sub.add_parser("plan", help="이벤트의 '지금 할 일 Top 1~3' 만 계산해 본다(모델 호출 없음)")
    plan_cmd.add_argument("event", help="이벤트 파일")
    plan_cmd.add_argument("--profile", default=None, help="프로필 파일(기본 data/profile.yaml)")
    eval_cmd = sub.add_parser("eval", help="라벨을 붙인 샘플로 판단 정확도·오탐률을 잰다")
    eval_cmd.add_argument("--cases", default=None, help="케이스 파일(기본 data/eval/cases.json)")
    eval_cmd.add_argument("--gate-only", action="store_true", help="관문만 평가(모델 호출 없음)")
    eval_cmd.add_argument("--model", dest="eval_model", default=None, help="평가에 쓸 모델")
    eval_cmd.add_argument("--out", default=None, help="보고서를 쓸 폴더(기본 docs/eval)")

    args = parser.parse_args(argv)
    ws = Workspace.discover(args.home)

    if args.cmd == "replay":
        targets = _events(ws) if args.all or not args.event else [Path(args.event)]
        if not targets:
            print("재생할 이벤트가 없습니다.")
            return 1
        results = [run_event(p, ws=ws, profile_path=args.profile, model_spec=args.model, tag=args.tag) for p in targets]
        for r in results:
            _print_result(r)
        return 0

    if args.cmd == "resolve":
        row = resolve_pending(ws, args.run_id, args.ticket, approve=args.approve, note=args.note)
        print(json.dumps(row, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "finish":
        result = finish_run(ws, args.run_id)
        _print_result(result)
        return 0

    if args.cmd == "list":
        index = ws.runs / "index.jsonl"
        if not index.exists():
            print("실행 기록이 없습니다.")
            return 0
        for line in index.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            print(f"{row['run_id']:<28} {row['event_id']:<4} {row['decision']:<8} {row['reason'][:60]}")
        return 0

    if args.cmd == "plan":
        from .gate import Event as _Event

        event = _Event.load(args.event)
        entry = next((c for c in ws.load_board().get("contests", []) if c.get("contest_id") == event.contest_id), None)
        actions = plan(
            (ws.root / event.notice_path).read_text(encoding="utf-8"),
            notice_path=event.notice_path,
            board_entry=entry,
            profile=ws.load_profile(args.profile),
            prev_notice_text=previous_notice_text(entry, ws.root),
        )
        print(render_markdown(actions) or "계산된 할 일이 없습니다.")
        return 0

    if args.cmd == "eval":
        from .evaluate import evaluate, write_report

        report = evaluate(
            cases_path=args.cases,
            ws=ws,
            model_spec=args.eval_model or args.model,
            gate_only=args.gate_only,
        )
        path = write_report(report, out_dir=args.out)
        print(report["summary"]["summary_text"])
        print(f"보고서: {path}")
        return 0

    if args.cmd == "doctor":
        print(f"MAGAM_HOME={ws.root}")
        print(f"board={'있음' if ws.board.exists() else '없음'} profile={'있음' if ws.profile.exists() else '없음'}")
        print(f"MAGAM_MODEL={os.environ.get('MAGAM_MODEL', '(기본 free)')}")
        print(f"MAGAM_BASE_URL={os.environ.get('MAGAM_BASE_URL', '(기본 무료 엔드포인트)')}")
        print(f"이벤트 {len(_events(ws))}건")
        return 0
    return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
