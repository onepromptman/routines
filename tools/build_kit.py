#!/usr/bin/env python3
"""Build dist/OnePromptMan-routines.zip from kit/. Same input gives the same bytes."""

import hashlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "dist" / "OnePromptMan-routines.zip"


def main():
    OUT.parent.mkdir(exist_ok=True)
    files = sorted(p for p in (REPO / "kit").rglob("*")
                   if p.is_file() and "__pycache__" not in p.parts)
    with ZipFile(OUT, "w", ZIP_DEFLATED) as archive:
        for path in files:
            info = ZipInfo(path.relative_to(REPO / "kit").as_posix(), date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    print(f"{OUT}  {len(files)} files  sha256 {hashlib.sha256(OUT.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
