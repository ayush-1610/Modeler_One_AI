"""Read a validation project's upload zip through the Data room's read stage (code only, OCR on, no AI model) and load
its value key: every file's state, and the key's row count. Read-only: the store is a temporary folder.

    uv run python validation/generator/read_check.py validation/projects/01-metformin-vbe
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from modeler_project import FileProjectStore, Workspace
from modeler_project.dataroom import DataRoomStore
from modeler_project.dataroom.reading import read_uploads
from modeler_project.value_key import load_key


def main(folder: Path) -> int:
    key = load_key((folder / "expected" / "value_key.xlsx").read_bytes(), "value_key.xlsx")
    print(f"value key: {len(key.rows)} rows")
    archive = next((folder / "upload").glob("*.zip"))
    store = DataRoomStore(Workspace(FileProjectStore(Path(tempfile.mkdtemp())), "t1", "validation"))
    store.add_upload(archive.name, archive.read_bytes(), by="user:validation")
    read_uploads(store, use_ocr=True, workers=2)
    bad = 0
    for f in store.files():
        name = f.path.split("/", 1)[1] if "/" in f.path else f.path
        print(f"  {f.state:12s} {f.kind:9s} pages={f.pages:<3} ocr={list(f.ocr_pages)} {name} {f.reason[:70]}")
        bad += f.state not in ("read", "partly_read")
    print(f"{len(store.files())} files, {bad} not read")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
