"""The Data room's values in the value scorer's long form (plan 2026-11-26 §5, §6): one row per value code read, so a
delivery read by the room is scored against an analysts' key (`value_key`, schema value-key/2) by the same scorer as
the intake pipeline (`modeler_project.value_score`, D0).

    uv run python -m modeler_project.value_score --root R --project P --key K.xlsx --source dataroom

`from_dataroom(ws)` reads the room's tables the way the room does (`assemble.read_extractions`): what is scored is what
the page shows, never a second reading. It gives, each as `value_score.Extracted`:

- every individual concentration of a concentrations table (`concentration`, one per subject, period and time; a value
  below the LLOQ censored, a missing sample with no value; the subject as the file writes it, as the key does);
- every per-subject PK parameter of a PK-parameters table (`pk.Cmax`, `pk.tmax`, `pk.AUC_last`, `pk.AUC_inf`,
  `pk.t_half`), wide (a column per parameter) or long (a line per parameter, its unit on the line);
- every test/reference ratio of a BE-statistics table (`relation.test_vs_reference.<parameter>`);
- every dissolution profile's mean per time (`percent_dissolved`, statistic `mean`: computed from the units read, as
  the room shows it).

The facts the documents state are scored apart, by `value_score.score_facts`: `quoted_facts(ws)` gives them as the page
checks them, a solubility table's rows among them, with the item statuses of the frozen readings the project uses.

No anchor is given (the scorer joins on labels, never on the anchor; the intake's anchor form is the ledger's), so the
report names a value's file but not its sheet or page. Labels come from the table as the agent (or code, for a CDISC
dataset) described it: the study from its "study" constant or what it is about, the analyte from each line's analyte
cell (a PC dataset holds the drug and its metabolites) else the table's constant, the matrix from its constants, the
arm from each row's treatment, as written; the scorer's name matching and
the key's Studies sheet do the rest. Not yet given in the long form (phase 3 and later): demographics, solubility and
composition; their key rows are then `missing`, which the report says.
"""

from __future__ import annotations

import re

from modeler_intake.room_specs import Fact
from modeler_intake.source_model import number_text
from modeler_project.dataroom import DataRoomStore, room_inputs
from modeler_project.dataroom.assemble import read_extractions
from modeler_project.dataroom.clinical import pk_role, samples_from
from modeler_project.dataroom.extract import parse_number
from modeler_project.dataroom.file_readings import ItemStatus, ReadingStore
from modeler_project.dataroom.invitro import dissolution_views
from modeler_project.dataroom.model import CheckedFact, ReadTable
from modeler_project.dataroom.observed import is_statistic
from modeler_project.value_key import format_conditions
from modeler_project.value_score import Extracted
from modeler_project.workspace import Workspace

METHOD = "dataroom"
# a PK-parameters table's column roles, as the ledger's field names
_PK_FIELDS = {"cmax": "pk.Cmax", "tmax": "pk.tmax", "auc_t": "pk.AUC_last", "auc_inf": "pk.AUC_inf", "t_half": "pk.t_half"}
_INF = re.compile(r"inf|∞|0\s*[-–]\s*i", re.IGNORECASE)


def _labels(table: ReadTable) -> dict[str, str]:
    desc = table.description
    const = {k.lower(): v.strip() for k, v in desc.constants.items()}
    return {"study": const.get("study", "") or desc.about.strip(), "analyte": const.get("analyte", ""),
            "matrix": const.get("matrix", "")}


def _concentrations(table: ReadTable) -> list[Extracted]:
    samples, _problems, unit = samples_from(table)
    labels = _labels(table)
    out = []
    for n, s in enumerate(samples):
        out.append(Extracted(
            file=table.description.file, study=labels["study"], arm=s.treatment, analyte=s.analyte or labels["analyte"],
            matrix=labels["matrix"], subject=s.subject_text or s.subject, period=s.period, sequence=s.sequence, field="concentration",
            time_min=round(s.time_h * 60.0, 6), value=None if s.value is None else number_text(s.value), verbatim=s.text,
            censored=s.blq, lloq=None, unit=unit or None, method=METHOD, anchor=None, id=f"{table.id}:c{n}"))
    return out


def _cells(table: ReadTable) -> list[dict[str, str]]:
    """Each data line's cells by role (the client's own summary lines left out)."""
    rows = []
    for row in table.rows:
        if row.summary:
            continue
        one = {c.role: c.text for c in row.cells}
        if is_statistic(one.get("subject", "")) or one.get("statistic", "").strip():
            continue
        rows.append(one)
    return rows


def _pk_parameters(table: ReadTable) -> list[Extracted]:
    labels = _labels(table)
    units = {c.role: c.unit for c in table.description.columns if c.unit}
    out = []
    for n, row in enumerate(_cells(table)):
        if "parameter" in row and "value" in row:          # a long table: one line per parameter (a PP dataset)
            role = pk_role(row["parameter"])
            if role not in _PK_FIELDS:
                continue
            row = {**row, role: row["value"]}
            units = {**units, role: row.get("unit", "").strip() or units.get("value", "")}
        for role, field in _PK_FIELDS.items():
            text = row.get(role, "").strip()
            if not text:
                continue
            number = parse_number(text, decimal_comma=table.decimal_comma)
            out.append(Extracted(
                file=table.description.file, study=labels["study"], arm=row.get("treatment", "").strip(),
                analyte=row.get("analyte", "").strip() or labels["analyte"], matrix=labels["matrix"],
                subject=row.get("subject", "").strip(),
                period=row.get("period", "").strip(), sequence=row.get("sequence", "").strip(), field=field, time_min=None,
                value=None if number is None else number_text(number), verbatim=text, censored=False, lloq=None,
                unit=units.get(role) or None, method=METHOD, anchor=None, id=f"{table.id}:p{n}:{role}"))
    return out


def _pk_name(parameter: str) -> str | None:
    text = parameter.lower().replace(" ", "")
    if "cmax" in text:
        return "Cmax"
    if "auc" in text:
        return "AUC_inf" if _INF.search(text) else "AUC_last"
    return None


def _be_statistics(table: ReadTable) -> list[Extracted]:
    labels = _labels(table)
    out = []
    for n, row in enumerate(_cells(table)):
        name = _pk_name(row.get("parameter", ""))
        text = row.get("ratio", "").strip()
        if name is None or not text:
            continue
        number = parse_number(text.rstrip("%").strip(), decimal_comma=table.decimal_comma)
        out.append(Extracted(
            file=table.description.file, study=labels["study"], arm="", analyte=labels["analyte"], matrix=labels["matrix"],
            subject="", field=f"relation.test_vs_reference.{name}", time_min=None,
            value=None if number is None else number_text(number), verbatim=text, censored=False, lloq=None,
            unit="%" if text.endswith("%") else (table.description.value_unit or None), method=METHOD, anchor=None,
            id=f"{table.id}:be{n}"))
    return out


def _dissolution(table: ReadTable) -> list[Extracted]:
    views, _problems = dissolution_views(table)
    out = []
    for view in views:
        conditions = format_conditions({"medium": view.medium}) if view.medium else ""
        for t, mean in zip(view.times_min, view.mean, strict=False):
            out.append(Extracted(
                file=table.description.file, study="", arm="", analyte="", matrix="", subject="", product=view.product,
                batch=view.batch, conditions=conditions, field="percent_dissolved", time_min=round(t, 6),
                value=number_text(round(mean, 6)), verbatim="", censored=False, lloq=None, unit="%", method=METHOD,
                anchor=None, id=f"{view.id}:{t:g}", statistic="mean", n=str(view.n_units) if view.n_units else None))
    return out


_READERS = {"concentrations": _concentrations, "pk_parameters": _pk_parameters, "be_statistics": _be_statistics,
            "dissolution": _dissolution}


def from_dataroom(ws: Workspace) -> list[Extracted]:
    """Every value the project's Data room reads from its described tables, in the scorer's long form."""
    tables, _facts, _problems = read_extractions(room_inputs(DataRoomStore(ws)))
    out: list[Extracted] = []
    for table in tables:
        reader = _READERS.get(table.description.kind)
        if reader is not None:
            out += reader(table)
    return out


def solubility_facts(table: ReadTable) -> list[CheckedFact]:
    """A solubility table's rows as solubility facts: the medium (and its pH) as the subject, the cell as the value."""
    units = {c.role: c.unit for c in table.description.columns if c.unit}
    unit = units.get("solubility") or table.description.value_unit
    out = []
    for row in _cells(table):
        value = row.get("solubility", "").strip()
        if not value:
            continue
        ph = row.get("ph", "").strip()
        medium = " ".join(x for x in (row.get("medium", "").strip(), f"pH {ph}" if ph else "") if x)
        out.append(CheckedFact(ok=True, fact=Fact(field="substance.solubility", value=value, unit=unit or "",
                                                  subject=medium, file=table.description.file,
                                                  quote=f"{medium} {value}".strip())))
    return out


def quoted_facts(ws: Workspace) -> tuple[list[CheckedFact], list[ItemStatus]]:
    """The facts the project's Data room reads from its documents, each checked against its file as the page checks it
    (`assemble.read_extractions`), the rows of its solubility tables among them; and the item statuses of the frozen
    readings the project uses, which say what a person has to decide. For `value_score.score_facts`."""
    store = DataRoomStore(ws)
    tables, facts, _problems = read_extractions(room_inputs(store))
    for table in tables:
        if table.description.kind == "solubility":
            facts += solubility_facts(table)
    readings = ReadingStore(ws)
    items = [item for f in store.files() if (used := readings.used(f.sha256, ws.project_id)) is not None
             for item in used.items]
    return facts, items


__all__ = ["METHOD", "from_dataroom", "quoted_facts", "solubility_facts"]
