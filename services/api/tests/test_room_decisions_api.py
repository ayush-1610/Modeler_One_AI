"""P6 (the note 2026-11-30 §3.7, §6): the Data room's answer lists the brief items a room decision leaves open, naming both
people, and the routes that decide and settle them, on the synthetic delivery (the made-up Exampleamide; never client
data). No AI model is called."""

from __future__ import annotations

import threading
import time
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from modeler_api import dataroom_api, project_api, room_cache
from modeler_api.auth import get_verifier
from modeler_api.main import app
from modeler_project import FileProjectStore, Workspace
from modeler_project.brief import Citation, FieldStatus, ProjectBrief
from modeler_project.brief_from_room import CODE, decided_food, match, wanted_scenarios
from modeler_project.brief_ops import BRIEF_ID, agent_set, edit_field, save_brief
from modeler_project.dataroom import DataRoomStore, room_view, synthetic
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.synthetic import QUESTION, REF, TEST, delivery_zip, seed
from modeler_project.members import Memberships
from modeler_project.room_basis import arms_of, chip_citation
from modeler_project.room_decisions import picks, place, project_decision
from modeler_project.steps import start_problems
from modeler_project.workspace import ArtifactKind

pytestmark = pytest.mark.req("T-41", "T-47", "T-50")
H = {"Authorization": "Bearer t"}
_AGENT = {"agent": "A8", "model": "recorded", "prompt": "synthetic"}
# the synthetic card, its approach also naming the food effect: it offers both applications, each alone, and none
BOTH = QUESTION.model_copy(update={"approach": "PBBM, and the food effect"})
APP, F0, F1 = "qoi.applications", "scenarios[0].food_state", "scenarios[1].food_state"
EDITED, CONFIRMED = FieldStatus.EDITED, FieldStatus.CONFIRMED
# the meal line of the room whose food is suggested fed (a high-fat breakfast before the dose)
BREAKFAST = "A high-fat breakfast was served before dosing."


class FakeVerifier:
    """u1, "Dev User"; a test changes the roles, the step-up and who is signed in (`sub`)."""

    roles: tuple[str, ...] = ("modeler-curator",)
    step_up = True
    sub = "u1"

    def verify(self, token):
        return {"sub": self.sub, "name": "Dev User", "tenant_id": "t1", "realm_access": {"roles": list(self.roles)},
                "projects": ["*"], "acr": "loa2" if self.step_up else "loa1", "auth_time": int(time.time())}


@pytest.fixture
def client(tmp_path, monkeypatch):
    store = FileProjectStore(tmp_path)
    monkeypatch.setenv("MODELER_READ_ROOT", str(tmp_path))
    monkeypatch.delenv("MODELER_LLM_PROVIDER", raising=False)
    monkeypatch.setattr(dataroom_api, "record_signature", lambda settings, tenant, signature: None)
    from modeler_api.config import reload_settings

    reload_settings()
    verifier = FakeVerifier()
    app.dependency_overrides[get_verifier] = lambda: verifier
    app.dependency_overrides[project_api.get_project_store] = lambda: store
    c = TestClient(app)
    c.verifier = verifier                       # type: ignore[attr-defined]
    yield c, store
    app.dependency_overrides.clear()
    reload_settings()


def _project(c: TestClient) -> str:
    started = c.post("/api/v1/projects:initiate", headers=H, data={"drug_name": "Exampleamide", "extract": "false",
                                                                    "context": "A reformulated tablet for a client."})
    assert started.status_code == 201, started.text
    return started.json()["data"]["project_id"]


def _food_room(store: DataRoomStore, monkeypatch, *, meal_times: str | None = None, meal: str | None = None,
               confirmed: bool = True) -> DataRoomStore:
    """The synthetic room with its synopsis not stating the fasting (so the food state is a decision), its meal times
    reworded to `meal_times` and a `meal` line added when given (test_room_decisions.py's `_food_room`, copied)."""
    lines = list(synthetic.SYNOPSIS)
    if meal_times is not None:
        lines[6] = f"Standardised meals were served at {meal_times} after dosing."
    if meal is not None:
        lines.append(meal)
    monkeypatch.setattr(synthetic, "SYNOPSIS", tuple(lines))
    store.add_upload("delivery.zip", delivery_zip(), by="u1")
    read_uploads(store, use_ocr=False, workers=1)
    seed(store, confirmed=confirmed)
    syn = next(f for f in store.files() if f.path.endswith("EX-01 synopsis.pdf"))
    ext = next(e for e in store.extractions() if e.file == syn.path)
    facts = []
    for fact in ext.facts:
        if fact.field == "study.fasting":
            continue
        if fact.field == "study.meal_times" and meal_times is not None:
            fact = fact.model_copy(update={"value": meal_times, "quote": lines[6]})
        facts.append(fact)
    if meal is not None:
        facts.append(synthetic._quote("study.meal_composition", "high-fat breakfast", meal, subject="EX-01"))
    store.put_extraction(ext.model_copy(update={"facts": facts}), syn.sha256, agent=_AGENT)
    return store


def _room(store: FileProjectStore, pid: str, monkeypatch, *, food: bool = False, meal_times: str | None = None,
          meal: str | None = None, confirmed: bool = True, card=None) -> DataRoomStore:
    """The project's room on the synthetic delivery. `food=True`: its food state is a decision (`_food_room`). `card`
    replaces the question card (BOTH offers the food effect, which the synthetic card does not)."""
    room = DataRoomStore(Workspace(store, "t1", pid))
    if food:
        _food_room(room, monkeypatch, meal_times=meal_times, meal=meal, confirmed=confirmed)
    else:
        room.add_upload("delivery.zip", delivery_zip(), by="u1")
        read_uploads(room, use_ocr=False, workers=1)
        seed(room, confirmed=confirmed)
    if card is not None:
        room.set_question(card, by="u1", confirmed=confirmed, reason="the card also names the food effect")
    return room


def _head(store: FileProjectStore, pid: str) -> ProjectBrief:
    version = Workspace(store, "t1", pid).latest(ArtifactKind.BRIEF, BRIEF_ID)
    assert version is not None
    return ProjectBrief.from_content(version.content)


def _put(c: TestClient, pid: str, *changes: dict):
    return c.put(f"/api/v1/projects/{pid}/brief", headers=H, json={"changes": list(changes)})


def _items(c: TestClient, pid: str) -> dict[str, dict]:
    """The P6 kinds of the room's Needs you, by id."""
    needs = c.get(f"/api/v1/projects/{pid}/dataroom", headers=H).json()["data"]["needs_you"]
    return {n["id"]: n for n in needs if n["kind"] in ("not_in_brief", "two_values")}


def _people(store: FileProjectStore, names: dict[str, str]) -> None:
    for subject, name in names.items():
        Memberships(store.root, "t1", store.audit("t1")).remember(subject, name)


def test_the_two_value_item_names_both_people(client, monkeypatch):
    c, store = client
    pid = _project(c)
    room = _room(store, pid, monkeypatch, card=BOTH)         # the synthetic card does not offer the food effect; BOTH does
    assert _put(c, pid, {"path": "qoi.applications", "status": "EDITED", "value": ["APP-05"]}).status_code == 200
    _people(store, {"u2": "Dr Second Modeller"})                  # the tenant's people list (Memberships)
    room.decide("applications", "food_effect", by="u2", reason="the food effect")
    item = _items(c, pid)["brief:applications:qoi.applications"]
    assert item["kind"] == "two_values" and item["takes"] == ["room", "start"] and len(item["seen"]) == 64
    sides = {v["side"]: v for v in item["values"]}
    assert (sides["start"]["value"], sides["start"]["by"]) == ("APP-05 pharmacogenomics", "Dev User")
    assert (sides["room"]["value"], sides["room"]["by"]) == ("APP-12 food effect", "Dr Second Modeller")
    room.decide("applications", "food_effect", by="u9", reason="the food effect")   # u9 is in no people list
    sides = {v["side"]: v for v in _items(c, pid)["brief:applications:qoi.applications"]["values"]}
    assert (sides["start"]["by"], sides["room"]["by"]) == ("Dev User", "u9")
    ids = [n["id"] for n in c.get(f"/api/v1/projects/{pid}/dataroom", headers=H).json()["data"]["needs_you"]]
    assert ids.index("brief:applications:qoi.applications") == (ids.index("question") + 1 if "question" in ids else 0)


@pytest.mark.parametrize("brief", ["an item open", "no brief"])
def test_reading_the_room_and_what_it_would_send_writes_nothing(client, monkeypatch, brief):
    """The note §3.6, §3.7: GET the room and GET its publication read P6's items and write nothing, no brief version and
    no decisions row, while a two-value item is open; and in a project with no brief, which gets none."""
    c, store = client
    pid = _project(c) if brief == "an item open" else "p-no-brief"
    room = _room(store, pid, monkeypatch, card=BOTH)
    if brief == "an item open":
        _card(c, pid)
        assert _put(c, pid, {"path": APP, "status": "EDITED", "value": ["APP-05"]}).status_code == 200
    room.decide("applications", "food_effect", by="u2", reason="the food effect")     # Start keeps APP-05: two values
    ws = Workspace(store, "t1", pid)
    head, rows = ws.latest(ArtifactKind.BRIEF, BRIEF_ID), room.decisions()
    assert (head is None) == (brief == "no brief")
    version = head.version if head is not None else None
    for _ in range(2):
        shown = c.get(f"/api/v1/projects/{pid}/dataroom", headers=H)
        plan = c.get(f"/api/v1/projects/{pid}/dataroom/publication", headers=H)
        assert shown.status_code == plan.status_code == 200, (shown.text, plan.text)
        ids = [n["id"] for n in shown.json()["data"]["needs_you"] if n["kind"] in ("not_in_brief", "two_values")]
        blocked = " · ".join(plan.json()["data"]["blocked"])
        if head is None:
            assert ids == [] and "the brief and the room's decisions differ" not in blocked
        else:
            assert ids == [f"brief:applications:{APP}"] and "the brief and the room's decisions differ" in blocked
    after = ws.latest(ArtifactKind.BRIEF, BRIEF_ID)
    assert (after.version if after is not None else None) == version         # no brief version (and no brief made)
    assert room.decisions() == rows                                            # no decisions row


# --- the decide route projects the person's choice (the note §3.7, exit tests 1-3, 5, 6, 9, 12, 19, 20, 28, 30, 31) ------


def _decide(c: TestClient, pid: str, decision: str, chosen: str, reason: str = ""):
    return c.post(f"/api/v1/projects/{pid}/dataroom/decisions/{quote(decision)}", headers=H,
                  json={"chosen": chosen, "reason": reason})


def _save(store: FileProjectStore, pid: str, brief: ProjectBrief, *, actor: str, reason: str) -> None:
    ws = Workspace(store, "t1", pid)
    with ws.editing(ArtifactKind.BRIEF, BRIEF_ID):
        save_brief(ws, brief, actor=actor, reason=reason)


def _start_draft(store: FileProjectStore, pid: str) -> None:
    """S0 as Start drafts it from a proposal: oral, 100 mg and fasted, each DRAFTED by `code:start-reading`, the food
    citing the proposal's "after an overnight fast"; no studies (test_room_decisions.py's `_start_draft`)."""
    fast = Citation(doc_sha256="c" * 64, page=1, quote="after an overnight fast")
    brief = _head(store, pid)
    for sub, value, cites in (("route", "oral", ()), ("dose", 100, ()), ("food_state", "fasted", (fast,))):
        brief = agent_set(brief, f"scenarios[0].{sub}", value=value, unit=None, citations=cites, status=FieldStatus.DRAFTED,
                          confidence=None, by="code:start-reading")
    _save(store, pid, brief, actor="code:start-reading", reason="read by code from the proposal")


def _card(c: TestClient, pid: str) -> None:
    """The room's question card confirmed through its route, which drafts Start's brief and confirms the card there."""
    card = c.get(f"/api/v1/projects/{pid}/dataroom", headers=H).json()["data"]["question"]
    done = c.put(f"/api/v1/projects/{pid}/dataroom/question", headers=H, json={"card": card, "confirmed": True,
                                                                              "reason": "as read"})
    assert done.status_code == 200, done.text


# what a person fills on Start to finish it, as test_steps.py's SHORT (never the applications or a food state)
_FILLS = {"qoi.text": "Exposure of the 100 mg tablets", "qoi.context_of_use": "A virtual bioequivalence check",
          "drug.modality": "small_molecule", "scope.pbpk_model": "full", "scope.site_of_action": "systemic",
          "scope.formulation_types": ["ir_tablet"], "m15.influence": "the team's own decision rests on the model",
          "m15.consequence": "a wrong decision changes the exposure of the patients who take it"}
_RATINGS = ("low", "medium", "high")
_CONFIRM = ("confirm the draft, or change it", "confirm the proposal's words, or change them")


def _risk(fields: dict) -> dict[str, dict]:
    """The ICH M15 ratings taken as the intake suggests them (else low), the higher as the tier, and its reason confirmed
    (or written) when they differ."""
    rated = {d: (fields.get(f"m15.{d}_suggested") or {}).get("value") or "low" for d in ("influence", "consequence")}
    out = {f"m15.{d}_rating": {"path": f"m15.{d}_rating", "status": "EDITED", "value": r} for d, r in rated.items()}
    out["acceptance.tier"] = {"path": "acceptance.tier", "status": "EDITED", "value": max(rated.values(), key=_RATINGS.index)}
    if len(set(rated.values())) > 1:
        why = fields.get("m15.risk_justification") or {}
        out["m15.risk_justification"] = ({"path": "m15.risk_justification", "status": "CONFIRMED"}
                                         if why.get("status") == "DRAFTED" and why.get("value") else
                                         {"path": "m15.risk_justification", "status": "EDITED",
                                          "value": "the team's decision rests on the model"})
    return out


def _finish_start(c: TestClient, pid: str) -> None:
    """Start finished as a person would (test_steps.py's SHORT): each draft `start_issues` names confirmed, each empty
    field it names filled, and a route oral and a dose of 100 for a scenario that lacks them when no scenario has a route.
    Never `qoi.applications` or a food state, so a send that passes shows P6's write."""
    url = f"/api/v1/projects/{pid}/brief"
    for _ in range(4):
        data = c.get(url, headers=H).json()["data"]
        issues = [i for i in data["start"]["issues"] if i["path"] != APP and not i["path"].endswith(".food_state")]
        if not issues:
            return
        changes: dict[str, dict] = {}
        for issue in issues:
            path, message = issue["path"], issue["message"]
            if message.endswith(_CONFIRM):
                changes[path] = {"path": path, "status": "CONFIRMED"}
            elif path in _FILLS:
                changes[path] = {"path": path, "status": "EDITED", "value": _FILLS[path]}
            elif path == "acceptance.tier":
                changes |= _risk(data["brief"]["fields"])
            elif path == "scenarios" and message.endswith("not set yet"):
                for i, item in enumerate(data["brief"]["groups"].get("scenarios") or [{}]):
                    for sub, value in (("route", "oral"), ("dose", 100)):
                        if (item.get(sub) or {}).get("value") in (None, ""):
                            changes[f"scenarios[{i}].{sub}"] = {"path": f"scenarios[{i}].{sub}", "status": "EDITED",
                                                                "value": value}
            else:
                raise AssertionError(f"Start asks for what this helper does not fill: {issue}")
        done = _put(c, pid, *changes.values())
        assert done.status_code == 200, done.text
    raise AssertionError(f"Start is not finished: {data['start']['issues']}")


def _confirm_stated_food(c: TestClient, pid: str) -> None:
    """The synthetic synopsis states EX-01's food, so no room decision is projected there: a person confirms the room's
    food drafts on Start (a document-stated draft counts in `start_issues` by design, plan revision 2.9). `_finish_start`
    never does, so in the food room a passing send shows P6's write."""
    assert _put(c, pid, {"path": F0, "status": "CONFIRMED"}, {"path": F1, "status": "CONFIRMED"}).status_code == 200


def _send(c: TestClient, pid: str):
    """Every other decision still waiting taken as suggested, through the route, then "Send to the model", signed with
    the step-up (the verifier's, as test_dataroom_api.py:162 sets it up)."""
    for _ in range(4):
        waiting = [d for d in c.get(f"/api/v1/projects/{pid}/dataroom", headers=H).json()["data"]["decisions"]
                   if not d["chosen"]]
        for d in waiting:
            made = _decide(c, pid, d["id"], d["suggested"])
            assert made.status_code == 200, made.text
        if not waiting:
            break
    return c.post(f"/api/v1/projects/{pid}/dataroom/publish", headers=H, json={"reason": "inputs confirmed"})


def _from_room(c: TestClient, pid: str) -> dict:
    """`POST brief:from-dataroom`: the room's draft again, as Start's button asks for it."""
    again = c.post(f"/api/v1/projects/{pid}/brief:from-dataroom", headers=H)
    assert again.status_code == 200, again.text
    return again.json()["data"]


def _version(store: FileProjectStore, pid: str) -> int:
    version = Workspace(store, "t1", pid).latest(ArtifactKind.BRIEF, BRIEF_ID)
    assert version is not None
    return version.version


def _meal_cites(room: DataRoomStore) -> tuple[Citation, ...]:
    """The food decision's evidence as citations: the meal chip's."""
    food = next(d for d in room_view(room).decisions if d.id == "food:EX-01")
    return tuple(cite for chip in food.evidence if (cite := chip_citation(chip)) is not None)


def test_start_count_does_not_grow_after_a_room_decision(client, monkeypatch):
    c, store = client
    pid = _project(c)
    _room(store, pid, monkeypatch, food=True)
    _start_draft(store, pid)                    # Start's draft first
    _card(c, pid)                               # the card confirmed and drafted
    before = start_problems(_head(store, pid))
    n = len(_head(store, pid).groups["scenarios"])
    assert _decide(c, pid, "applications", "pbbm_bridging_vbe").status_code == 200
    after = start_problems(_head(store, pid))
    assert len(after) < len(before) and not any(p.startswith("Applications") for p in after)
    assert _decide(c, pid, "food:EX-01", "fasted").status_code == 200
    last = start_problems(_head(store, pid))
    assert len(last) < len(after) and not any("food state" in p for p in last) and len(_head(store, pid).groups["scenarios"]) == n


def test_the_applications_decision_changed_twice_once_after_a_send_reaches_the_brief_both_times(client, monkeypatch):
    c, store = client
    pid = _project(c)
    _room(store, pid, monkeypatch, card=BOTH)                # the synthetic card does not offer the food effect; BOTH does
    _card(c, pid)
    assert _decide(c, pid, "applications", "food_effect", "the food effect only").status_code == 200
    record = _head(store, pid).get(APP)
    assert (record.value, record.status, record.by, record.decision, record.citations) == (
        ["APP-12 food effect"], EDITED, "u1", "applications", ())
    _confirm_stated_food(c, pid)
    _finish_start(c, pid)
    sent = _send(c, pid)
    assert sent.status_code == 200, sent.text
    assert _decide(c, pid, "applications", "pbbm_bridging_vbe", "the bridging only").status_code == 200
    record = _head(store, pid).get(APP)
    assert (record.value, record.status, record.by, record.decision, record.citations) == (
        ["APP-11 absorption and formulation", "APP-14 virtual bioequivalence"], EDITED, "u1", "applications", ())


def test_a_food_decision_reaches_the_scenario_as_that_persons_value(client, monkeypatch):
    c, store = client
    pid = _project(c)
    room = _room(store, pid, monkeypatch, food=True)
    _card(c, pid)
    head = _head(store, pid)
    assert [(head.get(f).value, head.get(f).status, head.get(f).by) for f in (F0, F1)] == [
        ("fasted", FieldStatus.DRAFTED, CODE)] * 2
    assert all(head.get(f"scenarios[{i}].studies").value == ["EX-01"] for i in (0, 1))
    cites = _meal_cites(room)
    assert cites and cites[0].quote == "Standardised meals were served at 4 h and 10 h after dosing."
    # fed over the room's draft, then fasted over that projection: EDITED both times (§4: its own earlier projection,
    # another value, is EDITED)
    for chosen, reason in (("fed", "the protocol says fed"), ("fasted", "")):
        assert _decide(c, pid, "food:EX-01", chosen, reason).status_code == 200
        head = _head(store, pid)
        for f in (F0, F1):
            record = head.get(f)
            assert (record.value, record.status, record.by, record.decision, record.citations) == (
                chosen, EDITED, "u1", "food:EX-01", cites)
        assert not any("food state" in p for p in start_problems(head)) and len(head.groups["scenarios"]) == 2
    # fasted over the room's fasted draft (another project): CONFIRMED, as that person's
    pid = _project(c)
    room = _room(store, pid, monkeypatch, food=True)
    _card(c, pid)
    assert _decide(c, pid, "food:EX-01", "fasted").status_code == 200
    head = _head(store, pid)
    for f in (F0, F1):
        record = head.get(f)
        assert (record.value, record.status, record.by, record.decision, record.citations) == (
            "fasted", CONFIRMED, "u1", "food:EX-01", _meal_cites(room))
    assert not any("food state" in p for p in start_problems(head))


def test_a_send_after_an_applications_decision_returns_200_and_the_applications_stay_confirmed(client, monkeypatch):
    c, store = client
    pid = _project(c)
    _room(store, pid, monkeypatch)
    _card(c, pid)
    assert _head(store, pid).get(APP).status is FieldStatus.DRAFTED           # the card drafted it
    assert _decide(c, pid, "applications", "pbbm_bridging_vbe").status_code == 200
    record = _head(store, pid).get(APP)
    assert (record.status, record.citations, record.decision, record.by) == (CONFIRMED, (), "applications", "u1")
    _confirm_stated_food(c, pid)
    _finish_start(c, pid)
    sent = _send(c, pid)
    assert sent.status_code == 200, sent.text
    assert _head(store, pid).get(APP) == record                              # after the post-send draft too
    again = _from_room(c, pid)
    assert APP not in again["drafted"] and APP not in again["kept"]


def test_none_of_these_sends_with_app_01_and_so_does_not_applicable_on_start(client, monkeypatch):
    c, store = client
    pid = _project(c)
    _room(store, pid, monkeypatch)
    _card(c, pid)
    assert _decide(c, pid, "applications", "none", "the core items only").status_code == 200
    record = _head(store, pid).get(APP)
    assert (record.value, record.status, record.decision, record.by) == (
        ["APP-01 model build and verification"], EDITED, "applications", "u1")              # never NOT_APPLICABLE
    _confirm_stated_food(c, pid)
    _finish_start(c, pid)
    sent = _send(c, pid)
    assert sent.status_code == 200, sent.text
    assert _head(store, pid).get(APP) == record
    # Start's "not applicable" first: the room's "None of these" says the same (the core items only), so nothing is written
    pid = _project(c)
    _room(store, pid, monkeypatch)
    assert _put(c, pid, {"path": APP, "status": "NOT_APPLICABLE"}).status_code == 200
    _card(c, pid)
    version = _version(store, pid)
    assert _decide(c, pid, "applications", "none", "the core items only").status_code == 200
    assert _version(store, pid) == version and _items(c, pid) == {}
    record = _head(store, pid).get(APP)
    assert (record.status, record.by, record.decision) == (FieldStatus.NOT_APPLICABLE, "u1", None)
    _confirm_stated_food(c, pid)
    _finish_start(c, pid)
    sent = _send(c, pid)
    assert sent.status_code == 200, sent.text


@pytest.mark.parametrize("draft", ["room", "start"])
def test_the_other_option_over_the_suggestions_draft_leaves_one_scenario_per_arm_and_sends(client, monkeypatch, draft):
    c, store = client
    pid = _project(c)
    room = _room(store, pid, monkeypatch, food=True)
    if draft == "room":
        _card(c, pid)                           # the room's draft: S0 and S1 of EX-01, fasted as suggested
    else:
        _start_draft(store, pid)                # the card confirmed in the store, not drafted; the proposal names fasted
    assert _decide(c, pid, "food:EX-01", "fed", "the protocol says fed").status_code == 200
    head = _head(store, pid)
    assert len(head.groups["scenarios"]) == 2                               # one scenario per arm:
    view = room_view(room)
    arms = arms_of(view)
    decided = decided_food(arms, view.decisions)
    wanted = wanted_scenarios(arms, decided=decided)
    assert len(wanted) == 2 and set(match(head, wanted, decided=decided)) == {0, 1}     # each arm takes its own
    for i in (0, 1):
        record = head.get(f"scenarios[{i}].food_state")
        assert (record.value, record.status, record.by, record.decision) == ("fed", EDITED, "u1", "food:EX-01")
        assert head.get(f"scenarios[{i}].studies").value == ["EX-01"]
    assert not any("food state" in p for p in start_problems(head))
    _finish_start(c, pid)                       # the drafted route and dose confirmed: the room's documents state them
    sent = _send(c, pid)
    assert sent.status_code == 200, sent.text


def test_the_post_send_draft_adds_no_scenario_after_a_food_decision_changed(client, monkeypatch):
    c, store = client
    pid = _project(c)
    _room(store, pid, monkeypatch, food=True)
    _card(c, pid)
    assert _decide(c, pid, "food:EX-01", "fasted").status_code == 200
    _finish_start(c, pid)
    sent = _send(c, pid)
    assert sent.status_code == 200, sent.text
    assert _decide(c, pid, "food:EX-01", "fed", "the protocol says fed").status_code == 200     # after the send
    head = _head(store, pid)
    assert [head.get(f).value for f in (F0, F1)] == ["fed", "fed"]
    again = _from_room(c, pid)                  # the sent snapshot (fasted) drafted again
    assert not any(p.startswith("scenarios[2]") for p in again["drafted"]) and not {F0, F1} & set(again["kept"])
    head = _head(store, pid)
    assert len(head.groups["scenarios"]) == 2 and [head.get(f).value for f in (F0, F1)] == ["fed", "fed"]


def test_a_decide_on_a_file_store_finishes_within_a_timeout(client, monkeypatch):
    c, store = client
    pid = _project(c)
    _room(store, pid, monkeypatch, food=True)
    _card(c, pid)
    answers = []
    decide = threading.Thread(target=lambda: answers.append(_decide(c, pid, "food:EX-01", "fed", "the protocol says fed")),
                              daemon=True)
    decide.start()
    decide.join(timeout=30)                     # a nested brief lock would hang it (test_dataroom.py:377 joins one so)
    assert not decide.is_alive() and [a.status_code for a in answers] == [200]
    assert [_head(store, pid).get(f).value for f in (F0, F1)] == ["fed", "fed"]


def test_decide_and_request_edit_read_the_room_fresh(client, monkeypatch):
    c, store = client
    monkeypatch.setattr(room_cache, "_stamp", lambda base: "same")       # the cached room is never assembled again
    pid = _project(c)
    room = DataRoomStore(Workspace(store, "t1", pid))
    room.add_upload("delivery.zip", delivery_zip(), by="u1")
    read_uploads(room, use_ocr=False, workers=1)
    cached = c.get(f"/api/v1/projects/{pid}/dataroom", headers=H).json()["data"]
    assert cached["question"] is None and cached["decisions"] == []
    seed(room, confirmed=True)
    assert c.get(f"/api/v1/projects/{pid}/dataroom", headers=H).json()["data"]["decisions"] == []   # still the cached view
    decided = _decide(c, pid, "applications", "pbbm_bridging_vbe")
    assert decided.status_code == 200, decided.text
    request = next(r.id for r in room_view(room).requests if r.id not in {q["id"] for q in cached["requests"]})
    listed = c.get(f"/api/v1/projects/{pid}/dataroom", headers=H).json()["data"]["requests"]
    assert request not in {q["id"] for q in listed}                         # a request only the fresh read finds
    edited = c.patch(f"/api/v1/projects/{pid}/dataroom/requests/{request}", headers=H, json={"status": "not_needed"})
    assert edited.status_code == 200, edited.text


def test_a_start_edit_of_the_dose_keeps_the_scenario_a_target(client, monkeypatch):
    c, store = client
    pid = _project(c)
    _room(store, pid, monkeypatch, food=True)
    _card(c, pid)                               # the room's draft first
    assert _put(c, pid, {"path": "scenarios[0].dose", "status": "EDITED", "value": 50}).status_code == 200
    for chosen, reason in (("fed", "the protocol says fed"), ("fasted", "")):
        assert _decide(c, pid, "food:EX-01", chosen, reason).status_code == 200
        head = _head(store, pid)
        assert len(head.groups["scenarios"]) == 2
        for f in (F0, F1):
            record = head.get(f)
            assert (record.value, record.status, record.by, record.decision) == (chosen, EDITED, "u1", "food:EX-01")
    _finish_start(c, pid)
    sent = _send(c, pid)
    assert sent.status_code == 200, sent.text
    assert len(_head(store, pid).groups["scenarios"]) == 2                 # after the post-send draft
    again = _from_room(c, pid)
    assert "scenarios[0].dose" in again["kept"] and not any(p.startswith("scenarios[2]") for p in again["drafted"])
    head = _head(store, pid)
    assert len(head.groups["scenarios"]) == 2 and head.value("scenarios[0].dose") == 50


@pytest.mark.parametrize("by", ["start", "a1"])
def test_a_persons_own_scenario_is_never_taken_as_a_duplicate(client, monkeypatch, by):
    c, store = client
    pid = _project(c)
    _room(store, pid, monkeypatch, food=True)
    _card(c, pid)                               # the room's draft first: S0 and S1 of EX-01
    assert _decide(c, pid, "food:EX-01", "fasted").status_code == 200
    # a person adds a food-effect prediction: an oral scenario at B's dose, fed (typed on Start, or recorded by A1)
    typed = [{"path": "scenarios[2].route", "status": "EDITED", "value": "oral"},
             {"path": "scenarios[2].dose", "status": "EDITED", "value": 100}]
    if by == "start":
        typed.append({"path": "scenarios[2].food_state", "status": "EDITED", "value": "fed"})
    assert _put(c, pid, *typed).status_code == 200
    if by == "a1":
        said = Citation(doc_sha256="e" * 64, page=2, quote="a food-effect prediction for the 100 mg tablet")
        _save(store, pid, agent_set(_head(store, pid), "scenarios[2].food_state", value="fed", unit=None, citations=(said,),
                                    status=FieldStatus.EXTRACTED, confidence=None, by="agent:A1"),
              actor="agent:A1", reason="recorded from the proposal")
    s2 = _head(store, pid).groups["scenarios"][2]
    assert _items(c, pid) == {}
    _finish_start(c, pid)
    sent = _send(c, pid)
    assert sent.status_code == 200, sent.text
    head = _head(store, pid)
    assert head.groups["scenarios"][2] == s2 and head.get("scenarios[2].studies").value in (None, [])
    assert len(head.groups["scenarios"]) == 3


def _two_scenarios(c: TestClient, store: FileProjectStore, pid: str, by: str) -> Citation | None:
    """S0 fasted and S1 fed, both oral, 100 mg of Refamide 100 mg, with no studies (a brief from before P6): typed on
    Start (EDITED by u1), or recorded by A1 (EXTRACTED, each quoted). Returns A1's quote of S1's food."""
    foods = ("fasted", "fed")
    rows = [(i, sub, value) for i, food in enumerate(foods)
            for sub, value in (("route", "oral"), ("dose", 100), ("product", "Refamide 100 mg"), ("food_state", food))]
    if by == "start":
        assert _put(c, pid, *[{"path": f"scenarios[{i}].{sub}", "status": "EDITED", "value": v} for i, sub, v in rows]
                    ).status_code == 200
        return None
    brief = _head(store, pid)
    for i, sub, value in rows:
        said = Citation(doc_sha256="d" * 64, page=1, quote=f"Refamide 100 mg taken by mouth, {foods[i]}")
        brief = agent_set(brief, f"scenarios[{i}].{sub}", value=value, unit=None, citations=(said,),
                          status=FieldStatus.EXTRACTED, confidence=None, by="agent:A1")
    _save(store, pid, brief, actor="agent:A1", reason="recorded from the proposal")
    return brief.get(F1).citations[0]


@pytest.mark.parametrize("card", ["before", "after"])
@pytest.mark.parametrize("how", ["choice", "suggestion"])
@pytest.mark.parametrize("by", ["start", "a1"])
def test_a_decided_study_takes_the_scenario_of_its_food(client, monkeypatch, by, how, card):
    c, store = client
    pid = _project(c)
    # fed by a choice (suggested fasted), or by taking the fed suggestion (a high-fat breakfast before the dose)
    room = _room(store, pid, monkeypatch, food=True, meal=BREAKFAST if how == "suggestion" else None)
    said = _two_scenarios(c, store, pid, by)
    if card == "before":
        _card(c, pid)
    before = _head(store, pid)
    s0 = before.groups["scenarios"][0]
    assert _decide(c, pid, "food:EX-01", "fed", "" if how == "suggestion" else "the protocol says fed").status_code == 200
    if card == "after":
        _card(c, pid)
    view = room_view(room)
    (pick,) = picks(view, only={"food:EX-01"})
    if by == "a1":                              # A1's fed is the choice: CONFIRMED, its quote kept, no decision id
        (p1,) = [p for p in place(before, pick, view) if p.path == F1]
        assert (p1.state, p1.status, p1.citations, p1.stamp) == ("write", CONFIRMED, None, False)
    head = _head(store, pid)
    assert _items(c, pid) == {}
    placed = {p.path: p.state for p in place(head, pick, view)}
    assert placed[F1] == "in_brief" and not any(p.startswith("scenarios[0].") for p in placed)
    record = head.get(F1)
    if by == "a1":
        assert (record.value, record.status, record.by, record.citations, record.decision) == (
            "fed", CONFIRMED, "u1", (said,), None)
    else:
        assert (record.value, record.status, record.by, record.decision) == ("fed", EDITED, "u1", None)
    assert head.groups["scenarios"][0] == s0 and head.get("scenarios[0].studies").value in (None, [])
    assert head.get("scenarios[1].studies").value in (None, [])
    (b,) = [i for i in range(len(head.groups["scenarios"])) if head.get(f"scenarios[{i}].product").value == "Exampleamide 100 mg"]
    assert b == 2 and len(head.groups["scenarios"]) == 3                   # S0, S1 and B's own: exactly three
    assert head.get(f"scenarios[{b}].studies").value == ["EX-01"] and head.get(f"scenarios[{b}].food_state").value == "fed"
    _finish_start(c, pid)
    sent = _send(c, pid)
    assert sent.status_code == 200, sent.text
    # EX-01 then changed to fasted: arm A takes S0, again with no item; S1 keeps fed (A1's, with its quote)
    assert _decide(c, pid, "food:EX-01", "fasted", "the protocol says fasted" if how == "suggestion" else "").status_code == 200
    view, head = room_view(room), _head(store, pid)
    (pick,) = picks(view, only={"food:EX-01"})
    placed = {p.path: p.state for p in place(head, pick, view)}
    assert placed[F0] == "in_brief" and not any(p.startswith("scenarios[1].") for p in placed)
    assert _items(c, pid) == {}
    assert head.get(F1).value == "fed" and (by != "a1" or head.get(F1).citations == (said,))
    assert head.get(F0).value == "fasted" and head.get(f"scenarios[{b}].food_state").value == "fasted"
    assert head.get("scenarios[0].studies").value in (None, []) and len(head.groups["scenarios"]) == b + 1


# --- the settle route: a click on a Needs you item (the note §3.5 `settle`, §5, §6; exit tests 4, 7, 15, 16, 27, 32) ------

F2 = "scenarios[2].food_state"
SAID = Citation(doc_sha256="d" * 64, page=1, quote="a pharmacogenomic question for the 100 mg tablet")
CODES = {"food_effect": ["APP-12 food effect"],
         "pbbm_bridging_vbe": ["APP-11 absorption and formulation", "APP-14 virtual bioequivalence"]}


def _settle(c: TestClient, pid: str, item: dict, take: str, client: TestClient | None = None):
    """A click on a Needs you item as it was shown (its decision, path and `seen`), asking for the value it showed, as
    `overview.tsx` sends it (Start's side for [Keep Start's], else the room's): [Apply] "apply", [Use the room's] "room",
    [Keep Start's] "start"."""
    value = next((v["value"] for v in item["values"] if v["side"] == ("start" if take == "start" else "room")), "")
    return (client or c).post(f"/api/v1/projects/{pid}/dataroom/settle", headers=H,
                              json={"decision": item["decision"], "take": take, "path": item["path"], "seen": item["seen"],
                                    "value": value})


def _decided_by(room: DataRoomStore, decision: str, chosen: str, by: str, reason: str = "the protocol") -> dict:
    """The decide route as another person than the verifier's u1: the room read, `by`'s row appended, then projected."""
    view = room_view(room)
    row = room.decide(decision, chosen, by=by, reason=reason)
    project_decision(room, view, row)
    return row


def _refused(c: TestClient, pid: str, *named: str) -> None:
    """The send refused while a brief item is open, its `blocked` naming each."""
    sent = _send(c, pid)
    assert sent.status_code == 409, sent.text
    blocked = " · ".join(sent.json()["detail"]["blocked"])
    assert "the brief and the room's decisions differ: " in blocked and all(n in blocked for n in named), blocked


def _a1_applications(store: FileProjectStore, pid: str) -> None:
    """A1's APP-05 recorded from the proposal: EXTRACTED, quoted (`SAID`)."""
    _save(store, pid, agent_set(_head(store, pid), APP, value=["APP-05"], unit=None, citations=(SAID,),
                                status=FieldStatus.EXTRACTED, confidence=None, by="agent:A1"),
          actor="agent:A1", reason="recorded from the proposal")


def _crash_once(monkeypatch, *, on: int = 1) -> None:
    """`save_brief` raises once inside the brief lock, on its `on`-th call: the first, as a crash between the room's row
    and the brief's version would; the second, between code's version and the person's (the owner's point 1)."""
    calls: list[bool] = []

    def once(*args, **kwargs):
        calls.append(True)
        if len(calls) == on:
            raise OSError("the disk is full")
        return save_brief(*args, **kwargs)
    monkeypatch.setattr("modeler_project.room_decisions.save_brief", once)


def _t4_applications(take: str):
    def case(c, store, pid, monkeypatch):
        room = _room(store, pid, monkeypatch, card=BOTH)       # the synthetic card does not offer the food effect; BOTH does
        _card(c, pid)
        assert _put(c, pid, {"path": APP, "status": "EDITED", "value": ["APP-05"]}).status_code == 200
        _decided_by(room, "applications", "food_effect", "u2", "the food effect")     # two values: nothing written
        items = _items(c, pid)
        item = items[f"brief:applications:{APP}"]
        assert list(items) == [item["id"]] and item["takes"] == ["room", "start"]
        assert {v["side"]: v["value"] for v in item["values"]} == {"start": "APP-05 pharmacogenomics",
                                                                   "room": "APP-12 food effect"}
        _confirm_stated_food(c, pid)
        _finish_start(c, pid)
        _refused(c, pid, "Applications: Start says APP-05 pharmacogenomics, the room APP-12 food effect")
        before = _head(store, pid).get(APP)
        clicked = _settle(c, pid, _items(c, pid)[item["id"]], take)
        assert clicked.status_code == 200, clicked.text
        record = _head(store, pid).get(APP)
        if take == "room":
            assert (record.value, record.status, record.by, record.decision, record.citations) == (
                ["APP-12 food effect"], EDITED, "u1", "applications", ())
            return
        assert record == before                                  # Start's value kept as it is
        row = room.decisions()["applications"]
        assert (row["chosen"], row["by"]) == ("as-on-start:APP-05", "u1")
        assert row["reason"].startswith("kept Start's value: APP-05 pharmacogenomics, set by u1 at ")
        audited = [r.event for r in store.audit("t1").records() if r.event.action == "dataroom.decide"][-1]
        assert (audited.actor, audited.resource_id, audited.after) == ("u1", f"{pid}/applications",
                                                                       {"chosen": "as-on-start:APP-05"})
    return case


def _t4_food(take: str):
    def case(c, store, pid, monkeypatch):
        room = _room(store, pid, monkeypatch, food=True)
        _card(c, pid)                           # the room's draft: S0 (A) and S1 (B) of EX-01, fasted
        assert _put(c, pid, {"path": F0, "status": "EDITED", "value": "fed"}).status_code == 200
        _decided_by(room, "food:EX-01", "fasted", "u2")          # S1 confirmed in u2's name; S0 holds Start's fed
        items = _items(c, pid)
        item = items[f"brief:food:EX-01:{F0}"]
        assert list(items) == [item["id"]] and item["takes"] == ["room", "start"]
        _finish_start(c, pid)
        _refused(c, pid, "Scenario 1: food state: Start says fed, the room fasted")
        before = _head(store, pid)
        clicked = _settle(c, pid, _items(c, pid)[item["id"]], take)
        assert clicked.status_code == 200, clicked.text
        head = _head(store, pid)
        if take == "room":
            record = head.get(F0)
            assert (record.value, record.status, record.by, record.decision, record.citations) == (
                "fasted", EDITED, "u1", "food:EX-01", _meal_cites(room))
            assert head.get(F1) == before.get(F1)
            return
        row = room.decisions()["food:EX-01"]
        assert (row["chosen"], row["by"]) == ("fed", "u1") and row["reason"].startswith("kept Start's value: fed, set by u1 at ")
        record = head.get(F1)
        assert (record.value, record.status, record.by, record.decision) == ("fed", EDITED, "u1", "food:EX-01")
        assert head.get(F0) == before.get(F0)
    return case


def _t4_added_on_start(c, store, pid, monkeypatch):
    _room(store, pid, monkeypatch, food=True)                   # the card confirmed in the store, not drafted
    assert _put(c, pid, *[{"path": f"scenarios[0].{sub}", "status": "EDITED", "value": v}
                          for sub, v in (("route", "oral"), ("dose", 100), ("food_state", "fed"))]).status_code == 200
    assert _decide(c, pid, "food:EX-01", "fasted").status_code == 200      # the match takes S0 and adds the other arm's
    head = _head(store, pid)
    assert len(head.groups["scenarios"]) == 2 and head.get(F1).value == "fasted"
    assert head.get("scenarios[1].product").value == TEST                     # B's, with its arm's code drafts
    assert head.get("scenarios[0].studies").value in (None, []) and head.get("scenarios[1].studies").value == ["EX-01"]
    items = _items(c, pid)
    item = items[f"brief:food:EX-01:{F0}"]
    assert list(items) == [item["id"]]
    _finish_start(c, pid)
    _refused(c, pid, "Scenario 1: food state: Start says fed, the room fasted")
    clicked = _settle(c, pid, _items(c, pid)[item["id"]], "room")
    assert clicked.status_code == 200, clicked.text
    head = _head(store, pid)
    record = head.get(F0)
    assert (record.value, record.status, record.by, record.decision) == ("fasted", EDITED, "u1", "food:EX-01")
    assert head.get("scenarios[0].studies").value == ["EX-01"] and len(head.groups["scenarios"]) == 2


def _t4_not_offered(start: str):
    """A food [Keep Start's] not offered (409): Start's value is "not applicable", or S1 holds another person's fasted."""
    def case(c, store, pid, monkeypatch):
        room = _room(store, pid, monkeypatch, food=True)
        _card(c, pid)
        if start == "not applicable":
            assert _put(c, pid, {"path": F0, "status": "NOT_APPLICABLE"}).status_code == 200
        else:
            assert _put(c, pid, {"path": F0, "status": "EDITED", "value": "fed"}).status_code == 200
            _save(store, pid, edit_field(_head(store, pid), F1, value="fasted", status=EDITED, by="u3"), actor="u3",
                  reason="Start")                               # u3's fasted on S1: fed there would be a second value
        _decided_by(room, "food:EX-01", "fasted", "u2")
        items = _items(c, pid)
        item = items[f"brief:food:EX-01:{F0}"]
        assert list(items) == [item["id"]] and item["takes"] == ["room"]
        _finish_start(c, pid)
        _refused(c, pid, f"Scenario 1: food state: Start says {start}, the room fasted")
        item = _items(c, pid)[item["id"]]
        version, rows = _version(store, pid), room.decisions()
        kept = _settle(c, pid, item, "start")
        assert kept.status_code == 409 and kept.json()["detail"] == "Keep Start's is not offered for this item", kept.text
        assert _version(store, pid) == version and room.decisions() == rows
        clicked = _settle(c, pid, item, "room")
        assert clicked.status_code == 200, clicked.text
        record = _head(store, pid).get(F0)
        assert (record.value, record.status, record.by, record.decision) == ("fasted", EDITED, "u1", "food:EX-01")
    return case


def _t4_applications_extracted(c, store, pid, monkeypatch):
    _room(store, pid, monkeypatch, card=BOTH)
    _card(c, pid)
    _a1_applications(store, pid)
    assert _decide(c, pid, "applications", "food_effect", "the food effect").status_code == 200
    item = _items(c, pid)[f"brief:applications:{APP}"]
    assert item["takes"] == ["room", "start"]
    _confirm_stated_food(c, pid)
    _finish_start(c, pid)
    _refused(c, pid, "Applications: Start says APP-05 pharmacogenomics, the room APP-12 food effect")
    clicked = _settle(c, pid, _items(c, pid)[item["id"]], "start")
    assert clicked.status_code == 200, clicked.text
    record = _head(store, pid).get(APP)                     # A1's value confirmed by the clicker: its quote kept, no id
    assert (record.value, record.status, record.by, record.citations, record.decision) == (
        ["APP-05 pharmacogenomics"], CONFIRMED, "u1", (SAID,), None)
    return lambda: _later_choice_raises_it_again(c, store, pid)


def _later_choice_raises_it_again(c, store, pid):
    assert _decide(c, pid, "applications", "pbbm_bridging_vbe", "the bridging only").status_code == 200
    assert _items(c, pid)[f"brief:applications:{APP}"]["kind"] == "two_values"
    record = _head(store, pid).get(APP)
    assert (record.value, record.status, record.citations, record.decision) == (
        ["APP-05 pharmacogenomics"], CONFIRMED, (SAID,), None)


T4 = {"applications-room": _t4_applications("room"), "applications-start": _t4_applications("start"),
      "food-room": _t4_food("room"), "food-start": _t4_food("start"), "added-on-start": _t4_added_on_start,
      "food-not-applicable": _t4_not_offered("not applicable"), "food-another-persons-value": _t4_not_offered("fed"),
      "applications-extracted": _t4_applications_extracted}
CASES = ["applications-room", "applications-start", "food-room", "food-start",
         "added-on-start", "food-not-applicable", "food-another-persons-value", "applications-extracted"]


@pytest.mark.parametrize("case", CASES)
def test_a_start_value_is_kept_and_the_two_value_item_refuses_the_send_until_one_click(client, monkeypatch, case):
    c, store = client
    pid = _project(c)
    then = T4[case](c, store, pid, monkeypatch)                 # the item shown, the send refused, then one click
    assert _items(c, pid) == {}
    _finish_start(c, pid)
    sent = _send(c, pid)
    assert sent.status_code == 200, sent.text
    if then:
        then()


def test_a_crash_after_the_append_shows_apply_and_refuses_the_send_until_clicked(client, monkeypatch):
    c, store = client
    crashing = TestClient(app, raise_server_exceptions=False)
    for maker in ("u1", "u2"):
        pid = _project(c)
        room = _room(store, pid, monkeypatch, card=BOTH)
        _card(c, pid)                           # the card drafted the applications
        if maker == "u1":
            _crash_once(monkeypatch)
            decided = crashing.post(f"/api/v1/projects/{pid}/dataroom/decisions/applications", headers=H,
                                    json={"chosen": "food_effect", "reason": "the food effect"})
            assert decided.status_code == 500
        else:                                   # what a crash in u2's request leaves: the row, and no projection
            room.decide("applications", "food_effect", by="u2", reason="the food effect")
        assert room.decisions()["applications"]["chosen"] == "food_effect"
        item = _items(c, pid)["brief:applications"]
        assert (item["kind"], item["takes"]) == ("not_in_brief", ["apply"])
        blocked = c.get(f"/api/v1/projects/{pid}/dataroom/publication", headers=H).json()["data"]["blocked"]
        assert any("Applications of the question: not in the brief yet (Apply it in Needs you)" in b for b in blocked), blocked
        version = _version(store, pid)
        clicked = _settle(c, pid, item, "apply")
        assert clicked.status_code == 200, clicked.text
        record, latest = _head(store, pid).get(APP), Workspace(store, "t1", pid).latest(ArtifactKind.BRIEF, BRIEF_ID)
        assert (record.value, record.status, record.by, record.decision) == (["APP-12 food effect"], EDITED, "u1", "applications")
        assert latest is not None and latest.version == version + 1 and latest.created_by == "u1"
        assert f"chosen by {maker} at" in latest.reason
        if maker == "u2":
            assert "chosen by u2 at" in record.note and "applied by u1" in record.note
        assert _items(c, pid) == {}
        _confirm_stated_food(c, pid)
        _finish_start(c, pid)
        sent = _send(c, pid)
        assert sent.status_code == 200, sent.text


def test_a_crash_inside_keep_starts_leaves_apply(client, monkeypatch):
    # §5's settle-`start` crash: the room's choice recorded, A1's value not yet confirmed (CONFIRMED is a write)
    c, store = client
    crashing = TestClient(app, raise_server_exceptions=False)
    pid = _project(c)
    room = _room(store, pid, monkeypatch, card=BOTH)
    _card(c, pid)
    _a1_applications(store, pid)
    assert _decide(c, pid, "applications", "food_effect", "the food effect").status_code == 200
    item = _items(c, pid)[f"brief:applications:{APP}"]
    _crash_once(monkeypatch)
    assert _settle(c, pid, item, "start", client=crashing).status_code == 500
    assert room.decisions()["applications"]["chosen"] == "as-on-start:APP-05"
    assert _head(store, pid).get(APP).status is FieldStatus.EXTRACTED
    items = _items(c, pid)
    item = items["brief:applications"]
    assert list(items) == [item["id"]] and (item["kind"], item["takes"]) == ("not_in_brief", ["apply"])
    _confirm_stated_food(c, pid)
    _finish_start(c, pid)
    _refused(c, pid, "Applications of the question: not in the brief yet (Apply it in Needs you)")
    clicked = _settle(c, pid, _items(c, pid)["brief:applications"], "apply")
    assert clicked.status_code == 200, clicked.text
    record = _head(store, pid).get(APP)
    assert (record.value, record.status, record.by, record.citations, record.decision) == (
        ["APP-05 pharmacogenomics"], CONFIRMED, "u1", (SAID,), None)
    assert _items(c, pid) == {}
    sent = _send(c, pid)
    assert sent.status_code == 200, sent.text


@pytest.mark.req("T-47")
def test_a_crash_between_codes_version_and_the_persons_shows_apply(client, monkeypatch):
    # the owner's point 1 (2026-12-04): code's records are saved as a version of their own, ahead of the person's; a crash
    # between the two leaves code's version the head, which [Apply] completes on the scenario code added, adding none
    c, store = client
    crashing = TestClient(app, raise_server_exceptions=False)
    pid = _project(c)
    room = _room(store, pid, monkeypatch, food=True)
    _two_scenarios(c, store, pid, "start")      # S0 fasted and S1 fed, both A's product, typed on Start: B has none
    version = _version(store, pid)
    _crash_once(monkeypatch, on=2)              # the person's version, after code's
    decided = crashing.post(f"/api/v1/projects/{pid}/dataroom/decisions/{quote('food:EX-01')}", headers=H,
                            json={"chosen": "fed", "reason": "the protocol says fed"})
    assert decided.status_code == 500
    assert room.decisions()["food:EX-01"]["chosen"] == "fed"
    latest, head = Workspace(store, "t1", pid).latest(ArtifactKind.BRIEF, BRIEF_ID), _head(store, pid)
    assert latest is not None and latest.version == version + 1 and latest.created_by == CODE
    assert len(head.groups["scenarios"]) == 3 and head.get("scenarios[2].product").value == TEST     # B's, added
    for sub in ("studies", "route", "dose", "product"):
        assert (head.get(f"scenarios[2].{sub}").status, head.get(f"scenarios[2].{sub}").by) == (FieldStatus.DRAFTED, CODE)
    assert head.get("scenarios[2].studies").value == ["EX-01"] and head.get(F2).status is FieldStatus.MISSING
    items = _items(c, pid)
    item = items["brief:food:EX-01"]
    assert list(items) == [item["id"]] and (item["kind"], item["takes"]) == ("not_in_brief", ["apply"])
    blocked = c.get(f"/api/v1/projects/{pid}/dataroom/publication", headers=H).json()["data"]["blocked"]
    assert any("Fed or fasted: EX-01: not in the brief yet (Apply it in Needs you)" in b for b in blocked), blocked
    version = _version(store, pid)
    clicked = _settle(c, pid, item, "apply")
    assert clicked.status_code == 200, clicked.text
    head, latest = _head(store, pid), Workspace(store, "t1", pid).latest(ArtifactKind.BRIEF, BRIEF_ID)
    record = head.get(F2)
    assert (record.value, record.status, record.by, record.decision) == ("fed", EDITED, "u1", "food:EX-01")
    assert len(head.groups["scenarios"]) == 3                                  # no scenario added
    assert latest is not None and latest.version == version + 1 and latest.created_by == "u1"   # one version, the clicker's
    assert _items(c, pid) == {}


def test_apply_twice_writes_one_version(client, monkeypatch):
    c, store = client
    pid = _project(c)
    room = _room(store, pid, monkeypatch)
    _card(c, pid)
    room.decide("applications", "pbbm_bridging_vbe", by="u1", reason="")       # the row alone: not in the brief yet
    item = _items(c, pid)["brief:applications"]
    version = _version(store, pid)
    assert [_settle(c, pid, item, "apply").status_code for _ in range(2)] == [200, 200]      # a double click, one `seen`
    assert _version(store, pid) == version + 1 and _items(c, pid) == {}


def _lands_after_the_next_append(monkeypatch, decision: str, chosen: str) -> list[dict]:
    """`DataRoomStore.decide` patched: the next append (the click's own) is followed once by u2's choice, as u2's decide
    route, which appends outside the brief lock, would land it. Returns u2's row once it has landed."""
    decide, landed = DataRoomStore.decide, []

    def and_u2s(self, decision_id, chosen_id, *, by, reason=""):
        row = decide(self, decision_id, chosen_id, by=by, reason=reason)
        if not landed:
            landed.append(decide(self, decision, chosen, by="u2", reason="u2's own choice"))
        return row
    monkeypatch.setattr(DataRoomStore, "decide", and_u2s)
    return landed


def test_two_decides_at_once_leave_the_latest_in_the_brief(client, monkeypatch):
    c, store = client
    # (a) two people's applications decides at once: the latest row is the brief's
    pid = _project(c)
    room = _room(store, pid, monkeypatch, card=BOTH)
    _card(c, pid)
    answers: list = []
    both = [threading.Thread(target=lambda chosen=chosen: answers.append(_decide(c, pid, "applications", chosen, "at once")),
                             daemon=True) for chosen in ("food_effect", "pbbm_bridging_vbe")]
    for t in both:
        t.start()
    for t in both:
        t.join(timeout=60)
    assert not any(t.is_alive() for t in both) and sorted(a.status_code for a in answers) == [200, 200]
    record = _head(store, pid).get(APP)
    assert (record.value, record.decision) == (CODES[room.decisions()["applications"]["chosen"]], "applications")
    assert _items(c, pid) == {}

    # (b) u2's decide landing between a [Keep Start's] and its re-read: the click writes nothing after its own decide, and
    # u2's route places u2's row in u2's name; the clicked field keeps Start's value
    pid = _project(c)
    room = _room(store, pid, monkeypatch, card=BOTH)
    _card(c, pid)
    assert _put(c, pid, {"path": APP, "status": "EDITED", "value": ["APP-05"]}).status_code == 200
    assert _decide(c, pid, "applications", "food_effect", "the food effect").status_code == 200
    item = _items(c, pid)[f"brief:applications:{APP}"]
    view, before, version = room_view(room), _head(store, pid).get(APP), _version(store, pid)   # u2's route reads the room
    landed = _lands_after_the_next_append(monkeypatch, "applications", "pbbm_bridging_vbe")
    assert _settle(c, pid, item, "start").status_code == 200
    assert landed and room.decisions()["applications"] == landed[0] and _version(store, pid) == version
    assert project_decision(room, view, landed[0]) == []       # u2's differs from Start's APP-05: two values, nothing written
    assert _head(store, pid).get(APP) == before
    item = _items(c, pid)[f"brief:applications:{APP}"]
    assert {v["side"]: (v["value"], v["by"]) for v in item["values"]} == {
        "start": ("APP-05 pharmacogenomics", "Dev User"), "room": (", ".join(CODES["pbbm_bridging_vbe"]), "u2")}

    # for food: the study's other scenario takes u2's choice, in u2's name
    pid = _project(c)
    room = _room(store, pid, monkeypatch, food=True)
    _card(c, pid)
    assert _put(c, pid, {"path": F0, "status": "EDITED", "value": "fed"}).status_code == 200
    _decided_by(room, "food:EX-01", "fasted", "u2")
    item = _items(c, pid)[f"brief:food:EX-01:{F0}"]
    view, before, version = room_view(room), _head(store, pid), _version(store, pid)
    landed = _lands_after_the_next_append(monkeypatch, "food:EX-01", "fed")
    assert _settle(c, pid, item, "start").status_code == 200
    assert landed and room.decisions()["food:EX-01"] == landed[0] and _version(store, pid) == version
    assert project_decision(room, view, landed[0]) == [F1]
    head, latest = _head(store, pid), Workspace(store, "t1", pid).latest(ArtifactKind.BRIEF, BRIEF_ID)
    assert head.get(F0) == before.get(F0)
    record = head.get(F1)
    assert (record.value, record.status, record.by, record.decision) == ("fed", EDITED, "u2", "food:EX-01")
    assert latest is not None and latest.created_by == "u2" and _items(c, pid) == {}

    # (c) `fed-arm:EX-01` = B decided as a fasted food decide runs (a meal at 0 h, so an arm may be named fed)
    _b_named_during_a_fasted_decide(c, store, monkeypatch, "before the read")
    _b_named_during_a_fasted_decide(c, store, monkeypatch, "after the read")


def _b_named_during_a_fasted_decide(c: TestClient, store: FileProjectStore, monkeypatch, when: str) -> None:
    """u2 names B fed while u1's fasted decide runs: before the projection's read of the room inside the brief lock
    (`Workspace.editing` patched to decide it first), B's scenario is not written; after it (the read patched to decide it
    after reading), B's scenario is written fasted and shows the named arm's item, [Use the room's] only."""
    pid = _project(c)
    room = _room(store, pid, monkeypatch, food=True, meal_times="0 h and 4 h")
    _card(c, pid)
    drafted = _head(store, pid)
    assert [drafted.get(f"scenarios[{i}].product").value for i in (0, 1)] == [REF, TEST]      # S1 is B's
    fired: list[dict] = []

    def name_b() -> None:
        if not fired:
            fired.append(room.decide("fed-arm:EX-01", "B", by="u2", reason="the protocol says B was fed"))
    editing = Workspace.editing
    if when == "before the read":           # between the decide's append and its brief lock

        def first(self, kind, artifact_id):
            name_b()
            return editing(self, kind, artifact_id)
        monkeypatch.setattr(Workspace, "editing", first)
    else:                                   # after the room is read inside the lock

        def read_then(r):
            view = room_view(r)
            name_b()
            return view
        monkeypatch.setattr("modeler_project.room_decisions.room_view", read_then)
    assert _decide(c, pid, "food:EX-01", "fasted").status_code == 200
    monkeypatch.setattr(Workspace, "editing", editing)
    monkeypatch.setattr("modeler_project.room_decisions.room_view", room_view)
    assert fired
    head = _head(store, pid)
    assert (head.get(F0).value, head.get(F0).by, head.get(F0).decision) == ("fasted", "u1", "food:EX-01")
    if when == "before the read":
        assert head.get(F1) == drafted.get(F1)                  # B's scenario is not written
        assert f"brief:food:EX-01:{F1}" not in _items(c, pid)
    else:
        assert (head.get(F1).value, head.get(F1).by, head.get(F1).decision) == ("fasted", "u1", "food:EX-01")
        item = _items(c, pid)[f"brief:food:EX-01:{F1}"]
        assert (item["kind"], item["takes"]) == ("two_values", ["room"])


def _drafted(brief: ProjectBrief, i: int, product: str, food: str, cites: tuple[Citation, ...]) -> ProjectBrief:
    """Scenario i as the room's drafter left it before P6: oral, 100 mg, `product` and `food`, each DRAFTED by `CODE`, the
    food citing `cites`; no studies."""
    for sub, value, cited in (("route", "oral", ()), ("dose", 100, ()), ("product", product, ()), ("food_state", food, cites)):
        brief = agent_set(brief, f"scenarios[{i}].{sub}", value=value, unit=None, citations=cited, status=FieldStatus.DRAFTED,
                          confidence=None, by=CODE)
    return brief


@pytest.mark.parametrize("before", ["one per arm", "revision 8.5's duplicates"])
def test_a_choice_made_before_p6_shows_apply_and_one_click_sends(client, monkeypatch, before):
    c, store = client
    pid = _project(c)
    room = _room(store, pid, monkeypatch, food=True)
    cites = _meal_cites(room)
    specs = [(REF, "fasted"), (TEST, "fasted")] + ([(REF, "fed"), (TEST, "fed")] if before != "one per arm" else [])
    brief = _head(store, pid)
    for i, (product, food) in enumerate(specs):
        brief = _drafted(brief, i, product, food, cites)
    _save(store, pid, brief, actor=CODE, reason="drafted from the Data room")
    room.decide("food:EX-01", "fed", by="u1", reason="the protocol says fed")          # chosen before P6: not projected
    items = _items(c, pid)
    assert list(items) == ["brief:food:EX-01"] and items["brief:food:EX-01"]["takes"] == ["apply"]
    clicked = _settle(c, pid, items["brief:food:EX-01"], "apply")
    assert clicked.status_code == 200, clicked.text
    head = _head(store, pid)
    assert len(head.groups["scenarios"]) == len(specs)                                  # none added
    for i in range(len(specs)):
        record = head.get(f"scenarios[{i}].food_state")
        assert (record.value, record.by, record.decision) == ("fed", "u1", "food:EX-01")
        assert record.status is (CONFIRMED if specs[i][1] == "fed" else EDITED)
        assert head.get(f"scenarios[{i}].studies").value == ["EX-01"]
    assert not any("food state" in p for p in start_problems(head)) and _items(c, pid) == {}
    _finish_start(c, pid)
    sent = _send(c, pid)
    assert sent.status_code == 200, sent.text


def test_a_click_on_an_item_changed_since_it_was_shown_is_refused(client, monkeypatch):
    c, store = client

    def refused(pid: str, room: DataRoomStore, item: dict, take: str) -> None:
        version, rows = _version(store, pid), room.decisions()
        answer = _settle(c, pid, item, take)
        assert answer.status_code == 409 and answer.json()["detail"] == "changed since it was shown: look again", answer.text
        assert _version(store, pid) == version and room.decisions() == rows      # no brief version, no decisions row

    # an earlier scenario removed, nothing moved onto the clicked index (two scenarios): refused too, not a 200 no-op
    pid = _project(c)
    room = _room(store, pid, monkeypatch, food=True)
    _card(c, pid)                               # the room's draft: A's (S0) and B's (S1)
    assert _put(c, pid, {"path": F0, "status": "EDITED", "value": "fed"}, {"path": F1, "status": "EDITED", "value": "fed"}
                ).status_code == 200
    assert _decide(c, pid, "food:EX-01", "fasted").status_code == 200
    item = _items(c, pid)[f"brief:food:EX-01:{F1}"]                    # B's
    removed = c.post(f"/api/v1/projects/{pid}/brief/items:remove", headers=H,
                     json={"group": "scenarios", "index": 0, "reason": "not a study of this question"})
    assert removed.status_code == 200, removed.text
    refused(pid, room, item, "room")
    assert f"brief:food:EX-01:{F0}" in _items(c, pid)                   # B's item, at its new index

    # an earlier scenario removed: another scenario is now at the clicked index
    pid = _project(c)
    room = _room(store, pid, monkeypatch, food=True)
    assert _put(c, pid, {"path": "scenarios[0].route", "status": "EDITED", "value": "iv_infusion"},
                {"path": "scenarios[0].dose", "status": "EDITED", "value": 5}).status_code == 200   # no arm's
    _card(c, pid)                               # the room's draft adds A's (S1) and B's (S2)
    assert [_head(store, pid).get(f"scenarios[{i}].product").value for i in (1, 2)] == [REF, TEST]
    assert _put(c, pid, {"path": F1, "status": "EDITED", "value": "fed"}, {"path": F2, "status": "EDITED", "value": "fed"}
                ).status_code == 200
    assert _decide(c, pid, "food:EX-01", "fasted").status_code == 200
    item = _items(c, pid)[f"brief:food:EX-01:{F1}"]                    # A's
    removed = c.post(f"/api/v1/projects/{pid}/brief/items:remove", headers=H,
                     json={"group": "scenarios", "index": 0, "reason": "not a study of this question"})
    assert removed.status_code == 200, removed.text
    refused(pid, room, item, "room")                                    # S1 is now B's
    again = _items(c, pid)[f"brief:food:EX-01:{F1}"]
    assert again["seen"] != item["seen"]
    assert _settle(c, pid, again, "room").status_code == 200
    head = _head(store, pid)
    assert (head.get(F1).value, head.get(F1).by, head.get("scenarios[1].product").value) == ("fasted", "u1", TEST)
    assert head.get(F0).value == "fed"                                  # A's, not clicked

    # a Start edit of the field, then a newer applications choice by u2
    pid = _project(c)
    room = _room(store, pid, monkeypatch)
    _card(c, pid)
    assert _put(c, pid, {"path": APP, "status": "EDITED", "value": ["APP-05"]}).status_code == 200
    assert _decide(c, pid, "applications", "pbbm_bridging_vbe").status_code == 200
    item = _items(c, pid)[f"brief:applications:{APP}"]
    assert _put(c, pid, {"path": APP, "status": "EDITED", "value": ["APP-10"]}).status_code == 200
    refused(pid, room, item, "room")
    assert _settle(c, pid, _items(c, pid)[item["id"]], "room").status_code == 200
    assert _head(store, pid).get(APP).value == CODES["pbbm_bridging_vbe"]
    assert _put(c, pid, {"path": APP, "status": "EDITED", "value": ["APP-05"]}).status_code == 200
    item = _items(c, pid)[f"brief:applications:{APP}"]
    room.decide("applications", "none", by="u2", reason="the core items only")
    refused(pid, room, item, "start")
    assert _settle(c, pid, _items(c, pid)[item["id"]], "start").status_code == 200
    assert (room.decisions()["applications"]["chosen"], room.decisions()["applications"]["by"]) == ("as-on-start:APP-05", "u1")

    # with `seen` unchanged, a decide landing between the route's read and the lock
    def decided_after_the_read(decision: str, chosen: str) -> None:
        fired: list[dict] = []

        def read_then(r):
            view = room_view(r)
            if not fired:
                fired.append(r.decide(decision, chosen, by="u2", reason="the protocol"))
            return view
        monkeypatch.setattr(dataroom_api, "room_view", read_then)

    room.decide("applications", "pbbm_bridging_vbe", by="u2", reason="the bridging only")
    item = _items(c, pid)[f"brief:applications:{APP}"]
    decided_after_the_read("applications", "none")                     # the clicked decision, by u2
    version = _version(store, pid)
    answer = _settle(c, pid, item, "room")
    assert answer.status_code == 409 and answer.json()["detail"] == "changed since it was shown: look again"
    assert _version(store, pid) == version and room.decisions()["applications"]["chosen"] == "none"
    again = _items(c, pid)[f"brief:applications:{APP}"]                 # the next click reads it
    assert _settle(c, pid, again, "room").status_code == 200
    assert _head(store, pid).get(APP).value == ["APP-01 model build and verification"]

    pid = _project(c)                                                   # `fed-arm:EX-01` = B under a food [Apply]
    room = _room(store, pid, monkeypatch, food=True, meal_times="0 h and 4 h")
    _card(c, pid)
    drafted = _head(store, pid)
    room.decide("food:EX-01", "fasted", by="u2", reason="the protocol")
    item = _items(c, pid)["brief:food:EX-01"]
    assert item["detail"] == "It sets Scenario 1: food state, Scenario 2: food state"
    decided_after_the_read("fed-arm:EX-01", "B")
    version = _version(store, pid)
    answer = _settle(c, pid, item, "apply")
    assert answer.status_code == 409 and answer.json()["detail"] == "changed since it was shown: look again"
    assert _version(store, pid) == version and room.decisions()["fed-arm:EX-01"]["chosen"] == "B"
    again = _items(c, pid)["brief:food:EX-01"]                          # the next click reads B named fed
    assert again["detail"] == "It sets Scenario 1: food state"
    assert _settle(c, pid, again, "apply").status_code == 200
    head = _head(store, pid)
    assert (head.get(F0).value, head.get(F0).by, head.get(F0).decision) == ("fasted", "u1", "food:EX-01")
    assert head.get(F1) == drafted.get(F1)                              # B's scenario is not written


# --- the owner's decisions on P6's PR (2026-12-04), point 2: a click on a closed item answers by the value it asked for -

TAKEN = [("room", "room"), ("start", "start"), ("room", "start"), ("start", "room")]


@pytest.mark.req("T-47")
@pytest.mark.parametrize("first, second", TAKEN, ids=[f"{a} then {b}" for a, b in TAKEN])
def test_settle_answers_a_closed_item_by_the_value_it_asked_for(client, monkeypatch, first, second):
    # two people shown the same food two-value item: u2 clicks first, then u1. u1's click answers 200 only when u2 settled
    # it to the value u1 asked for; else 409 "changed since it was shown: look again", and u1 writes nothing
    c, store = client
    pid = _project(c)
    room = _room(store, pid, monkeypatch, food=True)
    _card(c, pid)                               # the room's draft: S0 (A) and S1 (B) of EX-01, fasted
    assert _put(c, pid, {"path": F0, "status": "EDITED", "value": "fed"}).status_code == 200
    _decided_by(room, "food:EX-01", "fasted", "u3")          # S1 confirmed in u3's name; S0 holds Start's fed
    c.verifier.sub = "u2"
    shown_to_u2 = _items(c, pid)[f"brief:food:EX-01:{F0}"]
    c.verifier.sub = "u1"
    item = _items(c, pid)[f"brief:food:EX-01:{F0}"]
    for shown in (shown_to_u2, item):
        assert (shown["seen"], shown["takes"]) == (item["seen"], ["room", "start"])
        assert {v["side"]: v["value"] for v in shown["values"]} == {"start": "fed", "room": "fasted"}
    version = _version(store, pid)
    c.verifier.sub = "u2"
    clicked = _settle(c, pid, shown_to_u2, first)
    assert clicked.status_code == 200, clicked.text
    after, rows = _version(store, pid), room.decisions()
    assert after == version + 1 and _items(c, pid) == {}      # [Use the room's] writes S0; [Keep Start's] S1
    assert Workspace(store, "t1", pid).latest(ArtifactKind.BRIEF, BRIEF_ID).created_by == "u2"    # the clicker's version
    if first == "start":                                      # and the row [Keep Start's] records is the clicker's
        assert (rows["food:EX-01"]["chosen"], rows["food:EX-01"]["by"]) == ("fed", "u2")
    c.verifier.sub = "u1"
    answer = _settle(c, pid, item, second)
    if first == second:
        assert answer.status_code == 200, answer.text
    else:
        assert answer.status_code == 409 and answer.json()["detail"] == "changed since it was shown: look again", answer.text
    assert _version(store, pid) == after and room.decisions() == rows     # nothing written by the second


@pytest.mark.req("T-10")
def test_t51_after_the_send_the_slot_map_reads_each_arms_study_record_and_agrees_with_inputs(client, monkeypatch):
    """T51, project h of the readiness audit: the synthetic delivery after the send. The slot map shows the individual
    from each arm's study record, and its gaps are Inputs' readiness, line for line (the owner's rulings 2026-12-09)."""
    c, store = client
    pid = _project(c)
    _room(store, pid, monkeypatch)
    _card(c, pid)
    _confirm_stated_food(c, pid)
    _finish_start(c, pid)
    assert _send(c, pid).status_code == 200
    page = c.get(f"/api/v1/projects/{pid}/slots", headers=H).json()["data"]
    rows = {r["slot_id"]: r for r in page["slots"]}
    assert page["routes"] == ["oral"] and page["routes_from"] == "study records"
    for slot_id, value in (("individual.age", "33.67 y"), ("individual.population", "Asian_Tanaka_1996"),
                           ("individual.weight", "65.25 kg"), ("individual.height", "164.83 cm"),
                           ("individual.number_of_subjects", "6")):
        row = rows[slot_id]
        assert row["state"] == "matched" and row["source_ref"] == "study record", (slot_id, row)
        assert row["arms"] and {a["value"] for a in row["arms"]} == {value}, (slot_id, row["arms"])
    assert rows["administration.dose"]["gate"] == "study_level" and rows["administration.dose"]["arms"]
    assert rows["compound.halogens"]["gate"] == "listed" and not rows["compound.halogens"]["required"]
    blocking = [r["gate_line"] for r in page["slots"] if r["gate"] == "blocks"]
    inputs = c.get(f"/api/v1/projects/{pid}/inputs", headers=H).json()["data"]
    assert inputs["slot_readiness"]["blocking"] == blocking and inputs["slot_readiness"]["ready"] is page["ready"]
    check = next(ch for ch in inputs["readiness"]["content"]["checks"]
                 if ch["check"] == "every required slot filled (slot-first decision 3)")
    assert [d for d in check["detail"] if not d.startswith("listed, not blocking: ")] == blocking


@pytest.mark.req("T-10")
def test_t51_before_the_send_the_rooms_oral_products_require_solubility_on_the_map_and_on_inputs(client, monkeypatch):
    """T51, project f: the synthetic delivery read, not sent. No study record yet, so the routes are the room's products':
    its products name only their batches (no route: any route, solubility not required); once a file names the
    reference a tablet, the oral slots are required. Inputs shows the same gaps before any send."""
    c, store = client
    pid = _project(c)
    line = "Refamide 100 mg film-coated tablets."
    monkeypatch.setattr(synthetic, "SYNOPSIS", (*synthetic.SYNOPSIS, line))
    room = _room(store, pid, monkeypatch)

    def page_and_inputs():
        page = c.get(f"/api/v1/projects/{pid}/slots", headers=H).json()["data"]
        inputs = c.get(f"/api/v1/projects/{pid}/inputs", headers=H).json()["data"]["slot_readiness"]
        blocking = [r["gate_line"] for r in page["slots"] if r["gate"] == "blocks"]
        assert blocking and page["ready"] is False and inputs["blocking"] == blocking and inputs["routes"] == page["routes"]
        return page, {r["slot_id"]: r for r in page["slots"]}

    page, rows = page_and_inputs()
    assert page["routes"] == ["any"] and page["routes_from"] == "no product known: any route"
    assert rows["compound.solubility"]["gate"] == "not_required"
    syn = next(f for f in room.files() if f.path.endswith("EX-01 synopsis.pdf"))
    ext = next(e for e in room.extractions() if e.file == syn.path)
    tablet = synthetic._quote("product.dosage_form", "film-coated tablets", line, subject="Refamide 100 mg")
    room.put_extraction(ext.model_copy(update={"facts": [*ext.facts, tablet]}), syn.sha256, agent=_AGENT)
    page, rows = page_and_inputs()
    assert page["routes"] == ["oral"] and page["routes_from"] == "the room's products"
    assert rows["compound.solubility"]["gate"] == "blocks" and rows["compound.solubility"]["required"]
    assert rows["administration.route"]["gate"] == "study_level" and rows["formulation.release"]["gate"] == "study_level"
