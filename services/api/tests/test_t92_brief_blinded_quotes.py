"""D8 (T92): can Start's brief show the words of a study D-15 withholds (blinded until the MAP is signed)?

The Data room withholds such a study (`dataroom.withheld.withhold_room`, read through `deps.blinded_sources`): its files
are listed but not served, and no quote from them shows. The send's snapshot follows the same rule (`publish.
publication_basis` strips every quote from a withheld file, `strip_cites`). Before a send, the brief is drafted from the
live room (`room_basis(ws)` -> `basis_from_view(room_view(store))`), and `GET /brief` serves its citations as stored.
These tests read the brief as the API serves it after the two routes that draft it from the live room: "Fill from the
Data room" (`POST brief:from-dataroom`) and confirming the room's question card (`PUT dataroom/question`).

The study's metadata (route, dose, food, population) is what the split is decided on, and D-15 keeps it
(`blinding` module docstring; `publication_basis` keeps a withheld study's arms in `room_basis`), so these tests check
the quotes and the withheld files, not the arms' values. Software test data (the made-up Exampleamide), never client data.

Found as strict xfails by T92's room stream (D8); fixed in T92 (owner, 2026-12-11): the room's quotes from a withheld
file are not drafted (`brief_from_room.without_cites_of`, `audit_masks.withheld_files`), and every brief the API answers
leaves out a citation of a file withheld now (`audit_masks.without_withheld_cites`).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from modeler_project.dataroom import DataRoomStore, room_view
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.synthetic import QUESTION, SYNOPSIS, delivery_zip, seed
from modeler_project.dataset_register import propose_dataset
from modeler_project.datasets import ObservedDataset, Origin, Series
from modeler_project.evidence import SourceRef

from . import test_delivery_api
from .test_delivery_api import Project, _auth

pytestmark = pytest.mark.req("T-92", "T-47")
project = test_delivery_api.project      # the delivery tests' fixture: a project with a brief, agents off
H = _auth("t")
STUDY = "EX-01"
SYNOPSIS_FILE = "EX-01 synopsis.pdf"
# the synopsis's words the room's arms of EX-01 rest on (route, dose, food, population, sex), and its other lines
QUOTES = ("Route: oral.", "Each subject received 100 mg", "after an overnight fast", "with 240 mL of water", *SYNOPSIS[1:])


def _strings(x: Any, path: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _strings(v, f"{path}/{k}")
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v, f"{path}[]")
    elif isinstance(x, str):
        yield path, x


def _room(p: Project, *, confirmed: bool) -> DataRoomStore:
    """The synthetic delivery read in the room, the agents' answers seeded, every decision taken as suggested."""
    room = DataRoomStore(p.ws)
    room.add_upload("delivery.zip", delivery_zip(), by="u1")
    read_uploads(room, use_ocr=False, workers=1)
    seed(room, confirmed=confirmed)
    for d in room_view(room).decisions:
        room.decide(d.id, d.suggested, by="u1", reason="as suggested")
    return room


def _blind(p: Project) -> set[str]:
    """EX-01 put on the project's blinding list (a dataset of it entered for external validation), as in
    test_dataroom_blinding_api; returns the sha256 of the room's files D-15 now withholds, after checking the room
    withholds the study and its synopsis."""
    held = ObservedDataset(id="ds-ex01ext", kind="profile", origin=Origin.CLIENT, extraction="TABLE",
                           purpose="external_validation", source=SourceRef(title="EX-01 concentrations.tsv"),
                           study={"study_id": STUDY, "n": 6, "route": "oral", "dose_mg": 100.0, "formulation": "ir_tablet",
                                  "food_state": "fasted", "n_timepoints": 11},
                           series=(Series(times=(1.0, 2.0), values=(9.8, 16.9), n=6),))
    propose_dataset(p.ws, held, actor="u1")
    shown = p.client.get(f"{p.api}/dataroom", headers=H)
    assert shown.status_code == 200, shown.text
    room = shown.json()["data"]
    assert room["studies"] == [] and [w["study"] for w in room["withheld"]] == [STUDY]
    by_name = {f["name"]: f for f in room["files"]}
    assert by_name[SYNOPSIS_FILE]["blinded"] and by_name[SYNOPSIS_FILE]["blinded_by"] == [STUDY]
    for path, text in _strings(room):              # the room itself shows none of the synopsis's words
        assert not any(q in text for q in QUOTES), (path, text)
    return {f["sha256"] for f in room["files"] if f["blinded"]}


def _leaks(answer: dict[str, Any], withheld: set[str]) -> list[tuple[str, str]]:
    """Every string of an API answer that quotes the withheld synopsis or names a withheld file by its sha256 (the room's
    own list of its files, which names a withheld file as withheld, aside)."""
    return [(path, text) for path, text in _strings(answer) if not path.startswith("/data/files[]")
            and (text in withheld or any(q in text for q in QUOTES))]


def _brief(p: Project) -> dict[str, Any]:
    got = p.get("brief")
    assert got.status_code == 200, got.text
    return got.json()


@pytest.mark.req("T-92", "T-47", "F-402")
def test_fill_from_the_data_room_puts_no_quote_of_a_blinded_study_in_the_brief(project):
    """`POST brief:from-dataroom` while EX-01 is blinded: neither its answer nor `GET /brief` quotes the withheld
    synopsis or cites a withheld file."""
    p = project(blinding=True)
    _room(p, confirmed=True)
    withheld = _blind(p)
    filled = p.post("brief:from-dataroom")
    assert filled.status_code == 200, filled.text
    assert "qoi.text" in filled.json()["data"]["drafted"]              # the route drafted the brief
    assert _leaks(filled.json(), withheld) == []
    assert _leaks(_brief(p), withheld) == []


@pytest.mark.req("T-92", "T-47", "F-402")
def test_confirming_the_rooms_card_puts_no_quote_of_a_blinded_study_in_the_brief(project):
    """`PUT dataroom/question` confirmed while EX-01 is blinded drafts the brief (plan 2026-11-24 §7, B4): `GET /brief`
    then quotes nothing of the withheld synopsis and cites no withheld file."""
    p = project(blinding=True)
    _room(p, confirmed=False)
    withheld = _blind(p)
    confirmed = p.client.put(f"{p.api}/dataroom/question", headers=H,
                             json={"card": QUESTION.model_dump(), "confirmed": True, "reason": "as read"})
    assert confirmed.status_code == 200, confirmed.text
    assert _leaks(confirmed.json(), withheld) == []                     # the room's own answer is withheld
    brief = _brief(p)
    assert brief["data"]["brief"]["fields"]["qoi.text"]["status"] == "CONFIRMED"   # the card's route drafted the brief
    assert _leaks(brief, withheld) == []


@pytest.mark.req("T-92", "T-47", "F-402")
def test_a_study_blinded_after_the_fill_shows_no_quote_in_the_brief(project):
    """The fill ran while EX-01 was open; the study is blinded afterwards (the split proposes S5 from the moment a study
    is read, D-33): `GET /brief` then quotes nothing of the withheld synopsis and cites no withheld file."""
    p = project(blinding=True)
    _room(p, confirmed=True)
    filled = p.post("brief:from-dataroom")
    assert filled.status_code == 200, filled.text
    assert any(c["quote"] == "Each subject received 100 mg"            # open: the arm's dose cites the synopsis
               for item in _brief(p)["data"]["brief"]["groups"]["scenarios"] for c in item["dose"]["citations"])
    withheld = _blind(p)
    assert _leaks(_brief(p), withheld) == []


@pytest.mark.req("T-92", "T-47", "F-402")
def test_a_rule_that_cannot_be_read_hides_every_quote_of_a_file_in_the_brief(project, monkeypatch):
    """The safe failure (TRACKER decisions: hiding too much): when D-15's rule cannot be read, `GET /brief` cites no file
    at all, open studies' quotes included, rather than risk a withheld one."""
    p = project(blinding=True)
    _room(p, confirmed=True)
    filled = p.post("brief:from-dataroom")
    assert filled.status_code == 200, filled.text
    assert any(c["quote"] for item in _brief(p)["data"]["brief"]["groups"]["scenarios"] for c in item["dose"]["citations"])

    def unreadable(_ws):
        raise OSError("the blinding list could not be read")

    monkeypatch.setattr("modeler_api.audit_masks.blinded_sources", unreadable)
    cites = [text for path, text in _strings(_brief(p)) if path.endswith("citations[]/quote")]
    assert cites == []
    for name, answer in _every_brief_answer(p).items():         # the artifact routes hide them too
        assert not [t for path, t in _strings(answer) if any(q in t for q in QUOTES)], name


def _every_brief_answer(p: Project) -> dict[str, dict[str, Any]]:
    """Every answer that carries the brief besides its page (the code and security reviews of the first fix): the
    artifact route, each stored version, its history, an impact preview and an edit's preview."""
    answers = {"artifact": p.get("artifacts/brief/main"), "history": p.get("artifacts/brief/main/history"),
               "impact": p.post("impact", {"kind": "brief", "id": "main", "content": {}})}
    for v in answers["history"].json()["data"]["versions"]:
        answers[f"artifact v{v['version']}"] = p.get(f"artifacts/brief/main?version={v['version']}")
    answers["edit preview"] = p.client.put(f"{p.api}/brief", headers=H, json={
        "changes": [{"path": "scenarios[0].dose", "status": "MISSING"}], "preview": True})
    for name, got in answers.items():
        assert got.status_code == 200, (name, got.text)
    return {name: got.json() for name, got in answers.items()}


@pytest.mark.req("T-92", "T-47", "F-402")
def test_no_route_that_carries_the_brief_quotes_a_blinded_study(project):
    """The artifact route (any version), the history's changes and an impact or edit preview leave out the withheld
    synopsis's quotes and file, as `GET /brief` does; the stored brief keeps them (read-side, as the evidence: they show
    again once the study is not blinded)."""
    from modeler_project import ArtifactKind

    p = project(blinding=True)
    _room(p, confirmed=True)
    assert p.post("brief:from-dataroom").status_code == 200           # drafted while EX-01 is open: cites the synopsis
    withheld = _blind(p)
    for name, answer in _every_brief_answer(p).items():
        assert _leaks(answer, withheld) == [], name
    stored = p.ws.latest(ArtifactKind.BRIEF, "main").content          # kept as drafted: provenance is not lost
    assert any(q in text for _path, text in _strings(stored) for q in QUOTES)


@pytest.mark.req("T-92", "T-47", "F-402")
def test_a_brief_drafted_while_blinded_is_answered_without_the_quotes_on_every_route(project):
    """Filled while EX-01 is blinded: no route that carries the brief quotes the synopsis."""
    p = project(blinding=True)
    _room(p, confirmed=True)
    withheld = _blind(p)
    assert p.post("brief:from-dataroom").status_code == 200
    for name, answer in _every_brief_answer(p).items():
        assert _leaks(answer, withheld) == [], name


@pytest.mark.req("T-92", "T-47", "F-402")
def test_a_change_inside_a_withheld_citation_is_left_out_whatever_its_value(project):
    """The security review's leaf-diff case: an impact that changes only a withheld citation's page (a number no quote
    matches) lists no change at that citation's place."""
    import copy

    from modeler_project import ArtifactKind

    p = project(blinding=True)
    _room(p, confirmed=True)
    assert p.post("brief:from-dataroom").status_code == 200           # drafted while open: cites the synopsis
    withheld = _blind(p)
    content = copy.deepcopy(p.ws.latest(ArtifactKind.BRIEF, "main").content)
    changed = []
    for i, item in enumerate(content["groups"]["scenarios"]):
        for j, cite in enumerate(item["dose"]["citations"]):
            if cite["doc_sha256"] in withheld:
                cite["page"] = cite["page"] + 7
                changed.append(f"groups.scenarios[{i}].dose.citations[{j}]")
    assert changed                                                     # the brief does cite the withheld synopsis
    impact = p.post("impact", {"kind": "brief", "id": "main", "content": content})
    assert impact.status_code == 200, impact.text
    paths = [c["path"] for c in impact.json()["data"]["changes"]]
    assert not [x for x in paths if any(x == c or x.startswith(f"{c}.") for c in changed)], paths


@pytest.mark.req("T-92", "T-47", "F-402")
def test_an_impact_preview_tells_no_guess_from_the_withheld_quote(project):
    """The second security review's oracle: a reader posting guesses of a withheld quote as a brief's content gets every
    guess back as a change, the true quote's too, so the answer tells nothing about which one is in the synopsis."""
    p = project(blinding=True)
    _room(p, confirmed=True)
    assert p.post("brief:from-dataroom").status_code == 200
    _blind(p)
    guesses = {"g50": "Each subject received 50 mg", "g100": "Each subject received 100 mg", "g200": "Each subject received 200 mg"}
    impact = p.post("impact", {"kind": "brief", "id": "main", "content": guesses})
    assert impact.status_code == 200, impact.text
    shown = {c["path"]: c["after"] for c in impact.json()["data"]["changes"] if c["path"] in guesses}
    assert shown == guesses
