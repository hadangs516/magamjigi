"""경로·설정 로딩."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:  # PyYAML 은 선택
    import yaml
except Exception:  # pragma: no cover
    yaml = None  # type: ignore


def _read_structured(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix in {".yaml", ".yml"}:
        if yaml is None:
            raise RuntimeError("PyYAML 이 필요합니다: pip install pyyaml")
        return yaml.safe_load(text) or {}
    return json.loads(text)


@dataclass(frozen=True)
class Workspace:
    root: Path

    @classmethod
    def discover(cls, root: str | os.PathLike[str] | None = None) -> "Workspace":
        if root:
            return cls(Path(root).resolve())
        env = os.environ.get("MAGAM_HOME")
        if env:
            return cls(Path(env).resolve())
        here = Path(__file__).resolve()
        for parent in here.parents:
            if (parent / "data" / "board.json").exists():
                return cls(parent)
        return cls(Path.cwd())

    # --- 고정 경로 ---
    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def board(self) -> Path:
        return self.data / "board.json"

    @property
    def history(self) -> Path:
        return self.data / "history.json"

    @property
    def profile(self) -> Path:
        return self.data / "profile.yaml"

    @property
    def runs(self) -> Path:
        return self.root / "runs"

    @property
    def state_dir(self) -> Path:
        return self.root / "var" / "state"

    @property
    def seen(self) -> Path:
        return self.state_dir / "seen.json"

    # --- 로딩 ---
    def load_profile(self, path: str | os.PathLike[str] | None = None) -> dict[str, Any]:
        return _read_structured(Path(path) if path else self.profile)

    def load_board(self) -> dict[str, Any]:
        return json.loads(self.board.read_text(encoding="utf-8"))

    def load_history(self) -> dict[str, Any]:
        return json.loads(self.history.read_text(encoding="utf-8"))

    def load_seen(self) -> dict[str, Any]:
        if not self.seen.exists():
            return {"hashes": [], "contest_updates": []}
        return json.loads(self.seen.read_text(encoding="utf-8"))

    def save_seen(self, seen: dict[str, Any]) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.seen.write_text(json.dumps(seen, ensure_ascii=False, indent=2), encoding="utf-8")
