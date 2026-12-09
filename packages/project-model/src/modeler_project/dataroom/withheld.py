"""D-15 in the Data room (T47; the T18 audit §9.2.10): what the one blinding rule (`blinded_sources.BlindedSources`, the
object Inputs follows) withholds of the room, and the room as a viewer may see it. No second list: every file and study
withheld here is one the rule withholds.

- A **file** is withheld whole, as the delivery's rule withholds it: one the rule names (`BlindedSources.file`, by its
  sha256: the same bytes uploaded to the room are the same file), one the room itself read a withheld study's values
  from (a study `withholds` names, its chips; a file the sorting step gave to such a study), and a copy of either (the
  same file, or the same content in another format). The room lists it with `blinded` and `blinded_by` (the studies, as
  `GET /documents` lists them) and serves none of its content: no page, part or original (the API answers 409 BLINDED).
- A **value** whose source is a withheld file, or that names a withheld study, is left out of every room view: the
  sections' values, the studies (observed curves, NCA, BE), the decisions and their quotes, the data requests, the plan,
  the PK-Sim inputs, the checks, the question card's quotes, the slot review's candidates. What the page's layout points
  at is pointed at again, and one line in `problems` (code BLINDED) says what is left out and why.

The room is assembled from the store as before and kept so (the API's cache): this is a read over it, made again at each
request, so a file uploaded first and blinded later follows on the next read.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from pydantic import BaseModel

from modeler_project import blinding
from modeler_project.blinded_sources import BlindedSources
from modeler_project.dataroom.model import (
    Chip,
    DataRoomView,
    FileView,
    LayoutGroup,
    Problem,
    RequirementItem,
    Requirements,
)
from modeler_project.dataroom.slot_review import SlotReview

CODE = "BLINDED"
MIN_TEXT = 3            # the shortest study name matched in free text
_ID_FIELDS = frozenset({"study_id", "owner", "study", "about", "subject"})
_KEY_FIELDS = frozenset({"key", "id", "decision", "arm"})
_PARTS = re.compile(r"[.:\[\]/|]")
UNTIL = "withheld until the MAP is signed (D-15)"
_OFF = re.compile(r"[^A-Za-z0-9]")


@dataclass(frozen=True)
class RoomWithheld:
    """What D-15 withholds of one room now. `files`: sha256 -> the blinded studies it holds the values of; `paths`: the
    withheld files' paths and names (a chip, a quote or a slot candidate may cite a file by either); `studies`: the
    withheld studies' keys (`blinding.study_key`), which a value naming one is withheld by; `hidden`: the rule."""

    hidden: BlindedSources
    files: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    paths: frozenset[str] = frozenset()
    studies: frozenset[str] = frozenset()
    seen: tuple[str, ...] = ()      # the withheld studies the room itself holds (by their ids as the room reads them)

    def __bool__(self) -> bool:
        return bool(self.files or self.studies)

    @cached_property
    def _pattern(self) -> re.Pattern[str] | None:
        if not self.studies:
            return None
        # a study's name however it is written ("EX-01", "ex 01", "EX01"): its key's characters, anything not a letter
        # or digit between them, and no letter or digit either side. A name shorter than MIN_TEXT is matched only where a
        # field holds a study's id (`_ids`): in free text it would match every "A" or "12"
        sep = "[^A-Za-z0-9]*"
        alts = sorted((sep.join(re.escape(ch) for ch in key) for key in self.studies if len(key) >= MIN_TEXT),
                      key=len, reverse=True)
        if not alts:
            return None
        return re.compile(rf"(?<![A-Za-z0-9])(?:{'|'.join(alts)})(?![A-Za-z0-9])", re.IGNORECASE)

    def names(self, text: str) -> bool:
        """Whether a text names a withheld study or a withheld file."""
        if not text:
            return False
        if text in self.paths:
            return True
        pattern = self._pattern
        return pattern is not None and pattern.search(text) is not None

    def file(self, sha256: str | None) -> bool:
        return bool(sha256) and sha256 in self.files

    def by(self, sha256: str | None) -> list[str]:
        return list(self.files.get(sha256 or "", ()))

    def chip(self, chip: Chip) -> bool:
        return self.file(chip.sha256) or chip.file in self.paths

    def cites(self, source: str) -> bool:
        """Whether a source as a person cites it ("<file>, <page>") is a withheld file's."""
        return any(source == p or source.startswith(f"{p},") for p in self.paths)

    def tainted(self, node: Any) -> bool:
        """Whether anything in it comes from a withheld file or names a withheld study."""
        if isinstance(node, Chip):
            return self.chip(node) or self.names(node.text)
        if isinstance(node, BaseModel):
            if self._ids(node):
                return True
            return any(self.tainted(getattr(node, name)) for name in type(node).model_fields)
        if isinstance(node, str):
            return self.names(node)
        if isinstance(node, Mapping):
            return any(self.tainted(k) or self.tainted(v) for k, v in node.items())
        if isinstance(node, list | tuple | set | frozenset):
            return any(self.tainted(v) for v in node)
        return False

    def _ids(self, node: BaseModel) -> bool:
        """Whether a field that holds a study's id names a withheld one, by the rule (`withholds`): a study's, a row's
        owner, a triage's or a fact's subject, and each part of a key or an id ("study.EX-01.n", "analysis-set:EX-01")."""
        for name in _ID_FIELDS & set(type(node).model_fields):
            value = getattr(node, name)
            if isinstance(value, str) and value and self.hidden.withholds(value):
                return True
        for name in _KEY_FIELDS & set(type(node).model_fields):
            value = getattr(node, name)
            if isinstance(value, str) and any(self.hidden.withholds(p) for p in _PARTS.split(value) if p):
                return True
        return False

    def why(self) -> str:
        """The line that says what is left out, and why, in words."""
        studies = sorted({s for found in self.files.values() for s in found} | set(self.seen) | set(self.hidden.listed)
                         | {s for found in self.hidden.by.values() for s in found})
        said = []
        for s in studies:
            reason = self.hidden.study_why(s)
            said.append(f"{s} ({reason})" if reason else s)
        whose = (f"study {said[0]}" if len(said) == 1 else f"studies {', '.join(said)}") if said else "a blinded study"
        return f"The values of {whose} are {UNTIL}: they are left out of the room, and their files are not shown."


def _study_keys(hidden: BlindedSources, extra: Iterable[str]) -> set[str]:
    raw: set[str] = set(hidden.listed) | {s for found in hidden.by.values() for s in found} | set(extra)
    raw |= {k.removeprefix("study:") for k in hidden.joined if k.startswith("study:")}
    keys = {blinding.study_key(s) for s in raw if s and s != "None"}
    keys |= {n.removeprefix("study:") for n in hidden.names if n.startswith("study:")}
    return {k for k in keys if k}


def withheld(files: Iterable[FileView], hidden: BlindedSources, view: DataRoomView | None = None) -> RoomWithheld:
    """What the rule withholds of the room's files and values now (empty when nothing is withheld). `view`: the room,
    whose studies tell which files hold a withheld study's values; without it, only the files the rule names and their
    copies."""
    files = list(files)
    if not hidden:
        return RoomWithheld(hidden=hidden)
    by_path = {f.path: f for f in files}
    by_name: dict[str, list[FileView]] = {}
    for f in files:
        by_name.setdefault(f.name, []).append(f)
    out: dict[str, set[str]] = {}

    def add(sha: str, studies: Iterable[str]) -> None:
        out.setdefault(sha, set()).update(str(s) for s in studies)

    for f in files:
        if hidden.file(f.sha256):
            add(f.sha256, hidden.studies(f.sha256))
        if f.triage is not None and f.triage.study and hidden.withholds(f.triage.study):
            add(f.sha256, [f.triage.study])
    seen_studies: list[str] = []
    if view is not None:
        for study in (*view.studies, *view.other_analytes):
            if not hidden.withholds(study.study_id):
                continue
            seen_studies.append(study.study_id)
            for chip in _chips(study):
                found = ([f for f in files if f.sha256 == chip.sha256] if chip.sha256 else []) or \
                        ([by_path[chip.file]] if chip.file in by_path else by_name.get(chip.file, []))
                for f in found:
                    add(f.sha256, [study.study_id])
    # a copy of a withheld file: the same file (`duplicate_of`) or the same content in another format, either way
    changed = True
    while changed:
        changed = False
        for f in files:
            linked = [by_path[p] for p in (f.duplicate_of, f.same_content_as) if p in by_path]
            linked += [g for g in files if f.path in (g.duplicate_of, g.same_content_as)]
            for g in linked:
                if g.sha256 in out and (f.sha256 not in out or not out[g.sha256] <= out[f.sha256]):
                    add(f.sha256, out[g.sha256])
                    changed = True
    paths = frozenset(p for f in files if f.sha256 in out for p in (f.path, f.name) if p)
    return RoomWithheld(hidden=hidden, files={sha: tuple(sorted(s)) for sha, s in out.items()}, paths=paths,
                        studies=frozenset(_study_keys(hidden, seen_studies)), seen=tuple(seen_studies))


def _chips(node: Any) -> Iterable[Chip]:
    if isinstance(node, Chip):
        yield node
    elif isinstance(node, BaseModel):
        for name in type(node).model_fields:
            yield from _chips(getattr(node, name))
    elif isinstance(node, Mapping):
        for v in node.values():
            yield from _chips(v)
    elif isinstance(node, list | tuple):
        for v in node:
            yield from _chips(v)


# the room's lists whose items are values: an item that comes from a withheld file or names a withheld study is left out
_VALUES = ("substance", "adme", "products", "composition", "solubility", "absorption", "dissolution", "studies",
           "other_analytes", "decisions", "requests", "plan", "inputs")


def withhold_room(view: DataRoomView, hidden: BlindedSources) -> DataRoomView:
    """The room as a viewer may see it while D-15 withholds something of it (the view itself when nothing is)."""
    w = withheld(view.files, hidden, view)
    if not w:
        return view
    update: dict[str, Any] = {}
    left = 0
    for name in _VALUES:
        items = getattr(view, name)
        kept = tuple(x for x in items if not w.tainted(x))
        left += len(items) - len(kept)
        update[name] = kept
    dissolution = {d.id for d in update["dissolution"]}
    update["f2"] = tuple(f for f in view.f2 if f.test in dissolution and f.reference in dissolution and not w.tainted(f))
    left += len(view.f2) - len(update["f2"])
    gone_values = {v.key for name in ("substance", "adme", "products") for v in getattr(view, name)} - \
        {v.key for name in ("substance", "adme", "products") for v in update[name]}
    gone_decisions = {d.id for d in view.decisions} - {d.id for d in update["decisions"]}
    # the checks, each kept one at its new place (the layout points into them by index)
    moved: dict[int, int] = {}
    problems: list[Problem] = []
    for i, p in enumerate(view.problems):
        if not w.tainted(p):
            moved[i] = len(problems)
            problems.append(p)
    left += len(view.problems) - len(problems)
    update["checks"] = {k: tuple(p for p in ps if not w.tainted(p)) for k, ps in view.checks.items()}
    update["needs_you"] = tuple(
        n for n in view.needs_you
        if not w.tainted(n) and n.decision not in gone_decisions and n.id.removeprefix("decision:") not in gone_decisions
        and n.id.removeprefix("conflict:") not in gone_values)
    if view.dose_card is not None and w.tainted(view.dose_card):
        update["dose_card"] = None
        left += 1
    if view.question is not None:
        quotes = [q for q in view.question.quotes if not w.tainted(q)]
        if len(quotes) != len(view.question.quotes):
            update["question"] = view.question.model_copy(update={"quotes": quotes})
    if view.requirements is not None:
        update["requirements"] = _requirements(view.requirements, w)
    line = w.why()
    update["sections"] = tuple(s.model_copy(update={"finding": line if w.names(s.finding) else s.finding,
                                                    "computed": line if w.names(s.computed) else s.computed})
                               for s in view.sections)
    update["layout"] = tuple(_group(g, w, line, moved, gone_values, gone_decisions, dissolution) for g in view.layout)
    update["files"] = tuple(_file(f, w) for f in view.files)
    if left or w.files:
        problems.append(Problem(code=CODE, message=line, severity="info"))
    update["problems"] = tuple(problems)
    return view.model_copy(update=update)


def _file(f: FileView, w: RoomWithheld) -> FileView:
    if not w.file(f.sha256):
        return f
    # its own checks quote its lines (personal data): withheld with it
    return f.model_copy(update={"blinded": True, "blinded_by": tuple(w.by(f.sha256)), "checks": ()})


def _requirements(req: Requirements, w: RoomWithheld) -> Requirements:
    line = w.why()

    def item(i: RequirementItem) -> RequirementItem:
        chips = tuple(c for c in i.chips if not w.chip(c) and not w.names(c.text))
        found = tuple(f for f in i.found if not w.names(f))
        if chips == i.chips and found == i.found and not w.names(i.coverage_text):
            return i
        return i.model_copy(update={"chips": chips, "found": found,
                                    "coverage_text": line if w.names(i.coverage_text) else i.coverage_text})

    properties = tuple(p if not w.tainted(p) else p.model_copy(update={
        "value": "withheld", "known": False, "basis": line, "sources": tuple(c for c in p.sources if not w.tainted(c))})
        for p in req.properties)
    return req.model_copy(update={"items": tuple(item(i) for i in req.items), "properties": properties})


def _group(group: LayoutGroup, w: RoomWithheld, line: str, moved: Mapping[int, int], gone_values: set[str],
           gone_decisions: set[str], dissolution: set[str]) -> LayoutGroup:
    sections = tuple(s.model_copy(update={
        "values": tuple(k for k in s.values if k not in gone_values and not w.names(k)),
        "dissolution": tuple(d for d in s.dissolution if d in dissolution),
        "decisions": tuple(d for d in s.decisions if d not in gone_decisions),
        "checks": tuple(moved[i] for i in s.checks if i in moved),
        "finding": line if w.names(s.finding) else s.finding}) for s in group.sections)
    return group.model_copy(update={"sections": sections})


def withholds_option(review: SlotReview, option: str, w: RoomWithheld) -> bool:
    """Whether the review's option is one a viewer may not see now (`withhold_review` leaves it out): it may not be taken
    either, so a withheld file's value reaches no record before the MAP is signed."""
    kept = {o.id for o in withhold_review(review, w).options}
    return any(o.id == option for o in review.options) and option not in kept


def withhold_review(review: SlotReview, w: RoomWithheld) -> SlotReview:
    """A slot's review row as a viewer may see it: a candidate from a withheld file, or naming a withheld study, is left
    out, and the verifier's words on it with it (they compare its value); an arm of a withheld study is not listed."""
    options = tuple(o for o in review.options
                    if not (o.kind != "public" and w.cites(o.source)) and not w.names(o.quote) and not w.names(o.source))
    study = tuple(s for s in review.study if not w.names(s.arm))
    if options == review.options and study == review.study:
        return review
    update: dict[str, Any] = {"options": options, "study": study}
    if len(options) != len(review.options):
        update |= {"reason": w.why(), "check": "", "flags": (),
                   "suggested": review.suggested if any(o.id == review.suggested for o in options) else None}
        if review.chosen is not None and not any(o.id == review.chosen for o in options):
            update |= {"chosen": None, "chosen_by": "", "chosen_at": "", "chosen_reason": ""}
    return review.model_copy(update=update)
