import zipfile
from pathlib import Path

root = Path("/workspace/work/magamjigi/build/zip_pkg")
out = Path("/workspace/work/magamjigi/evidence/마감지기_출품일체.zip")
out.parent.mkdir(parents=True, exist_ok=True)
if out.exists():
    out.unlink()

with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(root.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts:
            z.write(p, p.relative_to(root))
print(out, out.stat().st_size)
