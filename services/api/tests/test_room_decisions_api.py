"""P6 (the note 2026-11-30 §3.7, §6): the Data room's answer lists the brief items a room decision leaves open, naming both
people, and the routes that decide and settle them, on the synthetic delivery (the made-up Exampleamide; never client
data). No AI model is called."""

from __future__ import annotations

import threading
import time
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from modeler_api import dataroom_api, project_api
from modeler_api.auth import get_verifier
from modeler_api.main import app
from modeler_project import FileProjectStore, Workspace
from modeler_project.brief import Citation, FieldStatus, ProjectBrief
from modeler_project.brief_from_room import CODE
from modeler_project.brief_ops import BRIEF_ID, agent_set, save_brief
from modeler_project.dataroom import DataRoomStore, room_view, synthetic
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.synthetic import QUESTION, delivery_zip, seed
from modeler_project.members import Memberships
from modeler_project.room_basis import chip_citation
from modeler_project.room_decisions import picks, place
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
    """u1, "Dev User"; a test changes the roles and the step-up."""

    roles: tuple[str, ...] = ("modeler-curator",)
    step_up = True

    def verify(self, token):
        return {"sub": "u1", "name": "Dev User", "tenant_id": "t1", "realm_access": {"roles": list(self.roles)},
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
    assert [(head.get(f).value, head.get(f).status, head.get(f).by) for f in (F0, F1)] == [("fasted", FieldStatus.DRAFTED, CODE)] * 2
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
    _room(store, pid, monkeypatch, food=True)
    if draft == "room":
        _card(c, pid)                           # the room's draft: S0 and S1 of EX-01, fasted as suggested
    else:
        _start_draft(store, pid)                # the card confirmed in the store, not drafted; the proposal names fasted
    assert _decide(c, pid, "food:EX-01", "fed", "the protocol says fed").status_code == 200
    head = _head(store, pid)
    assert len(head.groups["scenarios"]) == 2                               # one scenario per arm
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
    monkeypatch.setattr(dataroom_api, "_stamp", lambda base: "same")       # the cached room is never assembled again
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
    assert b >= 2 and head.get(f"scenarios[{b}].studies").value == ["EX-01"] and head.get(f"scenarios[{b}].food_state").value == "fed"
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
