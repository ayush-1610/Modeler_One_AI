"""Build the validation projects into validation/projects/ (each: its client delivery, the zip to upload, the expected
results). Deterministic: each project has its own seed and every file carries one fixed date, so a rebuild is byte for byte
the same unless a module changed.

    uv run python validation/generator/build_all.py            # every project
    uv run python validation/generator/build_all.py 01 03      # those whose folder starts with 01 or 03

Needs LibreOffice (`soffice`) for the PDFs. The outputs are committed, so using the projects needs none of this.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

MODULES = ["p1_metformin_vbe", "p2_dapagliflozin_food", "p3_midazolam_ddi", "p4_voriconazole_pgx", "p5_digoxin_renal"]
OUT = HERE.parent / "projects"


def main(prefixes: list[str]) -> None:
    for name in MODULES:
        number = f"{int(name[1:].split('_', 1)[0]):02d}"           # p1_... builds projects/01-...
        if prefixes and not any(number.startswith(p) or p.startswith(number) for p in prefixes):
            continue
        try:
            module = importlib.import_module(name)
        except ModuleNotFoundError as exc:
            if exc.name == name:
                print(f"skipped {name}: not written yet")
                continue
            raise
        project = module.build()
        out = project.write(OUT)
        print(f"{project.slug}: {len(project.files)} files, {len(project.key_rows)} key rows -> {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
