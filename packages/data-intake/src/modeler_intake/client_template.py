"""The client-data workbook (plan 2026-09-25 §10.2, D-11): a file read with no AI and no ambiguity.

One sheet per kind of data, one header row, one record per row from row 2. The column list below is the single source
of truth: the downloadable template is built from it and an uploaded workbook is read against it, so the two cannot
drift. Reading is deterministic. Every value keeps the cell it came from, a value that does not parse is reported with
its cell and never guessed, and a missing required value is an issue, not a default.
"""

from __future__ import annotations

import io
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from openpyxl.utils import get_column_letter

from modeler_intake.apply import UnparseableValueError, parse_numeric
from modeler_intake.grid import WorkbookGrid, as_text
from modeler_intake.recipe import DEFAULT_BELOW_LLOQ_TOKENS
from pbpk_domain.issues import Issue

TEMPLATE_ID = "ModelerOne_ClientData_v1"
ColumnKind = Literal["text", "number", "enum", "concentration"]


@dataclass(frozen=True)
class Column:
    name: str
    kind: ColumnKind = "text"
    required: bool = False
    options: tuple[str, ...] = ()
    help: str = ""


def _c(name: str, kind: ColumnKind = "text", required: bool = False, options: tuple[str, ...] = (), help: str = "") -> Column:
    return Column(name, kind, required, options, help)


YES_NO = ("yes", "no")
ROLES = ("TEST", "RLD", "REFERENCE", "SOLUTION", "OTHER")
ROUTES = ("oral", "iv_bolus", "iv_infusion")
FORMULATIONS = ("solution", "suspension", "ir_tablet", "ir_capsule", "mr", "other")
STATISTICS = ("arithmetic_mean", "geometric_mean", "median")
VARIABILITY = ("SD", "CV%", "SE")
PK_PARAMETERS = ("AUC_last", "AUC_inf", "Cmax", "tmax", "t_half", "Ctrough", "CL/F", "Vz/F")
USES = ("model_building", "internal_validation", "external_validation", "application_verification", "supportive")
TIME_UNITS = ("min", "h", "day")

SHEETS: dict[str, tuple[Column, ...]] = {
    "Studies": (
        _c("study_id", required=True, help="author-year-route-dose or the client's study code; one row per study arm"),
        _c("treatment", help="the arm within a study (e.g. TEST, RLD, fed); empty for a one-arm study"),
        _c("reference", help="protocol / report number"),
        _c("design", "enum", True, ("SD", "MD")),
        _c("crossover", "enum", options=YES_NO),
        _c("population", "enum", True, ("healthy", "patient")),
        _c("special_population", "enum", options=("pediatric", "hepatic_impairment", "renal_impairment", "pregnancy", "elderly")),
        _c("n", "number", True, help="subjects in this arm"),
        _c("age_mean", "number"), _c("age_min", "number"), _c("age_max", "number"),
        _c("weight_mean_kg", "number"), _c("percent_female", "number"),
        _c("ethnicity"), _c("genotype"), _c("co_medication"),
        _c("route", "enum", True, ROUTES),
        _c("dose", "number", True),
        _c("dose_unit", "enum", True, ("mg", "mg/kg")),
        _c("salt_or_base", "enum", options=("base", "salt")),
        _c("infusion_time_min", "number"),
        _c("product", help="as named on the Product sheet"),
        _c("product_role", "enum", options=ROLES),
        _c("formulation", "enum", True, FORMULATIONS),
        _c("strength_mg", "number"), _c("batch"),
        _c("food_state", "enum", True, ("fasted", "fed")),
        _c("meal_type"), _c("meal_kcal", "number"), _c("meal_fat_g", "number"),
        _c("dosing_interval_h", "number"), _c("n_doses", "number"),
        _c("analyte", help="parent or the metabolite's name"),
        _c("matrix", "enum", options=("plasma", "blood", "serum")),
        _c("lloq", "number"), _c("lloq_unit"),
        _c("intended_use", "enum", options=USES, help="what the client intends the study for, if anything"),
    ),
    "PK_Individual": (
        _c("study_id", required=True), _c("treatment"), _c("subject_id", required=True), _c("period"),
        _c("nominal_time", "number", True), _c("actual_time", "number"), _c("time_unit", "enum", True, TIME_UNITS),
        _c("concentration", "concentration", help="a number, or BLQ / <0.5 below the limit of quantification"),
        _c("unit", required=True), _c("blq_flag", "enum", options=YES_NO),
    ),
    "PK_Summary": (
        _c("study_id", required=True), _c("treatment"), _c("time", "number", True), _c("time_unit", "enum", True, TIME_UNITS),
        _c("statistic", "enum", True, STATISTICS), _c("value", "concentration", True), _c("variability", "number"),
        _c("variability_kind", "enum", options=VARIABILITY), _c("n", "number"), _c("unit", required=True),
    ),
    "PK_Parameters": (
        _c("study_id", required=True), _c("treatment"), _c("parameter", "enum", True, PK_PARAMETERS),
        _c("statistic", "enum", options=STATISTICS), _c("value", "number", True), _c("variability", "number"),
        _c("variability_kind", "enum", options=VARIABILITY), _c("unit", required=True, help="AUC as concentration*time, e.g. ng/ml*h"),
    ),
    "Dissolution": (
        _c("product", required=True), _c("role", "enum", True, ROLES), _c("strength_mg", "number"), _c("batch"),
        _c("apparatus", help="USP 1 basket / USP 2 paddle / ..."), _c("rpm", "number"), _c("medium", required=True),
        _c("ph", "number"), _c("volume_ml", "number"), _c("temperature_c", "number"), _c("surfactant"),
        _c("time", "number", True), _c("time_unit", "enum", True, TIME_UNITS),
        *(_c(f"vessel_{i}", "number") for i in range(1, 13)),
        _c("mean", "number"), _c("sd", "number"), _c("n", "number"),
        # T22: the split dimensions, added at the end so a workbook of the earlier template keeps its columns' places
        _c("surfactant_percent", "number", help="the surfactant's concentration (%), e.g. 0.5"),
        _c("ph_shift", help="a multi-stage pH shift's name: the same on every row of its stages"),
        _c("stage", help="the pH shift's stage (1, 2, …); each stage's rows give its medium and pH"),
        _c("batch_kind", help="biobatch / commercial / slow / fast"),
        _c("stability_time_point", help="e.g. initial, 6 months 40 °C/75 % RH"),
    ),
    "Product": (
        _c("product", required=True), _c("role", "enum", True, ROLES), _c("dosage_form"), _c("strength_mg", "number"),
        _c("release", "enum", options=("IR", "DR", "ER")), _c("particle_size_d10_um", "number"),
        _c("particle_size_d50_um", "number"), _c("particle_size_d90_um", "number"), _c("particle_size_method"),
        _c("polymorph"), _c("salt_form"),
    ),
    "Physchem_InVitro": (
        _c("parameter", required=True, help="the parameter id (phys.logp, bind.fu, …) or its name on the data plan"),
        _c("value", "number", True), _c("unit"), _c("conditions", help="pH, temperature, species, buffer …"),
        _c("method", help="shake flask, equilibrium dialysis, Caco-2 …; measured or predicted"), _c("report_reference"),
    ),
    "Urine_Feces": (
        _c("study_id", required=True), _c("treatment"), _c("matrix", "enum", True, ("urine", "feces")),
        _c("interval_start_h", "number", True), _c("interval_end_h", "number", True), _c("amount", "number", True),
        _c("unit", required=True, help="mg, µmol, or % of dose"), _c("analyte"),
    ),
}

# The columns a sheet's rows give as a run's conditions (what tells two runs or intervals apart, `fields.CONDITION_FIELDS`)
CONDITION_COLUMNS = ("apparatus", "rpm", "medium", "ph", "volume_ml", "temperature_c", "surfactant", "surfactant_percent",
                     "ph_shift", "stage", "batch_kind", "stability_time_point", "interval_start_h", "interval_end_h")
# Columns added to a sheet after the template was first sent (T22, the dissolution split dimensions): a workbook built
# from the earlier template lacks them and is still read as the template, with nothing missing
ADDED_COLUMNS: dict[str, tuple[str, ...]] = {
    "Dissolution": ("surfactant_percent", "ph_shift", "stage", "batch_kind", "stability_time_point"),
}


def headers(sheet: str) -> tuple[tuple[str, ...], ...]:
    """Today's header of a template sheet and, when columns were added to it, the earlier one without them (a prefix:
    they are added at the end)."""
    names = tuple(c.name for c in SHEETS[sheet])
    added = ADDED_COLUMNS.get(sheet, ())
    return (names, tuple(n for n in names if n not in added)) if added else (names,)


def is_template_header(sheet: str, header: Sequence[str]) -> bool:
    """`header` is the sheet's template header, in order, less none or some of its added columns (an earlier template,
    or a client who deleted an empty added column)."""
    names = tuple(c.name for c in SHEETS.get(sheet, ()))
    kept = tuple(n for n in names if n in header)
    return bool(names) and tuple(header) == kept and set(names) - set(kept) <= set(ADDED_COLUMNS.get(sheet, ()))


README = (
    TEMPLATE_ID,
    "",
    "Fill one sheet per kind of data you hold; leave the others empty. Row 1 is the header: do not rename, reorder or",
    "delete columns. One record per row from row 2. Empty rows end nothing: every non-empty row is read.",
    "",
    "Columns marked * are required for each row you fill. Enumerated columns accept only the values listed on the",
    "'Allowed values' rows below; anything else is reported with its cell, never guessed.",
    "Numbers: plain numbers with a decimal point (no thousands separators, no units in the cell).",
    "Below the limit of quantification: write BLQ (or <LLOQ, <0.5) in the concentration cell.",
    "Times: the time after the (first) dose, in the unit of the time_unit column.",
    "Studies with several arms (crossover TEST / RLD, fasted / fed): one Studies row per arm, the arm named in",
    "'treatment', and the same study_id + treatment on the PK rows of that arm.",
    "Physchem_InVitro: name the parameter by its id (phys.logp, phys.pka, phys.solubility.ref, bind.fu, dist.bp_ratio,",
    "perm.intestinal, elim.hepatic.<enzyme>.clint …) or by its name in the data plan, and state the conditions.",
    "Not sure where something goes? Upload what you have: other files (PDF, Word, CSV, Markdown) are accepted too.",
)


# The sheet a project's data request adds in front (page review 1, the owner's decision 2b): what the client is asked to
# send, and where in this workbook it goes. The reader skips it, as it skips the README.
REQUEST_SHEET = "Request"
# Where each kind of data in the data plan (its `data_category`) goes in this workbook; a kind not listed is sent as a file
SHEET_FOR_CATEGORY: dict[str, str] = {
    "clinical_pk_iv": "PK_Individual or PK_Summary", "clinical_pk_oral": "PK_Individual or PK_Summary",
    "clinical_pk_fed": "PK_Individual or PK_Summary", "clinical_pk_md": "PK_Individual or PK_Summary",
    "clinical_pk_special": "PK_Individual or PK_Summary", "clinical_ddi": "PK_Individual or PK_Summary",
    "rld_data": "PK_Individual or PK_Summary", "dissolution": "Dissolution and Product", "physchem": "Physchem_InVitro",
    "binding": "Physchem_InVitro", "in_vitro_adme": "Physchem_InVitro", "urine_feces": "Urine_Feces",
}


@dataclass(frozen=True)
class RequestRow:
    """One thing a project asks the client to send."""

    what: str
    why: str
    required: bool
    product: str | None = None
    sheet: str = ""


def build_template(request: Sequence[RequestRow] = (), *, heading: str = "") -> bytes:
    """The downloadable client-data workbook: README, then one sheet per kind of data with its header and checks. With
    a project's request, a first sheet says what the client is asked to send and where each goes."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    if request:
        sheet = wb.active
        sheet.title = REQUEST_SHEET
        sheet.append([heading or "Data request"])
        sheet["A1"].font = Font(bold=True, size=14)
        sheet.append([("Please send the data below in this workbook (one sheet per kind of data; see the README), or as "
                       "files where no sheet is named.")])
        sheet.append([])
        sheet.append(["#", "What we need", "Why", "Required", "Product", "Where it goes"])
        for cell in sheet[4]:
            cell.font = Font(bold=True)
        for i, row in enumerate(request, start=1):
            sheet.append([i, row.what, row.why, "yes" if row.required else "if available", row.product or "",
                          row.sheet or "send as a file"])
        for column, width in zip("ABCDEF", (4, 44, 40, 12, 28, 28), strict=True):
            sheet.column_dimensions[column].width = width
        readme = wb.create_sheet("README")
    else:
        readme = wb.active
        readme.title = "README"
    for line in README:
        readme.append([line])
    readme.append([])
    readme.append(["Sheet", "Column", "Required", "Allowed values", "Notes"])
    for sheet, columns in SHEETS.items():
        for col in columns:
            readme.append([sheet, col.name, "yes" if col.required else "", ", ".join(col.options), col.help])
    readme["A1"].font = Font(bold=True, size=14)
    readme.column_dimensions["A"].width = 20
    readme.column_dimensions["B"].width = 24
    readme.column_dimensions["D"].width = 50
    for sheet, columns in SHEETS.items():
        ws = wb.create_sheet(sheet)
        ws.append([f"{c.name}*" if c.required else c.name for c in columns])
        ws.freeze_panes = "A2"
        for i, col in enumerate(columns, start=1):
            ws.cell(1, i).font = Font(bold=True)
            ws.column_dimensions[get_column_letter(i)].width = max(12, len(col.name) + 3)
            if col.options:
                dv = DataValidation(type="list", formula1='"' + ",".join(col.options) + '"', allow_blank=True)
                dv.error = f"{col.name}: one of {', '.join(col.options)}"
                ws.add_data_validation(dv)
                dv.add(f"{get_column_letter(i)}2:{get_column_letter(i)}5000")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@dataclass(frozen=True)
class Row:
    """One read row: typed values by column name, and the cell each came from."""

    sheet: str
    row: int
    values: dict[str, Any]
    cells: dict[str, str]
    below_lloq: frozenset[str] = frozenset()   # columns whose cell said BLQ / <LLOQ (value None)

    @property
    def locator(self) -> str:
        return f"{self.sheet}!A{self.row}:{get_column_letter(max(1, len(SHEETS[self.sheet])))}{self.row}"


@dataclass
class ClientWorkbook:
    file_name: str
    sha256: str
    template: bool
    rows: dict[str, list[Row]] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)
    other_sheets: list[str] = field(default_factory=list)

    def sheet(self, name: str) -> list[Row]:
        return self.rows.get(name, [])


def _header(grid, column: int) -> str:
    return as_text(grid.cell(1, column).value).rstrip("*").strip().lower()


def is_template(workbook: WorkbookGrid) -> bool:
    """A workbook built from the template: its README says so, or a template sheet carries the template's header."""
    readme = workbook.sheets.get("README")
    if readme is not None and as_text(readme.cell(1, 1).value) == TEMPLATE_ID:
        return True
    for name in SHEETS:
        grid = workbook.sheets.get(name)
        if grid is not None and any(tuple(_header(grid, i) for i in range(1, len(header) + 1)) == header
                                    for header in headers(name)):
            return True
    return False


def _parse(column: Column, raw: Any, ref: str, issues: list[Issue]) -> tuple[Any, bool]:
    """(value, below_lloq). Text is stripped; numbers parse strictly; enums match case-insensitively."""
    if raw is None or as_text(raw) == "":
        return None, False
    if column.kind in ("number", "concentration"):
        try:
            parsed = parse_numeric(raw, below_lloq_tokens=list(DEFAULT_BELOW_LLOQ_TOKENS) if column.kind == "concentration" else [])
        except UnparseableValueError:
            issues.append(Issue("UNPARSEABLE_VALUE", ref, f"{column.name}: {as_text(raw)!r} is not a plain number "
                                                          "(the template takes a decimal point, no units or separators)"))
            return None, False
        return parsed.value, parsed.below_lloq
    text = as_text(raw)
    if column.kind == "enum":
        match = next((o for o in column.options if o.lower() == text.lower()), None)
        if match is None:
            issues.append(Issue("NOT_ALLOWED", ref, f"{column.name}: {text!r} is not one of {', '.join(column.options)}"))
            return None, False
        return match, False
    return text, False


def read_client_workbook(workbook: WorkbookGrid) -> ClientWorkbook:
    """Read every template sheet of `workbook` row by row (header in row 1, data from row 2)."""
    result = ClientWorkbook(file_name=workbook.file_name, sha256=workbook.sha256, template=is_template(workbook))
    for name, grid in workbook.sheets.items():
        columns = SHEETS.get(name)
        if columns is None:
            if name not in ("README", REQUEST_SHEET):
                result.other_sheets.append(name)
            continue
        found = {_header(grid, i): i for i in range(1, grid.max_column + 1) if _header(grid, i)}
        added = ADDED_COLUMNS.get(name, ())
        if not any(c.name in found for c in columns if c.name not in added):       # an added column alone is no header
            result.issues.append(Issue("NO_HEADER", f"{name}!A1", "the header row is not the template's; the sheet is not read"))
            continue
        missing = [c.name for c in columns if c.name not in found and c.name not in added]
        for col in missing:
            result.issues.append(Issue("MISSING_COLUMN", f"{name}!1:1", f"column {col!r} is missing from the header"))
        unknown = sorted(set(found) - {c.name for c in columns})
        for col in unknown:
            result.issues.append(Issue("UNKNOWN_COLUMN", f"{name}!{get_column_letter(found[col])}1",
                                       f"column {col!r} is not part of {TEMPLATE_ID}; it is not read"))
        rows: list[Row] = []
        for r in range(2, grid.max_row + 1):
            if grid.row_is_empty(r):
                continue
            values: dict[str, Any] = {}
            cells: dict[str, str] = {}
            blq: set[str] = set()
            for col in columns:
                index = found.get(col.name)
                if index is None:
                    continue
                cell = grid.cell(r, index)
                value, below = _parse(col, cell.value, cell.ref, result.issues)
                if value is not None or below:
                    values[col.name], cells[col.name] = value, cell.ref
                if below:
                    blq.add(col.name)
                if col.required and as_text(cell.value) == "":
                    result.issues.append(Issue("MISSING_VALUE", cell.ref, f"{col.name} is required"))
            rows.append(Row(sheet=name, row=r, values=values, cells=cells, below_lloq=frozenset(blq)))
        result.rows[name] = rows
    return result
