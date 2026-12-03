"""P6 (J-02): a person's Data room decision counts as theirs in the brief (the note 2026-11-30 §2.5, §3.5, §4).

The room decisions P6 projects are the applications (`applications`) and each study's fed or fasted (`food:<sid>`). A
person's choice there is their word, so the brief field it answers carries it: the decision id on the record, the
decider as its maker, the decision's evidence as its citations (none for the applications, which has none). What one
choice means for each brief field follows §4's tables: written (`write`), already in the brief (`in_brief`), or
differing from Start (`two_values`), which only a person settles. A food decision's fields are the scenarios of its
study's arms that take it, found by the drafter's own match (`brief_from_room.match`), so the two agree.

This half is pure and takes no lock: `picks` reads the choices in force, `place` places one on the brief, `pending` lists
what is not in the brief yet, `write` applies the writes, and `need_items` gives the room's two Needs you items ("Not in
the brief yet", and "Start and the room differ"). The decide's projection under the brief lock and the clicks follow
(`project_decision`, `settle`).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Container, Iterable, Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from modeler_project.brief import Citation, FieldRecord, FieldStatus, ProjectBrief, parse_path
from modeler_project.brief_from_room import (
    CODE,
    NOTE,
    _fits,
    _other_id,
    _other_room_draft,
    _same,
    _scenario,
    _scenario_studies,
    _study,
    _values,
    decided_food,
    match,
    wanted_scenarios,
)
from modeler_project.brief_ops import agent_set, edit_field
from modeler_project.dataroom import room_view  # noqa: F401  (the decide's projection reads the room; tests patch it here)
from modeler_project.dataroom.checklist import DECISION, recorded_codes
from modeler_project.dataroom.layout import _decision_section
from modeler_project.dataroom.model import DataRoomView, NeedItem, NeedValue, RoomDecision
from modeler_project.plan import application_label
from modeler_project.room_basis import ArmLine, StatedLine, arms_of, brief_codes, chip_citation
from modeler_project.steps import _named

APPLICATIONS = "qoi.applications"
# a value a document or a database states: confirmed by the same choice, flagged by another (§4)
DOCUMENT = (FieldStatus.EXTRACTED, FieldStatus.RETRIEVED, FieldStatus.COMPUTED)
# the routes the send gives food to, an unstated one counting as oral (`pm/dataroom/publish.py:715-718, 733-735`)
ORAL = (None, "", "oral")


class _B(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RoomPick(_B):
    """A person's choice in force: for a decision P6 projects, the latest row, while the decision still offers it; or
    the `fed-arm:<study>` choice a `fed_arm` placement shows and records."""

    decision: str                    # "applications", "food:<study>" or "fed-arm:<study>"
    title: str                       # the decision's title
    chosen: str                      # the option id
    label: str                       # the option's label
    value: Any                       # the brief value: the codes' labels, or "fasted" / "fed"
    codes: tuple[str, ...] = ()      # the applications: the brief codes
    study: str = ""                  # food and fed-arm: the study id
    citations: tuple[Citation, ...] = ()   # the decision's evidence as citations; () for the applications and fed-arm,
                                           # which have none (`pm/dataroom/checklist.py:182-185`,
                                           # `pm/dataroom/assemble.py:768-781`)
    by: str                          # the row's subject
    at: str
    reason: str = ""


class Placement(_B):
    """What one pick means for one brief field."""

    pick: RoomPick
    path: str                        # the field; an added scenario's index is the group's length when written
    state: Literal["write", "in_brief", "two_values"]
    status: FieldStatus | None = None            # write: EDITED or CONFIRMED
    citations: tuple[Citation, ...] | None = None  # write: what edit_field gets (None keeps)
    add: bool = False                # write: a scenario added for the study (studies, then food)
    set_studies: bool = False        # a scenario with no studies that is the study's (§3.5): code sets them first,
                                     # when its food is written with the decision id
    stamp: bool = True               # write: False when it confirms a document's value (§4): no decision id, no studies
    fed_arm: RoomPick | None = None  # two_values on a named fed arm's scenario (§3.5): the `fed-arm:<sid>` pick, value
                                     # "fed"; it is the room's side, and [Use the room's] writes it with () and no
                                     # decision id, its note and the version's reason naming this pick, not `pick`


def projected(decision_id: str) -> bool:
    """Whether P6 projects the decision into the brief: the applications, and a study's fed or fasted."""
    return decision_id == DECISION or decision_id.startswith("food:")


def start_codes(record: FieldRecord) -> frozenset[str] | None:
    """The application codes a `qoi.applications` record holds: a NOT_APPLICABLE reads as APP-01 (the core items only,
    as the room's "None of these"), a value as the first word of each label; anything else None."""
    if record.status is FieldStatus.NOT_APPLICABLE:
        return frozenset({"APP-01"})
    if record.value in (None, "", []):
        return None
    labels = record.value if isinstance(record.value, list | tuple) else [record.value]
    return frozenset(str(label).split(" ", 1)[0] for label in labels)


def _evidence(d: RoomDecision) -> tuple[Citation, ...]:
    return tuple(c for chip in d.evidence if (c := chip_citation(chip)) is not None)


def picks(view: DataRoomView, rows: Mapping[str, Mapping[str, str]] | None = None, *,
          only: Container[str] | None = None) -> tuple[RoomPick, ...]:
    """The person's choice in force on each decision P6 projects (`only`: these decision ids). Read paths pass no `rows`
    and take the view's merged choice; inside the brief lock `rows` are the store's latest rows, read after the view was
    assembled, and a row counts while its decision offers it (or, for the applications, while it records Start's codes).
    A decision with no choice gives no pick: its suggestion is the drafter's."""
    out: list[RoomPick] = []
    for d in view.decisions:
        if not projected(d.id) or (only is not None and d.id not in only):
            continue
        made: Mapping[str, str] | None = rows.get(d.id) if rows is not None else (
            {"chosen": d.chosen, "by": d.by, "at": d.at, "reason": d.reason} if d.chosen else None)
        chosen = str((made or {}).get("chosen") or "")
        offered = {o.id: o.label for o in d.options}
        kept = recorded_codes(chosen) if d.id == DECISION else ()
        if made is None or not chosen or (chosen not in offered and not kept):
            continue
        row = {"decision": d.id, "title": d.title, "chosen": chosen, "by": str(made.get("by", "")),
               "at": str(made.get("at", "")), "reason": str(made.get("reason", ""))}
        if d.id == DECISION:
            codes = kept or brief_codes(tuple(chosen.split("+")))
            label = offered.get(chosen) or "As on Start: " + ", ".join(application_label(c) for c in codes)
            out.append(RoomPick(**row, label=label, value=[application_label(c) for c in codes], codes=codes))
        else:
            out.append(RoomPick(**row, label=offered[chosen], value=chosen, study=d.id.removeprefix("food:"),
                                citations=_evidence(d)))
    return tuple(out)


# --- place: §4's rows on the fields a pick answers --------------------------------------------------------------------


def _by_row(pick: RoomPick, path: str, record: FieldRecord, same: bool, *, oral: bool = True,
            set_studies: bool = False) -> Placement | None:
    """One field's row of §4's tables: its own earlier projection, a draft, empty, a document's value, or a person's.
    On a target whose route is set and not oral only a draft and its own projection are placed; nothing else is."""
    def put(state: Literal["write", "in_brief", "two_values"], status: FieldStatus | None = None,
            citations: tuple[Citation, ...] | None = None, stamp: bool = True) -> Placement:
        return Placement(pick=pick, path=path, state=state, status=status, citations=citations, stamp=stamp,
                         set_studies=set_studies)

    if record.decision == pick.decision:                     # its own earlier projection
        return put("in_brief") if same else put("write", FieldStatus.EDITED, pick.citations)
    if record.status is FieldStatus.DRAFTED:                 # the room's, Start's or A1's draft
        return put("write", FieldStatus.CONFIRMED if same else FieldStatus.EDITED, pick.citations)
    if not oral:
        return None
    if record.status is FieldStatus.MISSING:                 # empty; a person's MISSING counts as empty
        return put("write", FieldStatus.EDITED, pick.citations)
    if record.status in DOCUMENT:                            # the same: confirmed with its quote, no id, no studies
        return put("write", FieldStatus.CONFIRMED, None, stamp=False) if same else put("two_values")
    return put("in_brief") if same else put("two_values")   # a person's value, or their "not applicable"


def _fed_arm(view: DataRoomView, sid: str) -> RoomDecision | None:
    """The study's `fed-arm:<sid>` decision while it names an arm."""
    d = next((d for d in view.decisions if d.id == f"fed-arm:{sid}"), None)
    return d if d is not None and d.chosen and d.chosen != "none" else None


def _fed_arm_pick(d: RoomDecision, sid: str) -> RoomPick:
    """The named arm's choice as the room's side of its scenario: value fed, no citations."""
    label = next((o.label for o in d.options if o.id == d.chosen), str(d.chosen))
    return RoomPick(decision=d.id, title=d.title, chosen=str(d.chosen), label=label, value="fed", study=sid, by=d.by,
                    at=d.at, reason=d.reason)


def _taking(arm: ArmLine, value: str) -> ArmLine:
    """The arm with the pick's value as its food; its citations stay (they are its study row's, the decision's evidence)."""
    food = arm.food.model_copy(update={"text": value, "value": value}) if arm.food else StatedLine(text=value, value=value)
    return arm.model_copy(update={"food": food})


def _place_food(brief: ProjectBrief, pick: RoomPick, view: DataRoomView) -> tuple[Placement, ...]:
    """The targets of §3.5: the scenarios the match gives the arms that take the pick; the study's other scenarios that
    such an arm fits, or that no arm of the study fits; a scenario with no studies pass 4 gives such an arm; revision
    8.5's duplicate; and an added scenario for such an arm left with none. A named fed arm's scenario, and one only that
    arm fits, is never a target: it is flagged only while it still holds this decision's fasted."""
    sid, value = pick.study, pick.value
    named = None if value == "fed" else _fed_arm(view, sid)       # under fed every arm takes the pick
    arm_id = named.chosen if named else None
    arms = [_taking(a, value) if a.study == sid and a.treatment != arm_id else a for a in arms_of(view)]
    decided = decided_food(arms, view.decisions)
    wanted = wanted_scenarios(arms, decided=decided)
    taken = match(brief, wanted, decided=decided)
    n = len(brief.groups.get("scenarios", ()))
    studies = [_scenario_studies(brief, i, decided) for i in range(n)]
    named_values = next((_values(_scenario(a)) for a in arms if a.study == sid and a.treatment == arm_id), None)
    mine = [k for k, item in enumerate(wanted) if _study(item) == sid]
    named_items = [k for k in mine if named_values is not None and _same(_values(wanted[k]), named_values)]
    takers = [k for k in mine if k not in named_items]
    stated = [k for k, item in enumerate(wanted) if _study(item) not in decided]
    given = {i: k for k, i in enumerate(taken) if i is not None}

    def fits(k: int, i: int) -> bool:
        return _fits(brief, wanted[k], i, decided)

    def fourth(k: int, i: int) -> bool:                       # pass 4's rule (§3.3)
        return (fits(k, i) and not any(fits(s, i) for s in stated)
                and not _other_room_draft(brief, wanted[k], i, decided) and not _other_id(brief, wanted[k], i))

    def duplicate(i: int) -> bool:                             # the room's own draft, citing nothing or this evidence
        record = brief.get(f"scenarios[{i}].food_state")
        return record.status is FieldStatus.DRAFTED and record.by == CODE and record.citations in ((), pick.citations)

    targets: dict[int, bool] = {}                              # scenario -> set_studies
    flagged: list[int] = []                                    # a named fed arm's scenarios
    for i in range(n):
        carries = brief.get(f"scenarios[{i}].food_state").decision
        if carries is not None and carries != pick.decision:   # another decision's: never a target
            continue
        k = given.get(i)
        if k is not None:
            if k in takers:
                targets[i] = not studies[i]                    # pass 4 gave it: no studies yet
            elif k in named_items:
                flagged.append(i)
        elif studies[i] == {sid}:                              # a leftover of the study
            taker_fits, fed_fits = any(fits(t, i) for t in takers), any(fits(f, i) for f in named_items)
            if taker_fits or (takers and not fed_fits):
                targets[i] = False
            elif fed_fits:
                flagged.append(i)
        elif not studies[i] and duplicate(i) and any(fourth(t, i) for t in takers):
            targets[i] = True

    placed: list[tuple[int, Placement]] = []
    for i, set_studies in targets.items():
        path = f"scenarios[{i}].food_state"
        record = brief.get(path)
        same = record.value not in (None, "", []) and _same(record.value, value)
        oral = brief.get(f"scenarios[{i}].route").value in ORAL
        if (p := _by_row(pick, path, record, same, oral=oral, set_studies=set_studies)) is not None:
            placed.append((i, p))
    for i in flagged:
        path = f"scenarios[{i}].food_state"
        record = brief.get(path)
        if (named is not None and brief.get(f"scenarios[{i}].route").value in ORAL
                and record.decision == pick.decision and _same(record.value, "fasted")):
            placed.append((i, Placement(pick=pick, path=path, state="two_values", fed_arm=_fed_arm_pick(named, sid))))
    out = [p for _i, p in sorted(placed, key=lambda x: x[0])]
    adds = [k for k in takers if taken[k] is None and wanted[k].get("route", (None, ()))[0] in ORAL]
    out += [Placement(pick=pick, path=f"scenarios[{n + j}].food_state", state="write", status=FieldStatus.EDITED,
                      citations=pick.citations, add=True) for j, _k in enumerate(adds)]
    return tuple(out)


def place(brief: ProjectBrief, pick: RoomPick, view: DataRoomView) -> tuple[Placement, ...]:
    """What the pick means for each brief field it answers, by §4's rows: one placement on `qoi.applications` for the
    applications; for a food decision, one per target scenario of §3.5, and one per scenario added. A food pick that is
    not fed needs `view` assembled under it (which arm `fed-arm:<sid>` names depends on it)."""
    if pick.decision == DECISION:
        record = brief.get(APPLICATIONS)
        p = _by_row(pick, APPLICATIONS, record, start_codes(record) == frozenset(pick.codes))
        return (p,) if p is not None else ()
    return _place_food(brief, pick, view)


def pending(brief: ProjectBrief, view: DataRoomView) -> tuple[Placement, ...]:
    """Every placement of the choices in force that is not in the brief yet: a write ([Apply]) or two values."""
    return tuple(p for pick in picks(view) for p in place(brief, pick, view) if p.state != "in_brief")


def _note(src: RoomPick, by: str) -> str:
    """The record's note: the decision, its choice and reason, and who chose it when someone else applies it."""
    note = f"the Data room's decision “{src.title}”: {src.label}" + (f"; {src.reason}" if src.reason else "")
    return note + (f"; chosen by {src.by} at {src.at}, applied by {by}" if by != src.by else "")


def write(brief: ProjectBrief, placements: Iterable[Placement], *, by: str | None = None) -> tuple[ProjectBrief, list[str]]:
    """The brief with each `write` placement applied in order (pure), as `by` or else the pick's decider; the paths
    written. An add takes the group's length at that moment, its `studies` first; so does a `set_studies` placement
    written with the decision id. A placement for a named fed arm writes that pick's value and names it."""
    paths: list[str] = []
    for p in placements:
        if p.state != "write" or p.status is None:
            continue
        src = p.fed_arm or p.pick
        who = by or src.by
        _group, index, sub = parse_path(p.path)
        if p.add:
            index = len(brief.groups.get("scenarios", ()))
        path = f"scenarios[{index}].{sub}" if p.add else p.path
        if p.add or (p.set_studies and p.stamp and p.fed_arm is None):
            brief = agent_set(brief, f"scenarios[{index}].studies", value=[p.pick.study], unit=None, citations=(),
                              status=FieldStatus.DRAFTED, confidence=None, by=CODE,
                              note=NOTE.format(where="its studies", why="the room studies whose arms it stands for"))
        brief = edit_field(brief, path, value=src.value, status=p.status, by=who, citations=p.citations,
                           decision=p.pick.decision if p.stamp else None, note=_note(src, who))
        paths.append(path)
    return brief, paths


# --- need_items: what is left for a person, in the room's Needs you ---------------------------------------------------


def _words(value: Any) -> str:
    if isinstance(value, list | tuple):
        return ", ".join(map(str, value))
    return "" if value is None else str(value)


def _start_value(record: FieldRecord) -> NeedValue:
    value = "not applicable" if record.status is FieldStatus.NOT_APPLICABLE else _words(record.value)
    at = record.at.isoformat(timespec="seconds") if record.at else ""
    return NeedValue(side="start", value=value, by=record.by or "", at=at)


def _room_value(src: RoomPick) -> NeedValue:
    return NeedValue(side="room", value=_words(src.value), by=src.by, at=src.at)


def _seen(values: tuple[NeedValue, ...], path: str, paths: list[str], brief: ProjectBrief) -> str:
    """What the item showed, hashed: both values with their makers and times, the field, the fields its detail lists and
    every record of each scenario among them (`studies` included), so a click on what changed since is refused."""
    items = brief.groups.get("scenarios", ())
    shown: dict[int, dict[str, Any]] = {}
    for x in (path, *paths):
        group, index, _sub = parse_path(x) if x else (None, 0, "")
        if group == "scenarios":
            shown[index] = {sub: r.model_dump(mode="json") for sub, r in items[index].items()} if index < len(items) else {}
    payload = {"values": [v.model_dump() for v in values], "path": path, "paths": paths, "scenarios": shown}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _sets(placements: Iterable[Placement]) -> str:
    return ", ".join(_named(p.path) + (" (a new scenario)" if p.add else "") for p in placements)


def _keep_start(brief: ProjectBrief, p: Placement, view: DataRoomView
                ) -> tuple[tuple[Literal["room", "start"], ...], str, list[str]]:
    """What a two-value item offers, its detail and the fields that detail lists. [Keep Start's] records Start's value
    as the room's choice (§3.5 `settle`, step 2): always for the applications; for food, only where Start's value is fed
    or fasted, not on a named fed arm's scenario, not fasted beside a meal that could name a fed arm, and only where the
    choice raises no two-value item on the study's other scenarios."""
    if p.pick.decision == DECISION:
        return ("room", "start"), "", []
    sid = p.pick.study
    if p.fed_arm is not None:
        return ("room",), f"The room names this arm fed (“{p.fed_arm.title}”)", []
    record = brief.get(p.path)
    start = record.value if record.status is not FieldStatus.NOT_APPLICABLE else None
    if start not in ("fed", "fasted"):
        return ("room",), "Start's value is not fed or fasted", []
    if start == "fasted" and any(d.id == f"meal:{sid}" for d in view.decisions):
        return ("room",), f"a meal of {sid} could name a fed arm: choose fasted in the room's decision", []
    d = next((d for d in view.decisions if d.id == p.pick.decision), None)
    label = next((o.label for o in d.options if o.id == start), start) if d else start
    then = place(brief, p.pick.model_copy(update={"chosen": start, "label": label, "value": start}), view)
    if any(q.state == "two_values" for q in then):
        return ("room",), f"{sid}'s other scenarios hold another value", []
    rewrites = [q for q in then if q.state == "write" and q.path != p.path]
    detail = f"Keep Start's records “{start}” as the room's choice for {sid}" + (
        f" and sets it on {_sets(rewrites)}" if rewrites else "")
    return ("room", "start"), detail, [q.path for q in rewrites]


def need_items(placements: Iterable[Placement], brief: ProjectBrief, view: DataRoomView) -> tuple[NeedItem, ...]:
    """The room's Needs you items for the placements not in the brief: one "Not in the brief yet" per decision with
    writes ([Apply] writes them all), and one "Start and the room differ" per two-value field ([Use the room's], and
    [Keep Start's] where it is offered), each in its decision's section, with what it showed hashed as `seen`."""
    grouped: dict[str, list[Placement]] = {}
    for p in placements:
        grouped.setdefault(p.pick.decision, []).append(p)
    out: list[NeedItem] = []
    for decision, mine in grouped.items():
        d = next((d for d in view.decisions if d.id == decision), None)
        section = _decision_section(d).split("/", 1)[1] if d else "question"
        sources = d.evidence[:3] if d else ()
        writes = [p for p in mine if p.state == "write"]
        if writes:
            values = (_room_value(writes[0].pick),)
            paths = [p.path for p in writes]
            out.append(NeedItem(id=f"brief:{decision}", kind="not_in_brief",
                                title=f"Not in the brief yet: {writes[0].pick.title}", detail=f"It sets {_sets(writes)}",
                                section=section, sources=sources, decision=decision, values=values, takes=("apply",),
                                seen=_seen(values, "", paths, brief)))
        for p in mine:
            if p.state != "two_values":
                continue
            values = (_start_value(brief.get(p.path)), _room_value(p.fed_arm or p.pick))
            takes, detail, paths = _keep_start(brief, p, view)
            out.append(NeedItem(id=f"brief:{decision}:{p.path}", kind="two_values",
                                title=f"{_named(p.path)}: Start and the room differ", detail=detail, section=section,
                                sources=sources, decision=decision, path=p.path, values=values, takes=takes,
                                seen=_seen(values, p.path, paths, brief)))
    return tuple(out)


__all__ = ["Placement", "RoomPick", "need_items", "pending", "picks", "place", "projected", "start_codes", "write"]
