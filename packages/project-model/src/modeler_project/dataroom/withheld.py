"""D-15 in the Data room (T47; T18 audit §9.2.10): what the room leaves out until the MAP is signed, by the one rule every
view follows (`modeler_project.blinded_sources.BlindedSources`, read through `deps.blinded_sources`; no second list).

- A **withheld file** is listed, never served (pages, parts, original): a file the rule withholds (`BlindedSources.file`),
  a file sorted to a study whose values are withheld (its triage's study), and a file a withheld study's values were read
  from (the room study's chips). Withheld whole, as the delivery's rule withholds a file; `blinded_by` names the studies.
- A **withheld study** is one whose values the rule withholds (`BlindedSources.withholds`), among the studies the room or
  the rule names.
- Every value of the room that rests on a withheld file (a chip into it, at any depth) or names a withheld study (its
  study id, an id or owner naming it, a line written about it) is left out: the sections' values, the studies and other
  analytes (observed curves, NCA, BE), dissolution and solubility rows, the dose card, decisions and their quotes, the
  items that need a person, data requests, PK-Sim inputs and checks. A requirement that a withheld file satisfied keeps
  its coverage, without its chips or words. Each withheld study gets one line saying why (`DataRoomView.withheld`).
- The plan's rows stay: a study's metadata (its arms, N, condition) is what the split is decided on (D-15 keeps it).

A room the rule withholds nothing of is returned as it is.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cached_property
from typing import Any

from modeler_project.blinded_sources import BlindedSources
from modeler_project.dataroom.model import DataRoomView, Withheld
from modeler_project.dataroom.slot_review import SlotReview

WHY = "blinded until the MAP is signed (D-15)"
LINE = "withheld until the MAP is signed (D-15)"


@dataclass(frozen=True)
class RoomWithheld:
    """What D-15 withholds of one room: `studies` (study id as the room or the rule names it -> why) and `files` (sha256 ->
    the studies it is withheld for)."""

    studies: Mapping[str, str]
    files: Mapping[str, tuple[str, ...]]

    def __bool__(self) -> bool:
        return bool(self.studies or self.files)

    def file(self, sha256: str | None) -> bool:
        return bool(sha256) and sha256 in self.files

    def by(self, sha256: str | None) -> tuple[str, ...]:
        return self.files.get(sha256 or "", ())

    @cached_property
    def _pattern(self) -> re.Pattern[str] | None:
        ids = sorted({s for s in self.studies if s.strip()}, key=len, reverse=True)
        if not ids:
            return None
        return re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(s) for s in ids) + r")(?![A-Za-z0-9])", re.IGNORECASE)

    def names(self, text: Any) -> bool:
        """Whether the words name a withheld study (its id as a whole token: "EX-01 arm A", never "EX-011")."""
        return bool(text) and self._pattern is not None and self._pattern.search(str(text)) is not None


def _chips(item: Any) -> Iterable[Mapping[str, Any]]:
    """Every chip (a dict with file, part and line) in a dumped item, at any depth."""
    if isinstance(item, Mapping):
        if {"file", "part", "line"} <= item.keys():
            yield item
            return
        for value in item.values():
            yield from _chips(value)
    elif isinstance(item, list | tuple):
        for value in item:
            yield from _chips(value)


def withheld_of(view: DataRoomView, hidden: BlindedSources) -> RoomWithheld:
    """What D-15 withholds of this room now, by `hidden` (the project's rule)."""
    if not hidden:
        return RoomWithheld({}, {})
    named = {s.study_id for s in (*view.studies, *view.other_analytes)}
    named |= {f.triage.study for f in view.files if f.triage is not None and f.triage.study}
    named |= set(hidden.listed)
    named |= {s for f in view.files for s in hidden.studies(f.sha256)}
    studies = {s: hidden.study_why(s) or WHY for s in sorted(named) if s and hidden.withholds(s)}
    for f in view.files:     # a file the rule withholds names its studies; the room says why for each
        for s in hidden.studies(f.sha256):
            studies.setdefault(s, hidden.study_why(s) or WHY)
    files: dict[str, set[str]] = {}
    for f in view.files:
        if hidden.file(f.sha256):
            files.setdefault(f.sha256, set()).update(hidden.studies(f.sha256))
        if f.triage is not None and f.triage.study in studies:
            files.setdefault(f.sha256, set()).add(f.triage.study)
    by_path = {f.path: f.sha256 for f in view.files}
    by_path |= {f.name: f.sha256 for f in view.files if f.name not in by_path}
    for study in (*view.studies, *view.other_analytes):
        if study.study_id in studies:
            for chip in _chips(study.model_dump(mode="python")):
                sha = chip.get("sha256") or by_path.get(str(chip.get("file")))
                if sha:
                    files.setdefault(sha, set()).add(study.study_id)
    # a copy of a withheld file is withheld with it: the same bytes under another path (`duplicate_of`) or the same text in
    # another format (`same_content_as`, a .docx beside its .pdf), whichever of the two was read (security review, T47)
    sha_of = {f.path: f.sha256 for f in view.files if not f.duplicate_of}
    sha_of |= {f.path: f.sha256 for f in view.files if f.path not in sha_of}
    changed = True
    while changed:
        changed = False
        for f in view.files:
            for other in (sha_of.get(f.duplicate_of or ""), sha_of.get(f.same_content_as or "")):
                if not other:
                    continue
                for a, b in ((f.sha256, other), (other, f.sha256)):
                    if a in files and not files[a] <= files.get(b, set()):
                        files.setdefault(b, set()).update(files[a])
                        changed = True
    return RoomWithheld(studies, {sha: tuple(sorted(s)) for sha, s in files.items()})


class _Filter:
    def __init__(self, view: DataRoomView, withheld: RoomWithheld) -> None:
        self.w = withheld
        self.by_path = {f.path: f.sha256 for f in view.files}
        self.by_path |= {f.name: f.sha256 for f in view.files if f.name not in self.by_path}

    def chip(self, chip: Mapping[str, Any]) -> bool:
        """Whether a chip points into a withheld file."""
        return self.w.file(chip.get("sha256") or self.by_path.get(str(chip.get("file"))))

    def touches(self, item: Any) -> bool:
        return any(self.chip(c) for c in _chips(item))

    def keep(self, items: list[Any], *texts: str) -> list[Any]:
        """The items that neither rest on a withheld file nor name a withheld study in the given fields."""
        return [i for i in items if not self.touches(i) and not any(self.w.names(i.get(t)) for t in texts)]

    def strip(self, item: Any) -> Any:
        """The item without a chip into a withheld file, at any depth (a list loses it; a single chip becomes None)."""
        if isinstance(item, Mapping):
            if {"file", "part", "line"} <= item.keys():
                return None if self.chip(item) else item
            return {k: self.strip(v) for k, v in item.items()}
        if isinstance(item, list | tuple):
            out = []
            for value in item:
                if isinstance(value, Mapping) and {"file", "part", "line"} <= value.keys() and self.chip(value):
                    continue
                out.append(self.strip(value))
            return out
        return item


def withhold_room(view: DataRoomView, hidden: BlindedSources) -> DataRoomView:
    """The room as a reader may see it under D-15 (see the module docstring); the room itself when nothing is withheld."""
    w = withheld_of(view, hidden)
    if not w:
        return view
    f = _Filter(view, w)
    d = view.model_dump(mode="python")
    placed = {x["key"] for k in ("substance", "adme", "products") for x in d[k]}
    placed |= {x["key"] for s in d["studies"] for x in s["facts"]} | {x["name"] for x in d["inputs"]}

    files = []
    for file in d["files"]:
        if w.file(file["sha256"]):
            file = {**file, "blinded": True, "blinded_by": list(w.by(file["sha256"])), "checks": []}
        files.append(file)
    d["files"] = files

    for key in ("substance", "adme", "products", "composition", "solubility", "absorption", "dissolution"):
        d[key] = f.keep(d[key], "key", "label", "product", "medium", "note")
    dissolution = {x["id"] for x in d["dissolution"]}
    d["f2"] = [x for x in d["f2"] if x["test"] in dissolution and x["reference"] in dissolution]
    for key in ("studies", "other_analytes"):
        d[key] = [s for s in f.keep(d[key], "study_id") if not hidden.withholds(s["study_id"])]
    if d["dose_card"] is not None and f.touches(d["dose_card"]):
        d["dose_card"] = None

    d["decisions"] = f.keep(d["decisions"], "id", "title", "question", "why")
    decisions = {x["id"] for x in d["decisions"]}
    d["needs_you"] = [n for n in f.keep(d["needs_you"], "id", "title", "detail")
                      if not n["decision"] or n["decision"] in decisions]
    d["requests"] = f.keep(d["requests"], "title", "why", "wording")
    d["inputs"] = [i for i in f.keep(d["inputs"], "owner", "decision", "note")
                   if not i["decision"] or i["decision"] in decisions]

    kept = [n for n, p in enumerate(d["problems"]) if not f.touches(p) and not w.names(p["message"])]
    index = {old: new for new, old in enumerate(kept)}
    d["problems"] = [d["problems"][n] for n in kept]
    d["checks"] = {k: f.keep(list(v), "message") for k, v in d["checks"].items()}

    for section in d["sections"]:
        for t in ("finding", "computed"):
            if w.names(section[t]):
                section[t] = LINE
    values = {x["key"] for k in ("substance", "adme", "products") for x in d[k]}
    values |= {x["key"] for s in d["studies"] for x in s["facts"]}
    values |= {x["name"] for x in d["inputs"]}
    for group in d["layout"]:
        for section in group["sections"]:
            section["values"] = [v for v in section["values"] if v in values or (v not in placed and not w.names(v))]
            section["decisions"] = [x for x in section["decisions"] if x in decisions]
            section["dissolution"] = [x for x in section["dissolution"] if x in dissolution]
            section["checks"] = [index[n] for n in section["checks"] if n in index]
            if w.names(section["finding"]):
                section["finding"] = LINE

    if d["requirements"] is not None:
        for item in d["requirements"]["items"]:
            if f.touches(item["chips"]) or any(w.names(x) for x in item["found"]):
                item.update(chips=[c for c in item["chips"] if not f.chip(c)], found=[], coverage_text=f"found in a file {LINE}")
        for prop in d["requirements"]["properties"]:
            if f.touches(prop["sources"]):
                prop.update(sources=[c for c in prop["sources"] if not f.chip(c)], value="withheld", known=False, basis=LINE)

    d = f.strip(d)
    d["withheld"] = [Withheld(study=s, why=why, files=tuple(sorted(x.path for x in view.files if s in w.by(x.sha256)))
                              ).model_dump() for s, why in w.studies.items()]
    return DataRoomView.model_validate(d)



def withhold_review(review: SlotReview, file_sha256: str | None, w: RoomWithheld) -> SlotReview:
    """A slot's review row under D-15: the candidate's value left out when it was read from a withheld file (its option,
    its quote, the suggestion of it), and a study slot's arms of a withheld study, with a flag saying why."""
    if not w:
        return review
    update: dict[str, Any] = {}
    flags = list(review.flags)
    if w.file(file_sha256):
        # the candidate's value, its quote, and every word the verifier wrote about it (its reason, check and flags name
        # the value and its file; a public value's `within` compares with it) are left out (security review, T47)
        update["options"] = tuple(o.model_copy(update={"within": None}) if o.kind == "public" else o
                                  for o in review.options if o.id != "file")
        if review.suggested == "file":
            update["suggested"] = None
        update["reason"] = f"the file's value is {LINE}"
        update["check"] = ""
        flags = [f"the file's value is {LINE}: it holds the values of {', '.join(w.by(file_sha256))}"]
    arms = tuple(a for a in review.study if not w.names(a.arm))
    if len(arms) != len(review.study):
        update["study"] = arms
        flags.append(f"the arms of a blinded study are {LINE}")
    if flags != list(review.flags):
        update["flags"] = tuple(flags)
    return review.model_copy(update=update) if update else review


def withheld_file(view: DataRoomView, hidden: BlindedSources, sha256: str) -> tuple[str, ...] | None:
    """The studies a room file is withheld for (D-15), None when it is not withheld."""
    w = withheld_of(view, hidden)
    return w.by(sha256) if w.file(sha256) else None
