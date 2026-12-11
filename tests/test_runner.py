import json
import shutil
from pathlib import Path

from magamjigi.config import Workspace
from magamjigi.runner import resolve_pending, run_event

ROOT = Path(__file__).resolve().parents[1]


def make_ws(tmp_path) -> Workspace:
    shutil.copytree(ROOT / "data", tmp_path / "data")
    return Workspace(tmp_path)


def test_gate_silence_writes_record(tmp_path):
    ws = make_ws(tmp_path)
    result = run_event(ROOT / "data/events/E3_C102_closed.json", ws=ws, model_spec="fake")
    assert result.decision == "silence"
    assert result.gate_code == "already-closed"
    record = json.loads((ws.runs / result.run_id / "record.json").read_text(encoding="utf-8"))
    assert record["decision"] == "silence"


def test_reject_records_no_send(tmp_path):
    ws = make_ws(tmp_path)
    run_dir = ws.runs / "20260101-000000-E9-test"
    (run_dir / "pending").mkdir(parents=True)
    (run_dir / "pending" / "AP-test.json").write_text(
        json.dumps({"id": "AP-test", "status": "pending"}), encoding="utf-8"
    )
    row = resolve_pending(ws, "20260101-000000-E9-test", "AP-test", approve=False, note="직접 한다")
    assert row["decision"] == "rejected"
    assert not (run_dir / "sent").exists()
    pending = json.loads((run_dir / "pending" / "AP-test.json").read_text(encoding="utf-8"))
    assert pending["status"] == "rejected"
    assert pending["note"] == "직접 한다"


def test_approve_moves_to_sent(tmp_path):
    ws = make_ws(tmp_path)
    run_dir = ws.runs / "20260101-000000-E9-test2"
    (run_dir / "pending").mkdir(parents=True)
    (run_dir / "pending" / "AP-ok.json").write_text(json.dumps({"id": "AP-ok"}), encoding="utf-8")
    row = resolve_pending(ws, "20260101-000000-E9-test2", "AP-ok", approve=True)
    assert row["decision"] == "approved"
    assert (run_dir / "sent" / "AP-ok.json").exists()
