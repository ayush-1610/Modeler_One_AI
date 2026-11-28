"""A validation project: the client's delivery (its files as sent), the zip uploaded to the platform, and the expected
results (the value key the platform's scorer reads, the expected.json the checker reads, and EXPECTED_RESULTS.md for a
person). Everything is written from the generator's truth, never from a run of the platform."""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lib.writers import STAMP, stable_zip

KEY_COLUMNS = ("file", "where", "table", "study", "arm", "analyte", "matrix", "subject", "product", "batch", "vessel",
               "period", "occasion", "sequence", "conditions", "field", "time", "time_unit", "value", "unit", "statistic",
               "spread", "spread_kind", "n", "note")


@dataclass
class Project:
    slug: str                                   # 01-metformin-vbe
    title: str
    delivery_name: str                          # the zip's name (and its top folder), as the client names it
    files: dict[str, bytes] = field(default_factory=dict)   # path inside the delivery -> bytes
    key_rows: list[dict[str, str]] = field(default_factory=list)
    studies: list[dict[str, str]] = field(default_factory=list)
    not_data: list[dict[str, str]] = field(default_factory=list)
    expected: dict[str, Any] = field(default_factory=dict)
    expected_md: str = ""
    readme_md: str = ""

    def add(self, path: str, data: bytes) -> str:
        assert path not in self.files, path
        self.files[path] = data
        return path

    # --- the value key's rows ---------------------------------------------------------------------------------------

    def key(self, **cells: Any) -> None:
        row = {c: "" for c in KEY_COLUMNS}
        for k, v in cells.items():
            assert k in KEY_COLUMNS, k
            row[k] = "" if v is None else str(v)
        self.key_rows.append(row)

    # --- writing ----------------------------------------------------------------------------------------------------

    def zip_bytes(self) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
            for path, data in sorted(self.files.items()):
                info = zipfile.ZipInfo(f"{self.delivery_name}/{path}", date_time=STAMP)
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, data)
        return buffer.getvalue()

    def write(self, root: Path) -> Path:
        from modeler_project.value_key import SCHEMA, write_key

        out = root / self.slug
        delivery = out / "client-delivery" / self.delivery_name
        for path, data in self.files.items():
            target = delivery / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        (out / "upload").mkdir(parents=True, exist_ok=True)
        (out / "upload" / f"{self.delivery_name}.zip").write_bytes(self.zip_bytes())
        exp = out / "expected"
        exp.mkdir(parents=True, exist_ok=True)
        header = {"schema": SCHEMA, "delivery": self.delivery_name, "analyst": "validation generator (by construction)",
                  "date": "2026-11-28", "status": "verified"}
        (exp / "value_key.xlsx").write_bytes(stable_zip(write_key(header, self.key_rows, self.studies, self.not_data)))
        (exp / "expected.json").write_text(json.dumps(self.expected, indent=2, ensure_ascii=False) + "\n")
        (exp / "EXPECTED_RESULTS.md").write_text(self.expected_md)
        (out / "README.md").write_text(self.readme_md)
        return out
