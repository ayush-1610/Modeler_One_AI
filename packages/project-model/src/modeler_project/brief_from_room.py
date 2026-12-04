"""Start from the Data room (plan 2026-11-24 §7, phase 4, B4): what the delivery already said is not typed again.

The Data room's question card, once a person confirmed it, its applications decision and what its studies state are
drafted into the brief through the agents' path (`brief_ops.agent_set`, DRAFTED, each with the quotes it rests on):

- the question of interest (`qoi.text`) and the context of use from the card;
- the applications (`qoi.applications`) from the room's applications by `room_basis.ROOM_TO_BRIEF` (the owner reviews
  the table);
- the agencies from the card's regulator, by name (FDA, EMA, PMDA, CDSCO, Health Canada, TGA, NMPA, MHRA; anything else is
  left for a person);
- the products and their roles from the card (reference and original as REFERENCE, test and reformulated as TEST);
- one scenario per study arm the room sends (route, dose in mg, fed or fasted, product, population, and the room studies it
  stands for), matched to the scenarios Start already holds on study, then route, dose and product, ordered by food
  (`match`): a scenario so matched is completed, the others are added;
- the formulation types from the dosage forms the delivery states (else, for the products the room sends with a release
  profile, an immediate-release tablet: what the send makes of them);
- the populations from the studies (healthy or patients as stated, the PK-Sim population the room chose, the sex);
then the ICH M15 ratings by the rule, as Start drafts them (`risk_draft.draft_risk`). Each is saved as its writer's
version (the owner, 2026-12-04): the room's drafts as `CODE`, the rule's ratings as `risk_draft.RULE`, each naming who asked.

A draft is not a value until a person confirms or changes it. A field a person set (or marked not stated), and a value a
document states (EXTRACTED, RETRIEVED, COMPUTED), are never overwritten: where they differ from the room, Start advises
(`steps.room_advice`). An earlier draft (the intake agent's, code's, or the room's own) gives way to the room's: the card
is a person's confirmed word on the question.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any, NamedTuple

from modeler_project.artifacts import ArtifactKind
from modeler_project.brief import Citation, FieldStatus, ProjectBrief
from modeler_project.brief_ops import BRIEF_ID, agent_set, locked, save_brief
from modeler_project.dataroom.model import RoomDecision
from modeler_project.plan import application_label
from modeler_project.risk_draft import RULE, draft_risk
from modeler_project.room_basis import ArmLine, DecisionLine, RoomBasis, RoomCite, StatedLine, decided_studies, room_basis
from modeler_project.start_drafts import _MR, FORMS, ROUTES
from modeler_project.workspace import Workspace

CODE = "code:data-room"
NOTE = "from the Data room ({where}): {why}"
#: why a scenario's route, dose, food state and product are drafted (the drafter's, and an added scenario's, departure 11)
ARM_WHY = "a study arm the room sends (route, dose, food state, product)"
#: a group item the room wants: each sub-field's value and the citations it rests on
Wanted = dict[str, tuple[Any, tuple[Citation, ...]]]

AGENCIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("FDA", re.compile(r"\bU\.?S\.? ?FDA\b|\bFDA\b|Food and Drug Administration")),
    ("EMA", re.compile(r"\bEMA\b|European Medicines Agency")),
    ("PMDA", re.compile(r"\bPMDA\b|Pharmaceuticals and Medical Devices Agency")),
    ("CDSCO", re.compile(r"\bCDSCO\b|Central Drugs Standard Control")),
    ("Health Canada", re.compile(r"Health Canada", re.IGNORECASE)),
    ("TGA", re.compile(r"\bTGA\b|Therapeutic Goods Administration")),
    ("NMPA", re.compile(r"\bNMPA\b|National Medical Products Administration")),
    ("MHRA", re.compile(r"\bMHRA\b|Medicines and Healthcare products Regulatory Agency")),
)
# the card's product roles and the brief's (`brief.PRODUCT_ROLES`); a draft a person confirms or changes
PRODUCT_ROLES = {"reference": "REFERENCE", "original": "REFERENCE", "test": "TEST", "reformulated": "TEST", "other": "OTHER"}
_HEALTHY = re.compile(r"\bhealthy\b", re.IGNORECASE)
_PATIENTS = re.compile(r"\bpatients?\b", re.IGNORECASE)
_SEX = {"MALE": "male", "FEMALE": "female", "MIXED": "male and female"}


class RoomError(ValueError):
    pass


def _cites(cites: tuple[RoomCite, ...] | list[RoomCite]) -> tuple[Citation, ...]:
    return tuple(dict.fromkeys(c for cite in cites if (c := cite.citation()) is not None))


def _stated_cites(*lines: StatedLine | None) -> tuple[Citation, ...]:
    return _cites([c for line in lines if line is not None for c in line.cites])


def _by_a_person(by: str | None) -> bool:
    return bool(by) and not str(by).startswith(("agent:", "code:", "system"))


def writable(brief: ProjectBrief, path: str) -> bool:
    """Whether the room may draft `path`: empty, or an earlier draft. A person's value (or their "not stated"), and a
    value a document or a database states, are kept."""
    record = brief.get(path)
    if locked(brief, path) or record.status in (FieldStatus.EXTRACTED, FieldStatus.RETRIEVED, FieldStatus.COMPUTED):
        return False
    if record.status in (FieldStatus.MISSING, FieldStatus.NOT_APPLICABLE) and _by_a_person(record.by):
        return False
    return record.status in (FieldStatus.MISSING, FieldStatus.DRAFTED)


def _same(a: Any, b: Any) -> bool:
    norm = (lambda v: sorted(map(str, v)) if isinstance(v, list | tuple) else " ".join(str(v).split()).lower()
            if isinstance(v, str) else v)
    return norm(a) == norm(b)


def agencies(regulator: str) -> list[str]:
    """The brief's agencies a regulator's words name, in the brief's order."""
    return [name for name, pattern in AGENCIES if pattern.search(regulator or "")]


def route_of(text: str) -> str | None:
    """The brief's route a study's route words give (as Start reads a proposal: an infusion, a bolus, by mouth)."""
    return next((option for option, pattern in ROUTES if pattern.search(text or "")), None)


def _dose_mg(line: StatedLine | None) -> float | None:
    if line is None or not isinstance(line.value, int | float) or isinstance(line.value, bool):
        return None
    return float(line.value) if line.unit.strip().lower() == "mg" else None


def formulation_types(basis: RoomBasis) -> tuple[list[str], tuple[Citation, ...], str]:
    """The formulation types the delivery states (a dosage form, with "extended release" read as modified release), else
    an immediate-release tablet for each product the send gives a release profile; the citations and why."""
    found: dict[str, StatedLine] = {}
    for line in basis.dosage_forms:
        for option, pattern, _not_medium in FORMS:
            if pattern.search(line.text):
                found.setdefault("mr" if option in ("ir_tablet", "ir_capsule") and _MR.search(line.text) else option, line)
        if _MR.search(line.text):
            found.setdefault("mr", line)
    if found:
        return list(found), _stated_cites(*found.values()), "the dosage forms the delivery states"
    if any(p.sent for p in basis.products):
        return ["ir_tablet"], (), "the products it sends with a release profile go to the model as immediate-release tablets"
    return [], (), ""


def _scenario(arm: ArmLine) -> Wanted:
    out: Wanted = {}
    if arm.route and (route := route_of(arm.route.text)):
        out["route"] = (route, _stated_cites(arm.route))
    if (dose := _dose_mg(arm.dose)) is not None:
        out["dose"] = (dose, _stated_cites(arm.dose))
    if arm.food and arm.food.value in ("fed", "fasted"):
        out["food_state"] = (arm.food.value, _stated_cites(arm.food))
    if arm.product:
        out["product"] = (arm.product, ())
    if arm.population and arm.population.text.strip():
        out["population"] = (arm.population.text.strip(), _stated_cites(arm.population))
    out["studies"] = ([arm.study], ())
    return out


def _population(arm: ArmLine) -> dict[str, tuple[Any, tuple[Citation, ...]]]:
    text = arm.population.text if arm.population else ""
    kind = "healthy" if _HEALTHY.search(text) else "patient" if _PATIENTS.search(text) else None
    if kind is None:
        return {}
    out: dict[str, tuple[Any, tuple[Citation, ...]]] = {"kind": (kind, _stated_cites(arm.population))}
    if arm.population_db:
        out["ethnicity"] = (arm.population_db, ())
    if arm.sex and arm.sex.text.strip():
        out["sex"] = (arm.sex.text.strip(), _stated_cites(arm.sex))
    return out


# --- the scenarios: study ids and the match (round 9; the note 2026-11-30 §3.3) -----------------------------------------


def decided_food(arms: Iterable[ArmLine], decisions: Iterable[DecisionLine | RoomDecision]) -> dict[str, tuple[Citation, ...]]:
    """Each study a person has a food decision on (`food:<sid>`), with its food citations: those of its arms that take
    the study's row (the decision's evidence), else `()`. A named fed arm's own row cites nothing, so any arm that cites
    something took the study's row. The drafter and the projection read them so, from the same arms, so they agree."""
    arms = list(arms)
    return {sid: next((cites for arm in arms if arm.study == sid and (cites := _stated_cites(arm.food))), ())
            for sid in sorted(decided_studies(decisions))}


def _values(item: Wanted) -> dict[str, Any]:
    return {k: v for k, (v, _c) in item.items() if k != "studies"}


def _study(item: Wanted) -> str | None:
    """The item's one study (an item of a decided study has exactly one); None for a twin of several stated studies."""
    ids = item.get("studies", ([], ()))[0]
    return ids[0] if len(ids) == 1 else None


def wanted_scenarios(arms: Iterable[ArmLine], *, decided: Mapping[str, tuple[Citation, ...]]) -> list[Wanted]:
    """One wanted scenario per distinct arm, its values compared without `studies`. A twin takes the union of the
    studies (the first arm's citations stand, as before); an arm of a study in `decided` never merges with an arm of
    another study, so its scenario stays that study's own."""
    out: list[Wanted] = []
    for arm in arms:
        item = _scenario(arm)
        if not _values(item):
            continue
        for k, other in enumerate(out):
            theirs = set(other["studies"][0])
            alone = arm.study not in decided and not theirs & decided.keys()
            if _same(_values(item), _values(other)) and (alone or theirs == {arm.study}):
                out[k] = {**other, "studies": (sorted(theirs | {arm.study}), ())}
                break
        else:
            out.append(item)
    return out


def _scenario_studies(brief: ProjectBrief, i: int, decided: Mapping[str, tuple[Citation, ...]]) -> frozenset[str]:
    """Scenario i's studies: its `studies`, less the decided ones when it holds more than one (none left: no studies,
    as a study whose statement left the reading becomes decided)."""
    ids = brief.get(f"scenarios[{i}].studies").value or []
    return frozenset(s for s in ids if len(ids) == 1 or s not in decided)


def _agrees(brief: ProjectBrief, item: Wanted, i: int, key: str) -> bool:
    """Scenario i's `key` takes the item's: empty, the same, or a value a room decision set."""
    record = brief.get(f"scenarios[{i}].{key}")
    return (key not in item or record.value in (None, "", []) or _same(record.value, item[key][0])
            or record.decision is not None)


def _fits(brief: ProjectBrief, item: Wanted, i: int, decided: Mapping[str, tuple[Citation, ...]]) -> bool:
    """The item fits scenario i on route, dose and product, and on food unless its study's food is decided."""
    keys = ("route", "dose", "product") + (() if _study(item) in decided else ("food_state",))
    return all(_agrees(brief, item, i, key) for key in keys)


def _food_rank(brief: ProjectBrief, item: Wanted, i: int) -> int:
    """0: scenario i's food is the item's food in force; 1: empty (a person's "not stated" included) or a draft; 2: a
    person or a document set it to another value."""
    record = brief.get(f"scenarios[{i}].food_state")
    if "food_state" in item and record.value not in (None, "", []) and _same(record.value, item["food_state"][0]):
        return 0
    return 1 if record.status in (FieldStatus.MISSING, FieldStatus.DRAFTED) else 2


def _other_id(brief: ProjectBrief, item: Wanted, i: int) -> bool:
    """Scenario i's food mirrors a decision other than the item's study's `food:<sid>`."""
    decision = brief.get(f"scenarios[{i}].food_state").decision
    return decision is not None and decision != f"food:{_study(item)}"


def _other_room_draft(brief: ProjectBrief, item: Wanted, i: int, decided: Mapping[str, tuple[Citation, ...]]) -> bool:
    """Scenario i's food is another study's room draft: the room drafted it citing neither nothing nor the item's
    study's food citations (a stated study's row cites its own statement)."""
    record = brief.get(f"scenarios[{i}].food_state")
    return (record.status is FieldStatus.DRAFTED and record.by == CODE
            and record.citations not in ((), tuple(decided.get(_study(item) or "", ()))))


def pass_four(brief: ProjectBrief, wanted: list[Wanted], k: int, i: int, *, stated: list[int],
              decided: Mapping[str, tuple[Citation, ...]]) -> bool:
    """Pass 4's rule (the note §3.3): item k, of a decided study, may take scenario i when i has no studies, k fits it on
    route, dose and product, no item of a stated study (`stated`, indexes into `wanted`) fits it, food included, and its
    food is neither another study's room draft nor another decision's. `match` and the projection's targets
    (`room_decisions`) both read it here, so they agree."""
    return (not _scenario_studies(brief, i, decided) and _fits(brief, wanted[k], i, decided)
            and not any(_fits(brief, wanted[s], i, decided) for s in stated)
            and not _other_room_draft(brief, wanted[k], i, decided) and not _other_id(brief, wanted[k], i))


def match(brief: ProjectBrief, wanted: list[Wanted], *, decided: Mapping[str, tuple[Citation, ...]]) -> list[int | None]:
    """The scenario of `brief` each wanted item takes (None: the item is added), by four passes, each over the items
    still without one and taking the first unused scenario it allows (the note 2026-11-30 §3.3; the owner's §9, point 5):

    1. a scenario whose studies meet the item's (for an item of a decided study: are exactly its study), that it fits;
    2. for an item of a stated study: a scenario with no studies that it fits;
    3. for an item of a decided study: a scenario of exactly its study, whatever its route and dose, that no other item
       of the study fits; a product that agrees first;
    4. for an item of a decided study: a scenario with no studies that it fits on route, dose and product, that no item
       of a stated study fits (food included), and whose food is not another study's room draft.

    The items of decided studies skip a scenario whose food mirrors another decision, and run in three rounds by food
    (the item's food, then empty or a draft, then a person's or a document's other value), so a study's fasted arms and
    its named fed arm each take a scenario of their own food. Pass 1 sweeps the stated items first: no scenario can be
    wanted by both."""
    n = len(brief.groups.get("scenarios", ()))
    taken: list[int | None] = [None] * len(wanted)
    used: set[int] = set()
    studies = [_scenario_studies(brief, i, decided) for i in range(n)]
    dec = [k for k, item in enumerate(wanted) if _study(item) in decided]
    stated = [k for k in range(len(wanted)) if k not in dec]

    def own(k: int) -> frozenset[str]:
        return frozenset(wanted[k].get("studies", ([], ()))[0])

    def fits(k: int, i: int) -> bool:
        return _fits(brief, wanted[k], i, decided)

    def other_id(k: int, i: int) -> bool:
        return _other_id(brief, wanted[k], i)

    def sweep(items: list[int], allows: Callable[[int, int], bool], *, rounds: bool = False,
              product_first: bool = False) -> None:
        for rank in ((0, 1, 2) if rounds else (None,)):
            for agree in ((True, False) if product_first else (None,)):
                for k in items:
                    if taken[k] is not None:
                        continue
                    i = next((i for i in range(n) if i not in used and allows(k, i)
                              and (rank is None or _food_rank(brief, wanted[k], i) == rank)
                              and (agree is None or _agrees(brief, wanted[k], i, "product") == agree)), None)
                    if i is not None:
                        taken[k] = i
                        used.add(i)

    def first(k: int, i: int) -> bool:                     # pass 1, the stated items
        return bool(studies[i] & own(k)) and fits(k, i)

    def first_decided(k: int, i: int) -> bool:             # pass 1, the decided items
        return studies[i] == own(k) and fits(k, i) and not other_id(k, i)

    def second(k: int, i: int) -> bool:                    # pass 2
        return not studies[i] and fits(k, i)

    def third(k: int, i: int) -> bool:                     # pass 3
        return (studies[i] == own(k) and not other_id(k, i)
                and not any(fits(o, i) for o in dec if o != k and _study(wanted[o]) == _study(wanted[k])))

    def fourth(k: int, i: int) -> bool:                    # pass 4
        return pass_four(brief, wanted, k, i, stated=stated, decided=decided)

    sweep(stated, first)
    sweep(dec, first_decided, rounds=True)
    sweep(stated, second)
    sweep(dec, third, rounds=True, product_first=True)
    sweep(dec, fourth, rounds=True)
    return taken


class _Drafter:
    def __init__(self, brief: ProjectBrief, basis: RoomBasis):
        self.brief, self.basis = brief, basis
        self.drafted: list[str] = []
        self.kept: list[str] = []

    def put(self, path: str, value: Any, why: str, cites: tuple[Citation, ...] = (), where: str = "its question card") -> None:
        if value in (None, "", []):
            return
        record = self.brief.get(path)
        if record.decision is not None and any(d.id == record.decision for d in self.basis.decisions):
            return                                       # a room decision set it: neither drafted nor kept
        if not writable(self.brief, path):
            if record.value not in (None, "", []) and not _same(record.value, value):
                self.kept.append(path)
            return
        if record.status is FieldStatus.DRAFTED and record.by == CODE and _same(record.value, value):
            return                                       # the room's draft as it stands: no new version
        self.brief = agent_set(self.brief, path, value=value, unit=None, citations=cites, status=FieldStatus.DRAFTED,
                               confidence=None, by=CODE, note=NOTE.format(where=where, why=why))
        self.drafted.append(path)

    def group(self, group: str, wanted: list[Wanted], keys: tuple[str, ...], why: str, where: str) -> None:
        """Each wanted item onto the group: an item whose values agree (or are empty) is completed, the rest are added."""
        used: set[int] = set()
        for item in wanted:
            items = self.brief.groups.get(group, ())
            index = next((i for i in range(len(items)) if i not in used and all(
                self.brief.get(f"{group}[{i}].{k}").value in (None, "", []) or _same(self.brief.get(f"{group}[{i}].{k}").value, v)
                for k, (v, _c) in item.items() if k in keys)), len(items))
            used.add(index)
            for field, (value, cites) in item.items():
                self.put(f"{group}[{index}].{field}", value, why, cites, where)

    def scenarios(self, wanted: list[Wanted], *, decided: Mapping[str, tuple[Citation, ...]]) -> None:
        """Each wanted scenario onto the one `match` gives it, or a new one, then its studies: the union of the
        scenario's (read less its decided ones) and the item's. A scenario with no studies that an item of a decided
        study takes, whose food a person or a document set, gets none: it is matched afresh at each draft."""
        why, where = ARM_WHY, "its studies"
        for item, i in zip(wanted, match(self.brief, wanted, decided=decided), strict=True):
            index = len(self.brief.groups.get("scenarios", ())) if i is None else i
            had = frozenset() if i is None else _scenario_studies(self.brief, i, decided)
            afresh = (i is not None and _study(item) in decided and not had
                      and self.brief.get(f"scenarios[{i}].food_state").status not in (FieldStatus.MISSING, FieldStatus.DRAFTED))
            for field, (value, cites) in item.items():
                if field != "studies":
                    self.put(f"scenarios[{index}].{field}", value, why, cites, where)
            if not afresh:
                self.put(f"scenarios[{index}].studies", sorted(had | set(item["studies"][0])),
                         "the room studies whose arms it stands for", (), where)


class Drafts(NamedTuple):
    """What the drafter drafts, apart by writer so each is saved as its own version (the owner, 2026-12-04)."""

    room: ProjectBrief                   # the brief with the room's drafts, by `CODE`
    brief: ProjectBrief                  # `room` with the rule's ratings on it, by `RULE`
    drafted: list[str]                   # the room's paths drafted, in order, no repeats
    ruled: list[str]                     # the rule's paths drafted
    kept: list[str]                      # a person's or a document's value that differs from the room's


def drafts_from_room(brief: ProjectBrief, basis: RoomBasis, *, proposal: list[str] | tuple[str, ...] = ()) -> Drafts:
    """The room's drafts on the brief, then the ICH M15 ratings by the rule on those (pure). Refused unless a person
    confirmed the room's question card."""
    if not basis.confirmed:
        raise RoomError("the Data room's question card is not confirmed yet: confirm it there first")
    card, cites = basis.card, basis.card_cites
    d = _Drafter(brief, basis)
    d.put("qoi.text", card.question.strip(), "the question the delivery must answer", _cites(cites.get("question.text", ())))
    d.put("qoi.context_of_use", card.context_of_use.strip(), "how the model will be used",
          _cites(cites.get("question.context_of_use", ())))
    chosen = "chosen in the Data room" if basis.applications_chosen else "as read from the question card"
    labels = [application_label(c) for c in basis.codes]
    d.put("qoi.applications", labels, f"{', '.join(basis.application_labels) or 'none of the drafts (core items only)'}, "
          f"{chosen}", _cites([c for f in ("question.text", "question.approach", "question.context_of_use")
                               for c in cites.get(f, ())]), "its applications decision")
    d.put("proj.agencies", agencies(card.regulator), f"the regulator “{card.regulator}”",
          _cites(cites.get("question.regulator", ())))
    product_cites = _cites([c for f in ("product.name", "product.role") for c in cites.get(f, ())])
    d.group("products", [{"name": (p.name, product_cites), "role": (PRODUCT_ROLES.get(p.role, "OTHER"), product_cites)}
                         for p in basis.products], ("name",), "the card's products and their roles", "its question card")
    decided = decided_food(basis.arms, basis.decisions)
    d.scenarios(wanted_scenarios(basis.arms, decided=decided), decided=decided)
    forms, form_cites, why = formulation_types(basis)
    d.put("scope.formulation_types", forms, why, form_cites, "its products")
    populations: list[dict[str, tuple[Any, tuple[Citation, ...]]]] = []
    for arm in basis.arms:
        p = _population(arm)
        if p and all(not _same({k: v for k, (v, _c) in p.items()}, {k: v for k, (v, _c) in o.items()}) for o in populations):
            populations.append(p)
    d.group("populations", populations, ("kind", "ethnicity"), "a study's subjects (the PK-Sim population the room chose)",
            "its studies")
    ruled_brief, ruled = draft_risk(d.brief, proposal=proposal)
    return Drafts(room=d.brief, brief=ruled_brief, drafted=list(dict.fromkeys(d.drafted)), ruled=ruled,
                  kept=list(dict.fromkeys(d.kept)))


def draft_from_room(brief: ProjectBrief, basis: RoomBasis, *, proposal: list[str] | tuple[str, ...] = ()
                    ) -> tuple[ProjectBrief, list[str], list[str]]:
    """The brief with the room's drafts and the rule's ratings (pure); the paths drafted, and the paths kept because a
    person or a document set another value. Refused unless a person confirmed the room's question card."""
    drafts = drafts_from_room(brief, basis, proposal=proposal)
    return drafts.brief, drafts.drafted + drafts.ruled, drafts.kept


def draft_brief_from_room(ws: Workspace, *, by: str) -> dict[str, Any]:
    """Draft the brief from the project's Data room and save it, each version with one writer (the owner, 2026-12-04,
    point 1 on PR #216): the room's drafts as `CODE`, then the rule's ratings as `RULE`, each only when it drafted
    something and each naming who asked; then the data plan, once, in the asker's name. A crash between the two leaves
    the room's version the head: the next fill drafts the ratings alone. `by`: who asked (a person, or the room's own
    route once it is wired). Returns the paths drafted (the room's, then the rule's), the paths kept (a person's or a
    document's value that differs from the room), and Start's advice."""
    from modeler_project.data_plan import refresh_data_plan
    from modeler_project.documents import DocumentLibrary
    from modeler_project.start_drafts import sentences
    from modeler_project.steps import room_advice

    basis = room_basis(ws)
    if basis is None:
        raise RoomError("the Data room has no question card yet")
    proposal = [s.text for s in sentences(DocumentLibrary(ws))]
    with ws.editing(ArtifactKind.BRIEF, BRIEF_ID):
        version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
        if version is None:
            raise RoomError("this project has no brief yet")
        drafts = drafts_from_room(ProjectBrief.from_content(version.content), basis, proposal=proposal)
        if drafts.drafted:
            save_brief(ws, drafts.room, actor=CODE,
                       reason=f"drafted from the Data room, asked by {by}: {', '.join(drafts.drafted)}")
        if drafts.ruled:
            save_brief(ws, drafts.brief, actor=RULE, reason=f"the ICH M15 ratings drafted by the rule from the brief's question "
                                                            f"and context of use, asked by {by}: {', '.join(drafts.ruled)}")
        if drafts.drafted or drafts.ruled:
            refresh_data_plan(ws, actor=by, reason="derived from the brief")
    return {"drafted": drafts.drafted + drafts.ruled, "kept": drafts.kept,
            "advice": [a.message for a in room_advice(drafts.brief, basis)]}


#: the brief's fields the room's question card answers, confirmed with the card (D3)
CARD_FIELDS = ("qoi.text", "qoi.context_of_use")


def confirm_card_in_brief(ws: Workspace, *, by: str) -> list[str]:
    """One question card (the owner's D3, 2026-11-27; plan 2026-11-27-one-way-in step 4): the person who confirms the Data
    room's question card has confirmed the question of interest and the context of use, so Start does not ask again.
    Only the room's own drafts of them (`CODE`, DRAFTED from that card) are confirmed, as `by`; a value a person or a
    document gave Start is never changed (where it differs, Start advises, `steps.room_advice`). Returns the paths
    confirmed (none: no new version)."""
    from modeler_project.brief_ops import edit_field

    with ws.editing(ArtifactKind.BRIEF, BRIEF_ID):
        version = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
        if version is None:
            return []
        brief = ProjectBrief.from_content(version.content)
        done = []
        for path in CARD_FIELDS:
            record = brief.get(path)
            if record.status is FieldStatus.DRAFTED and record.by == CODE and record.value not in (None, "", []):
                brief = edit_field(brief, path, status=FieldStatus.CONFIRMED, by=by,
                                   note="confirmed with the Data room's question card")
                done.append(path)
        if done:
            save_brief(ws, brief, actor=by, reason=f"confirmed with the Data room's question card: {', '.join(done)}")
    return done


__all__ = ["AGENCIES", "CARD_FIELDS", "CODE", "PRODUCT_ROLES", "Drafts", "RoomError", "Wanted", "agencies",
           "confirm_card_in_brief", "decided_food", "draft_brief_from_room", "draft_from_room", "drafts_from_room",
           "formulation_types", "match", "pass_four", "route_of", "wanted_scenarios", "writable"]
