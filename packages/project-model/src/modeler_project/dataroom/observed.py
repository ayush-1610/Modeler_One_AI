"""Observed data that know their statistic (plan 2026-11-24 §8 feature 5).

A client's mean concentrations are an arithmetic mean, a geometric mean or a median, with an SD, a CV, an SEM or a
geometric SD beside them, and an n. Comparing an arithmetic mean with a simulated geometric mean is a silent error
(docs/research/2026-11-24-clinical-pk-data-curation.md §5), so code records what the table itself states, from its own
words: the label of a summary line ("Mean", "Geo. mean", "SD", "SEM", "N"), the header of a column ("Mean (SD)"), or a
cell written "12.3 (4.5)" / "12.3 ± 4.5" under such a header. An SEM becomes an SD (SEM × √n) only where the table
states n. "Mean" alone is the arithmetic mean, and the profile says so; a mean whose statistic the table does not state
is said, never assumed.

The Observed slot (T12, plan 2026-12-05 decisions 5 and 6) holds what PK-Sim takes: time vs concentration per curve. A
curve is one arm's mean profile on one analysis set in one statistic, keyed by the split dimensions of
``pbpk_domain.slots.metadata`` (T8); it carries N, its SD, the LLOQ and the unit. The subjects' own rows stay in the pool:
a curve names them (study, arm, set, subject ids, source tables) and never copies their values.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from modeler_intake.records import ConcentrationObservation, SourceRef
from modeler_project.dataroom.extract import parse_number
from modeler_project.dataroom.model import Chip, ClientMean, ClientMeanPoint, Problem, ReadRow, ReadTable, RoomStudy
from pbpk_domain.slots.metadata import dimensions

# the words a table writes for each statistic, the more specific first
_KINDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("geometric_sd", re.compile(r"(?i)geo\w*\.?\s*(?:sd|s\.d\.|std|standard\s+deviation)|\bgsd\b")),
    ("geometric_cv_percent", re.compile(r"(?i)geo\w*\.?\s*(?:%\s*)?cv|\bgcv\b|geo\w*\.?\s*coefficient")),
    ("geometric_mean", re.compile(r"(?i)geo\w*\.?\s*mean|\bgmean\b|\bg\.?\s*mean\b|\bgm\b")),
    ("median", re.compile(r"(?i)\bmedian\b")),
    ("sem", re.compile(r"(?i)\bsem\b|\bs\.e\.m\.?|\bse\b|standard\s+error")),
    ("cv_percent", re.compile(r"(?i)\bcv\b|%\s*cv|cv\s*%|coefficient\s+of\s+variation|\brsd\b")),
    ("sd", re.compile(r"(?i)\bsd\b|\bs\.d\.|std\.?\s*dev|standard\s+deviation")),
    ("range", re.compile(r"(?i)\brange\b|\bmin(?:imum)?\b|\bmax(?:imum)?\b")),
    ("n", re.compile(r"(?i)^\s*n\s*$|^\s*n\s*[=:(]|\bnumber\s+of\s+(?:subjects|values|observations)\b|^\s*count\s*$")),
    ("arithmetic_mean", re.compile(r"(?i)arith\w*\.?\s*mean|\bmean\b|\baverage\b|\bavg\b")),
)
# a column that holds a statistic: "value", or a role named for the statistic (its header still decides)
_VALUE_ROLES = ("value", "mean", "sd", "sem", "cv", "n", "median", "geometric_mean", "geometric_sd")
CENTRAL = ("arithmetic_mean", "geometric_mean", "median")
SPREAD = ("sd", "cv_percent", "sem", "geometric_sd", "geometric_cv_percent", "range")
WORDS = {"arithmetic_mean": "arithmetic mean", "geometric_mean": "geometric mean", "median": "median", "sd": "SD",
         "cv_percent": "CV %", "sem": "SEM", "geometric_sd": "geometric SD", "geometric_cv_percent": "geometric CV %",
         "range": "range", "": "statistic not stated"}
# which spread goes with which central value when a table gives several
_PAIRS = {"arithmetic_mean": ("sd", "sem", "cv_percent", "range"), "geometric_mean": ("geometric_sd", "geometric_cv_percent",
          "cv_percent"), "median": ("range",)}
_N_IN = re.compile(r"(?i)\bn\s*=\s*(\d+)")
_PAIR_CELL = re.compile(r"^\s*([-+]?\d[\d.,]*(?:[eE][-+]?\d+)?)\s*(?:\(\s*([-+]?\d[\d.,]*(?:[eE][-+]?\d+)?)\s*%?\s*\)|"
                        r"±\s*([-+]?\d[\d.,]*(?:[eE][-+]?\d+)?))\s*$")


def is_statistic(text: str) -> bool:
    """A cell that names a statistic ("Mean", "SD", "N", "Geo. mean (CV%)"), not a subject."""
    return kinds_in(text) != (None, None, None)


def kinds_in(label: str) -> tuple[str | None, str | None, int | None]:
    """The central statistic, the spread and an n a label names ("Mean (SD)" → arithmetic mean, SD; "Geo. mean (CV%),
    n = 12"; "SEM"; "N"): its parts before and inside brackets or after "±", each matched alone."""
    central = spread = None
    n_hit = _N_IN.search(label)
    n = int(n_hit.group(1)) if n_hit else None
    for part in re.split(r"[()±/,;]|\bplus\s*/?\s*minus\b", label):
        part = _N_IN.sub("", part).strip()
        if not part:
            continue
        kind = next((k for k, rx in _KINDS if rx.search(part)), None)
        if kind in CENTRAL and central is None:
            central = kind
        elif kind in SPREAD and spread is None:
            spread = kind
        elif kind == "n" and central is None and spread is None and n is None:
            return None, None, -1                              # an n line: its values are the n per time
    return central, spread, n


def _hours(unit: str) -> float | None:
    """The factor to hours of a time unit as a table writes it; None when it states none or one code does not know (T84:
    never hours by default)."""
    from modeler_project.dataroom.clinical import _time_factor

    return _time_factor(unit) if unit.strip() else None


def _written(row: ReadRow) -> str:
    """What a summary line's own cells say it is (its label cell: the subject, statistic or treatment column)."""
    for role in ("statistic", "subject", "sequence", "group"):
        text = next((c.text.strip() for c in row.cells if c.role == role and c.text.strip()), "")
        if text and parse_number(text) is None:
            return text
    return ""


def _group(row: ReadRow) -> str:
    return " · ".join(dict.fromkeys(c.text.strip() for c in row.cells if c.role in ("treatment", "period") and c.text.strip()))


class _Lines:
    """One group's statistic lines: kind -> time -> (value, spread from a "12.3 (4.5)" cell, chip)."""

    def __init__(self) -> None:
        self.central: dict[str, dict[float, tuple[float, float | None, Chip]]] = defaultdict(dict)
        self.spread: dict[str, dict[float, tuple[float, Chip]]] = defaultdict(dict)
        self.n: dict[float, int] = {}
        self.written: dict[str, str] = {}
        self.label_n: int | None = None
        self.paired: dict[str, str] = {}                    # central -> the spread its own cells carry


def client_means(table: ReadTable) -> tuple[list[ClientMean], list[Problem]]:
    """The client's mean profiles in a concentrations table: its summary lines (times across), or its lines per time
    whose columns are statistics (times down). Each says the statistic and spread its own words state."""
    desc = table.description
    factor = _hours(desc.time_unit)
    if factor is None:
        # T84: a mean profile on a time axis no one stated is not read (its times would be taken as hours): said, and it
        # stays TIME_UNIT_NOT_STATED, as the table's own samples do (`clinical.samples_from`); a table with no mean line
        # (an actual-times sheet, subjects only) has nothing to say
        if not _means(table, 1.0)[0]:
            return [], []
        return [], [Problem(code="TIME_UNIT_NOT_STATED", severity="error", message=(
            f"the client's mean profiles on {desc.part} of {desc.file} are not read as hours: the table states no time "
            f"unit{'' if not desc.time_unit.strip() else f' code knows ({desc.time_unit!r})'}; ask the client for it"))]
    return _means(table, factor)


def _means(table: ReadTable, factor: float) -> tuple[list[ClientMean], list[Problem]]:
    """`client_means` with the table's times multiplied by `factor` (to hours)."""
    desc = table.description
    groups: dict[str, _Lines] = defaultdict(_Lines)

    def take(group: str, label: str, t: float, text: str, chip: Chip, fallback: str = "") -> None:
        central, spread, n = kinds_in(label)
        if central is None and spread is None and n is None and fallback:
            central, spread, n = kinds_in(fallback)
            label = f"{label} (described as {fallback})" if label else fallback
        lines = groups[group]
        if n == -1:
            if (x := parse_number(text, decimal_comma=table.decimal_comma)) is not None:
                lines.n[t] = int(x)
            return
        if n is not None:
            lines.label_n = n
        pair = _PAIR_CELL.match(text)
        value = parse_number(pair.group(1) if pair else text, decimal_comma=table.decimal_comma)
        if value is None:
            return
        second = parse_number(pair.group(2) or pair.group(3), decimal_comma=table.decimal_comma) if pair else None
        if central is not None:
            lines.central[central][t] = (value, second if spread else None, chip)
            lines.written.setdefault(central, label)
            if spread and second is not None:
                lines.paired[central] = spread
                lines.written.setdefault(spread, label)
        elif spread is not None:
            lines.spread[spread][t] = (value, chip)
            lines.written.setdefault(spread, label)
        elif label:
            lines.central[""][t] = (value, None, chip)
            lines.written.setdefault("", label)

    for row in table.rows:
        cells = [c for c in row.cells if c.role in _VALUE_ROLES]
        statistic_cell = any(c.role == "statistic" and c.text.strip() for c in row.cells)
        subject_cell = next((c for c in row.cells if c.role == "subject" and c.text.strip()), None)
        if row.summary or statistic_cell or (subject_cell is not None and is_statistic(subject_cell.text)):
            # a summary line, times across: its own label says the statistic (the description's name as a fallback)
            for c in cells:
                if c.time is not None:
                    take(_group(row) or c.group, _written(row), c.time * factor, c.text, c.chip, fallback=row.summary)
            continue
        time_cell = next((c for c in row.cells if c.role == "time" and c.text.strip()), None)
        if subject_cell is None and time_cell is not None:
            # a line per time, times down: each value column's header says its statistic
            t = parse_number(time_cell.text, decimal_comma=table.decimal_comma)
            if t is None:
                continue
            # columns that name no statistic are one profile's values only when there is one such column (several
            # are subjects or groups side by side, which are not a mean)
            nameless = [c for c in cells if c.role == "value" and not is_statistic(c.label)]
            for c in cells:
                if c in nameless and len(nameless) > 1:
                    continue
                if c.label.strip() or c.role != "value":
                    take(c.group or _group(row), c.label, t * factor, c.text, c.chip,
                         fallback="" if c.role == "value" else c.role.replace("_", " "))
    out: list[ClientMean] = []
    for group, lines in groups.items():
        spreads = dict(lines.spread)
        for central, points in lines.central.items():
            spread = lines.paired.get(central) or next((s for s in _PAIRS.get(central, ()) if s in spreads), None)
            if spread is None and central == "" and spreads:
                spread = next(iter(spreads))
            from_line = spreads.pop(spread, {}) if spread and spread != lines.paired.get(central) else {}
            n_all = lines.label_n
            notes: list[str] = []
            pts = []
            for t in sorted(points):
                value, own, _chip = points[t]
                s = own if own is not None else (from_line[t][0] if t in from_line else None)
                n = lines.n.get(t, n_all)
                sd = s if spread == "sd" else (round(s * math.sqrt(n), 6) if spread == "sem" and s is not None and n else None)
                pts.append(ClientMeanPoint(time_h=round(t, 6), value=value, spread=s, n=n, sd=sd))
            if spread == "sem":
                notes.append("SD = SEM × √n, with the n the table states" if any(p.n for p in pts) else
                             "SEM with no n stated: not turned into an SD")
            if central == "arithmetic_mean" and re.fullmatch(r"(?i)\s*(?:mean|average|avg)\s*(?:\(.*\)|±.*)?\s*",
                                                             lines.written.get(central, "")):
                notes.append("\"Mean\" read as the arithmetic mean (the table does not say geometric)")
            ns = {p.n for p in pts}
            chips = tuple(dict.fromkeys(c for _v, _s, c in points.values()))[:2]
            out.append(ClientMean(group=group, statistic=central, statistic_as_written=lines.written.get(central, ""),
                                  spread=spread or "", spread_as_written=lines.written.get(spread, "") if spread else "",
                                  n=next(iter(ns)) if len(ns) == 1 else None, points=tuple(pts), unit=desc.value_unit,
                                  note="; ".join(notes), sources=chips))
    problems = [Problem(code="STATISTIC_NOT_STATED", where=m.sources[0] if m.sources else None, message=(
        f"the client's mean profile{f' of {m.group}' if m.group else ''} on {desc.part} of {desc.file} "
        f"({m.statistic_as_written!r}) does not say which statistic it is (arithmetic or geometric mean, or median): "
        "ask, before it is compared with a simulation")) for m in out if not m.statistic]
    return out, problems


def statistic_words(mean: ClientMean) -> str:
    """The client's profile in words, exactly as its table states it: "geometric mean ± geometric SD, N = 12"."""
    text = WORDS[mean.statistic]
    if mean.spread:
        text += f" ± {WORDS[mean.spread]}" + (" (SD = SEM × √n)" if mean.spread == "sem" and any(p.sd for p in mean.points)
                                              else "")
    ns = sorted({p.n for p in mean.points if p.n})
    if ns:
        text += f", N = {ns[0]}" if len(ns) == 1 else f", N = {ns[0]}–{ns[-1]}"
    else:
        text += ", N not stated"
    said = " · ".join(x for x in dict.fromkeys((mean.statistic_as_written, mean.spread_as_written)) if x)
    return text + (f" (as the table writes it: {said})" if said else "")


def means_of(tables: Sequence[ReadTable]) -> tuple[list[ClientMean], list[Problem]]:
    out: list[ClientMean] = []
    problems: list[Problem] = []
    for t in tables:
        got, found = client_means(t)
        out += got
        problems += found
    return out, problems


# --- the Observed slot: mean curves keyed by the split dimensions (T12) -----------------------------------------------

# UNVERIFIED (science, the owner's approval): the series rule. One curve per arm of the chosen analysis set, in one
# statistic; its dimensions are the study, the arm's product role (mapped by metadata.yaml, the role as given kept) and
# food state (as the arm's definition words it), the statistic, N and the molecule, plus what the caller states for
# every arm (`common`) or one arm (`per_arm`). Two arms the dimensions do not tell apart are said, not merged.
# 0.1 approved by the owner 2026-12-07 (T12); stays UNVERIFIED until a PBPK SME signs it off.
SERIES_RULE_VERSION = "0.1"
SERIES_RULE_STATUS = "UNVERIFIED"

# the dimensions pksim.py writes from a record's own fields (study, product, dose, route, food state, N …): a record
# carries them there, never twice
_RECORD_FIELDS = {"study_id": "study_id", "molecule": "analyte", "route": "route", "food_state": "food_state",
                  "dosage_form": "formulation"}
_PKSIM_WRITES = {"study_id", "dosage_form", "dose", "route", "food_state", "data_type", "n_subjects", "species", "organ",
                 "compartment", "molecule"}


class _F(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SeriesPoint(_F):
    time_h: float
    value: float | None = None          # None: no value to average (every sample below the LLOQ, or none taken)
    sd: float | None = None
    n: int = 0                          # values in this point's mean
    n_blq: int = 0                      # subjects whose samples here are all below the LLOQ
    n_missing: int = 0                  # subjects with no sample here


class IndividualsRef(_F):
    """Where a curve's individual rows are in the pool: named, never copied (decision 5). The study, arm and set name
    them all; `subjects` lists those with an NCA row (a profile with fewer than three quantifiable samples has none)."""

    study_id: str
    analyte: str = ""
    treatment: str
    analysis_set: str
    subjects: tuple[str, ...]
    sources: tuple[Chip, ...] = ()      # the concentration tables the rows are read from


class ObservedSeries(_F):
    id: str
    study_id: str
    treatment: str                      # the arm's code as the data writes it
    analyte: str = ""
    dimensions: dict[str, str] = Field(default_factory=dict)   # split dimension id -> value (pbpk_domain.slots.metadata)
    statistic: Literal["arithmetic_mean", "geometric_mean", "median"]
    spread: Literal["sd", "cv_percent", "geometric_sd", ""] = ""
    n: int
    unit: str
    lloq: float | None = None
    points: tuple[SeriesPoint, ...]
    individuals: IndividualsRef


def _checked(values: Mapping[str, str], where: str) -> dict[str, str]:
    """Each value under a dimension of the observed list, and one of its allowed values (after its mapping)."""
    listed = dimensions("observed")
    out: dict[str, str] = {}
    for key, value in values.items():
        try:
            dim = listed.get(key)
        except KeyError:
            raise ValueError(f"{where}: {key!r} is not a split dimension of observed data (slots/metadata.yaml)") from None
        value = dim.normalise(str(value))
        if dim.values and value not in dim.values:
            raise ValueError(f"{where}: {key} {value!r} is not one of {', '.join(dim.values)}")
        out[key] = value
    return out


def _merged(dims: dict[str, str], stated: dict[str, str], where: str) -> dict[str, str]:
    """The caller's dimensions added to those the rule derives; a derived one is confirmed, never overwritten."""
    for key, value in stated.items():
        if key in dims and dims[key] != value:
            raise ValueError(f"{where}: {key} is {dims[key]!r} from the data, not {value!r}")
    return dims | stated


def observed_series(study: RoomStudy, *, analysis_set: str = "modeling",
                    statistic: Literal["arithmetic_mean", "geometric_mean", "median"] = "arithmetic_mean",
                    common: Mapping[str, str] | None = None,
                    per_arm: Mapping[str, Mapping[str, str]] | None = None) -> tuple[list[ObservedSeries], list[Problem]]:
    """The study's curves for the Observed slot: one per arm of `analysis_set`, its mean in `statistic` (below the LLOQ
    counted 0 in the arithmetic mean, left out of the geometric one, as the room computes them), keyed by its split
    dimensions. A median is not computed by the room: refused, never approximated."""
    from modeler_project.dataroom.assemble import food_of

    if statistic == "median":
        raise ValueError("the room computes no median profile from individual data: a median curve is not made")
    members = next((s.subjects for s in study.sets if s.name == analysis_set), None)
    if members is None:
        raise ValueError(f"{study.study_id} has no analysis set {analysis_set!r}")
    profiles = [p for p in study.profiles if p.analysis_set == analysis_set and p.n_subjects > 0]
    unknown = sorted(set(per_arm or {}) - {p.treatment for p in profiles})
    if unknown:
        raise ValueError(f"per_arm names {', '.join(unknown)}: not an arm of {study.study_id}'s {analysis_set} set")
    base = _checked(common or {}, "common")
    role_dim = dimensions("observed").get("product_role")
    arms = {a.treatment: a for a in study.arms}
    out: list[ObservedSeries] = []
    problems: list[Problem] = []
    for profile in profiles:
        trt = profile.treatment
        arm = arms.get(trt)
        dims: dict[str, str] = {"study_id": study.study_id, "data_type": "aggregated", "aggregation": statistic,
                                "n_subjects": str(profile.n_subjects)}
        if study.analyte:
            dims["molecule"] = study.analyte
        if arm is not None and arm.role:
            dims["client_product_role"] = arm.role
            role = role_dim.normalise(arm.role.upper())
            role = role if role in role_dim.values else arm.role.lower()
            if role in role_dim.values:
                dims["product_role"] = role
        if arm is not None and (food := food_of(arm.meaning)):
            dims["food_state"] = food
        dims = _merged(_merged(dims, base, "common"), _checked((per_arm or {}).get(trt, {}), f"arm {trt}"), f"arm {trt}")
        if statistic == "arithmetic_mean":
            points = tuple(SeriesPoint(time_h=p.time_h, value=None if (p.mean is None or (p.n_geo == 0 and p.mean == 0))
                                       else p.mean, sd=p.sd, n=p.n, n_blq=p.n_blq, n_missing=p.n_missing)
                           for p in profile.points)
        else:
            points = tuple(SeriesPoint(time_h=p.time_h, value=p.geomean, n=p.n_geo, n_blq=p.n_blq, n_missing=p.n_missing)
                           for p in profile.points)
        subjects = tuple(s for s in members if any(r.subject == s and r.treatment == trt for r in study.nca))
        if len(subjects) != profile.n_subjects:
            problems.append(Problem(code="INDIVIDUALS_NOT_ALL_NAMED", severity="info", message=(
                f"arm {trt} of {study.study_id}: {profile.n_subjects} subjects are in its mean, {len(subjects)} have an "
                f"NCA row and are named; the others are reached through the {analysis_set} set")))
        out.append(ObservedSeries(
            id="·".join(x for x in (study.study_id, study.analyte, trt, analysis_set, statistic) if x),
            study_id=study.study_id, treatment=trt, analyte=study.analyte, dimensions=dims, statistic=statistic,
            spread="sd" if any(p.sd is not None for p in points) else "", n=profile.n_subjects,
            unit=study.concentration_unit, lloq=study.lloq, points=points,
            individuals=IndividualsRef(study_id=study.study_id, analyte=study.analyte, treatment=trt,
                                       analysis_set=analysis_set, subjects=subjects, sources=study.sources)))
    seen: dict[tuple[tuple[str, str], ...], str] = {}
    for s in out:
        key = tuple(sorted((k, v) for k, v in s.dimensions.items() if k != "n_subjects"))
        if key in seen:
            problems.append(Problem(code="SERIES_NOT_TOLD_APART", message=(
                f"arms {seen[key]} and {s.treatment} of {study.study_id} have the same split dimensions: say what "
                "differs between them (product, condition, dosing …) before they are sent as separate curves")))
        else:
            seen[key] = s.treatment
    return out, problems


def series_records(series: ObservedSeries, *, source: SourceRef, dose: float | None = None, dose_unit: str | None = None,
                   matrix: str = "plasma") -> list[ConcentrationObservation]:
    """A curve as the intake records pksim.py writes into a PK-Sim observed-data set: the dimensions pksim.py writes
    from a record's own fields go there, every other dimension rides along as a custom extended property. A dimension
    pksim.py would write otherwise (another species, a dose that is not `dose`, an organ the matrix does not give) is
    refused, never dropped. A time with no sample is left out; one with every sample below the LLOQ is a censored value."""
    dims = series.dimensions
    if dims.get("species", "Human") != "Human":
        raise ValueError(f"{series.id}: pksim.py writes observed data of humans only, not {dims['species']!r}")
    if "organ" in dims or "compartment" in dims:
        raise ValueError(f"{series.id}: the organ and compartment follow the matrix ({matrix!r}), not a dimension")
    if "dose" in dims and dims["dose"] != (f"{dose:g} {dose_unit or ''}".strip() if dose is not None else "."):
        raise ValueError(f"{series.id}: the dose dimension {dims['dose']!r} is not the dose given ({dose} {dose_unit})")
    fields = {_RECORD_FIELDS[k]: v for k, v in dims.items() if k in _RECORD_FIELDS}
    extra = {k: v for k, v in dims.items() if k not in _PKSIM_WRITES}
    analyte = fields.pop("analyte", series.analyte) or "."
    study_id = fields.pop("study_id", series.study_id)
    label = f"{series.treatment} {WORDS[series.statistic]}"
    return [ConcentrationObservation(
        study_id=study_id, analyte=analyte, matrix=matrix, series=label, statistic=series.statistic,
        time=p.time_h, time_unit="h", value=p.value, unit=series.unit, below_lloq=p.value is None, lloq=series.lloq,
        sd=p.sd if series.spread == "sd" else None, n=series.n, dose=dose, dose_unit=dose_unit, dimensions=extra,
        source=source, **fields) for p in series.points if p.value is not None or p.n_blq > 0]
