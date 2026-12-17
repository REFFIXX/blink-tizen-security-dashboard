#!/usr/bin/env python3
"""Build an unsigned Tizen .wgt.

A .wgt is a zip of the app folder with config.xml at the archive root.
Apps2Samsung re-signs this during Custom WGT install. A distributor
certificate is tied to one Samsung account, so this repo does not ship a
signed package.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

SKIP_NAMES = {"author-signature.xml", "signature1.xml", ".manifest.tmp"}


def build_unsigned_wgt(app_dir: Path, out: Path) -> Path:
    app_dir = app_dir.resolve()
    if not (app_dir / "config.xml").is_file():
        raise SystemExit(f"Tizen app folder not found: {app_dir}")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(p for p in app_dir.rglob("*") if p.is_file()):
            if path.name in SKIP_NAMES or path.name.startswith("."):
                continue
            archive.write(path, path.relative_to(app_dir).as_posix())
    return out


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    destination = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "dist" / "BlinkLive.wgt"
    if not destination.is_absolute():
        destination = root / destination
    built = build_unsigned_wgt(root / "tizen", destination)
    print(built)


if __name__ == "__main__":
    main()
