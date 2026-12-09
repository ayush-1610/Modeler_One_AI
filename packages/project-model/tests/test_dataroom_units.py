"""T54 (walkthrough T19-M2): "Pick one" on the MW conflict (165.6 salt vs 129.16 base, one line of one file) entered 129.16
with no unit, and the send carried it: Inputs could not build the model. A picked side keeps the unit it was read with
(the row's, when the file wrote it once for the line), and the owner's invariant holds at the send: no value without the
unit its parameter needs reaches the model, whatever path wrote it; a dimensionless parameter is not blocked."""
from __future__ import annotations

import pytest

from modeler_intake.room_specs import Extraction, Fact
from modeler_project.blinded_sources import BlindedSources
from modeler_project.dataroom.assemble import Inputs, assemble
from modeler_project.dataroom.model import Value
from modeler_project.dataroom.publish import plan_publication, publish

from .test_dataroom import _file, _published_room, room  # noqa: F401  (the fixture)

pytestmark = pytest.mark.req("T-47")

MW_LINE = "Molecular weight: 165.6 g/mol (hydrochloride salt); 129.16 (free base)\n"


def _mw_view(room, entered=()):  # noqa: F811
    """The published room plus the drug substance summary whose one line states the salt's MW with its unit and the
    base's without (the agent read the base's unit as ""), and the values a person `entered`."""
    _published_room(room)
    files, docs, extractions = (list(x) if not isinstance(x, dict) else dict(x) for x in _published_room.last)  # type: ignore[attr-defined]
    v, d = _file("dss.txt", MW_LINE.encode())
    files.append(v)
    docs[v.sha256] = d
    extractions.append(Extraction(file=v.path, facts=[
        Fact(field="substance.mw", value="165.6", unit="g/mol", quote="Molecular weight: 165.6 g/mol"),
        Fact(field="substance.mw", value="129.16", unit="", quote="129.16 (free base)")]))
    question = room[2]
    view = assemble(Inputs(files=files, docs=docs, question=question, question_confirmed=True, extractions=extractions))
    decisions = {d.id: {"chosen": d.suggested, "reason": "as suggested", "by": "user:m"} for d in view.decisions}
    return assemble(Inputs(files=files, docs=docs, question=question, question_confirmed=True, extractions=extractions,
                           decisions=decisions, entered=list(entered)))


def _entered(key: str, value: float | str, unit: str) -> Value:
    """What the room's Enter endpoint records (the page's Pick one and Enter both go through it)."""
    return Value(key=key, label=key, value=value, unit=unit, as_written=str(value), status="entered", note="a test")


def test_picking_the_unitless_side_of_the_mw_conflict_sends_it_in_g_per_mol_and_the_model_builds(room, tmp_path):  # noqa: F811
    from modeler_project.inputs import assemble_cpf, choices
    from modeler_project.store import FileProjectStore
    from modeler_project.workspace import Workspace

    mw = next(r for r in _mw_view(room).inputs if r.name == "phys.mw")
    assert mw.status == "conflict"
    base = next(c for c in mw.choices if c.value == 129.16)
    assert base.unit == "g/mol"                       # the side keeps the unit of the line it was read from
    # the page's pick enters the side with its own unit (work.tsx PickOne)
    view = _mw_view(room, entered=[_entered("phys.mw", base.value, base.unit)])
    plan = plan_publication(view, by="user:m")
    assert plan.blocked == ()
    sent = next(e for e in plan.evidence if e.target == "phys.mw")
    assert (sent.value, sent.unit) == (129.16, "g/mol")
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    publish(ws, view, hidden=BlindedSources(), by="user:m", reason="a first model")
    cpf, report, _used = assemble_cpf(ws, "Exampleamide", choices(ws))
    record = next(p for p in cpf.parameters if p.id == "phys.mw")
    assert (record.value, record.unit) == (129.16, "g/mol") and not report["problems"]


@pytest.mark.parametrize("path", ["enter", "file"])
def test_a_unitless_mw_from_any_path_blocks_the_send_naming_phys_mw(room, path):  # noqa: F811
    if path == "file":
        # a file that states the MW with no unit at all (the agent read none)
        _published_room(room)
        files, docs, extractions = (list(x) if not isinstance(x, dict) else dict(x) for x in _published_room.last)  # type: ignore[attr-defined]
        v, d = _file("mw.txt", b"Molecular weight 129.16\n")
        files.append(v)
        docs[v.sha256] = d
        extractions.append(Extraction(file=v.path, facts=[Fact(field="substance.mw", value="129.16", unit="",
                                                               quote="Molecular weight 129.16")]))
        view = assemble(Inputs(files=files, docs=docs, question=room[2], question_confirmed=True, extractions=extractions))
        decisions = {d.id: {"chosen": d.suggested, "reason": "as suggested", "by": "user:m"} for d in view.decisions}
        view = assemble(Inputs(files=files, docs=docs, question=room[2], question_confirmed=True, extractions=extractions,
                               decisions=decisions))
    else:
        view = _mw_view(room, entered=[_entered("phys.mw", 129.16, "")])
    blocked = plan_publication(view, by="user:m").blocked
    said = [b for b in blocked if "phys.mw" in b]
    assert said and "g/mol" in said[0] and "Enter" in said[0], blocked
    with pytest.raises(ValueError, match="phys.mw"):
        publish(None, view, hidden=BlindedSources(), by="user:m", reason="x")  # type: ignore[arg-type]


def test_a_dimensionless_parameter_with_no_unit_is_not_blocked(room):  # noqa: F811
    # the fraction unbound (a fraction) and logP (dimensionless) have no unit and need none
    view = _mw_view(room, entered=[_entered("phys.mw", 129.16, "g/mol"), _entered("bind.fu", 0.97, ""),
                                   _entered("phys.logp", -1.43, "")])
    plan = plan_publication(view, by="user:m")
    assert plan.blocked == ()
    sent = {e.target: e for e in plan.evidence}
    assert sent["bind.fu"].unit is None and sent["phys.logp"].unit is None


def test_a_line_stating_two_units_lends_neither_and_the_unitless_side_waits_for_a_person(room):  # noqa: F811
    from modeler_project.dataroom.assemble import _value_sides
    from modeler_project.dataroom.model import Chip

    def side(value: float, unit: str) -> Value:
        return Value(key="substance.mw", label="MW", value=value, unit=unit,
                     sources=(Chip(file="D/dss.txt", part="body", line=6, text=f"{value} {unit}".strip()),))

    lone = _value_sides(side(165.6, "g/mol").model_copy(update={"others": (side(129.16, ""),)}), 1.0)
    assert [(c.value, c.unit) for c in lone] == [(165.6, "g/mol"), (129.16, "g/mol")]
    two = _value_sides(side(165.6, "g/mol").model_copy(update={"others": (side(0.1656, "kg/mol"), side(129.16, ""))}), 1.0)
    assert [(c.value, c.unit) for c in two] == [(165.6, "g/mol"), (0.1656, "kg/mol"), (129.16, "")]
