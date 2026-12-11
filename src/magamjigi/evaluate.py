"""판단 품질 자동 평가.

라벨을 붙인 샘플 케이스(`data/eval/cases.json`)를 각각 **격리된 작업 폴더**에서 실행하고,
기대 판단(action/silence/hold)과 실제 판단을 비교한다.

지표
  - 3분류 정확도: action / silence / hold 를 모두 맞힌 비율
  - 오탐률(false positive): 알릴 필요가 없는 건(silence 기대)에 결과물을 낸 비율
  - 놓친 알림(false negative): 알려야 하는 건(action 기대)을 침묵·보류로 끝낸 비율
  - 관문 정확도: 관문이 '모델을 부를 건'과 '부르지 않을 건'을 옳게 가른 비율
  - 우선순위 블록: action 결과물에 '지금 할 일 Top' 블록이 붙고 1순위가 기대와 맞은 비율

모델을 부르므로 실행 시간이 걸린다. `--gate-only` 는 관문만 즉시 평가한다.
"""
from __future__ import annotations

import json
import shutil
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import Workspace
from .gate import Event, decide, notice_hash
from .runner import run_event

DEFAULT_CASES = Path("data") / "eval" / "cases.json"


def _stage(ws: Workspace, case: dict[str, Any], root: Path) -> Workspace:
    """케이스 하나를 돌릴 임시 작업 폴더를 만든다(원본 데이터는 건드리지 않는다)."""
    data = root / "data"
    data.mkdir(parents=True)
    shutil.copy2(ws.board, data / "board.json")
    shutil.copy2(ws.history, data / "history.json")
    shutil.copy2(ws.profile, data / "profile.yaml")
    shutil.copytree(ws.data / "inbox", data / "inbox")
    if (ws.data / "profiles").exists():
        shutil.copytree(ws.data / "profiles", data / "profiles")
    (root / "var" / "state").mkdir(parents=True)
    (data / "events").mkdir()

    if case.get("history_add"):
        history = json.loads((data / "history.json").read_text(encoding="utf-8"))
        history.setdefault("items", []).extend(case["history_add"])
        (data / "history.json").write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    if case.get("board_set"):
        board = json.loads((data / "board.json").read_text(encoding="utf-8"))
        board["contests"] = case["board_set"]
        (data / "board.json").write_text(json.dumps(board, ensure_ascii=False, indent=2), encoding="utf-8")

    staged = Workspace(root=root)
    hashes = []
    for rel in case.get("seen", []) or []:
        try:
            hashes.append(notice_hash(staged.root, rel))
        except FileNotFoundError:
            pass
    staged.save_seen({"hashes": hashes, "contest_updates": []})

    event_path = data / "events" / f"{case['id']}.json"
    event_path.write_text(json.dumps(case["event"], ensure_ascii=False, indent=2), encoding="utf-8")
    return staged


def _run_case(ws: Workspace, case: dict[str, Any], model_spec: str | None, gate_only: bool) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix=f"magam-eval-{case['id']}-") as tmp:
        cws = _stage(ws, case, Path(tmp))
        event_path = cws.data / "events" / f"{case['id']}.json"
        event = Event.load(event_path)
        gate = decide(event, cws.root, cws.load_board(), cws.load_history(), cws.load_seen())
        row: dict[str, Any] = {
            "id": case["id"],
            "label": case.get("label", ""),
            "expect": case["expect"],
            "gate_code": gate.code,
            "gate_passed": gate.should_agent,
            "actual": "silence" if not gate.should_agent else "",
            "reason": gate.reason,
            "artifacts": [],
            "top1": "",
            "top1_ok": None,
            "priority_block": False,
            "model_calls": 0,
            "seconds": 0.0,
            "error": "",
        }
        if not gate.should_agent or gate_only:
            return row

        profile_rel = case.get("profile")
        t0 = time.time()
        result = run_event(
            event_path,
            ws=cws,
            profile_path=str(cws.root / profile_rel) if profile_rel else None,
            model_spec=model_spec,
            tag="eval",
        )
        row["seconds"] = round(time.time() - t0, 1)
        row["actual"] = result.decision
        row["reason"] = result.reason
        row["error"] = result.error
        if any(k in result.error for k in ("402", "Free limit", "한도")):
            # 무료 엔드포인트의 일일 호출 한도 — 판단이 아니라 실행 실패다.
            row["actual"] = ""
            row["reason"] = "무료 엔드포인트 일일 호출 한도로 실행하지 못했습니다."
        run_dir = cws.runs / result.run_id
        row["artifacts"] = list(result.artifacts)
        pri = run_dir / "priority.json"
        if pri.exists():
            actions = json.loads(pri.read_text(encoding="utf-8"))
            row["top1"] = actions[0]["title"] if actions else ""
        block = False
        for name in result.artifacts:
            f = run_dir / "artifacts" / name
            if f.exists() and "## 지금 할 일" in f.read_text(encoding="utf-8"):
                block = True
        row["priority_block"] = block
        want = case.get("expect_top1")
        row["top1_ok"] = (want in row["top1"]) if want else None
        trace = run_dir / "trace.jsonl"
        if trace.exists():
            row["model_calls"] = sum(1 for line in trace.read_text(encoding="utf-8").splitlines() if '"AIMessage"' in line)
        return row


def _rate(part: int, whole: int) -> float:
    return round(100.0 * part / whole, 1) if whole else 0.0


def _summarise(rows: list[dict[str, Any]], gate_only: bool) -> dict[str, Any]:
    n = len(rows)
    measured = [r for r in rows if r["actual"]]
    correct = sum(1 for r in measured if r["actual"] == r["expect"])
    silence = [r for r in rows if r["expect"] == "silence"]
    action = [r for r in rows if r["expect"] == "action"]
    hold = [r for r in rows if r["expect"] == "hold"]
    fp = [r for r in silence if r["actual"] == "action"]
    action_measured = [r for r in action if r["actual"]]
    miss = [r for r in action_measured if r["actual"] != "action"]
    hold_measured = [r for r in hold if r["actual"]]
    hold_ok = [r for r in hold_measured if r["actual"] == "hold"]
    gate_ok = sum(1 for r in rows if r["gate_passed"] == (r["expect"] != "silence"))
    block_cases = [r for r in action_measured if r["priority_block"]]
    top1_cases = [r for r in action_measured if r["top1_ok"]]
    baseline = n - len(silence)  # '모두 알린다' 기준선: silence 를 모두 틀린다

    return {
        "gate_only": gate_only,
        "total": n,
        "measured": len(measured),
        "correct": correct,
        "accuracy": _rate(correct, len(measured)),
        "baseline_all_alert": _rate(baseline, n),
        "gate_accuracy": _rate(gate_ok, n),
        "silence_total": len(silence),
        "false_positive_rate": _rate(len(fp), len(silence)),
        "action_total": len(action),
        "action_measured": len(action_measured),
        "missed_alert_rate": _rate(len(miss), len(action_measured)),
        "hold_total": len(hold),
        "hold_measured": len(hold_measured),
        "hold_accuracy": _rate(len(hold_ok), len(hold_measured)),
        "priority_block_rate": _rate(len(block_cases), len(action_measured)),
        "top1_rate": _rate(len(top1_cases), len([r for r in action_measured if r["top1_ok"] is not None])),
        "false_positives": [r["id"] for r in fp],
        "missed": [r["id"] for r in miss],
        "rows": rows,
    }


def _summary_text(s: dict[str, Any]) -> str:
    head = "관문만 평가" if s["gate_only"] else "관문+Deep Agents 판단 평가"
    lines = [
        f"[{head}] 케이스 {s['total']}건",
        f"  3분류 정확도 {s['correct']}/{s['measured']} = {s['accuracy']}% (판단 실행 {s['measured']}/{s['total']}건, '모두 알림' 기준선 {s['baseline_all_alert']}%)",
        f"  관문 정확도 {s['gate_accuracy']}% · 오탐률 {s['false_positive_rate']}% ({len(s['false_positives'])}/{s['silence_total']})",
        f"  놓친 알림 {s['missed_alert_rate']}% ({len(s['missed'])}/{s['action_measured']}) · 보류 정확도 {s['hold_accuracy']}%",
        f"  우선순위 블록 포함 {s['priority_block_rate']}% · 1순위 일치 {s['top1_rate']}%",
    ]
    if s["false_positives"]:
        lines.append(f"  오탐: {', '.join(s['false_positives'])}")
    if s["missed"]:
        lines.append(f"  놓침: {', '.join(s['missed'])}")
    s["summary_text"] = "\n".join(lines)
    return s["summary_text"]


def _report_md(s: dict[str, Any], meta: dict[str, Any]) -> str:
    rows = s["rows"]
    lines = [
        "# 마감지기 판단 자동 평가",
        "",
        f"- 실행: {meta['at']} · 모델: `{meta['model']}` · 모드: {'관문만' if s['gate_only'] else '관문 + Deep Agents'}",
        f"- 케이스: `data/eval/cases.json` {s['total']}건(가상 사용자·가상 공모전, 정답 라벨 포함)",
        "",
        "## 요약",
        "",
        "| 지표 | 값 |",
        "|---|---|",
        f"| 3분류 정확도 | **{s['correct']}/{s['measured']} ({s['accuracy']}%)** |",
        f"| '모두 알린다' 기준선 | {s['baseline_all_alert']}% |",
        f"| 관문 정확도(부를 건/말 건) | {s['gate_accuracy']}% |",
        f"| 오탐률(알릴 필요 없는 건에 알림) | {s['false_positive_rate']}% ({len(s['false_positives'])}/{s['silence_total']}) |",
        f"| 놓친 알림(알려야 하는데 침묵·보류) | {s['missed_alert_rate']}% ({len(s['missed'])}/{s['action_measured']}) |",
        f"| 보류 정확도 | {s['hold_accuracy']}% ({sum(1 for r in rows if r['expect']=='hold' and r['actual']=='hold')}/{s['hold_measured']}) |",
        f"| 우선순위 블록 포함 | {s['priority_block_rate']}% |",
        f"| 1순위 항목 일치 | {s['top1_rate']}% |",
        "",
        "## 케이스별",
        "",
        "| 케이스 | 기대 | 관문 | 실제 | 결과물 | 지금 할 일 1순위 | 판정 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        mark = "미실행" if not r["actual"] else ("일치" if r["actual"] == r["expect"] else "**불일치**")
        arts = ", ".join(r["artifacts"]) if r["artifacts"] else "—"
        top1 = r["top1"] or "—"
        lines.append(
            f"| {r['id']} {r['label']} | {r['expect']} | {r['gate_code']} | **{r['actual'] or '(미실행)'}** | {arts} | {top1} | {mark} |"
        )
    pending = [r["id"] for r in rows if not r["actual"]]
    if pending:
        lines += [
            "",
            f"미실행 {len(pending)}건({', '.join(pending)}): 무료 엔드포인트의 일일 호출 한도(IP당 100회)에 걸려 판단까지 가지 못했습니다.",
            "관문 단계는 12건 모두 평가했고, 판단 지표는 실제로 실행한 건만으로 계산했습니다.",
        ]
    lines += [
        "",
        "## 읽는 법",
        "",
        "- 오탐률은 '알릴 필요 없는 공지에 결과물을 낸 비율'이다. 이 에이전트의 기본값은 침묵이므로, 이 값이 낮을수록 사용자를 덜 부른다.",
        "- 놓친 알림은 반대 방향의 실패다. 둘을 함께 봐야 '조용하지만 놓치지 않는' 정도를 알 수 있다.",
        "- 관문 정확도는 모델을 부르기 전 단계만 따로 잰 값이다(모델 호출 0회).",
        "- 케이스는 `data/eval/cases.json`에 라벨과 함께 들어 있어 누구나 같은 방식으로 다시 잴 수 있다.",
        "",
    ]
    return "\n".join(lines)


def write_report(report: dict[str, Any], out_dir: str | None = None) -> Path:
    out = Path(out_dir) if out_dir else Path(report["meta"]["root"]) / "docs" / "eval"
    out.mkdir(parents=True, exist_ok=True)
    stamp = report["meta"]["stamp"]
    md = _report_md(report["summary"], report["meta"])
    (out / f"report-{stamp}.md").write_text(md, encoding="utf-8")
    (out / "latest.md").write_text(md, encoding="utf-8")
    (out / f"eval-{stamp}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return out / f"report-{stamp}.md"


def evaluate(
    cases_path: str | None = None,
    ws: Workspace | None = None,
    model_spec: str | None = None,
    gate_only: bool = False,
) -> dict[str, Any]:
    ws = ws or Workspace.discover()
    path = Path(cases_path) if cases_path else ws.root / DEFAULT_CASES
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = data["cases"]
    rows = [_run_case(ws, c, model_spec, gate_only) for c in cases]
    summary = _summarise(rows, gate_only)
    _summary_text(summary)
    now = datetime.now()
    meta = {
        "at": now.strftime("%Y-%m-%d %H:%M"),
        "stamp": now.strftime("%Y%m%d-%H%M%S"),
        "model": model_spec or "(기본: 무료 OpenAI 호환 엔드포인트)",
        "cases": str(path),
        "root": str(ws.root),
        "gate_only": gate_only,
    }
    return {"meta": meta, "summary": summary}
