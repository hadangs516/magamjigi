"""보드의 notice_hash 를 원문 파일 기준으로 채운다(최초 1회)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from magamjigi.gate import notice_hash  # noqa: E402

root = Path(__file__).resolve().parents[1]
board_path = root / "data" / "board.json"
board = json.loads(board_path.read_text(encoding="utf-8"))
for entry in board["contests"]:
    notice = entry.get("source_notice")
    if notice and (root / notice).exists():
        entry["notice_hash"] = notice_hash(root, notice)
board_path.write_text(json.dumps(board, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
for entry in board["contests"]:
    print(entry["contest_id"], entry["notice_hash"][:8] or "(없음)")
