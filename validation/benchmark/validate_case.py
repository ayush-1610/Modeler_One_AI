"""Validate and freeze an FS benchmark case folder.

    validate_case.py <case-dir>            check layout, schema, data files, blinding, criteria hash (exit 0 / 1)
    validate_case.py --freeze <case-dir>   write criteria.lock (sha256 of criteria.yaml, UTC time, who)

One line per problem on stdout. A case with no lock prints "NOT FROZEN" (still exit 0 when otherwise valid); FS-04 refuses
unfrozen cases. Self-contained: needs only pydantic and PyYAML."""

from __future__ import annotations

import argparse
import getpass
import hashlib
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case_schema import Case, Criteria

REQUIRED_FILES = ("case.yaml", "criteria.yaml")
REQUIRED_DIRS = ("sources", "data", "answer")
LOCK = "criteria.lock"
ANSWER_REF = re.compile(r"(^|[\s/\\\"'=:,(\[{])answer[/\\]", re.IGNORECASE)


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_yaml(path: Path, problems: list[str]) -> dict | None:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        problems.append(f"{path.name}: not readable YAML ({exc})")
        return None
    if not isinstance(data, dict):
        problems.append(f"{path.name}: must be a mapping")
        return None
    return data


def _schema_problems(model, data: dict, name: str) -> list[str]:
    try:
        model.model_validate(data)
    except ValidationError as exc:
        return [f"{name}: {'.'.join(str(p) for p in e['loc']) or '(root)'}: {e['msg']}" for e in exc.errors()]
    return []


def _read_lock(path: Path, problems: list[str]) -> dict | None:
    try:
        lock = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(lock, dict) and re.fullmatch(r"[0-9a-f]{64}", str(lock.get("sha256", ""))):
            return lock
    except (yaml.YAMLError, OSError, UnicodeDecodeError):
        pass
    problems.append(f"{LOCK}: unreadable or without a sha256")
    return None


def validate(case_dir: Path) -> tuple[list[str], bool]:
    """Return (problems, frozen)."""
    problems: list[str] = []
    if not case_dir.is_dir():
        return [f"{case_dir}: not a directory"], False
    for f in REQUIRED_FILES:
        if not (case_dir / f).is_file():
            problems.append(f"layout: {f} is missing")
    for d in REQUIRED_DIRS:
        if not (case_dir / d).is_dir():
            problems.append(f"layout: {d}/ is missing")

    case_data = _load_yaml(case_dir / "case.yaml", problems) if (case_dir / "case.yaml").is_file() else None
    crit_data = _load_yaml(case_dir / "criteria.yaml", problems) if (case_dir / "criteria.yaml").is_file() else None
    case = None
    if case_data is not None:
        issues = _schema_problems(Case, case_data, "case.yaml")
        problems += issues
        if not issues:
            case = Case.model_validate(case_data)
            if case.id != case_dir.name:
                problems.append(f"case.yaml: id {case.id!r} does not match the folder name {case_dir.name!r}")
    if crit_data is not None:
        issues = _schema_problems(Criteria, crit_data, "criteria.yaml")
        problems += issues
        if not issues:
            crit = Criteria.model_validate(crit_data)
            if case is not None:
                if crit.case_id != case.id:
                    problems.append(f"criteria.yaml: case_id {crit.case_id!r} does not match case.yaml id")
                known = {s.id for s in case.studies}
                for e in crit.exposure:
                    if e.study_id not in known:
                        problems.append(f"criteria.yaml: exposure refers to unknown study {e.study_id}")

    if case is not None and (case_dir / "data").is_dir():
        on_disk = {p.name for p in (case_dir / "data").glob("*.csv")}
        named = {d.file for d in case.data}
        for f in sorted(named - on_disk):
            problems.append(f"data: {f} is named in case.yaml but not in data/")
        for f in sorted(on_disk - named):
            problems.append(f"data: {f} is in data/ but not named in case.yaml")

    problems += _blinding_problems(case_dir)

    frozen = (case_dir / LOCK).is_file()
    if frozen and (case_dir / "criteria.yaml").is_file():
        lock = _read_lock(case_dir / LOCK, problems)
        current = sha256_of(case_dir / "criteria.yaml")
        if lock is not None and lock["sha256"] != current:
            approved = case is not None and any(c.new_sha256 == current for c in case.criteria_changes)
            if not approved:
                problems.append(
                    f"criteria: criteria.yaml changed after freezing (locked {lock['sha256'][:12]}, now {current[:12]}); "
                    "add a criteria_changes entry with the new sha256, the owner's approval and a reason, then re-freeze"
                )
    return problems, frozen


def _blinding_problems(case_dir: Path) -> list[str]:
    """case.yaml, criteria.yaml and data/ must not reference answer/ (path)."""
    out: list[str] = []
    targets = [case_dir / "case.yaml", case_dir / "criteria.yaml"]
    if (case_dir / "data").is_dir():
        targets += sorted((case_dir / "data").rglob("*"))
    for path in targets:
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            out.append(f"blinding: {path.relative_to(case_dir)} is unreadable ({exc.strerror})")
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if ANSWER_REF.search(line):
                out.append(f"blinding: {path.relative_to(case_dir)}:{n} references answer/")
    return out


def freeze(case_dir: Path, who: str) -> list[str]:
    problems, _ = validate(case_dir)
    # re-freezing replaces a stale lock only for an approved change; validate() already reports an unapproved one
    if problems:
        return problems
    crit_data = yaml.safe_load((case_dir / "criteria.yaml").read_text(encoding="utf-8"))
    pending = [e["study_id"] for e in crit_data.get("exposure", [])
               if e.get("gmfe_vs_library") is not None and e.get("library_gmfe") is None]
    if pending:
        return [(f"criteria: library_gmfe not set for {len(pending)} studies ({', '.join(pending[:5])}{'...' if len(pending) > 5 else ''}): a relative GMFE "
                 "criterion cannot be frozen before the library model's own GMFE is recorded (server tier-0 run)")]
    crit = case_dir / "criteria.yaml"
    lock = {
        "sha256": sha256_of(crit),
        "frozen_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "frozen_by": who,
    }
    (case_dir / LOCK).write_text(yaml.safe_dump(lock, sort_keys=False), encoding="utf-8")
    return []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("case_dir", type=Path)
    ap.add_argument("--freeze", action="store_true", help="write criteria.lock")
    ap.add_argument("--by", default=None, help="who freezes (default: the OS user)")
    args = ap.parse_args(argv)

    if args.freeze:
        problems = freeze(args.case_dir, args.by or getpass.getuser())
        for p in problems:
            print(p)
        if not problems:
            print(f"FROZEN {args.case_dir.name}: criteria.yaml sha256 {sha256_of(args.case_dir / 'criteria.yaml')}")
        return 1 if problems else 0

    problems, frozen = validate(args.case_dir)
    for p in problems:
        print(p)
    if not problems:
        print(f"OK {args.case_dir.name}" + ("" if frozen else ": NOT FROZEN (no criteria.lock; FS-04 refuses unfrozen cases)"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
