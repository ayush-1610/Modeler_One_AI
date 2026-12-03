"""P6 (the note 2026-11-30 §3.7, §6): the Data room's answer lists the brief items a room decision leaves open, naming both
people, and the routes that decide and settle them, on the synthetic delivery (the made-up Exampleamide; never client
data). No AI model is called."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from modeler_api import dataroom_api, project_api
from modeler_api.auth import get_verifier
from modeler_api.main import app
from modeler_project import FileProjectStore, Workspace
from modeler_project.brief import ProjectBrief
from modeler_project.brief_ops import BRIEF_ID
from modeler_project.dataroom import DataRoomStore, synthetic
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.synthetic import QUESTION, delivery_zip, seed
from modeler_project.members import Memberships
from modeler_project.workspace import ArtifactKind

pytestmark = pytest.mark.req("T-41", "T-47", "T-50")
H = {"Authorization": "Bearer t"}
_AGENT = {"agent": "A8", "model": "recorded", "prompt": "synthetic"}
# the synthetic card, its approach also naming the food effect: it offers both applications, each alone, and none
BOTH = QUESTION.model_copy(update={"approach": "PBBM, and the food effect"})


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
