"""Build a tier-1 FS benchmark case from an OSP library model snapshot (FS-05).

    osp_to_case.py <Drug>-Model.json <case-id> [--out DIR] [--roles Name=role,...] [--split development|evaluation]

Writes <out>/<case-id>/ (default out: docs/research/fitting-patterns/cases/):
  sources/   the snapshot copied unedited, and its line of the golden SOURCES.md
  data/      one CSV per observed dataset of the snapshot, values and units exactly as the snapshot holds them, the
             dataset name on every row
  case.yaml  tier 1, origin published, the objective "reproduce the OSP library model's fit on its own observed data",
             scenarios from FS-08, evidence roles from the snapshot's parameter identifications where it has them
  answer/    fitted_parameters.yaml: the values the snapshot itself marks as fitted, with value, unit and value origin
             as in the snapshot (blinded; never referenced from case.yaml or data/)
  criteria.yaml  PROPOSED pass criteria; never frozen here (freezing waits for the owner)

What counts as fitted is read from the snapshot only, never guessed:
  - a value origin with Source "ParameterIdentification", or a value-origin description naming fitting/optimisation;
  - a parameter without a value origin inside a process or alternative the library names as fitted ("fit",
    "fitted", ...) is listed under not_determinable: the snapshot does not say which of its parameters was fitted.
Evidence roles: datasets mapped as outputs of the snapshot's parameter identifications are development. The other
datasets are evaluation only when every fitted value traces (by its value-origin description) to one of those
identifications; otherwise not_determinable (the OSP evaluation report would say).

Self-contained: standard library and PyYAML only; reads no product package. Nothing is run on an engine. Everything
written is UNVERIFIED until the owner or SME confirms."""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
GOLDEN_SOURCES = ROOT / "services" / "engine-worker" / "golden" / "fixtures" / "SOURCES.md"
SCENARIO_DOC = ROOT / "docs" / "research" / "fitting-patterns" / "2026-12-osp-scenarios.md"
EXCLUSIONS = ROOT / "packages" / "pbpk-domain" / "src" / "pbpk_domain" / "reference" / "exclusions.yaml"
CASES = ROOT / "docs" / "research" / "fitting-patterns" / "cases"

# docs/CONTINUATION_PACKAGE.md §4.1, S1 row: these published models as-is escalate at S1 on a short IV infusion's Cmax
# (AUC in band); the S1 Cmax criterion is an open SME question (docs/SME_SIGNOFF.md §1).
S1_ESCALATES = {"Dapagliflozin", "Itraconazole", "Verapamil"}

PI_SOURCE = "ParameterIdentification"
FIT_WORDS = re.compile(r"\b(fit|fits|fitted|fitting|optimi[sz]ed|optimi[sz]ation|parameter identification)\b", re.IGNORECASE)
PI_NAME = re.compile(r"Value updated from '(.+)' on ")
BUILDING_BLOCKS = ("Compounds", "Formulations", "Individuals", "Populations", "ExpressionProfiles", "Protocols", "Events")
CONCENTRATION = ("Concentration (mass)", "Concentration (molar)")
NOT_IN_SNAPSHOT = "not stated in the snapshot"


# ---------------------------------------------------------------- reading the snapshot


def _label(node: dict) -> str | None:
    """The name a snapshot node is known by; processes carry InternalName / Molecule / DataSource instead of Name."""
    if "InternalName" in node:
        bits = [node["InternalName"]]
        if node.get("Molecule"):
            bits.append(node["Molecule"])
        if node.get("DataSource"):
            bits.append(f"DataSource {node['DataSource']}")
        return " | ".join(bits)
    if "Type" in node and "Pka" in node:
        return f"pKa ({node['Type']})"
    return node.get("Name") or node.get("Path")


def iter_parameters(snapshot: dict) -> Iterator[tuple[list[str], dict]]:
    """Every parameter-like entry (a dict with a Value, or a pKa entry) of the building blocks and simulations, with its
    location: [block, node labels ..., parameter name or path]. Observed data and PI blocks are not parameters."""

    def walk(node, loc: list[str], label: str | None = None):
        if isinstance(node, list):
            seen: dict[str, int] = {}
            for item in node:
                label = _label(item) if isinstance(item, dict) else None
                if label is not None:
                    seen[label] = seen.get(label, 0) + 1
                    if seen[label] > 1:  # siblings with one label stay apart: "<label> #2", "#3", ...
                        yield from walk(item, loc, f"{label} #{seen[label]}")
                        continue
                yield from walk(item, loc)
        elif isinstance(node, dict):
            here = label or _label(node)
            if ("Value" in node or "Pka" in node) and here is not None and not isinstance(node.get("Value"), (dict, list)):
                yield [*loc, here], node
                return
            sub = [*loc, here] if here is not None else loc
            for value in node.values():
                if isinstance(value, (dict, list)):
                    yield from walk(value, sub)

    for block in (*BUILDING_BLOCKS, "Simulations"):
        if block in snapshot:
            yield from walk(snapshot[block], [block])


def fitted_evidence(entry: dict) -> str | None:
    """Why the snapshot marks this value as fitted, or None. Reads the value origin only."""
    vo = entry.get("ValueOrigin")
    if not isinstance(vo, dict):
        return None
    if vo.get("Source") == PI_SOURCE or vo.get("Method") == PI_SOURCE:
        return "value origin: ParameterIdentification"
    return None


def _fit_named_container(loc: list[str]) -> str | None:
    """A process (DataSource) or alternative on the path that the library names as fitted."""
    for label in loc[1:-1]:
        if FIT_WORDS.search(label):
            return label
    return None


def _no_origin(entry: dict) -> bool:
    vo = entry.get("ValueOrigin")
    return not isinstance(vo, dict) or vo.get("Source") in (None, "Unknown")


def classify(snapshot: dict) -> tuple[list[dict], list[dict], list[dict]]:
    """(fitted, not_determinable, inputs). Simulation-level overrides are grouped by identical path, value and origin."""
    fitted: dict[str, dict] = {}
    undetermined: list[dict] = []
    inputs: list[dict] = []
    for loc, entry in iter_parameters(snapshot):
        value = entry.get("Value", entry.get("Pka"))
        evidence = fitted_evidence(entry)
        if evidence:
            item = {"location": loc, "value": value, "unit": entry.get("Unit"), "value_origin": entry["ValueOrigin"],
                    "evidence": evidence}
            if loc[0] == "Simulations":
                key = json.dumps([loc[2:], value, entry.get("Unit"), entry["ValueOrigin"]], sort_keys=True)
                if key in fitted:
                    fitted[key]["simulations"].append(loc[1])
                    continue
                item["simulations"] = [loc[1]]
            else:
                key = json.dumps(loc)
            fitted[key] = item
            continue
        vo = entry.get("ValueOrigin")
        description = (vo.get("Description") or "") if isinstance(vo, dict) else ""
        if FIT_WORDS.search(description) and loc[0] != "Simulations":
            undetermined.append({
                "location": loc, "value": value, "unit": entry.get("Unit"),
                "reason": f"value origin {_origin_text(vo)!r} mentions fitting but its source is not ParameterIdentification; "
                          "the snapshot does not say whether it was fitted",
            })
            continue
        container = _fit_named_container(loc)
        if container and _no_origin(entry) and loc[0] != "Simulations":
            undetermined.append({
                "location": loc, "value": value, "unit": entry.get("Unit"),
                "reason": f"inside '{container}', which the library names as fitted; this parameter has no value origin, "
                          "so the snapshot does not say whether it was fitted",
            })
            continue
        if loc[0] in ("Compounds", "Formulations") and isinstance(vo, dict) and vo.get("Source") not in (None, "Unknown"):
            inputs.append({"location": loc, "value": value, "unit": entry.get("Unit"), "value_origin": vo})
    return list(fitted.values()), undetermined, inputs


# ---------------------------------------------------------------- case parts


def _props(dataset: dict) -> dict[str, object]:
    return {p["Name"]: p.get("Value") for p in dataset.get("ExtendedProperties", [])}


def _num(v) -> str:
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return str(int(v))
    return str(v)


def _ref(snapshot_name: str, where: str) -> dict:
    return {"source": snapshot_name, "supplement": where}


def _columns(dataset: dict) -> tuple[dict, dict | None]:
    obs = [c for c in dataset["Columns"] if c["DataInfo"].get("Origin") == "Observation"]
    if len(obs) != 1:
        raise ValueError(f"dataset {dataset['Name']!r}: expected one observation column, found {len(obs)}")
    col = obs[0]
    err = next((r for r in col.get("RelatedColumns") or [] if r["DataInfo"].get("Origin") == "ObservationAuxiliary"), None)
    return col, err


def write_csv(dataset: dict, path: Path) -> None:
    col, err = _columns(dataset)
    grid = dataset["BaseGrid"]
    lloq = col["DataInfo"].get("LLOQ")
    statistic = col["QuantityInfo"]["Path"].rsplit("|", 1)[-1]
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["dataset", "time", "time_unit", "value", "value_unit", "dimension", "statistic", "error", "error_type",
                    "error_unit", "lloq", "molweight_g_per_mol"])
        for i, (t, v) in enumerate(zip(grid["Values"], col["Values"], strict=True)):
            w.writerow([
                dataset["Name"], repr(t), grid.get("Unit", ""), repr(v), col.get("Unit") or "", col.get("Dimension", ""),
                statistic, repr(err["Values"][i]) if err else "", err["DataInfo"]["AuxiliaryType"] if err else "",
                (err.get("Unit") or "") if err else "", "" if lloq is None else repr(lloq),
                col["DataInfo"].get("MolWeight", ""),
            ])


def _study(sid: str, dataset: dict, snapshot_name: str) -> dict:
    p = _props(dataset)
    col, err = _columns(dataset)
    grid = dataset["BaseGrid"]["Values"]
    unit = dataset["BaseGrid"].get("Unit", "")
    lloq = col["DataInfo"].get("LLOQ")

    def get(key):
        v = p.get(key)
        return NOT_IN_SNAPSHOT if v in (None, "", ".") else _num(v)

    design = "; ".join(
        f"{k}: {get(k)}" for k in ("Study Id", "Grouping", "Reference", "Source", "Comment") if get(k) != NOT_IN_SNAPSHOT
    ) or NOT_IN_SNAPSHOT
    return {
        "id": sid,
        "design": f"observed dataset '{dataset['Name']}'" + (f"; {design}" if design != NOT_IN_SNAPSHOT else ""),
        "dose_regimen": f"Dose: {get('Dose')}; Times of Administration [h]: {get('Times of Administration [h]')}",
        "route": get("Route"),
        "formulation": get("Formulation"),
        "food": get("Food state"),
        "population": f"Species: {get('Species')}; N: {get('N')}",
        "sampling": f"{len(grid)} time points, {_num(grid[0])} to {_num(grid[-1])} {unit}; Molecule: {get('Molecule')}; "
                    f"Organ: {get('Organ')}; Compartment: {get('Compartment')}",
        "assay_lloq": f"LLOQ {_num(lloq)} {col.get('Unit') or ''}".strip() if lloq is not None else NOT_IN_SNAPSHOT,
        "summary": "individual" if str(p.get("Data type", "")).lower() == "individual" else "mean",
        "sd": f"{err['DataInfo']['AuxiliaryType']} ({err.get('Unit') or 'no unit'})" if err else "none in the snapshot",
        "ref": _ref(snapshot_name, f"ObservedData '{dataset['Name']}'"),
    }


def scenario_tags(model: str, doc: Path = SCENARIO_DOC) -> tuple[list[str], list[str]]:
    """(scenarios, dataset-only tags) for a model from the FS-08 table: x / p marks are scenarios, d marks only datasets
    named for it."""
    header: list[str] | None = None
    for line in doc.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] == "Model":
            header = cells
            continue
        if header and cells and cells[0] == model:
            columns = {
                "particle-size/ dissolution": "particle-size/dissolution",
                "other-special-pop.": "other-special-population",
            }
            scen, dataset_only = [], []
            for name, mark in zip(header[1:], cells[1:], strict=True):
                name = columns.get(name, name)
                marks = {m.strip() for m in mark.split(",") if m.strip()}
                if marks & {"x", "p"}:
                    scen.append(name)
                elif "d" in marks:
                    dataset_only.append(f"dataset-only (FS-08 'd'): {name}")
            return scen, dataset_only
    raise ValueError(f"{model}: not in the FS-08 scenario table ({doc})")


def sources_line(snapshot_name: str, sources_md: Path = GOLDEN_SOURCES) -> str:
    text = sources_md.read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("|") and snapshot_name in line:
            return line
    drug = snapshot_name.removesuffix("-Model.json")
    for line in text.splitlines():
        if line.startswith("|") and re.search(rf"\b{re.escape(drug)}\b", line):
            return line
    raise ValueError(f"{snapshot_name}: no line in {sources_md}")


def excluded_datasets(model: str, path: Path = EXCLUSIONS) -> dict[str, str]:
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {e["dataset"]: " ".join(str(e["reason"]).split()) for e in data.get("exclusions", []) if e.get("model") == model}


def _pi_trace(fitted: list[dict], pi_names: set[str]) -> bool:
    """True when there are fitted values and each one's description names a parameter identification the snapshot
    holds."""
    if not fitted:
        return False
    for item in fitted:
        m = PI_NAME.search(item["value_origin"].get("Description") or "")
        if not m or m.group(1) not in pi_names:
            return False
    return True


# ---------------------------------------------------------------- the converter


def convert(snapshot_path: Path, case_id: str, out: Path = CASES, roles: dict[str, str] | None = None,
            split: str = "development", today: date | None = None, overwrite: bool = False) -> Path:
    snapshot_path = Path(snapshot_path)
    snap = json.loads(snapshot_path.read_text(encoding="utf-8"))
    name = snapshot_path.name
    model = name.removesuffix("-Model.json")
    compounds = [c["Name"] for c in snap.get("Compounds", [])]
    if len(compounds) == 1 and not roles:
        drugs = [{"name": compounds[0], "role": "single", "modality": "small molecule"
                  if snap["Compounds"][0].get("IsSmallMolecule", True) else "large molecule"}]
    else:
        roles = roles or {}
        missing = [c for c in compounds if c not in roles]
        if missing:
            raise ValueError(f"{name} has compounds {compounds}: give each its role with --roles Name=role "
                             f"(victim, perpetrator, metabolite); missing {missing}")
        drugs = [{"name": c, "role": roles[c]} for c in compounds]

    case_dir = Path(out) / case_id
    if (case_dir / "criteria.lock").exists():
        raise FileExistsError(f"{case_dir} is frozen (criteria.lock): regenerating it would discard frozen criteria; "
                              "the owner decides, and the folder is changed by hand")
    if case_dir.exists():
        if not overwrite:
            raise FileExistsError(f"{case_dir} exists; pass overwrite=True (--overwrite) to regenerate an unfrozen case")
        shutil.rmtree(case_dir)
    for sub in ("sources", "data", "answer"):
        (case_dir / sub).mkdir(parents=True)
    shutil.copyfile(snapshot_path, case_dir / "sources" / name)
    (case_dir / "sources" / "SOURCES.md").write_text(
        "# Source\n\nThe snapshot in this folder is copied unedited from `services/engine-worker/golden/fixtures/`. Its "
        "line of that folder's `SOURCES.md`:\n\n| snapshot | repository commit |\n|---|---|\n"
        f"{sources_line(name)}\n", encoding="utf-8")

    excluded = excluded_datasets(model)
    datasets = [d for d in snap.get("ObservedData", []) if d["Name"] not in excluded]
    names = [d["Name"] for d in datasets]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        raise ValueError(f"{name}: observed datasets share a name, so PI mappings are ambiguous: {dupes}")
    studies, data, criteria_exposure, by_name = [], [], [], {}
    for i, ds in enumerate(datasets, 1):
        sid = f"S{i:03d}"
        by_name[ds["Name"]] = sid
        write_csv(ds, case_dir / "data" / f"{sid}.csv")
        studies.append(_study(sid, ds, name))
        col, _ = _columns(ds)
        data.append({"file": f"{sid}.csv", "study_id": sid, "origin": "supplement",
                     "units": f"time {ds['BaseGrid'].get('Unit', '')}; {col.get('Dimension')} {col.get('Unit') or '(no unit)'}",
                     "ref": _ref(name, f"ObservedData '{ds['Name']}'")})
        if col.get("Dimension") in CONCENTRATION:
            criteria_exposure.append({"study_id": sid, "auc_ratio": [0.5, 2.0], "cmax_ratio": [0.5, 2.0], "gmfe_max": 2.0})

    fitted, undetermined, inputs = classify(snap)
    pis = snap.get("ParameterIdentifications") or []
    mapped = {m["ObservedData"] for p in pis for m in p.get("OutputMappings", [])}
    development = [by_name[n] for n in by_name if n in mapped]
    rest = [by_name[n] for n in by_name if n not in mapped]
    if pis and _pi_trace(fitted, {p["Name"] for p in pis}) and not undetermined:
        evaluation, not_det = rest, []
    else:
        evaluation, not_det = [], rest

    scenarios, dataset_only = scenario_tags(model)
    hard = list(dataset_only)
    if model in S1_ESCALATES:
        hard.append("as-is escalates at S1 on a short IV infusion's Cmax (SME question, docs/SME_SIGNOFF.md §1)")

    commit_cell = sources_line(name).strip().strip("|").split("|")[-1].strip()
    commit = commit_cell if re.fullmatch(r"[0-9a-f]{40}", commit_cell) else f"not recorded (SOURCES.md: {commit_cell})"
    model_inputs = [{
        "name": " > ".join(i["location"][1:]),
        "value": _num(i["value"]),
        "unit": i["unit"] or "(no unit in the snapshot)",
        "ref": _ref(name, f"{i['location'][0]}; value origin: {_origin_text(i['value_origin'])}"),
    } for i in inputs]

    case = {
        "id": case_id,
        "split": split,
        "tier": 1,
        "origin": "published",
        "objective": {"text": "Reproduce the OSP library model's fit on its own observed data",
                      "ref": {"supplement": "FS-05 brief (docs/tasks/FS-05.md): the tier-1 objective, set by FS, not by the library"}},
        "why_pbpk": {"text": "not stated"},
        "scenarios": scenarios,
        "citation": {"title": f"OSP PBPK model library: {model}-Model (PK-Sim snapshot {name})",
                     "url": f"https://github.com/Open-Systems-Pharmacology/{model}-Model",
                     "supplement_refs": [f"repository commit: {commit}", f"snapshot Version {snap.get('Version')}"]},
        "question": {"text": f"{NOT_IN_SNAPSHOT}: the snapshot has no purpose or question field; the model's OSP evaluation "
                             "report states its purpose (the owner can supply it)",
                     "context_of_use": "FS benchmark tier 1: re-fit of a published OSP library model on its own observed "
                                       "data. No regulatory, clinical or development decision depends on it.",
                     "ref": _ref(name, "whole snapshot (no question or purpose field)")},
        "drugs": drugs,
        "hard_case_tags": hard,
        "studies": studies,
        "data": data,
        "evidence_roles": {"development": development, "evaluation": evaluation, "not_determinable": not_det},
        "model_inputs": model_inputs,
        "extraction": {"extracted_by": "osp_to_case.py (FS-05)", "extracted_on": (today or datetime.now(UTC).date()).isoformat(),
                       "status": "UNVERIFIED"},
    }
    (case_dir / "case.yaml").write_text(
        "# Tier-1 case generated by validation/benchmark/osp_to_case.py from the OSP snapshot in sources/. UNVERIFIED.\n"
        + yaml.safe_dump(case, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")

    processes = [f"{c['Name']}: {_label(p)}" for c in snap.get("Compounds", []) for p in c.get("Processes", [])]
    criteria = {
        "case_id": case_id,
        "exposure": criteria_exposure,
        "mechanism": [{"statement": "The OSP library model's processes, as named in its snapshot: " + "; ".join(processes),
                       "defensible_alternatives": []}],
        "plausibility": {"ranges": [("PROPOSED: each fitted value within the bounds the library's own parameter "
                                     "identification used, where the snapshot holds them; otherwise set by the owner")],
                         "unexplained_bound_hits_allowed": 0},
        "evaluation_predicted_not_fitted": True,
        "decision_record_required": True,
    }
    head = ("# PROPOSED criteria (FS-05), not frozen: freezing waits for the owner's approval of this case's criteria.\n"
            "# Exposure: 2-fold AUC / Cmax and GMFE <= 2 per concentration profile is a placeholder for the owner to set\n"
            "# (the plan scores acceptance for the case's context of use and M15 risk). Fraction and mass datasets (e.g.\n"
            "# urinary excretion) have no AUC / Cmax criterion here. Mechanism: the library's processes. UNVERIFIED.\n")
    if model in S1_ESCALATES:
        head += ("# Exposure depends on an SME answer: the published model as-is escalates at S1 on a short IV infusion's\n"
                 "# Cmax with AUC in band (docs/CONTINUATION_PACKAGE.md §4.1 S1; docs/SME_SIGNOFF.md §1).\n")
    (case_dir / "criteria.yaml").write_text(head + yaml.safe_dump(criteria, sort_keys=False, allow_unicode=True, width=120),
                                            encoding="utf-8")

    answer = {
        "status": "UNVERIFIED",
        "snapshot": name,
        "rule": "fitted = value origin Source/Method ParameterIdentification, or a value-origin description naming "
                "fitting; not_determinable = no value origin inside a process / alternative the library names as fitted",
        "fitted": fitted,
        "not_determinable": undetermined,
        "parameter_identifications": [{
            "name": p["Name"],
            "simulations": p.get("Simulations", []),
            "output_mappings": p.get("OutputMappings", []),
            "identification_parameters": p.get("IdentificationParameters", []),
        } for p in pis],
        "excluded_datasets": [{"dataset": k, "reason": v} for k, v in excluded.items()],
    }
    if not fitted:
        answer["note"] = ("no value in this snapshot is marked as fitted: the fitted set is not determinable from the "
                          "snapshot; the OSP evaluation report is needed")
    (case_dir / "answer" / "fitted_parameters.yaml").write_text(
        "# BLINDED answer key (FS-05): values exactly as in the snapshot. Never given to the strategist. UNVERIFIED.\n"
        + yaml.safe_dump(answer, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")
    return case_dir


def _origin_text(vo: dict) -> str:
    return ", ".join(f"{k} {v}" for k, v in vo.items() if v not in (None, ""))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("snapshot", type=Path)
    ap.add_argument("case_id")
    ap.add_argument("--out", type=Path, default=CASES)
    ap.add_argument("--roles", default="", help="for multi-compound snapshots: Name=role,Name=role")
    ap.add_argument("--split", default="development", choices=("development", "evaluation"))
    ap.add_argument("--date", type=date.fromisoformat, default=None, help="extraction date (default: today, UTC)")
    ap.add_argument("--overwrite", action="store_true", help="regenerate an existing, unfrozen case folder")
    args = ap.parse_args(argv)
    roles = dict(r.split("=", 1) for r in args.roles.split(",") if r) or None
    case_dir = convert(args.snapshot, args.case_id, args.out, roles, args.split, args.date, args.overwrite)
    print(f"wrote {case_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
