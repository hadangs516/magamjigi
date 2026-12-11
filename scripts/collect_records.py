"""runs/ 의 실행 기록을 docs/run-records/ 로 복사하고 INDEX.md 를 만든다."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "runs"
DST = ROOT / "docs" / "run-records"

LABELS = {
    "E1": "C-101 공고 정정 → 변경 대조표",
    "E2": "같은 공지 재도착 → 침묵",
    "E3": "이미 낸 공모전 안내 → 침묵",
    "E4": "만 18세 이상 공모전 → 보류",
    "E5": "C-106 정정 → 변경 대조표",
    "E6": "참가비 3만 원 → 보류(선호 A)",
    "E7": "같은 공지·선호 변경 → 행동(선호 B)",
    "E8": "제출처 모순 → 승인 대기 → 거절",
    "E9": "접수 확인 메일 → 승인 대기 → 승인(발송 대기열)",
}


def main() -> None:
    DST.mkdir(parents=True, exist_ok=True)
    rows = []
    for run_dir in sorted(p for p in SRC.iterdir() if p.is_dir()):
        record = json.loads((run_dir / "record.json").read_text(encoding="utf-8"))
        target = DST / run_dir.name
        if target.exists():
            shutil.rmtree(target)
        target.mkdir()
        for name in ("event.json", "brief.txt", "trace.jsonl", "decision.json", "record.json", "approvals.jsonl"):
            if (run_dir / name).exists():
                shutil.copy2(run_dir / name, target / name)
        for sub in ("artifacts", "pending", "sent"):
            if (run_dir / sub).exists():
                shutil.copytree(run_dir / sub, target / sub)
        rows.append(record)

    def top1(run_dir: Path) -> str:
        path = run_dir / "priority.json"
        if not path.exists():
            return "—"
        actions = json.loads(path.read_text(encoding="utf-8"))
        return f"{actions[0]['title']} ({actions[0]['est_minutes']}분)" if actions else "—"

    lines = [
        "# 실행 기록 (제출물)",
        "",
        "2026-12-11 3차 제출 실행 9건. 각 폴더에 입력(`event.json`, `brief.txt`), 호출 순서(`trace.jsonl`),",
        "판단과 근거(`decision.json`), 결과물(`artifacts/`), 지금 할 일 목록(`priority.json`),",
        "승인 기록(`pending/`, `approvals.jsonl`)이 있다.",
        "",
        "| 실행 | 이벤트 | 관문 | 판단 | 결과물 | 지금 할 일 1순위 | 승인 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| `{r['run_id']}` | {r['event_id']} {LABELS.get(r['event_id'], '')} | {r['gate_code']} | "
            f"**{r['decision']}** | {', '.join(r.get('artifacts') or []) or '—'} | "
            f"{top1(SRC / r['run_id'])} | {', '.join(r.get('pending') or []) or '—'} |"
        )
    lines += [
        "",
        "## 침묵·보류·거절 사례",
        "",
        "- **침묵 E2**: 같은 원문 해시가 이미 처리 이력에 있어 모델 호출 없이 종료.",
        "- **침묵 E3**: 이력에 '제출완료'가 있는 공모전의 안내라 개입하지 않음.",
        "- **보류 E4**: 만 18세 이상 대학생 전용 → 마감이 임박해도 이 사용자에게는 해당 없음.",
        "- **보류 E6**: 참가비 3만 원 → 기본 선호(참가비 있는 공모전 제외)에 걸림. 사유만 `C-105_판정.md`에 남기고 할 일 목록은 만들지 않음.",
        "- **승인 거절 E8**: 회신 초안을 승인 대기에 올림 → 사용자가 거절 → 발송 기록 없음.",
        "- **승인 실행 E9**: 같은 방식으로 만든 초안을 사용자가 승인 → `sent/AP-2424a56d.json`과 `approvals.jsonl`에 approved 기록(데모라 실제 외부 전송은 하지 않음).",
        "",
        "## 지금 할 일 Top 1~3",
        "",
        "판단이 `action` 인 실행은 결과물 끝에 `## 지금 할 일 Top 1~3` 표가 붙는다(우선순위·예상 소요·마감·근거 줄).",
        "이 표는 모델이 쓴 문장이 아니라 `src/magamjigi/priority.py` 가 공지 원문·이전 원문·보드·선호에서 계산한 것이라,",
        "같은 입력이면 같은 목록이 나온다. 계산 값은 `priority.json` 에도 그대로 남는다.",
    ]
    (DST / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("copied", len(rows), "runs →", DST)


if __name__ == "__main__":
    main()
