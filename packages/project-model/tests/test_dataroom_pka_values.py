"""T27 (walkthrough T3-M3): two pKa that one file states are two values of the drug, not two sources that disagree; two
files that disagree on one pKa are still a conflict, and a person settles it by picking one (an entered value with the
reason), which no longer blocks the send."""
from __future__ import annotations

import pytest

from modeler_intake.room_specs import Extraction, Fact
from modeler_project.dataroom.assemble import Inputs, assemble
from modeler_project.dataroom.model import Value
from modeler_project.dataroom.publish import plan_publication

from .test_dataroom import _file, _published_room, room  # noqa: F401  (the fixture)

pytestmark = pytest.mark.req("T-47")

METFORMIN = "pKa: 12.4 (strongly basic biguanide); a second pKa of 2.8\n"


def _with(room, files_facts, entered=()):  # noqa: F811
    """The published room plus files that each state the pKa facts given: [(file name, text, [(value, quote)])]."""
    _published_room(room)
    files, docs, extractions = (list(x) if not isinstance(x, dict) else dict(x) for x in _published_room.last)  # type: ignore[attr-defined]
    for name, text, facts in files_facts:
        v, d = _file(name, text.encode())
        files.append(v)
        docs[v.sha256] = d
        extractions.append(Extraction(file=v.path, facts=[Fact(field="substance.pka", value=value, quote=quote)
                                                          for value, quote in facts]))
    question = room[2]
    view = assemble(Inputs(files=files, docs=docs, question=question, question_confirmed=True, extractions=extractions))
    decisions = {d.id: {"chosen": d.suggested, "reason": "as suggested", "by": "user:m"} for d in view.decisions}
    view = assemble(Inputs(files=files, docs=docs, question=question, question_confirmed=True, extractions=extractions,
                           decisions=decisions, entered=list(entered)))
    return view, [r for r in view.inputs if r.name.startswith("phys.pka")]


def test_two_pkas_one_file_states_are_two_values_and_no_conflict(room):  # noqa: F811
    view, rows = _with(room, [("ds.txt", METFORMIN, [("12.4", METFORMIN.strip()), ("2.8", METFORMIN.strip())])])
    assert [(r.name, r.value, r.status) for r in rows] == [("phys.pka.base.0", 12.4, "sponsor"),
                                                            ("phys.pka.base.1", 2.8, "sponsor")]
    # the second's own words state no type: it is basic by the file's sentence, and the row says so
    assert "not stated beside it" in rows[1].note and "not stated" not in rows[0].note
    assert not [v for v in view.substance if v.key.startswith("substance.pka") and v.status == "conflict"]
    assert not any(n.id.startswith("conflict:substance.pka") for n in view.needs_you)
    assert not any("pka" in b.lower() for b in plan_publication(view, by="u").blocked)


def test_a_second_file_disagreeing_on_one_pka_is_a_conflict_on_that_pka_only(room):  # noqa: F811
    _view, rows = _with(room, [("ds.txt", METFORMIN, [("12.4", METFORMIN.strip()), ("2.8", METFORMIN.strip())]),
                               ("lit.txt", "pKa 11.5 (basic)\n", [("11.5", "pKa 11.5 (basic)")])])
    # the two sides of the conflicting pKa side by side, then the second pKa, which no other file contradicts
    assert [(r.name, r.value, r.status) for r in rows] == [("phys.pka.base.0", 12.4, "conflict"),
                                                            ("phys.pka.base.1", 11.5, "conflict"),
                                                            ("phys.pka.base.2", 2.8, "sponsor")]
    assert [c.value for c in rows[0].choices] == [12.4, 11.5] and rows[2].choices == ()


def test_a_file_that_states_a_subset_of_anothers_pkas_agrees_and_each_pka_is_sent_once(room):  # noqa: F811
    view, rows = _with(room, [("ds.txt", METFORMIN, [("12.4", METFORMIN.strip()), ("2.8", METFORMIN.strip())]),
                              ("coa.txt", "pKa 12.4 (basic)\n", [("12.4", "pKa 12.4 (basic)")])])
    assert [(r.name, r.value, r.status, sorted(c.file for c in r.sources)) for r in rows] == [
        ("phys.pka.base.0", 12.4, "verified", ["D/coa.txt", "D/ds.txt"]), ("phys.pka.base.1", 2.8, "sponsor", ["D/ds.txt"])]
    sent = [(e.target, e.value) for e in plan_publication(view, by="u").evidence if e.target.startswith("phys.pka")]
    assert sorted(sent) == [("phys.pka.base.0", 12.4), ("phys.pka.base.1", 2.8)]


def test_a_paper_that_agrees_with_one_of_the_clients_pkas_is_no_disagreeing_note(room):  # noqa: F811
    from modeler_intake.room_specs import FileTriage

    _published_room(room)
    files, docs, extractions = (list(x) if not isinstance(x, dict) else dict(x) for x in _published_room.last)  # type: ignore[attr-defined]
    for name, text, facts, topics in (("ds.txt", METFORMIN, [("12.4", METFORMIN.strip()), ("2.8", METFORMIN.strip())], None),
                                      ("paper.txt", "pKa 12.4 (basic)\n", [("12.4", "pKa 12.4 (basic)")], ["literature"]),
                                      ("other.txt", "pKa 11.5 (basic)\n", [("11.5", "pKa 11.5 (basic)")], ["literature"])):
        v, d = _file(name, text.encode())
        if topics:
            v = v.model_copy(update={"triage": FileTriage(path=v.path, purpose="used", topics=topics, reason="a paper")})
        files.append(v)
        docs[v.sha256] = d
        extractions.append(Extraction(file=v.path, facts=[Fact(field="substance.pka", value=x, quote=q) for x, q in facts]))
    view = assemble(Inputs(files=files, docs=docs, question=room[2], question_confirmed=True, extractions=extractions))
    rows = [r for r in view.inputs if r.name.startswith("phys.pka")]
    assert [(r.name, r.value, r.status) for r in rows] == [("phys.pka.base.0", 12.4, "sponsor"), ("phys.pka.base.1", 2.8, "sponsor")]
    assert "reports 11.5" in rows[0].note and "reports 12.4" not in rows[0].note and "published" not in rows[1].note


def test_a_pick_is_matched_by_its_value_not_its_position(room):  # noqa: F811
    # picked 12.4 on the conflict's second slot's name; the second pKa (2.8) is never replaced by it, whatever the order
    stated = [("ds.txt", METFORMIN, [("12.4", METFORMIN.strip()), ("2.8", METFORMIN.strip())]),
              ("lit.txt", "pKa 11.5 (basic)\n", [("11.5", "pKa 11.5 (basic)")])]
    picked = Value(key="phys.pka.base.2", label="pKa (basic)", value=12.4, as_written="12.4", status="entered", note="picked")
    for files in (stated, stated[::-1]):
        view, rows = _with(room, files, entered=[picked])
        assert sorted((r.value, r.status) for r in rows) == [(2.8, "sponsor"), (12.4, "entered")]
        assert next(r for r in rows if r.status == "entered").name == "phys.pka.base.2"
        assert len({r.name for r in rows}) == 2
        assert not any("pka" in b.lower() for b in plan_publication(view, by="u").blocked)


def test_an_entered_pka_answers_the_missing_row_that_states_it(room):  # noqa: F811
    entered = Value(key="phys.pka.base.0", label="pKa (basic)", value=8.9, as_written="8.9", status="entered", note="basic")
    _view, rows = _with(room, [("t.txt", "pKa 8.9\n", [("8.9", "pKa 8.9")])])
    assert [(r.name, r.status) for r in rows if r.name.startswith("phys.pka")] == [("phys.pka", "missing")]
    _view, rows = _with(room, [("t.txt", "pKa 8.9\n", [("8.9", "pKa 8.9")])], entered=[entered])
    assert [(r.name, r.value, r.status) for r in rows] == [("phys.pka.base.0", 8.9, "entered")]


def test_two_files_disagreeing_block_until_a_person_picks_one(room):  # noqa: F811
    two = [("pka1.txt", "Drugx pKa 8.9 (basic)\n", [("8.9", "Drugx pKa 8.9 (basic)")]),
           ("pka2.txt", "Drugx pKa 9.5 (basic)\n", [("9.5", "Drugx pKa 9.5 (basic)")]),
           ("acid.txt", "pKa 3.1 (carboxylic acid)\n", [("3.1", "pKa 3.1 (carboxylic acid)")])]
    view, rows = _with(room, two)
    conflict = [r for r in rows if r.status == "conflict"]
    assert [(r.name, r.value) for r in conflict] == [("phys.pka.base.0", 8.9), ("phys.pka.base.1", 9.5)]
    assert any(b.startswith("pKa (basic): the sources disagree") for b in plan_publication(view, by="u").blocked)
    # the page's pick: the value of one side, entered at the first conflicting row's slot, with the person's reason
    picked = Value(key="phys.pka.base.0", label="pKa (basic)", value=9.5, as_written="9.5", status="entered",
                   note="picked 9.5 (D/pka2.txt) over 8.9: the newer potentiometric method")
    view, rows = _with(room, two, entered=[picked])
    assert sorted((r.name, r.value, r.status) for r in rows) == [("phys.pka.acid.0", 3.1, "sponsor"),
                                                                  ("phys.pka.base.0", 9.5, "entered")]
    assert "newer potentiometric" in next(r for r in rows if r.name == "phys.pka.base.0").note
    assert not any("pka" in b.lower() for b in plan_publication(view, by="u").blocked)


def test_an_entered_basic_pka_with_no_facts_is_its_row(room):  # noqa: F811
    entered = Value(key="phys.pka.base.0", label="pKa (basic)", value=12.4, as_written="12.4", status="entered", note="e-mail")
    _view, rows = _with(room, [], entered=[entered])
    assert [(r.name, r.value, r.status) for r in rows if r.name.startswith("phys.pka.base")] == [
        ("phys.pka.base.0", 12.4, "entered")]


def test_the_conflict_opens_the_inputs_with_its_sides_and_goes_once_picked(room):  # noqa: F811
    two = [("pka1.txt", "Drugx pKa 8.9 (basic)\n", [("8.9", "Drugx pKa 8.9 (basic)")]),
           ("pka2.txt", "Drugx pKa 9.5 (basic)\n", [("9.5", "Drugx pKa 9.5 (basic)")])]
    view, rows = _with(room, two)
    assert [(c.value, [s.file for s in c.sources]) for c in rows[0].choices] == [(8.9, ["D/pka1.txt"]), (9.5, ["D/pka2.txt"])]
    need = next(n for n in view.needs_you if n.id.startswith("conflict:substance.pka"))
    assert need.section == next(s.id for g in view.layout for s in g.sections if "inputs" in s.parts)
    picked = Value(key="phys.pka.base.1", label="pKa (basic)", value=8.9, as_written="8.9", status="entered", note="picked")
    view, rows = _with(room, two, entered=[picked])     # picked on the second row: it settles the pKa all the same
    assert [(r.name, r.value, r.status, r.choices) for r in rows] == [("phys.pka.base.1", 8.9, "entered", ())]
    assert not any(n.id.startswith("conflict:substance.pka") for n in view.needs_you)


def test_a_molecular_weight_conflict_row_offers_its_sides(room):  # noqa: F811
    view, _rows = _with(room, [])
    files, docs, extractions = (list(x) if not isinstance(x, dict) else dict(x) for x in _published_room.last)  # type: ignore[attr-defined]
    for name, value in (("mw1.txt", "412.5"), ("mw2.txt", "421.5")):
        v, d = _file(name, f"MW {value} g/mol\n".encode())
        files.append(v)
        docs[v.sha256] = d
        extractions.append(Extraction(file=v.path, facts=[Fact(field="substance.mw", value=value, unit="g/mol",
                                                               quote=f"MW {value} g/mol")]))
    view = assemble(Inputs(files=files, docs=docs, question=room[2], question_confirmed=True, extractions=extractions))
    mw = next(r for r in view.inputs if r.name == "phys.mw")
    assert mw.status == "conflict"
    sides = {c.value: [s.file for s in c.sources] for c in mw.choices}
    assert sides[421.5] == ["D/mw2.txt"] and "D/mw2.txt" not in sides[412.5]      # each side credits its own files
