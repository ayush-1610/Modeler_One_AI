"""T84: the remaining silent fallbacks of the Data room become explicit states (plan 2026-12-11 §T84, spec 2026-12-10 §5.5).

One test per row of the plan's table, each failing on `main` before T84:

1. a statistical set the client states as a count that no set of ours has: never the first candidate's subjects; a
   decision for a person, and STATISTICAL_SET_DIFFERS blocks the send until they settle it;
2. a sex split no file counts: the share of women is a "missing" row, "not stated", never 0 men and 0 women;
3. a dose's unit: read as the fact states it (its unit, else its own words), never "mg" by default; none stated blocks;
4. the solubility dose numbers: the free base's dose from the dose card, or held back (said) when a salt's base amount
   cannot be worked out, never the salt's mass as written;
5. a client's mean profile from a table that states no time unit: never read as hours, TIME_UNIT_NOT_STATED;
6. a concentration table that names no study: never the study "study"; a person names it, and the send waits.

The room is the synthetic Exampleamide delivery (software test data, no model called), edited per row."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from modeler_intake.room import document_parts
from modeler_intake.room_specs import ColumnSpec, Extraction, Fact, FileTriage, TableDescription
from modeler_project.dataroom import DataRoomStore, room_view
from modeler_project.dataroom.model import CheckedFact, DataRoomView, Value
from modeler_project.dataroom.publish import plan_publication
from modeler_project.dataroom.reading import read_uploads
from modeler_project.dataroom.synthetic import FOLDER, QUESTION, answers, delivery, seed
from modeler_project.store import FileProjectStore
from modeler_project.workspace import Workspace

pytestmark = pytest.mark.req("T84")

SYNOPSIS = "Clinical/EX-01 synopsis.pdf"
CONC = "Clinical/EX-01 concentrations.tsv"
DEMOGRAPHICS = "Clinical/EX-01 demographics.tsv"
AGENT = {"agent": "A8", "model": "recorded", "prompt": "t84"}


def _store(root: Path, *, extra: dict[str, str] | None = None, rename: dict[str, str] | None = None) -> DataRoomStore:
    """The synthetic delivery, read and seeded as the agents would answer it; `extra`: files added (path -> text, their
    triage and extraction written by the test); `rename`: a delivery file uploaded under another path."""
    store = DataRoomStore(Workspace(FileProjectStore(root), "t1", "p1"))
    files = delivery()
    for old, new in (rename or {}).items():
        files[f"{FOLDER}/{new}"] = files.pop(f"{FOLDER}/{old}")
    files |= {f"{FOLDER}/{k}": v.encode() for k, v in (extra or {}).items()}
    for name, data in files.items():
        store.add_upload(name, data, by="user:m")
    read_uploads(store, use_ocr=False, workers=1)
    if not rename:
        seed(store, confirmed=True)
        return store
    # `seed`, with each renamed file's answers under its new path (and no study its triage gives)
    moved = {f"{FOLDER}/{old}": f"{FOLDER}/{new}" for old, new in rename.items()}
    uploaded = {f.path: f for f in store.files()}
    parts = {old: document_parts(doc)[0].name for old, new in moved.items() if (doc := store.doc(uploaded[new].sha256))}
    parts |= {f.path: document_parts(doc)[0].name for f in uploaded.values() if (doc := store.doc(f.sha256))}
    triage, extractions = answers(parts)
    store.set_question(QUESTION, by="user:m", confirmed=True, reason="seeded")
    for t in triage:
        path = moved.get(t.path, t.path)
        if path in uploaded:
            store.put_triage(t.model_copy(update={"path": path, "study": "" if path != t.path else t.study}),
                             uploaded[path].sha256)
    for e in extractions:
        path = moved.get(e.file, e.file)
        if path in uploaded:
            e = e.model_copy(update={"file": path, "tables": [x.model_copy(update={"file": path}) for x in e.tables]})
            store.put_extraction(e, uploaded[path].sha256, agent=AGENT)
    return store


def _sha(store: DataRoomStore, path: str) -> str:
    return next(f.sha256 for f in store.files() if f.path == f"{FOLDER}/{path}")


def _edit(store: DataRoomStore, path: str, change: Callable[[Extraction], Extraction]) -> None:
    sha = _sha(store, path)
    got = store.extraction(sha)
    assert got is not None
    store.put_extraction(change(got[0]), sha, agent=got[1])


def _facts(path: str, *facts: Fact, drop: tuple[str, ...] = ()) -> Callable[[Extraction], Extraction]:
    """An extraction's facts less those of the fields `drop`, plus `facts`."""
    def change(e: Extraction) -> Extraction:
        return e.model_copy(update={"facts": [f for f in e.facts if f.field not in drop] + list(facts)})
    return change


def _add(store: DataRoomStore, path: str, *facts: Fact, topics: tuple[str, ...] = ("clinical_design",)) -> None:
    """An added file's triage and its quoted facts, as A6 and A8 would answer them."""
    sha = _sha(store, path)
    store.put_triage(FileTriage(path=f"{FOLDER}/{path}", purpose="used", topics=list(topics), study="EX-01",
                                reason="added for the test"), sha)
    store.put_extraction(Extraction(file=f"{FOLDER}/{path}", facts=list(facts)), sha, agent=AGENT)


def _settled(store: DataRoomStore, **chosen: str) -> DataRoomView:
    """The room with every suggested decision taken (and `chosen`: decision id -> option, a person's choice)."""
    for _ in range(3):                    # a choice can offer the next decision (the population after the analysis set)
        view = room_view(store)
        waiting = [d for d in view.decisions if not d.chosen and (d.suggested or d.id in chosen)]
        if not waiting:
            break
        for d in waiting:
            store.decide(d.id, chosen.get(d.id) or d.suggested, by="user:m", reason="the test's choice")
    return room_view(store)


def _blocked(view: DataRoomView) -> str:
    return " | ".join(plan_publication(view, by="user:m").blocked)


# --- 1. clinical.py: a stated statistical set that no set of ours has ---------------------------------------------------


def test_a_statistical_set_no_set_of_ours_has_is_a_decision_for_a_person(tmp_path):
    # the client states 5 subjects and names none; ours: 7 completers (subject 4 withdrew), a modeling set of 6
    stats = "Clinical/EX-01 statistics.txt"
    store = _store(tmp_path, extra={stats: "The statistical analysis set comprised 5 subjects.\n"})
    _add(store, stats, Fact(field="study.statistical_set", subject="EX-01", value="5",
                            quote="The statistical analysis set comprised 5 subjects"))
    view = _settled(store)
    study = view.studies[0]
    differs = [p for p in study.problems if p.code == "STATISTICAL_SET_DIFFERS"]
    assert differs and differs[0].severity == "error"
    assert "5 subjects" in differs[0].message
    # no set is offered as the client's: its subjects are not known (never the completers, the first candidate)
    assert "client_statistical" not in {s.name for s in study.sets}
    assert "the client states a statistical set of 5 subjects" in _blocked(view)
    # the person's decision, with nothing suggested; saying the room's sets stand settles it, said, and the send goes on
    decision = next(d for d in view.decisions if d.id == "statistical-set:EX-01")
    assert decision.suggested == "" and [o.id for o in decision.options] == ["ours"]
    store.decide(decision.id, "ours", by="user:m", reason="the client's count includes a subject the data do not")
    view = room_view(store)
    study = view.studies[0]
    assert not [p for p in study.problems if p.code == "STATISTICAL_SET_DIFFERS"]
    stands = next(p for p in study.problems if p.code == "STATISTICAL_SET_STANDS")
    assert stands.severity == "info" and "user:m" in stands.message
    assert "statistical set" not in _blocked(view)


def test_a_statistical_set_matched_by_hand_exclusions_needs_no_decision(tmp_path):
    # excluding two subjects by hand makes the completers less those excluded the client's 5: that set is the client's
    stats = "Clinical/EX-01 statistics.txt"
    store = _store(tmp_path, extra={stats: "The statistical analysis set comprised 5 subjects.\n"})
    _add(store, stats, Fact(field="study.statistical_set", subject="EX-01", value="5",
                            quote="The statistical analysis set comprised 5 subjects"))
    for subject in ("7", "8"):
        store.exclude("EX-01", subject, period="", reason="the CSR leaves it out", source="the CSR", by="user:m")
    view = _settled(store)
    study = view.studies[0]
    assert not [p for p in study.problems if p.code in ("STATISTICAL_SET_DIFFERS", "STATISTICAL_SET_STANDS")]
    assert len(next(s for s in study.sets if s.name == "client_statistical").subjects) == 5
    assert not [d for d in view.decisions if d.id == "statistical-set:EX-01"]


# --- 2. assemble.py: a sex split no file counts -------------------------------------------------------------------------


def _no_sex_column(e: Extraction) -> Extraction:
    return e.model_copy(update={"tables": [t.model_copy(update={"columns": [c for c in t.columns if c.role != "sex"]})
                                           for t in e.tables]})


@pytest.mark.parametrize("sex_fact", [True, False], ids=["the files say 'male and female'", "no file says the sex"])
def test_a_share_of_women_no_file_counts_is_a_missing_row_not_stated(tmp_path, sex_fact):
    store = _store(tmp_path)
    _edit(store, DEMOGRAPHICS, _no_sex_column)
    if not sex_fact:
        _edit(store, SYNOPSIS, _facts(SYNOPSIS, drop=("study.sex",)))
    view = _settled(store)
    rows = {r.name: r for r in view.inputs if r.block == "individual" and r.owner == "EX-01"}
    share = rows["ProportionOfFemales"]
    assert (share.value, share.status) == (None, "missing")
    assert "not stated" in share.note
    # and the study record carries no share (the MAP's limitation), never 0 % from no count
    from modeler_project.dataroom.publish import _individual

    study = view.studies[0]
    demographics, _note, _why = _individual(study, rows)
    assert demographics is None or "proportion_of_females" not in demographics


# --- 3. assemble.py, dosecard.py, administration.py: a dose's unit ------------------------------------------------------


def test_a_dose_unit_is_never_mg_by_default():
    from modeler_project.dataroom.administration import dose_in_mg, dose_unit

    assert dose_in_mg(100.0, "") is None                       # not stated: never mg
    assert dose_in_mg(0.1, "g") == (100.0, False)
    # the unit a fact states, else the one its own words write; none, or two, is not stated
    assert dose_unit("mg", "100") == "mg"
    assert dose_unit("", "0.1 g") == "g" and dose_unit("", "250 µg") == "µg" and dose_unit("", "2 x 50 mg") == "mg"
    assert dose_unit("", "2 mg/kg") == "mg/kg"
    assert dose_unit("", "100") == "" and dose_unit("", "100 mg or 0.1 g") == ""


def test_a_dose_card_with_no_stated_unit_gives_no_amount_and_says_so():
    from modeler_project.dataroom.dosecard import dose_card

    unstated = CheckedFact(fact=Fact(field="study.dose", subject="EX-01", value="100", quote="a dose of 100"), ok=True,
                           number=100.0)
    card, problems = dose_card([unstated])
    assert card is not None and card.dose_as_base_mg is None and card.molar_dose_umol is None
    said = next(p for p in problems if p.code == "DOSE_UNIT_NOT_STATED")
    assert said.severity == "error" and "100" in said.message
    # a unit the fact's words write is read, and a gram is 1000 mg on the card
    in_words = CheckedFact(fact=Fact(field="study.dose", subject="EX-01", value="0.1 g", quote="0.1 g"), ok=True,
                           number=0.1)
    card, problems = dose_card([in_words])
    assert card is not None and card.dose_as_base_mg == 100.0 and not problems


def test_a_dose_whose_unit_only_its_words_write_is_sent_in_that_unit(tmp_path):
    # "0.1 g" read with no unit of its own: 100 mg, never 0.1 mg (the arms' own words state no dose here, so each arm
    # is given the study's)
    dosing = "Clinical/EX-01 dosing.txt"
    store = _store(tmp_path, extra={dosing: "Treatments: A = Refamide (reference product); B = Exampleamide (test "
                                            "product).\nEach subject received 0.1 g of Exampleamide.\n"})
    _edit(store, SYNOPSIS, _facts(SYNOPSIS, drop=("study.dose", "study.treatment_code")))
    _add(store, dosing,
         Fact(field="study.treatment_code", subject="A", product="Refamide 100 mg", value="Refamide (reference product)",
              quote="A = Refamide (reference product)"),
         Fact(field="study.treatment_code", subject="B", product="Exampleamide 100 mg",
              value="Exampleamide (test product)", quote="B = Exampleamide (test product)"),
         Fact(field="study.dose", subject="EX-01", value="0.1 g", quote="Each subject received 0.1 g"))
    view = _settled(store)
    doses = [r for r in view.inputs if r.name == "InputDose"]
    assert doses and all((r.value, r.unit) == (0.1, "g") for r in doses)
    plan = plan_publication(view, by="user:m")
    assert plan.datasets and all(d.study["dose_mg"] == 100.0 for d in plan.datasets)
    assert view.dose_card is not None and view.dose_card.dose_as_base_mg == 100.0


def test_a_dose_row_with_no_unit_blocks_the_send(tmp_path):
    view = _settled(_store(tmp_path))
    rows = tuple(r.model_copy(update={"unit": ""}) if r.name == "InputDose" else r for r in view.inputs)
    blocked = _blocked(view.model_copy(update={"inputs": rows}))
    assert "the dose unit is not stated" in blocked


# --- 4. assemble.py: the solubility dose number ------------------------------------------------------------------------

SALT = "Drug substance/Exampleamide hydrochloride.txt"
SALT_TEXT = ("Exampleamide is supplied as the hydrochloride salt.\n"
             "Exampleamide hydrochloride: molecular weight 449.0 g/mol.\n")
SALT_FORM = Fact(field="substance.salt", value="hydrochloride", quote="supplied as the hydrochloride salt")
SALT_MW = Fact(field="substance.mw", subject="Exampleamide hydrochloride", value="449.0", unit="g/mol",
               quote="Exampleamide hydrochloride: molecular weight 449.0 g/mol")


def _water(view: DataRoomView):
    return next(r for r in view.solubility if r.medium == "Water")


def test_the_solubility_dose_number_is_the_free_base_dose_from_the_dose_card(tmp_path):
    store = _store(tmp_path, extra={SALT: SALT_TEXT})
    _add(store, SALT, SALT_FORM, SALT_MW, topics=("drug_substance",))
    view = _settled(store, **{"dose-basis": "salt"})          # 100 mg of the salt
    card = view.dose_card
    assert card is not None and card.basis == "salt" and card.dose_as_base_mg == pytest.approx(100 * 412.5 / 449.0, abs=1e-3)
    water = _water(view)                                      # 0.21 mg/mL; Do = dose / (250 mL × Cs)
    assert water.dose_number == pytest.approx(card.dose_as_base_mg / (250 * 0.21), abs=1e-3)
    assert not [p for p in view.problems if p.code == "DOSE_NUMBER_HELD_BACK"]


def test_the_solubility_dose_number_is_held_back_when_the_base_dose_cannot_be_worked_out(tmp_path):
    store = _store(tmp_path, extra={SALT: SALT_TEXT})
    _add(store, SALT, SALT_FORM, topics=("drug_substance",))   # the salt's MW is not given
    view = _settled(store, **{"dose-basis": "salt"})
    assert view.dose_card is not None and view.dose_card.dose_as_base_mg is None
    assert all(r.dose_number is None and r.volume_for_dose_ml is None for r in view.solubility)
    assert not view.absorption
    held = next(p for p in view.problems if p.code == "DOSE_NUMBER_HELD_BACK")
    assert "molecular weight is not known" in held.message and "free base" in held.message


def test_the_solubility_dose_number_of_a_dose_per_kg_is_held_back(tmp_path):
    # 2 mg/kg is no amount in mg: never a dose number for 2 mg
    dosing = "Clinical/EX-01 dosing.txt"
    store = _store(tmp_path, extra={dosing: "Each subject received 2 mg/kg of Exampleamide.\n"})
    _edit(store, SYNOPSIS, _facts(SYNOPSIS, drop=("study.dose",)))
    _add(store, dosing, Fact(field="study.dose", subject="EX-01", value="2", unit="mg/kg",
                             quote="Each subject received 2 mg/kg"))
    view = _settled(store)
    assert all(r.dose_number is None for r in view.solubility)
    held = next(p for p in view.problems if p.code == "DOSE_NUMBER_HELD_BACK")
    assert "per kg body weight" in held.message


# --- 5. observed.py: a client's mean profile with no stated time unit ---------------------------------------------------


def _means_table(time_unit: str):
    from modeler_intake.room import read_file
    from modeler_project.dataroom.extract import read_table

    text = "Statistic,0,1,2,4\nMean,0,10,8,5\nSD,0,2,1.5,1\n"
    desc = TableDescription(file="means.csv", kind="concentrations", part="sheet:means", header_lines=[1], first_line=2,
                            last_line=3, time_unit=time_unit, value_unit="ng/mL",
                            columns=[ColumnSpec(index=1, role="statistic")] + [
                                ColumnSpec(index=2 + i, role="value", time=float(t)) for i, t in enumerate((0, 1, 2, 4))])
    f = read_file("means.csv", text.encode())
    return read_table(desc, f.document, file="means.csv", sha256=f.sha256)


@pytest.mark.parametrize("unit", ["", "Zeit"], ids=["no time unit", "a unit code does not know"])
def test_a_client_mean_with_no_stated_time_unit_is_never_read_as_hours(unit):
    from modeler_project.dataroom.observed import client_means

    means, problems = client_means(_means_table(unit))
    assert not means                                           # no profile on a time axis nobody stated
    said = next(p for p in problems if p.code == "TIME_UNIT_NOT_STATED")
    assert said.severity == "error" and "not read as hours" in said.message
    # a stated unit is read as before: minutes are hours / 60
    means, problems = client_means(_means_table("min"))
    assert [p.time_h for p in means[0].points] == [0.0, round(1 / 60, 6), round(2 / 60, 6), round(4 / 60, 6)]
    assert not [p for p in problems if p.code == "TIME_UNIT_NOT_STATED"]


def test_a_table_with_no_mean_line_and_no_time_unit_says_nothing_of_client_means():
    # an actual-times sheet (subjects only): no client mean to hold back, so no check that would block the send
    from modeler_intake.room import read_file
    from modeler_project.dataroom.extract import read_table
    from modeler_project.dataroom.observed import client_means

    desc = TableDescription(file="t.csv", kind="concentrations", part="sheet:t", header_lines=[1], first_line=2,
                            last_line=3, time_unit="", columns=[ColumnSpec(index=1, role="subject")] + [
                                ColumnSpec(index=2 + i, role="actual_time", time=float(t)) for i, t in enumerate((0, 1))])
    f = read_file("t.csv", b"Subject,0,1\n1,0.02,1.05\n2,0,0.98\n")
    assert client_means(read_table(desc, f.document, file="t.csv", sha256=f.sha256)) == ([], [])


# --- 6. assemble.py: a concentration table that names no study ----------------------------------------------------------


def test_a_concentration_table_that_names_no_study_waits_for_a_person_to_name_it(tmp_path):
    plasma = "Clinical/Plasma concentrations.tsv"          # a file name that names no study either
    store = _store(tmp_path, rename={CONC: plasma})
    _edit(store, plasma, lambda e: e.model_copy(update={"tables": [t.model_copy(update={"about": ""}) for t in e.tables]}))
    view = _settled(store)
    study = view.studies[0]
    assert study.study_id != "study"                     # never made up

    from modeler_project.dataroom.assemble import STUDY_ID_INPUT

    unnamed = next(p for p in study.problems if p.code == "STUDY_NOT_NAMED")
    assert unnamed.severity == "error" and "Plasma concentrations.tsv" in unnamed.message
    assert "names no study" in _blocked(view)
    row = next(r for r in view.inputs if r.name == STUDY_ID_INPUT)
    assert row.status == "missing" and row.value is None
    assert any(q.input == STUDY_ID_INPUT for q in view.requests)
    # a person names it, with the reason: the study is theirs, said, and the send no longer waits for it
    store.enter(Value(key=STUDY_ID_INPUT, label="Study id", value="EX-01"), by="user:m", reason="the protocol's number")
    view = _settled(store)
    study = view.studies[0]
    assert study.study_id == "EX-01"
    assert not [p for p in study.problems if p.code == "STUDY_NOT_NAMED"]
    row = next(r for r in view.inputs if r.name == STUDY_ID_INPUT)
    assert (row.value, row.status) == ("EX-01", "entered")
    assert "names no study" not in _blocked(view)
