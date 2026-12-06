"""Dissolution in the project (plan §10.3, T-48): canonical profiles from the client files, their checks and Weibull
fits, f2 between test and reference, and the release model a person proposes from a profile.

Profiles are DISSOLUTION artifacts (``diss-<key hash>``), rebuilt from every client file whenever one arrives or a
mapping is confirmed; an unchanged profile keeps its version. The comparisons (``DISSOLUTION/comparisons``) pair each
TEST profile with the RLD / REFERENCE profile measured under the same conditions. Which profile represents in vivo
release (biorelevant vs QC medium, one batch or pooled) is a planning decision (D-12): nothing becomes a CPF value
until a person proposes a profile's fit as a formulation's release model and the evidence is accepted.

T13 (docs/plans/2026-12-05-slot-first-data-room.md, decision 6): PK-Sim uses one Formulation per simulation, so every
distinct condition is its own profile (`condition_profiles`): beyond the canonical key (`ProfileKey`: product, role,
strength, batch, apparatus, rpm, medium, pH, volume) a surfactant and its %, the batch kind and the stability time point
split profiles too, and a multi-stage pH shift (rows naming `ph_shift`, each with its `stage`) stays one profile with its
stages (its medium: the stages' media in order). Each profile carries its split dimensions by
`pbpk_domain.slots.metadata`'s ids and names the Formulation building block it feeds (`formulation`, from its id). A
profile none of the new dimensions apply to keeps the id it had, and so does one a dimension now splits while it is the
only one stored under that id (`_ids`). f2 pairs a test and a reference under the same test conditions, surfactant and pH
shift included (`compared_on`).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from modeler_project.artifacts import ArtifactKind
from modeler_project.evidence import EvidenceItem, Extraction, SourceRef, SourceType, new_id
from modeler_project.workspace import Workspace
from pbpk_domain.dissolution import (
    _MINUTES,
    ENGINE_CHECK,
    ENGINE_CONFIRMED,
    EQUATION,
    FUNCTION_VERSION,
    Profile,
    ProfileKey,
    check_profile,
    f2,
    fit_weibull,
    profiles_from_records,
    profiles_from_rows,
)
from pbpk_domain.slots.metadata import dimensions

COMPARISONS = "comparisons"
REFERENCE_ROLES = ("RLD", "REFERENCE")


class DissolutionRegisterError(ValueError):
    pass


# the split dimensions the canonical key does not hold, read from a row's values (or a record) as given
EXTRA_DIMENSIONS = ("surfactant", "surfactant_percent", "batch_kind", "stability_time_point")
SHIFT = "ph_shift"
# a pH shift's stage: not a dimension (the profile holds its stages), read from each row of the shift
STAGE = "stage"
# the conditions a dissolution run is split by beyond `ProfileKey`'s: the intake landing keys runs by them, its rows carry
# them and the intake checks count them as keyed (T22)
SPLIT_CONDITIONS = (*EXTRA_DIMENSIONS, SHIFT, STAGE)
# the extra dimensions that are test conditions (a test and a reference profile are compared under the same ones)
CONDITION_EXTRAS = ("surfactant", "surfactant_percent", SHIFT)
# the identity of a pH-shift profile: the canonical key less what changes from stage to stage (medium and pH)
_SHIFT_FIELDS = ("product", "role", "strength_mg", "batch", "apparatus", "rpm", "volume_ml")


def _text(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value).split()) if value is not None else ""


def split_of(conditions: Any) -> tuple[tuple[str, str], ...]:
    """A run's split dimensions beyond `ProfileKey`, as `_prepared` groups rows by them (`_text`): the extra dimensions,
    and a pH shift with its stage. A stage with no pH shift splits nothing here (T22: the landing and the intake checks
    key runs by exactly this)."""
    given = {k: _text(conditions.get(k)) for k in SPLIT_CONDITIONS}
    if not given[SHIFT]:
        given[STAGE] = ""
    return tuple((k, v) for k, v in given.items() if v)


def _medium(medium: Any, ph: Any) -> str:
    """A medium as the dissolution dimension records it: its name with its pH (unless the name says it already)."""
    text = _text(medium)
    if ph is None or ph == "" or re.search(r"\bph\b", text, re.IGNORECASE):
        return text
    try:
        return " ".join(b for b in (text, f"pH {float(ph):g}") if b)
    except (TypeError, ValueError):
        return text


@dataclass(frozen=True)
class Stage:
    """One stage of a multi-stage pH shift: its number as given, its medium (with pH), and when it starts (min)."""

    stage: str
    medium: str
    from_min: float


@dataclass(frozen=True)
class ConditionProfile:
    """A profile measured under one distinct condition (T13): the canonical profile, the split dimensions its key does
    not hold (`extra`, as given, sorted by id; a pH shift's `ph_shift` among them) and, for a pH shift, its stages."""

    profile: Profile
    extra: tuple[tuple[str, str], ...] = ()
    stages: tuple[Stage, ...] = ()

    @property
    def key(self) -> ProfileKey:
        return self.profile.key

    @property
    def id(self) -> str:
        return profile_id(self)

    @property
    def formulation(self) -> str:
        """The Formulation building block the profile feeds: one per profile, named by its id (no dots, as
        `form.<name>.*` needs)."""
        return formulation_id(self.id)

    def label(self) -> str:
        return " · ".join([self.key.label(), *(v for d, v in self.extra if d != SHIFT)])

    def dimensions(self) -> dict[str, str]:
        """The profile's split dimensions, by `pbpk_domain.slots.metadata`'s dissolution ids; an unset one is absent."""
        k = self.key
        given = {"product": _text(k.product), "medium": _text(k.medium) if self.stages else _medium(k.medium, k.ph),
                 "apparatus": _text(k.apparatus), "agitation": f"{_text(k.rpm)} rpm" if k.rpm is not None else "",
                 "volume": f"{_text(k.volume_ml)} mL" if k.volume_ml is not None else "",
                 "strength": f"{_text(k.strength_mg)} mg" if k.strength_mg is not None else "", "batch": _text(k.batch),
                 **dict(self.extra)}
        known = {d.id for d in dimensions("dissolution").dimensions}
        return {d: v for d, v in given.items() if v and d in known}


def profile_id(key: ProfileKey | ConditionProfile) -> str:
    """A profile's id: a hash of its canonical key and, only when it has them, its extra dimensions (a profile with none
    keeps the id it had before T13)."""
    extra = key.extra if isinstance(key, ConditionProfile) else ()
    payload = asdict(key.key if isinstance(key, ConditionProfile) else key) | dict(extra)
    return "diss-" + hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:10]


def formulation_id(pid: str) -> str:
    return "form-" + pid.removeprefix("diss-")


def _prepared(items: list[dict[str, Any]], values: Any) -> list[tuple[tuple, list[dict[str, Any]], tuple[Stage, ...]]]:
    """Rows (or records) grouped by their extra dimensions (sorted by id), each group with its stages. A pH shift (same
    shift name, product, batch and method) is a group of its own, its rows rewritten to one medium (its stages' in
    order), so the canonical reader keeps it one profile."""
    groups: dict[tuple, list[dict[str, Any]]] = {}
    shifts: dict[tuple, tuple[tuple, dict[str, Stage], list[dict[str, Any]]]] = {}
    for item in items:
        v = values(item)
        extra = tuple((d, _text(v.get(d))) for d in EXTRA_DIMENSIONS if _text(v.get(d)))
        if not _text(v.get(SHIFT)):
            groups.setdefault(tuple(sorted(extra)), []).append(item)
            continue
        extra = tuple(sorted((*extra, (SHIFT, _text(v.get(SHIFT))))))
        same = (extra, *(_text(v.get(f)).upper() for f in _SHIFT_FIELDS))
        _extra, by_stage, members = shifts.setdefault(same, (extra, {}, []))
        members.append(item)
        unit = v.get("time_unit", "min")
        if v.get("time") is None or unit not in _MINUTES:
            continue                       # the canonical reader leaves the row out and says so
        medium = _medium(v.get("medium"), v.get("ph"))
        stage = _text(v.get(STAGE)) or medium
        start = float(v["time"]) * _MINUTES[unit]
        held = by_stage.get(stage)
        by_stage[stage] = Stage(stage, medium, start if held is None else min(held.from_min, start))
    out = [(extra, group, ()) for extra, group in groups.items()]
    for extra, by_stage, members in shifts.values():
        ordered = tuple(sorted(by_stage.values(), key=lambda s: (s.from_min, s.stage)))
        label = " → ".join(s.medium for s in ordered)
        out.append((extra, [{**m, "values": {**m["values"], "medium": label, "ph": None}} if "values" in m
                            else {**m, "medium": label, "ph": None} for m in members], ordered))
    return out


def condition_profiles(rows: Sequence[dict[str, Any]] = (), records: Sequence[dict[str, Any]] = ()
                       ) -> tuple[list[ConditionProfile], list[str]]:
    """One profile per distinct condition (the module docstring), from template rows and mapping-recipe records, with the
    problems met reading them."""
    out: list[ConditionProfile] = []
    problems: list[str] = []
    for items, values, build in ((rows, lambda r: r["values"], profiles_from_rows),
                                 (records, lambda r: r, profiles_from_records)):
        for extra, group, stages in _prepared(list(items), values):
            built, said = build(group)
            problems += said
            out += [ConditionProfile(p, extra, stages) for p in built]
    return out, problems


def compared_on(found: ConditionProfile) -> tuple[Any, ...]:
    """What a test and a reference profile share to be compared (f2): the test conditions, the extra ones (surfactant,
    pH shift) case and spacing aside; never the product's own (batch kind, stability time point)."""
    return (found.key.condition(), tuple((d, v.lower()) for d, v in found.extra if d in CONDITION_EXTRAS))


def _content(found: ConditionProfile, sources: list[str], pid: str) -> dict[str, Any]:
    profile = found.profile
    flags, release = check_profile(profile)
    fit = fit_weibull(profile) if release == "Weibull" else None
    return {
        "key": asdict(profile.key), "label": found.label(), "dimensions": found.dimensions(),
        "formulation": formulation_id(pid), "stages": [asdict(s) for s in found.stages], "times_min": list(profile.times_min),
        "vessels": [list(v) for v in profile.vessels], "mean": [round(m, 4) for m in profile.mean],
        "sd": [None if s is None else round(s, 4) for s in profile.sd],
        "cv": [None if c is None else round(c, 2) for c in profile.cv], "n": profile.n, "cells": list(profile.cells),
        "flags": flags, "release_model": release, "fit": fit.to_content() if fit else None, "files": sources,
    }


def _name(name: str, aliases: dict[str, str]) -> str:
    """A product or batch name as the register matches it: the name a person linked it to, then case, spaces and
    punctuation aside (plan 2026-11-03 §3.4: one product or batch, however the files write it)."""
    return re.sub(r"[^A-Z0-9]", "", str(aliases.get(name, name)).upper())


def batch_alias_key(product_key: str, batch: str) -> str:
    """Where a person's "same batch" answer is kept: a batch name is linked within its product (I4c)."""
    return f"{product_key}|{batch}"


def identity(key: ProfileKey, aliases: dict[str, dict[str, str]] | None = None,
             extra: tuple[tuple[str, str], ...] = ()) -> tuple[Any, ...]:
    """What makes two profiles one: the same product and batch (by `_name`; a batch linked within its product), role,
    strength and test conditions, and the same extra dimensions (T13: surfactant, batch kind, stability, pH shift)."""
    aliases = aliases or {}
    product = _name(key.product, aliases.get("product", {}))
    batches = {k.split("|", 1)[1]: v for k, v in aliases.get("batch", {}).items() if k.split("|", 1)[0] == product}
    def text(v: Any) -> str:
        return " ".join(str(v or "").lower().split())

    return (product, key.role.upper(), key.strength_mg, _name(key.batch, batches), text(key.apparatus), key.rpm,
            text(key.medium), key.ph, key.volume_ml, tuple((d, text(v)) for d, v in extra))


def _aliases(ws: Workspace) -> dict[str, dict[str, str]]:
    from modeler_project.client_data import review_record

    record = review_record(ws)
    return {"product": record.get("product_aliases", {}), "batch": record.get("batch_aliases", {})}


def _given(ws: Workspace) -> list[tuple[ConditionProfile, Any]]:
    """Every profile each client file gives (one per distinct condition), oldest file first, with the file's record."""
    from modeler_project.client_data import submissions

    versions = [ws.latest(ArtifactKind.CLIENT_SUBMISSION, sub["id"]) for sub in submissions(ws)
                if sub.get("dissolution") or sub.get("dissolution_records")]
    first_seen = {v.id: ws.versions(ArtifactKind.CLIENT_SUBMISSION, v.id)[0].created_at for v in versions}
    out = []
    for version in sorted(versions, key=lambda v: first_seen[v.id]):
        found, _problems = condition_profiles(version.content.get("dissolution", []),
                                              version.content.get("dissolution_records", []))
        out += [(profile, version) for profile in found]
    return out


def by_file(ws: Workspace) -> dict[ConditionProfile, list[tuple[Profile, str, str]]]:
    """Each profile (same product, batch and conditions, however the files write the names) with the client files that
    give it, oldest file first: the profile as that file gives it, the file's submission id and its name. Keyed by the
    first file's profile, whose id the register keeps (`profile_id`)."""
    aliases = _aliases(ws)
    first: dict[tuple[Any, ...], ConditionProfile] = {}
    out: dict[ConditionProfile, list[tuple[Profile, str, str]]] = {}
    for found, version in _given(ws):
        key = first.setdefault(identity(found.key, aliases, found.extra), found)
        out.setdefault(key, []).append((found.profile, version.id, version.content["file"]))
    return out


def _ids(ws: Workspace, first: dict[tuple[Any, ...], ConditionProfile]) -> dict[tuple[Any, ...], str]:
    """Each profile's id: the first file's (`profile_id`), except that a profile an extra dimension now splits keeps the
    id it had before T13 (its canonical key's), while that profile is stored there with the same extra dimensions or
    none, and no profile without extras has that id: a release proposed from it keeps naming it."""
    ids = {same: profile_id(found) for same, found in first.items()}
    taken = set(ids.values())
    for same, found in first.items():
        legacy = profile_id(found.key)
        if ids[same] == legacy or legacy in taken or ws.latest(ArtifactKind.DISSOLUTION, ids[same]) is not None:
            continue
        old = ws.latest(ArtifactKind.DISSOLUTION, legacy)
        stored = (old.content.get("dimensions") or {}) if old is not None else {}
        if old is not None and not old.content.get("retired") and \
                {d: v for d, v in stored.items() if d in (*EXTRA_DIMENSIONS, SHIFT)} in ({}, dict(found.extra)):
            ids[same] = legacy
            taken.add(legacy)
    return ids


def rebuild(ws: Workspace, *, by: str) -> list[dict[str, Any]]:
    """Profiles and comparisons from every client file (idempotent: unchanged content keeps its version). When a profile
    (same product, batch and conditions) arrives in a later file too, the later file's data replace the earlier, unless
    a person selected the file to keep on Inputs (plan 2026-11-03 §3.4, I3: a contradiction is settled by a person and
    the choice is kept in the review record's `profile_sources`)."""
    from modeler_project.client_data import review_record, submissions

    latest: dict[tuple[Any, ...], tuple[ConditionProfile, Any]] = {}
    first: dict[tuple[Any, ...], ConditionProfile] = {}  # the id stays the first file's, however later files write it
    problems: list[str] = []
    keep = review_record(ws).get("profile_sources", {})
    aliases = _aliases(ws)
    for sub in submissions(ws):
        if sub.get("dissolution") or sub.get("dissolution_records"):
            version = ws.latest(ArtifactKind.CLIENT_SUBMISSION, sub["id"])
            _found, said = condition_profiles(version.content.get("dissolution", []),
                                              version.content.get("dissolution_records", []))
            problems += [f"{version.content['file']}: {p}" for p in said]
    for profile, version in _given(ws):
        same = identity(profile.key, aliases, profile.extra)
        key = first.setdefault(same, profile)
        if same in latest:
            kept = keep.get(profile_id(key))
            if kept == latest[same][1].id:
                problems.append(f"{key.label()}: {latest[same][1].content['file']} kept over "
                                f"{version.content['file']} (selected on Inputs)")
                continue
            problems.append(f"{key.label()}: {version.content['file']} replaces {latest[same][1].content['file']}")
        latest[same] = (profile, version)
    if not latest:
        return []
    ids = _ids(ws, first)
    out = []
    for same, (profile, version) in latest.items():
        saved = ws.commit(ArtifactKind.DISSOLUTION, ids[same], _content(profile, [version.content["file"]], ids[same]),
                          derived_from=[version.ref], actor=by, reason=f"profile {profile.label()}")
        out.append(saved.content | {"id": saved.id})
    built_ids = set(ids.values())
    for stale in ws.list(ArtifactKind.DISSOLUTION):   # a profile no file gives under its id any more is retired, not erased
        if stale.id not in built_ids and stale.id != COMPARISONS and not stale.content.get("retired"):
            ws.commit(ArtifactKind.DISSOLUTION, stale.id, {**stale.content, "retired": "no client file gives this profile "
                      "under this id any more: the same product and batch written another way (merged into it), or split "
                      "by a condition the files give"}, actor=by, reason=f"profile {stale.id} retired")
    built = [(p, ids[same]) for same, (p, _v) in latest.items()]
    pairs = []
    for test, test_id in ((p, i) for p, i in built if p.key.role == "TEST"):
        for reference, reference_id in ((p, i) for p, i in built if p.key.role in REFERENCE_ROLES):
            if compared_on(test) == compared_on(reference):
                condition = f"{test.key.medium}" + (f" pH {test.key.ph:g}" if test.key.ph is not None else "")
                pairs.append({"test": test_id, "reference": reference_id,
                              "condition": " · ".join([condition, *(v for d, v in test.extra if d != SHIFT)]),
                              **f2(test.profile, reference.profile).to_content()})
    used = sorted({v.ref for _p, v in latest.values()}, key=lambda r: r.id)
    ws.commit(ArtifactKind.DISSOLUTION, COMPARISONS, {"comparisons": pairs, "problems": problems}, derived_from=used,
              actor=by, reason="test vs reference")
    return out


def profiles(ws: Workspace) -> list[dict[str, Any]]:
    return [v.content | {"id": v.id, "version": v.version} for v in ws.list(ArtifactKind.DISSOLUTION)
            if v.id != COMPARISONS and not v.content.get("retired")]


def comparisons(ws: Workspace) -> dict[str, Any]:
    version = ws.latest(ArtifactKind.DISSOLUTION, COMPARISONS)
    return version.content if version else {"comparisons": [], "problems": []}


def propose_release_model(ws: Workspace, pid: str, *, formulation: str, by: str) -> list[EvidenceItem]:
    """A person proposes a profile as a formulation's release model: its fitted Weibull values (or "Dissolved" for a
    rapidly dissolving product) become evidence (extraction COMPUTED, grade C), with the profile, the function version
    and the fit's quality as conditions. A plateau below complete release is refused: it needs a table formulation."""
    from modeler_project.evidence_register import propose

    version = ws.latest(ArtifactKind.DISSOLUTION, pid)
    if version is None or pid == COMPARISONS or version.content.get("retired"):
        raise DissolutionRegisterError(f"no dissolution profile {pid}")
    name = formulation.strip()
    if not name or "." in name:
        raise DissolutionRegisterError("name the formulation (no dots: it becomes part of form.<name>.weibull.*)")
    content = version.content
    source = SourceRef(locator=f"{pid} v{version.version}: {content['label']}", title=", ".join(content["files"]))
    common = {"source_type": SourceType.CLIENT_FILE, "source": source, "extraction": Extraction.COMPUTED, "provider": "CLIENT",
              "purpose": "model_building"}
    if content["release_model"] == "Table":
        raise DissolutionRegisterError("the profile plateaus below complete release: a Weibull curve cannot represent it, "
                                       "and table formulations are not placed by the builder yet")
    if content["release_model"] == "Dissolved":
        quote = f"{content['label']}: ≥ 85 % dissolved within 15 min (rapidly dissolving, MS-01 §4 S2)"
        items = [EvidenceItem(id=new_id(), target=f"form.{name}.type", value="Dissolved", quote=quote, **common)]
    else:
        fit = content["fit"] or {}
        if not fit.get("converged") or fit.get("t50_min") is None:
            raise DissolutionRegisterError(f"the Weibull fit did not converge ({fit.get('note') or 'no fit'})")
        quote = (f"{FUNCTION_VERSION} fit of {content['label']} (n = {fit['n_points']} points, RMSE {fit['rmse_percent']} %): "
                 f"t50 = {fit['t50_min']} min, shape = {fit['shape']}, lag = {fit['lag_min']} min")
        conditions = {"profile": f"{pid} v{version.version}", "function": FUNCTION_VERSION, "equation": EQUATION,
                      "fit": f"SE t50 {fit['se_t50']}, SE shape {fit['se_shape']}"}
        if ENGINE_CONFIRMED:
            conditions["engine check"] = ENGINE_CHECK
        flags = () if ENGINE_CONFIRMED else ("unconfirmed: the Weibull equation is not yet compared with PK-Sim's own release curve",)
        items = [EvidenceItem(id=new_id(), target=f"form.{name}.type", value="Weibull", quote=quote, conditions=conditions, **common)]
        for key, value, unit in (("t50", fit["t50_min"], "min"), ("shape", fit["shape"], None), ("lag", fit["lag_min"], "min")):
            items.append(EvidenceItem(id=new_id(), target=f"form.{name}.weibull.{key}", value=value, unit=unit, quote=quote,
                                      conditions=conditions, flags=flags, **common))
    return [propose(ws, item, actor=by, value_in_quote=True) for item in items]
