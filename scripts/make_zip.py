"""출품 ZIP 만들기 — build/zip_pkg 를 항상 현재 트리에서 다시 만들어 ZIP 으로 묶는다.

    python scripts/make_zip.py

이전에는 build/zip_pkg 를 손으로 만들어 두고 ZIP 만 다시 묶어서, 문서·영상을 고친 뒤
ZIP 에는 옛 파일이 들어가는 일이 있었다(2026-12-11 3차 제출). 이제 매번 다시 만든다.
"""
from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "build" / "zip_pkg" / "마감지기"
OUT = ROOT / "evidence" / "마감지기_출품일체.zip"

INCLUDE = ["LICENSE", "README.md", "pyproject.toml", "requirements.txt", "data", "docs", "scripts", "src", "tests"]
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".git", "build", "runs", "var", ".venv"}
SKIP_SUFFIX = {".pyc", ".pyo", ".log"}


def build_stage() -> None:
    if STAGE.parent.exists():
        shutil.rmtree(STAGE.parent)
    STAGE.mkdir(parents=True)
    for name in INCLUDE:
        src = ROOT / name
        if not src.exists():
            continue
        dst = STAGE / name
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*SKIP_DIRS, *[f"*{s}" for s in SKIP_SUFFIX]))
        else:
            shutil.copy2(src, dst)


def build_zip() -> Path:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        OUT.unlink()
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(STAGE.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(STAGE.parent))
    return OUT


def main() -> None:
    build_stage()
    out = build_zip()
    print(out, out.stat().st_size)


if __name__ == "__main__":
    main()
