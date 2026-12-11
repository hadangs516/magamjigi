"""평가를 케이스 단위로 나눠 실행한다(무료 엔드포인트의 호출 간격 때문에 한 번에 다 돌리기 어렵다).

    python scripts/eval_run.py --case EV1        # 한 케이스 실행 → docs/eval/partial/EV1.json
    python scripts/eval_run.py --report          # 남은(관문) 케이스 채우고 보고서 작성

`--case` 는 이미 끝난 케이스를 건너뛰므로 중간에 끊겨도 이어서 돌릴 수 있다.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from magamjigi.config import Workspace  # noqa: E402
from magamjigi.evaluate import _report_md, _run_case, _summarise, _summary_text  # noqa: E402

OUT = ROOT / "docs" / "eval"
PARTIAL = OUT / "partial"


def load_cases() -> list[dict]:
    return json.loads((ROOT / "data" / "eval" / "cases.json").read_text(encoding="utf-8"))["cases"]


def partial_path(case_id: str) -> Path:
    return PARTIAL / f"{case_id}.json"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", help="케이스 ID 하나만 실행")
    ap.add_argument("--report", action="store_true", help="남은 관문 케이스를 채우고 보고서를 쓴다")
    ap.add_argument("--model", default=None)
    args = ap.parse_args()

    ws = Workspace.discover(str(ROOT))
    PARTIAL.mkdir(parents=True, exist_ok=True)
    cases = load_cases()

    if args.case:
        case = next(c for c in cases if c["id"] == args.case)
        if partial_path(case["id"]).exists():
            print(f"{case['id']} 이미 완료 — 건너뜀")
            return 0
        t0 = time.time()
        row = _run_case(ws, case, args.model, gate_only=False)
        row["at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        partial_path(case["id"]).write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{case['id']} {row['expect']} → {row['actual'] or '(미실행)'} · {row['seconds']}s · top1={row['top1'] or '-'}")
        print(f"  전체 {time.time() - t0:.0f}s")
        return 0

    if args.report:
        rows = []
        for case in cases:
            p = partial_path(case["id"])
            if p.exists():
                rows.append(json.loads(p.read_text(encoding="utf-8")))
            else:
                rows.append(_run_case(ws, case, args.model, gate_only=True))
        summary = _summarise(rows, gate_only=False)
        summary["summary_text"] = _summary_text(summary)
        now = datetime.now()
        meta = {
            "at": now.strftime("%Y-%m-%d %H:%M"),
            "stamp": now.strftime("%Y%m%d-%H%M%S"),
            "model": args.model or "(기본: 무료 OpenAI 호환 엔드포인트)",
            "cases": "data/eval/cases.json",
            "root": str(ROOT),
            "gate_only": False,
        }
        md = _report_md(summary, meta)
        (OUT / f"report-{meta['stamp']}.md").write_text(md, encoding="utf-8")
        (OUT / "latest.md").write_text(md, encoding="utf-8")
        data = {"meta": meta, "summary": summary}
        (OUT / f"eval-{meta['stamp']}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        (OUT / "latest.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        report_path = OUT / f"report-{meta['stamp']}.md"
        print(summary["summary_text"])
        print(f"보고서: {report_path}")
        return 0

    print("--case 또는 --report 중 하나가 필요합니다.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
