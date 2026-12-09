"""The project's slot readiness, the one answer the room's slot map and Inputs' readiness both show (task T51; the owner's
decision 2026-12-09: the slot map is the single source of readiness, Inputs' readiness a view of the same gate).

The rules are the T11 gate's (`pbpk_domain.slots.gate.slot_verdicts`), never copied here; this module only says what the
project gives the gate (the owner's rulings on `docs/tasks/T18-readiness-disagreements.md`):
- the routes: the study records' (Inputs' study catalog); before any study record, the routes the room's products are
  given by, read from their own words (an oral product: the oral slots are required); `any` when no product is known;
- the questions: the effective applications (APP-03 and APP-04: ddi; APP-12: food_effect);
- the study-level slots (administration, events, individual, a formulation's release): read from each arm's study
  record and shown per arm, read only (writing them is T46);
- a fed arm with no meal named: the MAP gives it the plan's default meal template (`campaign.map.generate_map`'s, read
  from its signature, never restated), shown here and listed in the MAP as a default nobody chose.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict

from pbpk_domain import slots
from pbpk_domain.campaign.map import generate_map
from pbpk_domain.campaign.split import Demographics
from pbpk_domain.cpf.models import CPF
from pbpk_domain.slots.gate import SlotGate, SlotVerdict, gate_of, slot_verdicts
from pbpk_domain.slots.state import SlotState, State, slot_states

# The brief's application codes that make a slot's `required_when.questions` apply (DDI: APP-03 enzyme, APP-04
# transporter; food effect: APP-12)
SLOT_QUESTIONS = {"APP-03": "ddi", "APP-04": "ddi", "APP-12": "food_effect"}
# the meal template the MAP gives a fed study with no meal named (`generate_map`'s default: read, never restated)
DEFAULT_MEAL: str = inspect.signature(generate_map).parameters["meal_template"].default
WITHHELD = "withheld until the MAP is signed (D-15)"
_EMPTY = CPF(compound="none", version=1, parameters=())
_DISSOLVED = ("solution", "suspension")      # simulated as PK-Sim's Dissolved formulation: no release input


class ArmValue(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    arm: str                  # the study id
    value: str                # as shown; WITHHELD for a blinded study
    default: bool = False     # the value is a default nobody chose from the data (a PK-Sim or healthy-adult default)


class SlotReadiness(BaseModel):
    """One slot for this project: how the CPF or the study records fill it, and the gate's verdict."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: SlotState
    verdict: SlotVerdict
    arms: tuple[ArmValue, ...] = ()


class ProjectSlots(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    routes: tuple[str, ...]
    routes_from: str          # "study records", "the room's products", or "no product known: any route"
    questions: tuple[str, ...]
    slots: tuple[SlotReadiness, ...]
    meal_defaults: tuple[str, ...] = ()     # each fed arm the MAP gives DEFAULT_MEAL, by study id

    @property
    def gate(self) -> SlotGate:
        return gate_of(s.verdict for s in self.slots)

    @property
    def meal_lines(self) -> tuple[str, ...]:
        """What the MAP lists of the fed arms given the default meal (`meal_default_lines`)."""
        return _meal_lines(self.meal_defaults)


def _num(value: Any) -> str:
    return f"{value:g}" if isinstance(value, int | float) else str(value)


def _fed_default(row: dict[str, Any]) -> bool:
    return row.get("route") == "oral" and row.get("food_state") == "fed" and not row.get("meals")


def _demo(row: dict[str, Any], key: str, unit: str) -> tuple[str, bool] | None:
    """The arm's individual as the MAP simulates it (`study.demographics or DEFAULT_DEMOGRAPHICS`): the record's value, or
    the default it falls back to, said as one (None for a published individual: the model's own)."""
    demo = row.get("demographics") or {}
    if demo.get(key) is not None:
        return f"{_num(demo[key])}{f' {unit}' if unit else ''}", False
    if not demo:
        if row.get("published_individual"):
            return None
        if row.get("demographics_choice") == "healthy_adult_default":
            return "healthy adult default (chosen, D-29)", True
        return "not stated (the send waits for it, D-29)", True
    default = Demographics.model_fields[key].default
    if default is not None:
        return f"{_num(default)}{f' {unit}' if unit else ''} (the study record's default, not stated)", True
    return "PK-Sim's, from the population, age and sex", True


def _design(row: dict[str, Any]) -> str:
    return str(row.get("design") or "SD").upper()


def arm_value(slot_id: str, row: dict[str, Any]) -> tuple[str, bool] | None:
    """What one arm's study record holds for a study-level slot, as shown, and whether it is a default nobody chose from
    the data; None when the record does not hold it (or the slot does not apply to the arm)."""
    route, oral = row.get("route"), row.get("route") == "oral"
    match slot_id:
        case "administration.route":
            return (str(route), False) if route else None
        case "administration.dose":
            if row.get("dose_mg") is not None:
                return f"{_num(row['dose_mg'])} mg", False
            return (f"{_num(row['dose_per_kg'])} mg/kg", False) if row.get("dose_per_kg") is not None else None
        case "administration.infusion_time":
            minutes = row.get("infusion_time_min")
            return (f"{_num(minutes)} min", False) if route == "iv_infusion" and minutes is not None else None
        case "administration.number_of_doses":
            if _design(row) == "SD":
                return "1", False
            return (_num(row["n_doses"]), False) if row.get("n_doses") is not None else None
        case "administration.dosing_interval":
            hours = row.get("dosing_interval_h")
            return (f"{_num(hours)} h", False) if _design(row) == "MD" and hours is not None else None
        case "formulation.release":
            if not oral or not row.get("formulation"):
                return None
            if row["formulation"] in _DISSOLVED:
                return f"{row['formulation']}: dissolved, no release", False
            return str(row.get("formulation_name") or row["formulation"]), False
        case "events.meal_kind":
            if not oral:
                return None
            if meals := row.get("meals"):
                return ", ".join(dict.fromkeys(str(m.get("template") or m.get("name") or "") for m in meals)), False
            if _fed_default(row):
                return f"PK-Sim default: {DEFAULT_MEAL}", True
            return ("none (fasted)", False) if row.get("food_state") == "fasted" else None
        case "events.meal_time":
            meals = row.get("meals") or []
            times = [m["time_h"] for m in meals if m.get("time_h") is not None]
            return (", ".join(f"{_num(t)} h" for t in times), False) if oral and times else None
        case "events.coadministered_drug":
            return (str(row["co_medication"]), False) if row.get("co_medication") else ("none", False)
        case "individual.population":
            return _demo(row, "population", "")
        case "individual.age":
            return _demo(row, "age_years", "y")
        case "individual.weight":
            return _demo(row, "weight_kg", "kg")
        case "individual.height":
            return _demo(row, "height_cm", "cm")
        case "individual.number_of_subjects":
            return (_num(row["n"]), False) if row.get("n") is not None else None
        case "individual.proportion_of_females":      # the study's share for its population runs, when stated (T50)
            share = (row.get("demographics") or {}).get("proportion_of_females")
            return (f"{_num(share)} %", False) if share is not None else None
    return None       # species, ethnicity, a share not stated, the co-drug's dose and start: not on the record


def _arms(slot_id: str, rows: Sequence[dict[str, Any]], withheld: Callable[[str], bool]) -> tuple[ArmValue, ...]:
    out = []
    for row in rows:
        if (got := arm_value(slot_id, row)) is None:
            continue
        sid = str(row.get("study_id", ""))
        out.append(ArmValue(arm=sid, value=WITHHELD, default=False) if withheld(sid)
                   else ArmValue(arm=sid, value=got[0], default=got[1]))
    return tuple(out)


def _from_records(state: SlotState, arms: tuple[ArmValue, ...]) -> SlotState:
    """A study-level slot the CPF leaves empty or to PK-Sim, as each arm's study record fills it."""
    if not arms or state.state not in ("empty", "default"):
        return state
    shown = [a for a in arms if a.value != WITHHELD]
    said = "; ".join(f"{a.arm}: {a.value}" for a in arms)
    if not shown:      # every arm blinded (D-15): the state stands, the reason says why no value shows
        return state.model_copy(update={"reason": f"each arm's study record: {said}"})
    values = tuple(dict.fromkeys(a.value for a in shown))
    new: State = "default" if any(a.default for a in shown) else "matched"
    return state.model_copy(update={
        "state": new, "value": (values[0] if len(values) == 1 else values) if values else None, "unit": None,
        "source_ref": "study record", "reason": f"each arm's study record: {said}"})


def product_routes(products: Sequence[Any], names: Iterable[str]) -> tuple[str, ...]:
    """The routes the room's own products (`names`: the question card's) are given by, from their own words (their name
    and the files' name and dosage-form facts about them, `administration.product_words` and `route_of`): "oral", or both
    IV routes for an IV product whose words the record would still settle. A product of another drug (a DDI perpetrator,
    a comparator in a paper) is not read. Empty when no product says."""
    from modeler_project.dataroom.administration import product_words, route_of

    routes: list[str] = []
    for name in names:
        said = route_of(" ".join([name, *product_words(products, name)]))
        if said in ("oral", "both"):
            routes.append("oral")
        if said in ("iv", "both"):
            routes += ["iv_bolus", "iv_infusion"]
    return tuple(dict.fromkeys(routes))


def project_slots(cpf: CPF | None, rows: Sequence[dict[str, Any]], codes: Iterable[str], *,
                  products: Sequence[str] = (), withheld: Callable[[str], bool] = lambda _sid: False) -> ProjectSlots:
    """Every catalog slot for the project: its state (the CPF's, or each arm's study record for a study-level slot) and
    the gate's verdict for the project's routes and questions. `rows`: the study records (Inputs' study catalog);
    `products`: the routes of the room's products (`product_routes`), used only before any study record; `withheld`: a
    blinded study id, whose values are not shown (D-15)."""
    record_routes = [str(r["route"]) for r in rows if r.get("route")]
    if record_routes:
        routes, routes_from = tuple(dict.fromkeys(record_routes)), "study records"
    elif products:
        routes, routes_from = tuple(products), "the room's products"
    else:
        routes, routes_from = ("any",), "no product known: any route"
    questions = tuple(dict.fromkeys(q for c in codes if (q := SLOT_QUESTIONS.get(c))))
    cpf_ = cpf or _EMPTY
    catalog = slots.catalog()
    verdicts = slot_verdicts(cpf_, routes, questions, catalog)
    out = []
    for slot, state, verdict in zip(catalog.slots, slot_states(cpf_, catalog), verdicts, strict=True):
        # a study-level slot the CPF does not fill (a compound parameter, or a release the CPF holds, is the CPF's)
        study = verdict.verdict == "study_level" or not slot.cpf_keys
        arms = _arms(slot.id, rows, withheld) if study else ()
        out.append(SlotReadiness(state=_from_records(state, arms), verdict=verdict, arms=arms))
    meals = tuple(str(r.get("study_id", "")) for r in rows if _fed_default(r))
    return ProjectSlots(routes=routes, routes_from=routes_from, questions=questions, slots=tuple(out), meal_defaults=meals)


def meal_default_lines(rows: Sequence[dict[str, Any]]) -> tuple[str, ...]:
    """What the MAP names of the fed arms with no meal named: the default template it gives them, nobody's choice."""
    return _meal_lines([str(r.get("study_id", "")) for r in rows if _fed_default(r)])


def _meal_lines(fed: Sequence[str]) -> tuple[str, ...]:
    if not fed:
        return ()
    return (f"Meal kind: {', '.join(fed)} fed, no meal named in the data; the PK-Sim default {DEFAULT_MEAL} is used",)


def room_product_routes(ws: Any) -> tuple[str, ...]:
    """`product_routes` of the project's Data room (none when it has no files)."""
    from modeler_project.dataroom import DataRoomStore, room_view

    room = DataRoomStore(ws)
    if not room.available or not room.files():
        return ()
    view = room_view(room)
    return product_routes(view.products, [p.name for p in (view.question.products if view.question else ())])


def workspace_slots(ws: Any, withheld: Callable[[str], bool] = lambda _sid: False) -> ProjectSlots:
    """`project_slots` for a project as it stands: its CPF and study catalog (Inputs' latest assembly, none before it),
    its effective applications (the brief's, else the room's confirmed card) and, before any study record, the routes
    of the room's products. A project with no brief and no assembly still has its gaps."""
    from modeler_project.artifacts import ArtifactKind
    from modeler_project.brief import ProjectBrief
    from modeler_project.inputs import catalog_rows, current_cpf
    from modeler_project.plan import effective_applications
    from modeler_project.room_basis import room_basis

    rows = catalog_rows(ws)
    brief_version = ws.latest(ArtifactKind.BRIEF, "main")
    brief = ProjectBrief.from_content(brief_version.content) if brief_version else None
    codes = effective_applications(brief, room_basis(ws, full=False))[0]
    products = () if any(r.get("route") for r in rows) else room_product_routes(ws)
    return project_slots(current_cpf(ws), rows, codes, products=products, withheld=withheld)
