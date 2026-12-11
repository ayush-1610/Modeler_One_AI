"""The Data room's code half (plan 2026-11-21 v2 §8, §9): tables read from an agent's description, facts checked
against their quotes, the analysis sets, mean profiles, NCA beside the client's, dissolution checks and fits,
solubility, decisions, data requests and PK-Sim inputs. A synthetic delivery (Exampleamide); no client data.
"""

from __future__ import annotations

import re

import pytest

from modeler_intake.room import document_parts
from modeler_intake.room_specs import ColumnSpec as C
from modeler_intake.room_specs import Extraction, Fact, FileTriage, ProductRef, QuestionCard, TableDescription
from modeler_intake.source import parse_document
from modeler_project import dataset_register, evidence_register
from modeler_project.blinded_sources import BlindedSources
from modeler_project.dataroom.assemble import Inputs, _sex_why, assemble
from modeler_project.dataroom.clinical import subjects_in
from modeler_project.dataroom.extract import check_fact, parse_number, read_table
from modeler_project.dataroom.model import DataRoomView, FileView
from modeler_project.dataroom.publish import plan_publication, publish
from modeler_project.dataroom.withheld import RoomWithheld, withheld_of

pytestmark = pytest.mark.req("T-47")

TIMES = (0, 0.5, 1, 2, 4, 8, 12, 24)
# subject, sequence, treatment, period, concentrations ("." missing, 0 below the LLOQ)
PROFILE_A = ("0", "5.1", "12.0", "20.4", "15.2", "8.1", "4.0", "1.1")
PROFILE_B = ("0", "6.0", "13.5", "21.0", "14.1", "7.6", "3.8", "1.0")
ROWS = [("1", "AB", "A", "1", PROFILE_A), ("1", "AB", "B", "2", PROFILE_B),
        ("2", "BA", "B", "1", PROFILE_B), ("2", "BA", "A", "2", PROFILE_A),
        ("3", "AB", "A", "1", PROFILE_A), ("3", "AB", "B", "2", ("0", "0", "0", "0", "0", "0", "0", "0")),   # all BLQ
        ("4", "BA", "B", "1", PROFILE_B), ("4", "BA", "A", "2", ("0", "5.1", "12.0", "20.4", "15.2", ".", ".", ".")),  # stopped
        ("5", "AB", "A", "1", PROFILE_A), ("5", "AB", "B", "2", PROFILE_B[:-1] + (".",)),        # 24 h sample missing
        ("6", "BA", "B", "1", PROFILE_B), ("6", "BA", "A", "2", PROFILE_A)]
CONC = "SUB\tSEQ\tTRT\tPER\t" + "\t".join(f"{t:g}" for t in TIMES) + "\n" + "".join(
    "\t".join((s, q, t, p, *v)) + "\n" for s, q, t, p, v in ROWS)
DISS = "Unit\t5\t10\t15\t30\t45\n" + "".join(f"{u}\t{50 + u}\t{70 + u}\t{80 + u}\t{88 + u % 3}\t{96 + u % 3}\n" for u in range(1, 7)) \
    + "Mean\t53.5\t73.5\t83.5\t91\t97\n"   # 30 min: the units give 89.0, the client wrote 91
SOL = "Medium\tpH\tSolubility\nWater\t6.5\t0.20\npH 1.2 HCl\t1.2\t4.0\n"
NOTES = ("# Study EX-01 synopsis\n\nTreatments: A = reference product (Refamide 100 mg); B = test product.\n"
         "Subjects withdrawn: 4 (adverse event in period 2).\nAll subjects were of Asian origin.\n"
         "Each subject received 100 mg with 240 mL of water after an overnight fast.\n")


def _file(name: str, data: bytes) -> tuple[FileView, object]:
    doc = parse_document(data, name)
    return FileView(path=f"D/{name}", name=name, sha256=doc.file_sha256, kind="delimited"), doc


def _conc_description(part: str) -> TableDescription:
    return TableDescription(file="D/conc.tsv", kind="concentrations", about="EX-01", part=part, header_lines=[1],
                            first_line=2, last_line=len(ROWS) + 1, time_unit="h", value_unit="ng/mL", zero_means_blq=True,
                            columns=[C(index=1, role="subject"), C(index=2, role="sequence"), C(index=3, role="treatment"),
                                     C(index=4, role="period")] + [C(index=5 + i, role="value", time=t) for i, t in enumerate(TIMES)])


@pytest.fixture
def room():
    files, docs = [], {}
    for name, data in (("conc.tsv", CONC), ("diss.tsv", DISS), ("sol.tsv", SOL), ("synopsis.md", NOTES)):
        view, doc = _file(name, data.encode())
        files.append(view)
        docs[view.sha256] = doc
    part = {f.name: document_parts(docs[f.sha256])[0].name for f in files}
    question = QuestionCard(question="Is the test product bioequivalent in vivo?", products=[
        ProductRef(name="Refamide 100 mg", role="reference"), ProductRef(name="Exampleamide 100 mg", role="test")])
    quote_codes = "Treatments: A = reference product (Refamide 100 mg); B = test product."
    extractions = [
        Extraction(file="D/conc.tsv", tables=[_conc_description(part["conc.tsv"])]),
        Extraction(file="D/diss.tsv", tables=[TableDescription(
            file="D/diss.tsv", kind="dissolution", part=part["diss.tsv"], header_lines=[1], first_line=2, last_line=7,
            summary_lines={"mean": 8}, time_unit="min", value_unit="%", constants={"medium": "pH 6.8 phosphate buffer"},
            columns=[C(index=1, role="unit")] + [C(index=2 + i, role="value", time=t, group="LOT-1")
                                                 for i, t in enumerate((5, 10, 15, 30, 45))])]),
        Extraction(file="D/sol.tsv", tables=[TableDescription(
            file="D/sol.tsv", kind="solubility", part=part["sol.tsv"], header_lines=[1], first_line=2, last_line=3,
            value_unit="mg/mL", columns=[C(index=1, role="medium"), C(index=2, role="ph"), C(index=3, role="solubility")])]),
        Extraction(file="D/synopsis.md", facts=[
            Fact(field="study.treatment_code", subject="A", value="reference product", product="Refamide 100 mg", quote=quote_codes),
            Fact(field="study.treatment_code", subject="B", value="test product", product="Exampleamide 100 mg", quote=quote_codes),
            Fact(field="study.excluded_subjects", subject="EX-01", value="4", note="adverse event in period 2",
                 quote="Subjects withdrawn: 4 (adverse event in period 2)."),
            Fact(field="study.ethnicity", subject="EX-01", value="Asian", quote="All subjects were of Asian origin."),
            Fact(field="study.dose", subject="EX-01", value="100", unit="mg", quote="Each subject received 100 mg"),
            Fact(field="study.water", subject="EX-01", value="240", unit="mL", quote="100 mg with 240 mL of water"),
            Fact(field="product.batch", value="LOT-1", product="Exampleamide 100 mg", quote="B = test product"),   # refused
            Fact(field="substance.mw", value="412.5", unit="g/mol", quote="molecular weight 412.5 g/mol"),          # refused
        ])]
    return files, docs, question, extractions


def test_a_number_is_read_only_when_written_as_one():
    assert [parse_number(t) for t in ("12.5", "1,234.5", "−3", "<0.5", "BLQ", ".", "12,5", "1.2e-3")] == [
        12.5, 1234.5, -3.0, None, None, None, None, 0.0012]


def test_a_subject_list_is_read_with_its_ranges():
    assert subjects_in("03-05, 07, 11 to 13 and 20") == ["3", "4", "5", "7", "11", "12", "13", "20"]


def test_a_table_is_read_cell_by_cell_from_its_description_with_each_cells_place(room):
    files, docs, _q, extractions = room
    conc = files[0]
    table = read_table(extractions[0].tables[0], docs[conc.sha256], file=conc.path, sha256=conc.sha256)
    assert not table.problems and len(table.rows) == len(ROWS)
    first = table.rows[0].cells
    assert [c.text for c in first[:4]] == ["1", "AB", "A", "1"] and first[6].text == "12.0" and first[6].time == 1
    assert first[6].chip.line == 2 and first[6].chip.cell == 7 and first[6].chip.ref == "G2"


def test_a_fact_stands_only_when_its_quote_is_in_the_file_and_its_value_in_the_quote(room):
    files, docs, _q, extractions = room
    synopsis = files[3]
    checked = [check_fact(f, docs[synopsis.sha256], file=synopsis.path, sha256=synopsis.sha256) for f in extractions[3].facts]
    assert [c.ok for c in checked] == [True, True, True, True, True, True, False, False]
    assert "not in its quote" in checked[6].problem and "not in" in checked[7].problem
    assert checked[2].chip.part == "body" and checked[4].number == 100.0


def test_the_sets_follow_the_rules_and_say_why_each_subject_is_out(room):
    files, docs, question, extractions = room
    view = assemble(Inputs(files=files, docs=docs, question=question, extractions=extractions))
    (study,) = view.studies
    sets = {s.name: s.subjects for s in study.sets}
    assert sets["dosed"] == ("1", "2", "3", "4", "5", "6")
    assert sets["completed"] == ("1", "2", "3", "5", "6")             # 4 withdrawn (the client says so, and stopped early)
    assert sets["modeling"] == ("1", "2", "5", "6")                   # 3: every sample below the LLOQ in period 2
    assert sets["auc"] == ("1", "2", "6")                             # 5: the 24 h sample missing
    assert "LLOQ" in study.excluded["3"] and "adverse event" in study.excluded["4"]
    assert [a.role for a in study.arms] == ["reference", "test"]


def test_mean_profiles_count_below_the_lloq_as_zero_and_leave_it_out_of_the_geometric_mean(room):
    files, docs, question, extractions = room
    (study,) = assemble(Inputs(files=files, docs=docs, question=question, extractions=extractions)).studies
    arm_a = next(p for p in study.profiles if p.treatment == "A" and p.analysis_set == "modeling")
    at_1h = next(p for p in arm_a.points if p.time_h == 1)
    assert (arm_a.n_subjects, at_1h.n, at_1h.mean, round(at_1h.geomean, 6)) == (4, 4, 12.0, 12.0)
    predose = next(p for p in arm_a.points if p.time_h == 0)
    assert (predose.mean, predose.n_geo, predose.geomean, predose.n_blq) == (0.0, 0, None, 4)


def test_exposure_per_arm_uses_the_modeling_set_for_cmax_and_the_auc_set_for_auc(room):
    files, docs, question, extractions = room
    (study,) = assemble(Inputs(files=files, docs=docs, question=question, extractions=extractions)).studies
    cmax_a = next(e for e in study.exposures if e.treatment == "A" and e.metric == "cmax")
    auc_a = next(e for e in study.exposures if e.treatment == "A" and e.metric == "auc_t")
    assert (cmax_a.n, cmax_a.value, auc_a.n) == (4, 20.4, 3)


def test_dissolution_is_averaged_from_the_units_and_checked_against_the_clients_mean(room):
    files, docs, question, extractions = room
    view = assemble(Inputs(files=files, docs=docs, question=question, extractions=extractions))
    (profile,) = view.dissolution
    assert profile.n_units == 6 and profile.times_min == (5, 10, 15, 30, 45) and profile.mean[0] == 53.5
    assert profile.product == ""                                      # LOT-1's batch fact was refused: no product guessed
    assert profile.weibull["converged"] and profile.plateau is False and profile.very_rapid is False
    (differs,) = [p for p in profile.problems if p.code == "MEAN_ROW_DIFFERS"]
    assert differs.message.startswith("30 min") and differs.where.line == 8


def test_solubility_gives_the_volume_the_dose_needs(room):
    files, docs, question, extractions = room
    view = assemble(Inputs(files=files, docs=docs, question=question, extractions=extractions))
    water = next(r for r in view.solubility if r.medium == "Water")
    assert (water.solubility_mg_ml, water.volume_for_dose_ml, water.fraction_in_glass) == (0.2, 500.0, 0.5)


def test_decisions_requests_and_inputs_say_what_is_proposed_and_what_is_missing(room):
    files, docs, question, extractions = room
    view = assemble(Inputs(files=files, docs=docs, question=question, extractions=extractions,
                           decisions={"population:EX-01": {"chosen": "European_ICRP_2002", "reason": "sensitivity", "by": "u"}}))
    decisions = {d.id: d for d in view.decisions}
    assert decisions["analysis-set:EX-01"].suggested == "modeling"
    assert decisions["population:EX-01"].suggested == "Asian_Tanaka_1996"
    assert decisions["population:EX-01"].chosen == "European_ICRP_2002"
    assert decisions["solubility-ref"].suggested == "sol-0"          # water
    titles = [r.title for r in view.requests]
    assert any("Subject 3" in t and "LLOQ" in t for t in titles)
    assert "Molecular weight" in titles                               # its fact was refused: Missing, asked for
    inputs = {(r.block, r.owner, r.name): r for r in view.inputs}
    assert inputs[("individual", "EX-01", "Population")].value == "European_ICRP_2002"
    assert inputs[("compound", "", "phys.mw")].status == "missing"
    assert inputs[("compound", "", "phys.solubility.ref")].value == 0.2
    assert inputs[("protocol", "EX-01 · A", "InputDose")].value == 100.0
    assert any(p.code == "FACT_REFUSED" for p in view.problems)


def test_the_room_says_what_each_screen_needs_in_a_persons_words(room):
    # the Data room's page (plan §5, §10): every section in the rail, the fitted release curve to draw over the means,
    # decisions and problems in words, and the input a person may enter for a missing compound value
    files, docs, question, extractions = room
    view = assemble(Inputs(files=files, docs=docs, question=question, extractions=extractions))
    assert [s.id for s in view.sections] == ["files", "requirements", "substance", "adme", "formulation", "solubility",
                                             "dissolution", "clinical", "observed", "decisions", "requests", "plan", "inputs"]
    sections = {s.id: s for s in view.sections}
    assert sections["observed"].finding.startswith("2 mean profiles")
    assert sections["plan"].finding == "3 simulations: 1 calibration, 1 verification, 1 prediction"
    (profile,) = view.dissolution
    curve = dict(profile.weibull_curve)
    assert curve[0.0] == 0.0 and max(curve) == profile.times_min[-1]
    t50 = profile.weibull["t50_min"]
    below, above = max(t for t in curve if t <= t50), min(t for t in curve if t >= t50)
    assert curve[below] <= 50.0 <= curve[above]                       # half the dose dissolved at t50, as fitted
    population = next(d for d in view.decisions if d.id == "population:EX-01")
    assert {o.id: o.label for o in population.options}["Asian_Tanaka_1996"] == "Asian (Tanaka 1996)"
    mw = next(r for r in view.requests if r.title == "Molecular weight")
    assert mw.input == "phys.mw"
    refused = [p.message for p in view.problems if p.code == "FACT_REFUSED"]
    assert any(m.startswith("molecular weight “412.5”") for m in refused) and not any("substance.mw" in m for m in refused)


DISS_REF = "Unit\t5\t10\t15\t30\t45\n" + "".join(f"{u}\t{55 + u}\t{75 + u}\t{84 + u}\t{90 + u % 3}\t{97 + u % 3}\n" for u in range(1, 7))
BATCHES = "Batches: LOT-1 is the test product; LOT-R is the reference product.\n"


def _published_room(room, extra_facts=()):
    files, docs, question, extractions = room
    files, docs = list(files), dict(docs)
    extra = []
    for name, data in (("diss_ref.tsv", DISS_REF), ("batches.txt", BATCHES)):
        view, doc = _file(name, data.encode())
        files.append(view)
        docs[view.sha256] = doc
        extra.append((view, doc))
    (_ref_view, ref_doc), _ = extra
    extractions = list(extractions) + [
        Extraction(file="D/diss_ref.tsv", tables=[TableDescription(
            file="D/diss_ref.tsv", kind="dissolution", part=document_parts(ref_doc)[0].name, header_lines=[1], first_line=2,
            last_line=7, time_unit="min", value_unit="%", constants={"medium": "pH 6.8 phosphate buffer"},
            columns=[C(index=1, role="unit")] + [C(index=2 + i, role="value", time=t, group="LOT-R")
                                                 for i, t in enumerate((5, 10, 15, 30, 45))])]),
        Extraction(file="D/synopsis.md", facts=[
            Fact(field="study.fasting", subject="EX-01", value="overnight fast", quote="after an overnight fast")]),
        Extraction(file="D/batches.txt", facts=[
            Fact(field="product.batch", value="LOT-1", product="Exampleamide 100 mg", quote="LOT-1 is the test product"),
            Fact(field="product.batch", value="LOT-R", product="Refamide 100 mg", quote="LOT-R is the reference product")])]
    for name, text, fact in extra_facts:
        v, d = _file(name, text.encode())
        files.append(v)
        docs[v.sha256] = d
        extractions.append(Extraction(file=f"D/{name}", facts=[fact]))
    _published_room.last = (files, docs, extractions)  # type: ignore[attr-defined]
    view = assemble(Inputs(files=files, docs=docs, question=question, question_confirmed=True, extractions=extractions))
    decisions = {d.id: {"chosen": d.suggested, "reason": "as suggested", "by": "user:m"} for d in view.decisions}
    return assemble(Inputs(files=files, docs=docs, question=question, question_confirmed=True, extractions=extractions,
                           decisions=decisions))


def test_nothing_is_sent_while_a_decision_waits_or_an_arm_has_no_release(room):
    from modeler_project.dataroom.publish import plan_publication

    files, docs, question, extractions = room
    view = assemble(Inputs(files=files, docs=docs, question=question, question_confirmed=False, extractions=extractions))
    blocked = " ".join(plan_publication(view, by="user:m").blocked)
    assert "decisions waiting" in blocked and "not confirmed" in blocked and "has no release input" in blocked


def test_send_to_the_model_lands_the_arms_profiles_and_the_release_once(room, tmp_path):
    from modeler_project import dataset_register, evidence_register
    from modeler_project.dataroom.publish import plan_publication, publish
    from modeler_project.store import FileProjectStore
    from modeler_project.workspace import Workspace

    view = _published_room(room)
    plan = plan_publication(view, by="user:m")
    assert plan.blocked == ()
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    first = publish(ws, view, hidden=BlindedSources(), by="user:m", reason="inputs confirmed")
    assert first["datasets"] == 2 and first["evidence"] >= 8 and first["skipped"] == 0
    again = publish(ws, view, hidden=BlindedSources(), by="user:m", reason="again")                 # the same content: nothing new, nothing replaced
    assert (again["evidence"], again["datasets"], again["skipped"], again["superseded"]) == (0, 0, first["evidence"] + 2, 0)
    landed = {d.study["study_id"]: d for d in dataset_register.datasets(ws)}
    arm_a = landed["EX-01-A"]
    assert arm_a.state == "ACCEPTED" and arm_a.study["n"] == 4 and arm_a.study["dose_mg"] == 100.0
    # no demographics table: the individual is left for a person to give (D-29), never a silent default
    assert arm_a.study["formulation_name"] == "Refamide_100_mg" and arm_a.study["demographics"] is None
    assert arm_a.demographics_choice is None and arm_a.study["water_ml_per_kg"] is None
    assert [s.statistic for s in arm_a.series] == ["arithmetic_mean", "geometric_mean"] and arm_a.series[0].values[0] is None
    targets = {e.target: e for e in evidence_register.items(ws)}
    assert targets["form.Refamide_100_mg.type"].value == "Weibull" and targets["phys.solubility.ref"].value == 0.2
    assert all(e.state == "ACCEPTED" for e in targets.values())


def test_a_facts_number_is_the_value_not_a_count_or_a_tolerance():
    from modeler_project.dataroom.extract import number_of

    cases = [("1 x 90 mg", "mg"), ("240±2 mL", "mL"), ("30 +/- 6", "years"), ("0.500", ""), ("18-44", ""), ("0 / 0.5 / 1", "h")]
    assert [number_of(v, u) for v, u in cases] == [90.0, 240.0, 30.0, 0.5, None, None]


def test_one_sentence_defining_several_treatment_codes_gives_one_arm_per_code(room):
    files, docs, question, extractions = room
    synopsis = Extraction(file="D/synopsis.md", facts=[Fact(
        field="study.treatment_code", value="A = reference product (Refamide 100 mg); B = test product",
        quote="Treatments: A = reference product (Refamide 100 mg); B = test product.")])
    view = assemble(Inputs(files=files, docs=docs, question=question, extractions=[extractions[0], synopsis]))
    (study,) = view.studies
    assert [(a.treatment, a.role, a.product) for a in study.arms] == [
        ("A", "reference", "Refamide 100 mg"), ("B", "test", "Exampleamide 100 mg")]


def _page_pdf(rows: list[list[tuple[float, str]]]) -> bytes:
    """A one-page PDF: each row a line of (x, text) cells, 16 points apart."""
    ops = "\n".join(f"BT /F1 10 Tf {x} {700 - 16 * r} Td ({text}) Tj ET" for r, row in enumerate(rows) for x, text in row)
    stream = ops.encode("latin-1")
    objects = [b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n", b"2 0 obj << /Type /Pages /Kids [4 0 R] /Count 1 >> endobj\n",
               b"3 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >> endobj\n",
               (b"4 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> "
                b"/Contents 5 0 R >> endobj\n"),
               f"5 0 obj << /Length {len(stream)} >> stream\n".encode() + stream + b"\nendstream endobj\n"]
    body, offsets = b"%PDF-1.4\n", []
    for obj in objects:
        offsets.append(len(body))
        body += obj
    xref = len(body)
    body += f"xref\n0 {len(offsets) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return body + f"trailer << /Size {len(offsets) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()


def test_a_page_line_missing_a_cell_has_its_cells_placed_under_their_columns():
    cols = (72, 160, 240, 320)
    pdf = _page_pdf([list(zip(cols, ("Unit", "5", "10", "15"), strict=True)), list(zip(cols, ("1", "81", "88", "90"), strict=True)),
                     [(72, "2"), (160, "80"), (320, "91")]])   # vessel 2 has no 10 min value
    doc = parse_document(pdf, "diss.pdf")
    desc = TableDescription(file="diss.pdf", kind="dissolution", part="p1", header_lines=[1], first_line=2, last_line=3,
                            columns=[C(index=1, role="unit")] + [C(index=i + 2, role="value", time=t) for i, t in enumerate((5, 10, 15))])
    table = read_table(desc, doc, file="diss.pdf", sha256=doc.file_sha256)
    assert not table.problems
    second = {c.time: c.text for c in table.rows[1].cells if c.role == "value"}
    assert second == {5: "80", 10: "", 15: "91"}


def test_an_existing_projects_client_files_open_in_the_data_room_once(tmp_path):
    from modeler_project.dataroom.reading import import_existing
    from modeler_project.dataroom.store import DataRoomStore
    from modeler_project.intake_files import open_delivery, record_arrival
    from modeler_project.store import FileProjectStore
    from modeler_project.workspace import Workspace

    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    delivery = open_delivery(ws, by="user:m")
    for name, data in (("conc.tsv", CONC.encode()), ("synopsis.md", NOTES.encode()), ("again.tsv", CONC.encode())):
        record_arrival(ws, data, name, delivery=delivery, by="user:m")
    store = DataRoomStore(ws)
    added = import_existing(store, by="user:m")
    assert [u["name"] for u in added] == ["conc.tsv", "synopsis.md"]
    assert import_existing(store, by="user:m") == [] and len(store.uploads()) == 2


def test_files_read_in_parallel_on_a_job_thread_are_read_by_fresh_interpreters_and_alike(tmp_path, monkeypatch):
    """A room run reads on a job thread of the API: its pool's workers are fresh interpreters (spawn), never forks of a
    multi-threaded process, which can deadlock (a run that stayed `running` in CI, 2026-11-27), and they read every
    file as one worker does."""
    import threading
    from concurrent.futures import ProcessPoolExecutor

    from modeler_project.dataroom import reading
    from modeler_project.dataroom.store import DataRoomStore
    from modeler_project.dataroom.synthetic import delivery
    from modeler_project.store import FileProjectStore
    from modeler_project.workspace import Workspace

    def room(name: str) -> DataRoomStore:
        store = DataRoomStore(Workspace(FileProjectStore(tmp_path / name), "t1", "p1"))
        for upload, data in delivery().items():
            store.add_upload(upload, data, by="user:m")
        return store

    methods: list[str] = []

    def pool(*args, **kwargs):
        methods.append(kwargs["mp_context"].get_start_method())
        return ProcessPoolExecutor(*args, **kwargs)

    monkeypatch.setattr(reading, "ProcessPoolExecutor", pool)
    read: dict[str, list] = {}
    job = threading.Thread(target=lambda: read.setdefault("pool", reading.read_uploads(room("pool"), use_ocr=False,
                                                                                         workers=3)))
    job.start()
    job.join(timeout=120)
    assert not job.is_alive() and methods == ["spawn"]
    one = reading.read_uploads(room("one"), use_ocr=False, workers=1)
    assert len(one) > 1 and read["pool"] == one


# --- the independent review's cases (2026-11-22) -------------------------------------------------------------------


def _study(conc: str, columns: list, *, pk: str = "", pk_columns: list | None = None, facts: list | None = None,
           time_unit: str = "h", value_unit: str = "ng/mL", extra: tuple[str, str] | None = None):
    """A study view from tab-separated concentration (and PK) text and its column roles."""
    from modeler_project.dataroom.clinical import study_view
    from modeler_project.dataroom.model import CheckedFact

    def table(text: str, cols: list, kind: str, name: str):
        doc = parse_document(text.encode(), name)
        part = document_parts(doc)[0]
        desc = TableDescription(file=name, kind=kind, about="EX", part=part.name, header_lines=[1], first_line=2,
                                last_line=len(part.lines), time_unit=time_unit, value_unit=value_unit, zero_means_blq=True,
                                columns=cols)
        return read_table(desc, doc, file=name, sha256=doc.file_sha256)

    tables = [table(conc, columns, "concentrations", "conc.tsv")]
    if extra:
        tables.append(table(extra[0], columns, "concentrations", extra[1]))
    pk_tables = [table(pk, pk_columns, "pk_parameters", "pk.tsv")] if pk else []
    checked = [CheckedFact(fact=f, ok=True, number=None) for f in (facts or [])]
    return study_view("EX", concentrations=tables, pk_tables=pk_tables, facts=checked)


def _wide(header: str, n_fixed: int, times: tuple) -> list:
    roles = header.split("\t")[:n_fixed]
    return [C(index=i + 1, role=r) for i, r in enumerate(roles)] + [C(index=n_fixed + 1 + i, role="value", time=t)
                                                                      for i, t in enumerate(times)]


T6 = (0, 1, 2, 4, 8, 12)
P_A, P_B = "0\t10\t20\t15\t8\t3", "0\t14\t24\t18\t9\t4"


def test_a_crossover_listed_without_periods_keeps_each_treatment_a_profile_of_its_own():
    rows = "".join(f"{s}\tA\t{P_A}\n{s}\tB\t{P_B if s != 3 else '0\t0\t0\t0\t0\t0'}\n" for s in (1, 2, 3, 4))
    view = _study("subject\ttreatment\t" + "\t".join(map(str, T6)) + "\n" + rows, _wide("subject\ttreatment", 2, T6))
    sets = {s.name: s.subjects for s in view.sets}
    assert sets["modeling"] == ("1", "2", "4")                       # 3 is below the LLOQ throughout B
    arm_a = next(p for p in view.profiles if p.treatment == "A" and p.analysis_set == "modeling")
    at_1h = next(p for p in arm_a.points if p.time_h == 1)
    assert (arm_a.n_subjects, at_1h.n, at_1h.mean) == (3, 3, 10.0)
    assert {(r.subject, r.treatment) for r in view.nca} >= {("1", "A"), ("1", "B")}


def test_a_replicate_design_counts_each_subject_once_per_arm():
    rows = "".join(f"{s}\t{p}\t{'A' if (p + s) % 2 else 'B'}\t{P_A if (p + s) % 2 else P_B}\n" for s in (1, 2) for p in (1, 2, 3, 4))
    view = _study("subject\tperiod\ttreatment\t" + "\t".join(map(str, T6)) + "\n" + rows, _wide("subject\tperiod\ttreatment", 3, T6))
    arm_a = next(p for p in view.profiles if p.treatment == "A" and p.analysis_set == "modeling")
    assert arm_a.n_subjects == 2 and next(p for p in arm_a.points if p.time_h == 2).n == 2
    assert any(p.code == "REPLICATE_DESIGN" for p in view.problems)
    assert next(e for e in view.exposures if e.treatment == "A" and e.metric == "cmax").n == 2


def test_a_long_listing_counts_a_withdrawn_subjects_absent_rows_as_missing():
    long = "subject\ttreatment\ttime\tconc\n"
    for s in (1, 2, 3):
        for t, c in zip(T6, P_A.split("\t"), strict=True):
            if s == 3 and t > 2:
                continue   # subject 3 withdrew after 2 h: its later rows are not in the listing at all
            long += f"{s}\tA\t{t}\t{c}\n"
    cols = [C(index=1, role="subject"), C(index=2, role="treatment"), C(index=3, role="time"), C(index=4, role="value")]
    view = _study(long, cols)
    sets = {s.name: s.subjects for s in view.sets}
    assert sets["completed"] == ("1", "2") and "stopped early" in view.excluded["3"]


def test_the_same_samples_in_two_files_count_once_and_a_differing_value_is_a_conflict():
    head = "subject\tperiod\ttreatment\t" + "\t".join(map(str, T6)) + "\n"
    one = head + "".join(f"{s}\t1\tA\t{P_A}\n" for s in (1, 2, 3, 4))
    other = head + "".join(f"{s}\t1\tA\t{P_A if s != 2 else '0\t2.0\t20\t15\t8\t3'}\n" for s in (1, 2, 3, 4))
    view = _study(one, _wide("subject\tperiod\ttreatment", 3, T6), extra=(other, "appendix.tsv"))
    at_1h = next(p for p in next(p for p in view.profiles if p.analysis_set == "modeling").points if p.time_h == 1)
    assert at_1h.n == 4 and at_1h.mean == 10.0
    (conflict,) = [p for p in view.problems if p.code == "SAMPLE_CONFLICT"]
    assert "subject 2" in conflict.message and "appendix.tsv" in conflict.message


def test_the_clients_pk_rows_keyed_by_treatment_are_compared_and_prefixed_ids_join():
    from modeler_project.dataroom.clinical import subjects_in

    conc = "subject\ttreatment\t" + "\t".join(map(str, T6)) + "\n" + "".join(f"S0{s}\tA\t{P_A}\n" for s in (1, 2, 3))
    pk = "subject\ttreatment\tCmax\n" + "".join(f"S0{s}\tA\t{30 if s == 2 else 20}\n" for s in (1, 2, 3))
    view = _study(conc, _wide("subject\ttreatment", 2, T6), pk=pk,
                  pk_columns=[C(index=1, role="subject"), C(index=2, role="treatment"), C(index=3, role="cmax")],
                  facts=[Fact(field="study.excluded_subjects", value="S03", note="vomited", quote="x")])
    assert {s.name: s.subjects for s in view.sets}["modeling"] == ("1", "2")   # S03 excluded, as the client says
    assert [p.message.split(":")[0] for p in view.problems if p.code == "NCA_DIFFERS"] == ["subject 2, treatment A"]
    assert subjects_in("101-001, 101-005") == ["101-1", "101-5"] and subjects_in("S06, S09") == ["6", "9"]
    assert subjects_in("34, 35 38, 40") == ["34", "35", "38", "40"] and subjects_in("03-05") == ["3", "4", "5"]


def test_a_time_unit_written_with_words_is_read_and_an_unknown_one_blocks():
    head = "subject\tperiod\ttreatment\t" + "\t".join(f"{t * 60:g}" for t in T6) + "\n"
    rows = "".join(f"{s}\t1\tA\t{P_A}\n" for s in (1, 2, 3))
    minutes = _study(head + rows, _wide("subject\tperiod\ttreatment", 3, tuple(t * 60 for t in T6)), time_unit="min post-dose")
    assert minutes.times_h == T6
    unknown = _study(head + rows, _wide("subject\tperiod\ttreatment", 3, tuple(t * 60 for t in T6)), time_unit="ticks")
    assert any(p.code == "TIME_UNIT_NOT_STATED" and p.severity == "error" for p in unknown.problems)


def test_a_value_is_in_its_quote_only_as_a_whole_number_or_word():
    from modeler_project.dataroom.extract import _value_in_quote, number_of

    assert not _value_in_quote("10", "Each subject received 100 mg with 240 mL of water")
    assert _value_in_quote("100", "Each subject received 100 mg") and _value_in_quote("0.500", "LOQ : 0.5")
    assert [number_of(v, u) for v, u in (("2 x 50 mg", "mg"), ("2,5 mg", "mg"), ("0,25 mg/mL", ""))] == [100.0, None, None]


def test_a_description_shifted_by_one_column_is_caught_by_each_columns_own_header():
    doc = parse_document((b"Unit\t0\t0.5\t1\t2\n1\t0\t5.1\t12\t20\n"), "d.tsv")
    part = document_parts(doc)[0].name
    shifted = [C(index=1, role="subject")] + [C(index=3 + i, role="value", time=t) for i, t in enumerate((0, 0.5, 1))]
    desc = TableDescription(file="d.tsv", kind="concentrations", part=part, header_lines=[1], first_line=2, last_line=2,
                            columns=shifted)
    problems = read_table(desc, doc, file="d.tsv", sha256=doc.file_sha256).problems
    assert [p.code for p in problems] == ["TIME_NOT_IN_HEADER"] * 3


def test_the_published_dataset_is_the_chosen_sets_own_profile_with_its_arms_n(room, tmp_path):
    from modeler_project.dataroom.publish import plan_publication

    view = _published_room(room)
    question = room[2]
    files, docs, extractions = _published_room.last  # type: ignore[attr-defined]
    decisions = {d.id: {"chosen": d.suggested, "by": "u"} for d in view.decisions} | {
        "analysis-set:EX-01": {"chosen": "completed", "by": "u", "reason": "all completers"}}
    chosen = assemble(Inputs(files=files, docs=docs, question=question, question_confirmed=True, extractions=extractions,
                             decisions=decisions))
    plan = plan_publication(chosen, by="u")
    arm_b = next(d for d in plan.datasets if d.study["study_id"] == "EX-01-B")
    at_2h = arm_b.series[0].values[arm_b.series[0].times.index(2)]
    assert arm_b.study["n"] == 5 and arm_b.series[0].n == 5 and round(at_2h, 6) == 16.8   # subject 3: all BLQ in B
    assert "completed" in arm_b.note.lower()


def test_meal_times_are_read_with_their_unit_and_direction_and_a_clock_time_is_not():
    from modeler_project.dataroom.assemble import meal_times

    assert meal_times("lunch 4 h and dinner 10 h after dosing") == [4.0, 10.0]
    assert meal_times("a high-fat breakfast 30 minutes before dosing") == [-0.5]
    assert meal_times("meals at 4, 8 and 12 hours post-dose") == [4.0, 8.0, 12.0]
    assert meal_times("breakfast at 07:30") is None


def test_fraction_unbound_is_converted_once_from_what_the_words_say():
    from modeler_project.dataroom.assemble import fraction_unbound

    assert fraction_unbound(95.0, "%", "Plasma protein binding was 95%") == (0.05, "from 95 % bound")
    assert fraction_unbound(5.0, "%", "fu 5 % in human plasma")[0] == 0.05
    assert fraction_unbound(0.05, "", "fraction unbound 0.05") == (0.05, "")
    assert fraction_unbound(95.0, "%", "95 %")[0] is None


def test_a_binding_quote_with_both_a_percent_and_a_fraction_gives_the_fraction_either_way():
    """Validation project 2 (F1): the quote's "%" made 0.09 a percent (fu 0.0009) and its "unbound" made 91 % unbound
    (fu 0.91). The words beside each value decide."""
    from modeler_project.dataroom.assemble import fraction_unbound

    quote = "About 91 % bound (fraction unbound 0.09)"
    assert fraction_unbound(0.09, "", quote) == (0.09, "")
    assert fraction_unbound(91.0, "%", quote) == (0.09, "from 91 % bound")
    assert fraction_unbound(9.0, "%", "unbound 9 % (91 % bound)") == (0.09, "9 % unbound")
    assert fraction_unbound(0.05, "", "fu 0.05 (95 % bound)") == (0.05, "")


def test_a_duration_is_no_meal_time_and_a_time_with_its_direction_still_is():
    """Validation project 2 (F2): "eaten within 25 minutes" was a meal at +0.42 h and "an overnight fast of at least
    10 hours" a meal at +10 h."""
    from modeler_project.dataroom.assemble import meal_times

    fed = ("one tablet with 240 mL of water 30 minutes after the start of a standard high-fat, high-calorie breakfast "
           "(Table 1), eaten within 25 minutes, after an overnight fast of at least 10 hours.")
    assert meal_times(fed) == [-0.5]
    assert meal_times("one tablet with 240 mL of water after an overnight fast of at least 10 hours.") is None
    assert meal_times("subjects fasted for 10 hours; lunch 4 h after dosing") == [4.0]
    assert meal_times("after a 10 h fast, breakfast 30 min before dosing") == [-0.5]
    assert meal_times("the dose was given within 30 minutes after the start of the meal") == [-0.5]


def test_demographics_written_with_decimal_commas_keep_their_numbers():
    """Validation project 2 (F3): "71,9" was read without the table's decimal comma, so every weight was lost."""
    from modeler_project.dataroom.assemble import _demographics

    text = "Subject;Sex;Age;Weight\n1001;M;34;71,9\n1002;F;29;58,4\n1003;M;41;80,0\n"
    doc = parse_document(text.encode(), "dm.csv")
    part = document_parts(doc)[0]
    desc = TableDescription(file="dm.csv", kind="demographics", about="EX", part=part.name, header_lines=[1],
                            first_line=2, last_line=len(part.lines),
                            columns=[C(index=1, role="subject"), C(index=2, role="sex"), C(index=3, role="age"),
                                     C(index=4, role="weight", unit="kg")])
    table = read_table(desc, doc, file="dm.csv", sha256=doc.file_sha256)
    assert table.decimal_comma
    dem = _demographics([table], ["1001", "1002", "1003"])
    assert dem["weight_mean"] == 70.1 and dem["weight_min"] == 58.4 and dem["weight_max"] == 80.0
    assert (dem["male"], dem["female"]) == (2, 1)


def test_the_pka_type_is_read_never_assumed_and_the_population_matches_whole_words():
    from modeler_project.dataroom.assemble import pka_type, population_of, sex_of

    assert (pka_type("The carboxylic acid has a pKa of 4.2"), pka_type("pKa 8.9 (basic amine)"), pka_type("pKa 6.5")) == (
        "acid", "base", None)
    assert population_of("Caucasian") == "European_ICRP_2002" and population_of("Asian Indian") == "Asian_Tanaka_1996"
    assert population_of("White American") == "WhiteAmerican_NHANES_1997" and population_of("Martian") is None
    assert (sex_of("healthy women"), sex_of("male volunteers"), sex_of("males and females"), sex_of("adults")) == (
        "FEMALE", "MALE", "MIXED", None)


def test_codes_stop_at_the_sentence_or_the_next_code():
    from modeler_project.dataroom.assemble import _code_pairs

    assert _code_pairs("A: Refamide 100 mg tablet (Lot R-12). Treatment B: Exampleamide 100 mg tablet (Lot T-07)") == [
        ("A", "Refamide 100 mg tablet (Lot R-12)"), ("B", "Exampleamide 100 mg tablet (Lot T-07)")]
    assert _code_pairs("B = test product; A = reference product") == [("B", "test product"), ("A", "reference product")]


def test_f2_pairs_only_profiles_run_under_the_same_conditions_and_reformulated_against_original():
    from modeler_project.dataroom.invitro import _quantity, f2_pairs
    from modeler_project.dataroom.model import DissolutionView

    def view(i, product, medium, rpm=50.0):
        return DissolutionView(id=f"d{i}", product=product, medium=medium, ph=6.8, rpm=rpm, n_units=12,
                               times_min=(5, 10, 15, 30), mean=(30, 50, 70, 90), sd=(2, 2, 2, 2))

    roles = {"R": "reference", "T": "test", "O": "original", "N": "reformulated"}
    pairs = f2_pairs([view(1, "R", "pH 6.8 phosphate"), view(2, "T", "pH 6.8 phosphate + 1% SLS"), view(3, "T", "pH 6.8 phosphate"),
                      view(4, "O", "pH 6.8 phosphate", rpm=75), view(5, "N", "pH 6.8 phosphate", rpm=75)], roles)
    assert {(p.test, p.reference) for p in pairs} == {("d3", "d1"), ("d5", "d4")}
    assert _quantity("900 mL at 37 ± 0.5 °C", {"ml": 1.0, "l": 1000.0}) == 900.0


def test_sources_that_disagree_block_sending_until_a_person_chooses(room):
    from modeler_project.dataroom.publish import plan_publication

    view = _published_room(room, extra_facts=[
        ("mw1.txt", "Molecular weight: 412.5 g/mol\n", Fact(field="substance.mw", value="412.5", unit="g/mol",
                                                             quote="Molecular weight: 412.5 g/mol")),
        ("mw2.txt", "MW 421.5 g/mol (free base)\n", Fact(field="substance.mw", value="421.5", unit="g/mol",
                                                         quote="MW 421.5 g/mol (free base)"))])
    mw = next(r for r in view.inputs if r.name == "phys.mw")
    assert mw.status == "conflict"
    assert any("sources disagree" in b for b in plan_publication(view, by="u").blocked)


def _mw_room(room, paper_mw, field="substance.mw", client=("mw1.txt", "Molecular weight: 412.5 g/mol\n", "412.5", "g/mol"),
             paper_text="MW {value} g/mol (free base)", unit="g/mol", client_subject="", paper_subject="", topics=("literature",),
             client_note=""):
    """The client's mw1.txt (412.5 g/mol) beside papers triaged as literature (or `topics`): [(name, value)]."""
    from modeler_intake.room_specs import FileTriage

    _published_room(room, extra_facts=[
        (client[0], client[1], Fact(field=field, subject=client_subject, value=client[2], unit=client[3],
                                       quote=client[1].strip(), note=client_note))])
    base, docs, extractions = _published_room.last  # type: ignore[attr-defined]
    base, docs = list(base), dict(docs)
    for name, value in paper_mw:
        text = paper_text.format(value=value) + "\n"
        v, d = _file(name, text.encode())
        base.append(v.model_copy(update={"triage": FileTriage(path=v.path, purpose="used", topics=list(topics), reason="a paper")}))
        docs[v.sha256] = d
        extractions = list(extractions) + [Extraction(file=v.path, facts=[
            Fact(field=field, subject=paper_subject, value=value, unit=unit, quote=text.strip())])]
    return assemble(Inputs(files=base, docs=docs, question=room[2], question_confirmed=True, extractions=extractions))


def test_a_paper_that_disagrees_with_the_client_is_a_note_and_does_not_block(room):
    from modeler_project.dataroom.publish import plan_publication

    view = _mw_room(room, [("paper.txt", "421.5")])
    mw = next(v for v in view.substance if v.key == "substance.mw")
    assert mw.value == 412.5 and mw.status == "sponsor" and mw.others == ()
    assert "a published source reports 421.5 g/mol" in mw.note and "paper.txt" in mw.note
    assert [c.file for c in mw.sources] == ["D/mw1.txt"]
    assert "a published source reports 421.5 g/mol" in next(r for r in view.inputs if r.name == "phys.mw").note
    assert not any(n.id.startswith("conflict:substance.mw") for n in view.needs_you)
    assert not any("sources disagree" in b for b in plan_publication(view, by="u").blocked)


def test_a_paper_that_agrees_verifies_the_client_value(room):
    mw = next(v for v in _mw_room(room, [("paper.txt", "413.0")]).substance if v.key == "substance.mw")
    assert mw.status == "verified" and "published source" not in mw.note and len(mw.sources) == 2
    assert "published source" not in next(r for r in _mw_room(room, [("paper.txt", "413.0")]).inputs if r.name == "phys.mw").note


def test_one_agreeing_and_one_disagreeing_paper(room):
    view = _mw_room(room, [("paper.txt", "413.0"), ("other.txt", "421.5")])
    mw = next(v for v in view.substance if v.key == "substance.mw")
    assert mw.status == "verified" and mw.value == 412.5
    assert "other.txt" in mw.note and "paper.txt" not in mw.note and "421.5" in mw.note


def test_papers_alone_that_disagree_are_still_a_conflict(room):
    from modeler_intake.room_specs import FileTriage

    _published_room(room)
    base, docs, extractions = _published_room.last  # type: ignore[attr-defined]
    base, docs, extractions = list(base), dict(docs), list(extractions)
    for name, value in (("p1.txt", "412.5"), ("p2.txt", "421.5")):
        text = f"MW {value} g/mol\n"
        v, d = _file(name, text.encode())
        base.append(v.model_copy(update={"triage": FileTriage(path=v.path, purpose="used", topics=["literature"], reason="a paper")}))
        docs[v.sha256] = d
        extractions.append(Extraction(file=v.path, facts=[Fact(field="substance.mw", value=value, unit="g/mol", quote=text.strip())]))
    view = assemble(Inputs(files=base, docs=docs, question=room[2], question_confirmed=True, extractions=extractions))
    assert next(r for r in view.inputs if r.name == "phys.mw").status == "conflict"


_PKA = dict(field="substance.pka", unit="", client=("pka1.txt", "pKa 8.9 (basic)\n", "8.9", ""))


def _pka_rows_of(room, papers, paper_text="pKa {value} (basic)"):
    view = _mw_room(room, papers, paper_text=paper_text, **_PKA)
    return view, [r for r in view.inputs if r.name.startswith("phys.pka")]


def test_a_paper_pka_that_disagrees_is_a_note_on_the_clients_row_not_a_row_of_its_own(room):
    from modeler_project.dataroom.publish import plan_publication

    view, rows = _pka_rows_of(room, [("paper.txt", "9.2")])
    assert [(r.name, r.value) for r in rows] == [("phys.pka.base.0", 8.9)]
    assert "a published source reports 9.2" in rows[0].note and rows[0].status == "sponsor"
    assert not any("pka" in b.lower() for b in plan_publication(view, by="u").blocked)


def test_a_paper_pka_that_agrees_adds_no_row_and_no_note(room):
    _view, rows = _pka_rows_of(room, [("paper.txt", "8.9")])
    assert [(r.name, r.value) for r in rows] == [("phys.pka.base.0", 8.9)] and "published source" not in rows[0].note


def test_a_papers_acidic_pka_beside_the_clients_basic_one_is_its_own_row(room):
    _view, rows = _pka_rows_of(room, [("paper.txt", "4.1")], paper_text="pKa {value} (acidic)")
    assert sorted((r.name, r.value) for r in rows) == [("phys.pka.acid.0", 4.1), ("phys.pka.base.0", 8.9)]
    assert all("published source" not in r.note for r in rows)


def test_papers_on_opposite_sides_of_the_client_value_verify_it_and_are_no_conflict(room):
    from modeler_project.dataroom.publish import plan_publication

    view = _mw_room(room, [("p1.txt", "412.0"), ("p2.txt", "413.0")])      # 412.5 +- 0.12 %: both within 1 %
    mw = next(v for v in view.substance if v.key == "substance.mw")
    assert mw.status == "verified" and mw.value == 412.5 and mw.others == () and mw.note == ""
    assert not any(n.id.startswith("conflict:") for n in view.needs_you)
    assert not any("sources disagree" in b for b in plan_publication(view, by="u").blocked)
    view, rows = _pka_rows_of(room, [("p1.txt", "8.85"), ("p2.txt", "8.95")])
    pka = next(v for v in view.substance if v.key == "substance.pka")
    assert pka.status == "verified" and pka.others == () and [(r.name, r.value) for r in rows] == [("phys.pka.base.0", 8.9)]
    assert rows[0].status != "conflict"


def test_a_paper_under_another_subject_name_never_becomes_the_compound_row(room):
    view = _mw_room(room, [("paper.txt", "421.5")], client=("mw1.txt", "Drugx molecular weight: 412.5 g/mol\n", "412.5", "g/mol"),
                    client_subject="Drugx")
    row = next(r for r in view.inputs if r.name == "phys.mw")
    assert row.value == 412.5 and row.status != "literature"


def test_papers_that_disagree_among_themselves_never_become_the_compound_row_over_the_client(room):
    from modeler_project.dataroom.publish import plan_publication

    # the papers name no drug, the client names it: two groups, the papers' a "conflict" of papers alone
    view = _mw_room(room, [("p1.txt", "430"), ("p2.txt", "450")],
                    client=("mw1.txt", "Drugx molecular weight: 412.5 g/mol\n", "412.5", "g/mol"), client_subject="Drugx")
    row = next(r for r in view.inputs if r.name == "phys.mw")
    assert (row.value, row.status, [c.file for c in row.sources]) == (412.5, "sponsor", ["D/mw1.txt"])
    assert not any("sources disagree" in b for b in plan_publication(view, by="u").blocked)


def test_a_metabolites_client_value_never_becomes_the_compound_row_over_the_drugs_paper(room):
    # a Value whose subject is a metabolite comes after every other: client before papers holds within each kind
    view = _mw_room(room, [("paper.txt", "300.4")],
                    client=("mw1.txt", "Metabolite M1 molecular weight: 428.5 g/mol\n", "428.5", "g/mol"), client_subject="M1")
    row = next(r for r in view.inputs if r.name == "phys.mw")
    assert (row.value, row.status) == (300.4, "literature")


_DRUGX = dict(client=("mw1.txt", "Drugx molecular weight: 412.5 g/mol\n", "412.5", "g/mol"), client_subject="Drugx")


def test_a_paper_that_names_the_drug_differently_is_a_note_on_the_clients_value(room):
    view = _mw_room(room, [("paper.txt", "421.5")], **_DRUGX)
    (mw,) = [v for v in view.substance if v.key.startswith("substance.mw")]
    assert (mw.key, mw.value, mw.status) == ("substance.mw[Drugx]", 412.5, "sponsor")
    assert "a published source reports 421.5 g/mol (D/paper.txt, body)" in mw.note
    assert "a published source reports 421.5 g/mol (D/paper.txt, body)" in next(r for r in view.inputs if r.name == "phys.mw").note


def test_a_metabolites_paper_never_joins_the_drugs_value(room):
    view = _mw_room(room, [("paper.txt", "428.5")], paper_subject="M1", **_DRUGX)
    values = {v.key: v for v in view.substance if v.key.startswith("substance.mw")}
    assert set(values) == {"substance.mw[Drugx]", "substance.mw[M1]"}
    assert "published source" not in values["substance.mw[Drugx]"].note and values["substance.mw[M1]"].status == "literature"
    assert next(r for r in view.inputs if r.name == "phys.mw").value == 412.5


def test_a_paper_under_another_medium_or_a_reference_compound_never_joins_the_clients_value(room):
    # a solubility's subject is its medium, and a lab's reference compound is not the drug: the paper is its own value
    view = _mw_room(room, [("p.txt", "0.05")], field="substance.solubility", unit="mg/mL", paper_subject="FaSSIF",
                    paper_text="Solubility in FaSSIF: {value} mg/mL", client_subject="water",
                    client=("sol1.txt", "Solubility in water: 0.20 mg/mL\n", "0.20", "mg/mL"))
    values = {v.key: v for v in view.substance if v.key.startswith("substance.solubility")}
    assert set(values) == {"substance.solubility[water]", "substance.solubility[FaSSIF]"}
    assert "published source" not in values["substance.solubility[water]"].note
    view = _mw_room(room, [("p.txt", "25")], field="substance.permeability", unit="10^-6 cm/s", paper_subject="metoprolol",
                    paper_text="metoprolol Caco-2 Papp {value} x 10^-6 cm/s", client_subject="Drugx",
                    client=("perm.txt", "Drugx Caco-2 Papp 28 x 10^-6 cm/s\n", "28", "10^-6 cm/s"))
    values = {v.key: v for v in view.substance if "permeability" in v.key}
    assert set(values) == {"substance.permeability[Drugx]", "substance.permeability.reference[metoprolol]"}
    assert "published source" not in values["substance.permeability[Drugx]"].note


def test_papers_whose_pka_names_no_drug_are_notes_on_the_clients_row_and_no_conflict(room):
    from modeler_project.dataroom.publish import plan_publication

    view = _mw_room(room, [("p1.txt", "9.5"), ("p2.txt", "10.2")], paper_text="pKa {value} (basic)", field="substance.pka",
                    unit="", client=("pka1.txt", "Drugx pKa 8.9 (basic)\n", "8.9", ""), client_subject="Drugx")
    rows = [r for r in view.inputs if r.name.startswith("phys.pka")]
    assert [(r.name, r.value, r.status) for r in rows] == [("phys.pka.base.0", 8.9, "sponsor")]
    assert "a published source reports 9.5 (D/p1.txt, body)" in rows[0].note
    assert "a published source reports 10.2 (D/p2.txt, body)" in rows[0].note
    assert not any(n.id.startswith("conflict:substance.pka") for n in view.needs_you)
    assert not any("pka" in b.lower() for b in plan_publication(view, by="u").blocked)


def test_a_pka_type_is_a_conflict_only_when_its_own_sources_disagree(room):
    # the papers' acidic pKas disagree among themselves: their rows are a conflict, the client's basic row is not
    _view, rows = _pka_rows_of(room, [("p1.txt", "4.1"), ("p2.txt", "4.9")], paper_text="pKa {value} (acidic)")
    assert sorted((r.name, r.status) for r in rows) == [("phys.pka.acid.0", "conflict"), ("phys.pka.acid.1", "conflict"),
                                                        ("phys.pka.base.0", "sponsor")]


def _client_pka_rows(room, *stated):
    """The room with the client's pKa facts, each in its own file: (file name, text, subject, value)."""
    view = _published_room(room, extra_facts=[(name, text, Fact(field="substance.pka", subject=subject, value=value,
                                                                  quote=text.strip())) for name, text, subject, value in stated])
    return view, [r for r in view.inputs if r.name.startswith("phys.pka")]


def test_a_metabolites_pka_never_makes_the_drugs_pka_row_a_conflict(room):
    from modeler_project.dataroom.publish import plan_publication

    # a row's conflict is within its type and its class (the drug's, or a metabolite's or labelled form's)
    view, rows = _client_pka_rows(room, ("pka1.txt", "Drugx pKa 8.9 (basic)\n", "Drugx", "8.9"),
                                  ("m1.txt", "M1 pKa 6.1 (basic)\n", "M1", "6.1"))
    assert rows and not [r for r in rows if r.status == "conflict"]
    assert not any("pka" in b.lower() for b in plan_publication(view, by="u").blocked)


def test_two_client_basic_pkas_of_the_drug_that_disagree_are_still_a_conflict(room):
    from modeler_project.dataroom.publish import plan_publication

    view, rows = _client_pka_rows(room, ("pka1.txt", "Drugx pKa 8.9 (basic)\n", "Drugx", "8.9"),
                                  ("pka2.txt", "Drugx pKa 9.5 (basic)\n", "Drugx", "9.5"))
    assert [(r.name, r.status) for r in rows] == [("phys.pka.base.0", "conflict"), ("phys.pka.base.1", "conflict")]
    assert any(b.startswith("pKa (basic): the sources disagree") for b in plan_publication(view, by="u").blocked)


def test_a_papers_pka_is_on_the_missing_row_when_the_clients_is_not_one_number(room):
    view = _mw_room(room, [("p.txt", "9.1")], paper_text="pKa {value} (basic)", field="substance.pka", unit="",
                    client=("pka1.txt", "pKa 8.7-9.0 (basic)\n", "8.7-9.0", ""))
    rows = [r for r in view.inputs if r.name.startswith("phys.pka")]
    assert [(r.name, r.status) for r in rows] == [("phys.pka", "missing")]
    assert rows[0].note == "not one number as written: '8.7-9.0'; a published source reports 9.1 (D/p.txt, body)"


def test_a_client_file_with_a_label_topic_among_others_is_not_a_paper(room):
    # a paper is a file whose topics are all literature or label: the client's drug substance file that also covers the
    # label disagrees as a client file does (a conflict to resolve), as before 2026-12-04
    view = _mw_room(room, [("ds.txt", "421.5")], topics=("drug_substance", "label"))
    mw = next(v for v in view.substance if v.key == "substance.mw")
    assert mw.status == "conflict" and "published source" not in mw.note
    assert any(n.id.startswith("conflict:substance.mw") for n in view.needs_you)
    assert next(r for r in view.inputs if r.name == "phys.mw").status == "conflict"
    for topics in (("literature",), ("label",), ("literature", "label")):
        mw = next(v for v in _mw_room(room, [("p.txt", "421.5")], topics=topics).substance if v.key == "substance.mw")
        assert mw.status == "sponsor" and "a published source reports 421.5 g/mol" in mw.note


def test_the_highest_basic_pka_is_the_clients_not_a_disagreeing_papers(room):
    view, _rows = _pka_rows_of(room, [("paper.txt", "9.5")])
    assert {p.name: p.value for p in view.requirements.properties}["highest_basic_pka"] == "8.9"
    view, _rows = _pka_rows_of(room, [("paper.txt", "9.5")], paper_text="pKa {value} (acidic)")
    assert {p.name: p.value for p in view.requirements.properties}["highest_basic_pka"] == "8.9"   # another type: kept


def test_a_papers_value_with_a_semicolon_is_on_the_row_whole(room):
    view = _mw_room(room, [("paper.txt", "2.1; 2.4")], field="substance.logp", unit="", paper_text="logP {value}",
                    client=("logp.txt", "logP 2.9\n", "2.9", ""))
    row = next(r for r in view.inputs if r.name == "phys.logp")
    assert (row.value, row.note) == (2.9, "a published source reports 2.1; 2.4 (D/paper.txt, body)")


def test_a_value_from_a_file_with_a_literature_topic_never_becomes_the_row_over_the_clients(room):
    # a file triaged [drug_substance, literature] is no paper (its disagreement is a conflict), but its value under
    # another subject is "literature": it sorts after the client's, as before 2026-12-04 (re-review I-C)
    view = _mw_room(room, [("ds.txt", "421.5")], topics=("drug_substance", "literature"), paper_text="MW {value} g/mol",
                    **_DRUGX)
    row = next(r for r in view.inputs if r.name == "phys.mw")
    assert (row.value, row.status) == (412.5, "sponsor")


def test_a_value_from_a_literature_tagged_client_file_is_the_row_over_a_paper_kept_apart(room):
    from modeler_intake.room_specs import FileTriage

    # re-review I-E: the client's file triaged [drug_substance, literature] and a paper kept apart (its quote names a
    # metabolite) are both all-literature values: the one with a source that is no paper comes first
    _published_room(room)
    base, docs, extractions = _published_room.last  # type: ignore[attr-defined]
    base, docs, extractions = list(base), dict(docs), list(extractions)
    for name, text, topics, subject, value in (("ib.txt", "Drugx logP 2.9", ("drug_substance", "literature"), "Drugx", "2.9"),
                                               ("paper.txt", "logP 2.1 (the metabolite M1 is more polar)", ("literature",), "",
                                                "2.1")):
        v, d = _file(name, (text + "\n").encode())
        base.append(v.model_copy(update={"triage": FileTriage(path=v.path, purpose="used", topics=list(topics), reason="x")}))
        docs[v.sha256] = d
        extractions.append(Extraction(file=v.path, facts=[Fact(field="substance.logp", subject=subject, value=value,
                                                                 quote=text)]))
    view = assemble(Inputs(files=base, docs=docs, question=room[2], question_confirmed=True, extractions=extractions))
    row = next(r for r in view.inputs if r.name == "phys.logp")
    assert ([c.file for c in row.sources], row.value) == (["D/ib.txt"], 2.9)


def test_the_agents_note_never_reaches_the_row_even_when_it_uses_the_papers_words(room):
    note = "lower than what a published source reports elsewhere"
    logp = dict(field="substance.logp", unit="", paper_text="logP {value}", client=("logp.txt", "logP 2.9\n", "2.9", ""),
                client_note=note)
    view = _mw_room(room, [("paper.txt", "2.1")], **logp)
    assert next(r for r in view.inputs if r.name == "phys.logp").note == "a published source reports 2.1 (D/paper.txt, body)"
    assert next(r for r in _mw_room(room, [], **logp).inputs if r.name == "phys.logp").note == ""


_PERM = dict(field="substance.permeability", unit="10^-6 cm/s", paper_text="metoprolol Caco-2 Papp {value} x 10^-6 cm/s",
             client_subject="Drugx", client=("perm.txt", "Drugx Caco-2 Papp 28 x 10^-6 cm/s\n", "28", "10^-6 cm/s"))


def test_a_paper_that_names_no_subject_but_quotes_a_reference_compound_never_joins_the_drugs_value(room):
    # re-review I-D: the paper's quote names metoprolol, a lab's reference compound: it stays the assay's calibration set
    named = _mw_room(room, [("p.txt", "25")], paper_subject="metoprolol", **_PERM)
    for value in ("25", "28.1"):      # disagreeing, and agreeing (it had made the drug's value "verified")
        view = _mw_room(room, [("p.txt", value)], **_PERM)
        values = {v.key: v for v in view.substance if "permeability" in v.key}
        assert set(values) == {"substance.permeability[Drugx]", "substance.permeability.reference[metoprolol]"}
        drug = values["substance.permeability[Drugx]"]
        assert (drug.status, [c.file for c in drug.sources]) == ("sponsor", ["D/perm.txt"])
        assert "published source" not in drug.note
        assert [r.title for r in view.requests] == [r.title for r in named.requests]
        assert "The lab's reference compounds for the permeability assay" not in [r.title for r in view.requests]


def test_a_paper_that_names_no_subject_but_quotes_a_metabolite_never_joins_the_drugs_value(room):
    view = _mw_room(room, [("paper.txt", "428.5")], paper_text="Metabolite M1 MW {value} g/mol", **_DRUGX)
    values = {v.key: v for v in view.substance if v.key.startswith("substance.mw")}
    assert set(values) == {"substance.mw[Drugx]", "substance.mw"}
    assert "published source" not in values["substance.mw[Drugx]"].note and values["substance.mw[Drugx]"].sources[1:] == ()
    assert next(r for r in view.inputs if r.name == "phys.mw").value == 412.5


def test_a_papers_pka_is_read_when_the_client_states_that_type_only_for_a_metabolite(room):
    # re-review M-1: a paper's pKa is left out only where the client states one of its type and its class
    view = _mw_room(room, [("p.txt", "9.5")], paper_text="pKa {value} (basic)", field="substance.pka", unit="",
                    client=("m1.txt", "M1 pKa 6.1 (basic)\n", "6.1", ""), client_subject="M1")
    assert {p.name: p.value for p in view.requirements.properties}["highest_basic_pka"] == "9.5"


# --- found replaying a real model's answers on the synthetic delivery (Nemotron Ultra, 2026-11-22) ---------------------


def test_a_marker_listed_both_as_missing_and_below_the_lloq_is_refused_and_read_as_below_the_lloq():
    # "BLQ" in both lists made every value below the LLOQ a missing sample: the subject sets and the AUC set changed
    from modeler_project.dataroom.clinical import samples_from

    conc = "SUB\tPER\tTRT\t0\t1\t2\n1\t1\tA\t0\t5.2\tBLQ\n1\t2\tB\tBLQ\tBLQ\tBLQ\n"
    doc = parse_document(conc.encode(), "c.tsv")
    part = document_parts(doc)[0]
    desc = TableDescription(file="c.tsv", kind="concentrations", about="EX", part=part.name, header_lines=[1], first_line=2,
                            last_line=3, time_unit="h", value_unit="ng/mL", missing_tokens=[".", "BLQ"], blq_tokens=["BLQ"],
                            columns=[C(index=1, role="subject"), C(index=2, role="period"), C(index=3, role="treatment")]
                            + [C(index=4 + i, role="value", time=t) for i, t in enumerate((0, 1, 2))])
    table = read_table(desc, doc, file="c.tsv", sha256=doc.file_sha256)
    assert any(p.code == "TOKEN_BOTH_MISSING_AND_BLQ" and p.severity == "error" for p in table.problems)
    samples, _problems, _unit = samples_from(table)
    blq = [s for s in samples if s.text == "BLQ"]
    assert len(blq) == 4 and all(s.blq and not s.missing for s in blq)


def test_a_treatment_code_must_say_what_it_is_and_its_product_must_be_in_the_quote():
    text = "SUB\tTRT\tC1\n001\tA\t3.28\n\nTreatments: A = Refamide 100 mg (reference product); B = Exampleamide 100 mg.\n"
    doc = parse_document(text.encode(), "s.md")

    def check(**kw):
        return check_fact(Fact(field="study.treatment_code", **kw), doc, file="s.md", sha256=doc.file_sha256)

    repeated = check(subject="A", value="A", product="Exampleamide 100 mg", quote="001 A 3.28")
    assert not repeated.ok and "not repeat the code" in repeated.problem
    unnamed = check(subject="A", value="first arm", product="Exampleamide 100 mg", quote="Treatments: A = Refamide 100 mg")
    assert unnamed.ok is False and "does not name the product" in unnamed.problem
    good = check(subject="A", value="Refamide 100 mg (reference product)", product="Refamide 100 mg",
                 quote="A = Refamide 100 mg (reference product)")
    assert good.ok, good.problem


def test_a_sentence_defining_several_codes_gives_each_code_whatever_its_subject():
    # the study's number given as the subject made "EX-01" an arm of the study
    from modeler_project.dataroom.assemble import _arms
    from modeler_project.dataroom.model import CheckedFact

    question = QuestionCard(question="BE?", products=[ProductRef(name="Refamide 100 mg", role="reference"),
                                                       ProductRef(name="Exampleamide 100 mg", role="test")])
    sentence = "A = Refamide 100 mg (reference product); B = Exampleamide 100 mg (test product)"
    fact = CheckedFact(fact=Fact(field="study.treatment_code", subject="EX-01", value=sentence, quote=sentence), ok=True)
    arms = _arms([fact], question)
    assert [(a.treatment, a.role, a.product) for a in arms] == [("A", "reference", "Refamide 100 mg"),
                                                                ("B", "test", "Exampleamide 100 mg")]


def test_a_method_condition_no_file_states_is_left_out_and_said():
    # "50 rpm" and "900 mL" reached f2 from a table's constants that no file of the delivery stated
    from modeler_project.dataroom.assemble import _said_constants

    doc = parse_document(b"Dissolution: USP 2 paddle at 50 rpm in pH 6.8 phosphate buffer.\n", "method.md")
    diss = parse_document(DISS.encode(), "diss.tsv")
    desc = TableDescription(file="D/diss.tsv", kind="dissolution", part=document_parts(diss)[0].name, header_lines=[1],
                            first_line=2, last_line=7, time_unit="min", value_unit="%", columns=[C(index=1, role="unit")],
                            constants={"medium": "pH 6.8 phosphate buffer", "apparatus": "USP 2 paddle", "rpm": "50",
                                       "volume": "900 mL", "batch": "LOT-1"})
    table = read_table(desc, diss, file="D/diss.tsv", sha256=diss.file_sha256)
    (kept,), problems = _said_constants([table], [doc, diss], quotes=[])
    assert kept.description.constants == {"medium": "pH 6.8 phosphate buffer", "apparatus": "USP 2 paddle", "rpm": "50",
                                          "batch": "LOT-1"}
    assert [p.code for p in problems] == ["CONSTANT_NOT_IN_FILES"] and "volume '900 mL'" in problems[0].message


def test_the_agents_note_never_decides_bound_or_unbound(room):
    # the note "fraction unbound = 3%" beside "Plasma protein binding: 97 %" made fu 0.97 instead of 0.03
    files, docs, question, extractions = room
    label = parse_document(b"# Label\n\nPlasma protein binding: 97 %\n", "label.md")
    view = FileView(path="D/label.md", name="label.md", sha256=label.file_sha256, kind="text")
    facts = [Fact(field="adme.fu", subject="Exampleamide", value="97 %", unit="%", quote="Plasma protein binding: 97 %",
                  note="Plasma protein binding (bound fraction); fraction unbound = 3%")]
    room_view = assemble(Inputs(files=[*files, view], docs={**docs, label.file_sha256: label}, question=question,
                                question_confirmed=True, extractions=[*extractions, Extraction(file="D/label.md", facts=facts)]))
    fu = next(r for r in room_view.inputs if r.name == "bind.fu")
    assert fu.value == 0.03 and fu.note == "from 97 % bound"


def test_a_data_row_is_no_statement_a_dose_is_a_mass_and_a_counted_list_gives_its_subjects():
    # the sample delivery on Nemotron: subject 12 "excluded" and "48 dosed" quoted from concentration rows, a dose of 1
    # from "single oral dose of 1 tablet", and "14 (01, 02, 06 …)" read as the tokens "14 (01" and "46)"
    text = ("12\tAB\t1\tA\t0\t0\t.\t.\n\nsingle oral dose of 1 tablet of cinacalcet 90 mg.\n"
            "No. Of subjects withdrawn/dropout: 14 (01, 02, 06, 10, 15, 27, 29, 33, 36, 37, 39, 41, 45 and 46)\n")
    doc = parse_document(text.encode(), "s.md")

    def check(field, value, quote, unit=""):
        return check_fact(Fact(field=field, value=value, unit=unit, quote=quote), doc, file="s.md", sha256=doc.file_sha256)

    row = check("study.excluded_subjects", "12", "12 | AB | 1 | A | 0 | 0 | . | .")
    assert not row.ok and "a line of a data table" in row.problem
    count = check("study.dose", "1 tablet", "single oral dose of 1 tablet")
    assert not count.ok and "is a mass" in count.problem
    assert check("study.dose", "90", "1 tablet of cinacalcet 90 mg", unit="mg").ok
    assert subjects_in("14 (01, 02, 06, 10, 15, 27, 29, 33, 36, 37, 39, 41, 45 and 46)") == [
        "1", "2", "6", "10", "15", "27", "29", "33", "36", "37", "39", "41", "45", "46"]


# --- "Send to the model", right for the study it sends (plan 2026-11-24 §7, phase 4) ----------------------------------


def _send_room(room, *, drop=(), files=(), decisions=None, entered=(), question=None, inputs_choices=True, without=()):
    """The room "Send to the model" reads (`_published_room`: both products' releases read, the study fasted), with the
    synopsis's facts of the `drop` fields left out, more files ((name, text, triage topics, facts)), decisions other than
    the suggestions, values a person entered, another question card. Every other decision is made as suggested; with
    `inputs_choices` False, the population, sex and meal template are left for Inputs (the owner's D1). `without`: the
    files (paths) whose reading is left out (their tables and facts)."""
    from modeler_intake.room_specs import FileTriage

    _published_room(room)
    base, docs, extractions = _published_room.last  # type: ignore[attr-defined]
    base, docs = list(base), dict(docs)
    extractions = [e.model_copy(update={"facts": [f for f in e.facts if f.field not in drop]}) if e.file == "D/synopsis.md"
                   else e for e in extractions if e.file not in without]
    for name, text, topics, facts in files:
        view, doc = _file(name, text.encode())
        if topics:
            view = view.model_copy(update={"triage": FileTriage(path=view.path, purpose="used", topics=list(topics),
                                                                reason="a test file")})
        base.append(view)
        docs[view.sha256] = doc
        extractions.append(Extraction(file=view.path, facts=list(facts)))
    card = question or room[2]
    made = dict(decisions or {})

    def assembled():
        return assemble(Inputs(files=base, docs=docs, question=card, question_confirmed=True, extractions=extractions,
                               decisions=made, entered=list(entered)))

    for _ in range(3):        # a decision that appears once another is made (release model, the convention) too
        view = assembled()
        # a decision with no suggestion (T28): the person picks its first option
        waiting = {d.id: {"chosen": d.suggested or d.options[0].id, "reason": "as suggested", "by": "user:m"}
                   for d in view.decisions
                   if d.id not in made and (inputs_choices or not d.on_inputs)}
        if not waiting:
            return view
        made |= waiting
    return assembled()


FE_CODES = "Treatments: A = Refamide 100 mg tablet, fasted; B = Refamide 100 mg tablet after a high-fat breakfast."
FE_MEAL = "A high-fat breakfast was served 30 minutes before dosing; lunch 4 h and dinner 10 h after dosing."
FE_TIMES = "30 minutes before dosing; lunch 4 h and dinner 10 h after dosing"
FE_CARD = QuestionCard(question="What is the food effect on Refamide exposure?", products=[
    ProductRef(name="Refamide 100 mg", role="reference"), ProductRef(name="Exampleamide 100 mg", role="test")])


def _food_effect(codes: str = FE_CODES, a: str = "Refamide 100 mg tablet, fasted",
                 b: str = "Refamide 100 mg tablet after a high-fat breakfast", meal: str = FE_MEAL,
                 times: str = FE_TIMES) -> tuple:
    composition = [Fact(field="study.meal_composition", subject="EX-01", value="high-fat breakfast", quote=meal)]
    return ("fe.txt", f"{codes}\n{meal}\n", (), [
        Fact(field="study.treatment_code", subject="A", value=a, product="Refamide 100 mg", quote=codes),
        Fact(field="study.treatment_code", subject="B", value=b, product="Refamide 100 mg", quote=codes),
        *(composition if "high-fat breakfast" in meal else []),
        Fact(field="study.meal_times", subject="EX-01", value=times, quote=meal)])


def _meal(t: float) -> dict:
    # every meal of a study takes its one meal decision's template (here high-fat, from the composition): a known gap
    return {"time_h": t, "template": "Meal: High-fat breakfast (Human)", "name": "High-fat breakfast (Human)"}


def test_a_food_effect_study_gives_the_fed_meal_to_its_fed_arm_only_and_the_later_meals_to_every_arm(room):
    # R1: every study meal went on every arm: the fasted arm of a food-effect study had the fed breakfast. "Fasted" is the
    # condition at dosing: the protocol's lunch and dinner are every arm's day. B9: the fed arm was "calibration"; the
    # room only proposes the plan
    from modeler_project.dataroom.publish import plan_publication

    view = _send_room(room, drop=("study.treatment_code",), question=FE_CARD, files=[_food_effect()])
    food = {r.owner: r.value for r in view.inputs if r.name == "Food state"}
    assert food == {"EX-01 · A": "fasted", "EX-01 · B": "fed"}
    plan = plan_publication(view, by="u")
    assert plan.blocked == ()
    sent = {d.study["study_id"]: d.study for d in plan.datasets}
    assert (sent["EX-01-A"]["food_state"], sent["EX-01-A"]["meals"]) == ("fasted", [_meal(4.0), _meal(10.0)])
    assert (sent["EX-01-B"]["food_state"], sent["EX-01-B"]["meals"]) == ("fed", [_meal(-0.5), _meal(4.0), _meal(10.0)])
    assert any(n.startswith("EX-01 arm A: fasted at dosing, so the fed condition's meal at -0.5 h is not given to it")
               and "the meals after the dose (4, 10 h) are" in n for n in plan.notes)
    rows = {r.observed.split(" (")[0]: r for r in view.plan}
    assert (rows["EX-01 arm A"].role, rows["EX-01 arm B"].role) == ("calibration", "verification")
    assert "food-effect question" in rows["EX-01 arm B"].why and "never fitted" in rows["EX-01 arm B"].why
    assert all(r.why.startswith("proposed; the MS-01 split decides: ") for r in view.plan)


def test_fed_arms_naming_different_meals_block_sending_with_what_to_decide(room):
    from modeler_project.dataroom.publish import plan_publication

    codes = ("Treatments: A = Refamide 100 mg tablet after a standard breakfast; "
             "B = Refamide 100 mg tablet after a high-fat breakfast.")
    view = _send_room(room, drop=("study.treatment_code",), question=FE_CARD, files=[_food_effect(
        codes, a="Refamide 100 mg tablet after a standard breakfast")])
    (why,) = [b for b in plan_publication(view, by="u").blocked if b.startswith("EX-01:")]
    assert "A: a standard meal; B: a high-fat meal" in why and "decide which meal each fed arm had" in why


def test_a_later_meal_one_arm_names_is_that_arms_and_a_meal_no_rule_places_blocks(room):
    from modeler_project.dataroom.assemble import meal_times
    from modeler_project.dataroom.publish import plan_publication

    # the sign of a meal's time places it: a dose given after the meal puts the meal before the dose
    assert meal_times("the dose was given 30 minutes after the start of a high-fat breakfast") == [-0.5]
    assert meal_times("dinner 10 h after dosing, breakfast 30 min before dosing") == [-0.5, 10.0]
    # a snack after the dose that only the fed arm's definition names is that arm's; the lunch is every arm's
    codes = ("Treatments: A = Refamide 100 mg tablet, fasted; "
             "B = Refamide 100 mg tablet after a high-fat breakfast with a snack 2 h after dosing.")
    meal = "A high-fat breakfast was served 30 minutes before dosing; a snack 2 h and lunch 4 h after dosing."
    view = _send_room(room, drop=("study.treatment_code",), question=FE_CARD, files=[_food_effect(
        codes, b="Refamide 100 mg tablet after a high-fat breakfast with a snack 2 h after dosing", meal=meal,
        times="30 minutes before dosing; a snack 2 h and lunch 4 h after dosing")])
    plan = plan_publication(view, by="u")
    assert plan.blocked == ()
    sent = {d.study["study_id"]: [m["time_h"] for m in d.study["meals"]] for d in plan.datasets}
    assert sent == {"EX-01-A": [4.0], "EX-01-B": [-0.5, 2.0, 4.0]}
    assert any(n.startswith("EX-01 arm A: the meal at 2 h is another arm's") for n in plan.notes)
    # a meal before the dose in a study dosed fasted (the synopsis says so): proposed, no arm fed and that meal left out
    # (the owner's rule 1; one-way-in plan, the remaining open choices); taken as suggested here, nothing is blocked by it
    breakfast = "A high-fat breakfast was served 30 minutes before dosing."
    fasted_view = _send_room(room, files=[("meal.txt", f"{breakfast}\n", (), [
        Fact(field="study.meal_times", subject="EX-01", value="30 minutes before dosing", quote=breakfast)])])
    fasted = plan_publication(fasted_view, by="u")
    ask = next(d for d in fasted_view.decisions if d.id == "fed-arm:EX-01")
    assert (ask.suggested, ask.chosen) == ("none", "none") and "no arm is dosed fed" in ask.why
    assert not any("no arm is fed" in b for b in fasted.blocked)
    assert all(-0.5 not in [m["time_h"] for m in d.study["meals"]] for d in fasted.datasets)
    # a fed arm whose meals are all after the dose: the fed meal proposed 30 minutes before dosing (FDA's fed guidance),
    # taken as suggested here: the fed arm gets it, the fasted arm does not
    later = "Lunch 4 h and dinner 10 h after dosing."
    late_view = _send_room(room, drop=("study.treatment_code",), question=FE_CARD, files=[_food_effect(
        meal=later, times="Lunch 4 h and dinner 10 h after dosing")])
    fed_late = plan_publication(late_view, by="u")
    ask = next(d for d in late_view.decisions if d.id == "fed-meal:EX-01")
    assert (ask.suggested, ask.chosen) == ("-0.5", "-0.5") and "30 minutes before dosing" in ask.why
    assert not any("fed, but the meals given are all after the dose" in b for b in fed_late.blocked)
    late = {d.study["study_id"]: [m["time_h"] for m in d.study["meals"]] for d in fed_late.datasets}
    assert late == {"EX-01-A": [4.0, 10.0], "EX-01-B": [-0.5, 4.0, 10.0]}


def test_sending_again_replaces_the_rooms_earlier_items_and_inputs_reads_the_latest(room, tmp_path):
    # R3: new content got new ids, and Inputs kept the earliest dataset of a study id: a second send changed nothing
    from modeler_project import dataset_register, evidence_register
    from modeler_project.dataroom.model import Value
    from modeler_project.dataroom.publish import SUPERSEDED, plan_publication, publish
    from modeler_project.inputs import InputChoices, study_catalog
    from modeler_project.store import FileProjectStore
    from modeler_project.workspace import Workspace

    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")

    def mw(value: float) -> Value:
        return Value(key="phys.mw", label="Molecular weight", value=value, unit="g/mol", as_written=str(value),
                     status="entered", note="the client's e-mail of 2026-11-20")

    modeling = _send_room(room, entered=[mw(412.5)])
    first = publish(ws, modeling, hidden=BlindedSources(), by="u", reason="first", publication="pub-20261124T100000Z-aaaaaa")
    assert first["datasets"] == 2 and first["superseded"] == 0
    completed = _send_room(room, entered=[mw(412.6)], decisions={
        "analysis-set:EX-01": {"chosen": "completed", "by": "u", "reason": "all completers"}})
    second = publish(ws, completed, hidden=BlindedSources(), by="u", reason="the completers", publication="pub-20261124T110000Z-bbbbbb")
    assert (second["datasets"], second["evidence"], second["superseded"]) == (2, 1, 3)
    # the latest send is what Inputs reads: one dataset per study id, the completers' N, no second dataset named
    rows, notes, _versions = study_catalog(ws, InputChoices())
    latest = {d.study["study_id"]: d.id for d in plan_publication(completed, by="u").datasets}
    assert {r["study_id"]: r["dataset_id"] for r in rows} == latest
    assert next(r for r in rows if r["study_id"] == "EX-01-B")["n"] == 5 and not notes
    old = [d for d in dataset_register.datasets(ws) if d.state == "REJECTED"]
    assert len(old) == 2 and {d.decision_reason for d in old} == {f"{SUPERSEDED} pub-20261124T110000Z-bbbbbb"}
    weights = {e.value: e for e in evidence_register.items(ws) if e.target == "phys.mw"}
    assert weights[412.5].state == "REJECTED" and weights[412.5].decision_reason.startswith(SUPERSEDED)
    assert weights[412.6].state == "ACCEPTED"
    # going back accepts the first send's items again and replaces the second's; the same content again changes nothing
    back = publish(ws, modeling, hidden=BlindedSources(), by="u", reason="back", publication="pub-20261124T120000Z-cccccc")
    assert (back["datasets"], back["evidence"], back["superseded"]) == (2, 1, 3)
    rows, _notes, _versions = study_catalog(ws, InputChoices())
    assert {r["dataset_id"] for r in rows} == {d.id for d in plan_publication(modeling, by="u").datasets}
    same = publish(ws, modeling, hidden=BlindedSources(), by="u", reason="same", publication="pub-20261124T130000Z-dddddd")
    assert (same["datasets"], same["evidence"], same["superseded"]) == (0, 0, 0)


def test_a_study_already_in_the_project_through_inputs_or_delivery_is_not_sent_twice(room, tmp_path, monkeypatch):
    # R4: the Data room loaded a study again that Delivery or Inputs had already brought in
    from modeler_project import dataset_register, intake_review
    from modeler_project.dataroom.publish import plan_publication, publish
    from modeler_project.datasets import ObservedDataset, Origin, Series
    from modeler_project.evidence import EvidenceState, SourceRef
    from modeler_project.store import FileProjectStore
    from modeler_project.workspace import Workspace

    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    view = _send_room(room)
    assert plan_publication(view, by="u", ws=ws).blocked == ()
    conc = next(f for f in view.files if f.name == "conc.tsv")
    assert {d.source.doc_sha256 for d in plan_publication(view, by="u").datasets} == {conc.sha256}
    read_on_inputs = ObservedDataset(
        id="ds-inputs0001", kind="profile", study={"study_id": "EX-01", "n": 6, "dose_mg": 100.0, "n_timepoints": 3},
        series=(Series(times=(0.5, 1, 2), values=(5.1, 12.0, 20.4)),), origin=Origin.CLIENT, extraction="TABLE",
        source=SourceRef(doc_sha256=conc.sha256, locator="conc!2", title="conc.tsv"), provider="CLIENT")
    dataset_register.propose_dataset(ws, read_on_inputs, actor="u")
    (why,) = plan_publication(view, by="u", ws=ws).blocked
    assert why.startswith("EX-01: its concentrations (D/conc.tsv) are already in the project as dataset ds-inputs0001")
    assert "read on Inputs" in why and "nothing is loaded twice" in why
    with pytest.raises(ValueError, match="nothing is loaded twice"):
        publish(ws, view, hidden=BlindedSources(), by="u", reason="again")
    dataset_register.decide_dataset(ws, "ds-inputs0001", state=EvidenceState.REJECTED, reason="sent from the Data room",
                                    by="u")
    assert plan_publication(view, by="u", ws=ws).blocked == ()

    # a signed Delivery confirmation that covers it: the legacy readers' rule (`intake_review.delivery_covers`)
    class Confirmation:
        id = "cf-7"

    monkeypatch.setattr(intake_review, "delivery_covers", lambda ws, found, sheets=None: (found[0], Confirmation()))
    (why,) = plan_publication(view, by="u", ws=ws).blocked
    assert "the signed Delivery confirmation cf-7 already covers its concentrations" in why


def test_a_multiple_dose_or_not_oral_study_or_a_modified_release_product_is_not_sent(room):
    # R5: the record said single-dose oral immediate-release tablet whatever the study was
    from modeler_project.dataroom.publish import plan_publication

    def blocked(name, text, fact):
        return plan_publication(_send_room(room, files=[(name, f"{text}\n", (), [fact])]), by="u").blocked

    md = blocked("regimen.txt", "Dosing: 100 mg once daily for 7 days.", Fact(
        field="study.regimen", subject="EX-01", value="100 mg once daily for 7 days", quote="100 mg once daily for 7 days"))
    assert any(b.startswith("EX-01: multiple-dose studies are not sent yet: the model is built from single-dose data")
               for b in md)
    # an IV study is sent since G1 (2026-11-29), but its quote states no duration: the infusion time is asked for
    iv = blocked("route.txt", "Route: intravenous infusion over 30 min.", Fact(
        field="study.route", subject="EX-01", value="intravenous infusion", quote="Route: intravenous infusion"))
    assert any(b.startswith('EX-01 arm A: an IV dose with no stated duration and no "bolus"') for b in iv)
    er = blocked("er.txt", "Refamide 100 mg is an extended-release tablet.", Fact(
        field="product.release", subject="Refamide 100 mg", value="extended-release", product="Refamide 100 mg",
        quote="Refamide 100 mg is an extended-release tablet."))
    assert any(b.startswith("EX-01 arm A: Refamide 100 mg is a modified-release product ('extended-release')") for b in er)
    assert not any("arm B" in b for b in er)
    # a reformulation is not a modified release; an oral single-dose study is sent as one, a route not stated is said
    reformulated = blocked("t.txt", "Exampleamide 100 mg is a modified formulation of Refamide.", Fact(
        field="product.composition_change", subject="Exampleamide 100 mg", value="a modified formulation",
        quote="Exampleamide 100 mg is a modified formulation of Refamide."))
    assert reformulated == ()
    unstated = plan_publication(_send_room(room), by="u")
    assert unstated.blocked == () and any("the route is not stated in the files: sent as oral" in n for n in unstated.notes)
    oral = plan_publication(_send_room(room, files=[("route.txt", "Route: oral.\n", (), [Fact(
        field="study.route", subject="EX-01", value="oral", quote="Route: oral.")])]), by="u")
    assert oral.blocked == () and not any("route" in n for n in oral.notes)
    assert {(d.study["route"], d.study["design"], d.study["formulation"]) for d in oral.datasets} == {("oral", "SD", "ir_tablet")}


def _iv_and_solution_room(room, *, codes: str, facts: list, entered=()):
    """The send room with its two arms given another way: `codes` the file's sentence, `facts` its treatment codes."""
    from modeler_intake.room_specs import ProductRef, QuestionCard

    card = QuestionCard(question="Build and verify the model on its IV and oral data", products=[
        ProductRef(name="Refamide 10 mg/mL injection", role="reference"),
        ProductRef(name="Refamide 2 mg/mL oral solution", role="test")])
    return _send_room(room, drop=("study.treatment_code",), files=[("codes.txt", f"{codes}\n", (), facts)],
                      question=card, entered=entered)


def test_an_iv_infusion_arm_and_an_oral_solution_arm_are_sent_each_as_given_with_its_own_dose(room):
    """G1 (validation projects 3 to 5, 2026-11-29): only oral tablets with a dissolution-based release were sent. An IV
    arm goes with its infusion time and no release; an oral solution as PK-Sim's dissolved form; each arm its own dose."""
    from modeler_project.dataroom.publish import plan_publication

    codes = ("Treatments: A = 10 mg intravenous infusion over 30 min (Refamide 10 mg/mL injection); B = 20 mg oral "
             "solution (Refamide 2 mg/mL oral solution).")
    view = _iv_and_solution_room(room, codes=codes, facts=[
        Fact(field="study.treatment_code", subject="A", value="10 mg intravenous infusion over 30 min",
             product="Refamide 10 mg/mL injection", quote=codes),
        Fact(field="study.treatment_code", subject="B", value="20 mg oral solution",
             product="Refamide 2 mg/mL oral solution", quote=codes)])
    routes = {r.owner: r.value for r in view.inputs if r.name == "ApplicationType"}
    assert routes == {"EX-01 · A": "Intravenous infusion", "EX-01 · B": "Oral (solution)"}
    doses = {r.owner: (r.value, r.unit) for r in view.inputs if r.name == "InputDose"}
    assert doses == {"EX-01 · A": (10.0, "mg"), "EX-01 · B": (20.0, "mg")}
    plan = plan_publication(view, by="u")
    assert plan.blocked == (), plan.blocked
    got = {d.study["study_id"]: d.study for d in plan.datasets}
    iv, oral = got["EX-01-A"], got["EX-01-B"]
    assert (iv["route"], iv["infusion_time_min"], iv["dose_mg"]) == ("iv_infusion", 30.0, 10.0)
    assert not {"formulation", "food_state", "meals", "water_ml_per_kg"} & set(iv)
    assert (oral["route"], oral["formulation"], oral["formulation_name"], oral["dose_mg"]) == ("oral", "solution", None, 20.0)
    assert oral["food_state"] == "fasted"
    from pbpk_domain.campaign.split import StudyRecord

    for record in (iv, oral):                    # what the MAP's split reads takes each record as it is
        StudyRecord(**{k: v for k, v in record.items() if k in StudyRecord.model_fields})


def test_an_iv_arm_with_no_stated_duration_waits_for_its_infusion_time_and_takes_it_entered(room):
    """No guess: an IV dose with no duration and no "bolus" asks for its infusion time (a data request a person may
    answer in the room); entered as minutes, or as "bolus", it is sent so."""
    from modeler_project.dataroom.administration import infusion_key
    from modeler_project.dataroom.model import Value
    from modeler_project.dataroom.publish import plan_publication

    codes = ("Treatments: A = 10 mg intravenous injection (Refamide 10 mg/mL injection); B = 20 mg oral solution "
             "(Refamide 2 mg/mL oral solution).")
    facts = [Fact(field="study.treatment_code", subject="A", value="10 mg intravenous injection",
                  product="Refamide 10 mg/mL injection", quote=codes),
             Fact(field="study.treatment_code", subject="B", value="20 mg oral solution",
                  product="Refamide 2 mg/mL oral solution", quote=codes)]
    key = infusion_key("EX-01", "A")
    view = _iv_and_solution_room(room, codes=codes, facts=facts)
    row = next(r for r in view.inputs if r.name == key)
    assert row.status == "missing" and row.label == "Infusion time"
    assert any(q.input == key and q.status == "open" for q in view.requests)
    blocked = plan_publication(view, by="u").blocked
    assert any(b.startswith("EX-01 arm A: an IV dose with no stated duration") for b in blocked)
    for value, route in ((2.0, "iv_infusion"), ("bolus", "iv_bolus")):
        entered = [Value(key=key, label="Infusion time", value=value, unit="min" if value != "bolus" else "",
                         status="entered", note="the protocol's section 6.2, by e-mail")]
        sent = plan_publication(_iv_and_solution_room(room, codes=codes, facts=facts, entered=entered), by="u")
        assert sent.blocked == (), sent.blocked
        iv = next(d.study for d in sent.datasets if d.study["study_id"] == "EX-01-A")
        assert iv["route"] == route and iv.get("infusion_time_min") == (2.0 if route == "iv_infusion" else None)


def test_a_dose_is_sent_in_mg_from_its_unit_and_one_outside_the_mass_table_blocks():
    from modeler_project.dataroom.administration import arm_dose, dose_in_mg

    assert dose_in_mg(250, "µg") == (0.25, False) and dose_in_mg(0.5, "g") == (500.0, False)
    assert dose_in_mg(2, "mg/kg") == (2.0, True) and dose_in_mg(3, "IU") is None
    assert arm_dose("0.5 mg digoxin oral (2 x 0.25 mg tablets)") == (0.5, "mg", "0.5 mg")
    assert arm_dose("ITRACONAZOLE 200 mg ORAL CAPSULE + MIDAZOLAM 3 mg ORAL SYRUP", ["midazolam"]) == (3.0, "mg", "3 mg")
    assert arm_dose("Digoxin Injection USP 0.25 mg/mL") is None


def test_an_arms_route_infusion_and_form_are_read_from_its_own_words():
    from modeler_project.dataroom.administration import administration

    def read(text, study_route="", drugs=()):
        a = administration([text], study_route=study_route, drugs=drugs)
        return a.route, a.infusion_min, a.form

    assert read("MIDAZOLAM 3 mg ORAL SYRUP") == ("oral", None, "solution")
    assert read("ITRACONAZOLE 200 mg ORAL CAPSULE + MIDAZOLAM 3 mg ORAL SYRUP", drugs=["midazolam"]) == ("oral", None, "solution")
    assert read("0.5 mg digoxin IV over 5 min") == ("iv_infusion", 5.0, "")
    assert read("voriconazole 200 mg as a 2-h intravenous infusion") == ("iv_infusion", 120.0, "")
    assert read("1 mg IV bolus") == ("iv_bolus", None, "")
    assert read("MIDAZOLAM 1 mg INTRAVENOUS INJECTION")[0] == "iv"          # no duration: asked, never guessed
    assert read("reference", "intravenous infusion over 30 minutes") == ("iv_infusion", 30.0, "")
    assert read("reference", "intravenous and oral")[0] == ""               # the study names both: say which
    assert read("test tablet") == ("oral", None, "ir_tablet")
    assert read("10 mg subcutaneous injection")[0] == "other"
    # an arm's own route against the study's: the files disagree, so neither is picked
    conflict = administration(["test tablet"], study_route="intravenous infusion over 30 min")
    assert conflict.route == "" and "name different routes: say which" in conflict.why


def test_a_special_population_or_genotype_study_is_held_and_a_healthy_one_is_not():
    """One mean over renal groups or CYP2C19 phenotypes sent as healthy would be fitted (MS-01 classes them apart)."""
    from modeler_project.dataroom.assemble import population_groups
    from modeler_project.dataroom.model import CheckedFact

    def fact(value, quote):
        return CheckedFact(fact=Fact(field="study.population", subject="S", value=value, quote=quote), ok=True)

    renal = population_groups([fact("24 subjects", "24 subjects with normal renal function or mild, moderate or severe "
                                                     "renal impairment")], [])
    assert renal is not None and renal.code == "SPECIAL_POPULATION" and renal.severity == "error"
    healthy = population_groups([fact("12 healthy adults", "12 healthy adults with normal renal function (eGFR >= 90)")], [])
    assert healthy is None
    gene = population_groups([fact("16 men", "16 healthy men: 6 extensive, 6 intermediate and 4 poor metabolisers")], [])
    assert gene is not None and gene.code == "GENOTYPE_GROUPS"
    # a group column of phenotypes only (a listing's "CYP2C19" column: PM, EM, IM)
    text = "Subject\tCYP2C19\tTime\tConc\n1\tPM\t1\t2.0\n2\tEM\t1\t1.5\n"
    doc = parse_document(text.encode(), "c.tsv")
    part = document_parts(doc)[0]
    desc = TableDescription(file="c.tsv", kind="concentrations", about="S", part=part.name, header_lines=[1], first_line=2,
                            last_line=len(part.lines), time_unit="h", value_unit="ng/mL",
                            columns=[C(index=1, role="subject"), C(index=2, role="group"), C(index=3, role="time"),
                                     C(index=4, role="value")])
    table = read_table(desc, doc, file="c.tsv", sha256=doc.file_sha256)
    listed = population_groups([], [table])
    assert listed is not None and listed.code == "GENOTYPE_GROUPS"


def test_a_co_medicated_arm_goes_with_its_co_medication_and_its_control_without():
    """A DDI arm sent as plain midazolam would be fitted; with its co-medication the split classes it DDI."""
    from modeler_project.dataroom.administration import comedication
    from modeler_project.dataroom.model import Arm, Value

    combined = Arm(treatment="ITRACONAZOLE 200 mg ORAL CAPSULE + MIDAZOLAM 3 mg ORAL SYRUP")
    alone = Arm(treatment="MIDAZOLAM 3 mg ORAL SYRUP")
    assert comedication(combined, facts=[], analyte="Midazolam", arms=[combined, alone]) == ("ITRACONAZOLE 200 mg ORAL CAPSULE", "")
    assert comedication(alone, facts=[], analyte="Midazolam", arms=[combined, alone]) == ("", "")
    stated = [Value(key="study.comedication[S]", label="", as_written="itraconazole 200 mg once daily, days 1 to 5")]
    a, b = Arm(treatment="A", meaning="midazolam 3 mg alone"), Arm(treatment="B", meaning="midazolam on day 5 of itraconazole")
    assert comedication(b, facts=stated, analyte="midazolam", arms=[a, b])[0].startswith("itraconazole")
    assert comedication(a, facts=stated, analyte="midazolam", arms=[a, b]) == ("", "")
    c, d = Arm(treatment="A", meaning="reference"), Arm(treatment="B", meaning="test")
    assert "say which arm was given it" in comedication(c, facts=stated, analyte="midazolam", arms=[c, d])[1]
    none = [Value(key="study.comedication", label="", as_written="No concomitant medication was allowed")]
    assert comedication(c, facts=none, analyte="x", arms=[c, d]) == ("", "")


def test_each_value_is_sent_with_its_own_source_entered_literature_by_convention_and_fitted(room):
    # R6 (ICH M15): an entered value went as PREDICTED with the reason dropped, a label's as the client's report, a pH by
    # convention as the sponsor's, the datasets with no source and the release fit without its function
    from modeler_project.dataroom.model import Value
    from modeler_project.dataroom.publish import plan_publication
    from pbpk_domain.dissolution import EQUATION, FUNCTION_VERSION

    label = ("label.md", "# Refamide label\n\nPlasma protein binding: 97 %\n", ("label",), [
        Fact(field="adme.fu", value="97", unit="%", quote="Plasma protein binding: 97 %")])
    hcl = ("sol_hcl.txt", "Solubility in 0.1 N HCl: 4.0 mg/mL\n", (), [
        Fact(field="substance.solubility", subject="0.1 N HCl", value="4.0", unit="mg/mL",
             quote="Solubility in 0.1 N HCl: 4.0 mg/mL")])
    entered = Value(key="phys.mw", label="Molecular weight", value=412.5, unit="g/mol", as_written="412.5",
                    status="entered", note="the client's e-mail of 2026-11-20")
    view = _send_room(room, files=[label, hcl], entered=[entered], decisions={
        "solubility-ref": {"chosen": "sol-2", "by": "user:m", "reason": "the acid medium"},
        "media-ph-convention": {"chosen": "use", "by": "user:sme", "reason": "0.1 N HCl is the pH 1.2 medium"}})
    ph_row = next(r for r in view.inputs if r.name == "phys.solubility.ref_ph")
    assert (ph_row.value, ph_row.status) == (1.2, "calculated") and "not stated (confirmed by user:sme)" in ph_row.note
    plan = plan_publication(view, by="u")
    assert plan.blocked == ()
    ev = {e.target: e for e in plan.evidence}
    mw = ev["phys.mw"]
    assert (mw.source_type, mw.extraction, mw.provider) == ("ASSUMPTION", "MANUAL", "CLIENT")
    assert mw.note.endswith("entered by a person: the client's e-mail of 2026-11-20")
    fu = ev["bind.fu"]
    assert (fu.source_type, fu.provider, fu.value) == ("PUBLICATION", "LITERATURE", 0.03)
    assert fu.source.title.startswith("D/label.md") and fu.source.doc_sha256 and fu.quote == "Plasma protein binding: 97 %"
    ph = ev["phys.solubility.ref_ph"]
    assert ph.source_type == "ASSUMPTION" and "pH 1.2 by convention for 0.1 N HCl, not stated (confirmed by user:sme)" in ph.note
    assert (ev["phys.solubility.ref"].source_type, ev["phys.solubility.ref"].provider) == ("CLIENT_REPORT", "CLIENT")
    weibull = ev["form.Refamide_100_mg.weibull.t50"]
    assert (weibull.source_type, weibull.extraction) == ("CLIENT_FILE", "COMPUTED")
    assert weibull.conditions["function"] == FUNCTION_VERSION and weibull.conditions["equation"] == EQUATION
    assert "engine check" in weibull.conditions and ev["form.Refamide_100_mg.type"].conditions == weibull.conditions
    conc = next(f for f in view.files if f.name == "conc.tsv")
    for d in plan.datasets:
        assert d.source.doc_sha256 == conc.sha256 and d.source.title == "D/conc.tsv"
        assert (d.analyte, d.matrix) == ("parent", "plasma") and "the matrix is not stated: plasma" in d.note


def test_the_individual_chosen_goes_on_the_record_from_the_synopsis_and_water_is_never_filled_in_silently(room):
    # R7: with no demographics table the population and sex chosen were dropped, the synopsis's age ignored, and the
    # water left to PK-Sim's default without a word
    from modeler_project.dataroom.assemble import mean_and_range
    from modeler_project.dataroom.publish import plan_publication

    assert mean_and_range("mean (SD) age 30.5 (7.2) years; range 21 to 44") == (30.5, (21.0, 44.0), "mean")
    assert mean_and_range("32 ± 8 years") == (32.0, None, "")
    assert mean_and_range("between 19 and 45 years") == (None, (19.0, 45.0), "")      # a range gives no mean
    assert mean_and_range("18 years or older") == (None, None, "")                     # nor does an inclusion limit

    said = "All subjects were healthy male volunteers, mean age 31 years (range 19-45), mean weight 72.0 kg."
    synopsis = ("dem.txt", f"{said}\n", (), [
        Fact(field="study.sex", subject="EX-01", value="male", quote=said),
        Fact(field="study.age", subject="EX-01", value="mean age 31 years (range 19-45)", quote=said),
        Fact(field="study.weight", subject="EX-01", value="mean weight 72.0 kg", quote=said)])
    european = {"population:EX-01": {"chosen": "European_ICRP_2002", "by": "u", "reason": "the subjects' origin"}}
    plan = plan_publication(_send_room(room, files=[synopsis], decisions=european), by="u")
    assert plan.blocked == ()
    for d in plan.datasets:
        assert d.study["demographics"] == {"population": "European_ICRP_2002", "sex": "MALE", "age_years": 31.0,
                                           "age_min": 19.0, "age_max": 45.0, "weight_kg": 72.0,
                                           # the files name one sex: its share and why (T50)
                                           "proportion_of_females": 0.0, "sex_reason": "the files say 'male'"}
        assert d.demographics_choice == "entered" and d.study["water_ml_per_kg"] == round(240 / 72.0, 3)
    # a range alone gives no age: the individual is left to Inputs (D-29), and the note names what was chosen
    ranged = "Healthy male volunteers aged 18 to 45 years."
    plan = plan_publication(_send_room(room, drop=("study.water",), decisions=european, files=[("dem.txt", f"{ranged}\n", (), [
        Fact(field="study.sex", subject="EX-01", value="male", quote=ranged),
        Fact(field="study.age", subject="EX-01", value="18 to 45 years", quote=ranged)])]), by="u")
    assert plan.blocked == () and all(d.study["demographics"] is None for d in plan.datasets)
    assert any("no mean age is stated (only the range 18–45 years)" in n and "European (ICRP 2002), male" in n
               for n in plan.notes)
    water = [n for n in plan.notes if "the water drunk with the dose is not stated" in n]
    assert len(water) == 2 and all("PK-Sim's default (3.5 ml/kg) applies" in n for n in water)
    assert all(d.study["water_ml_per_kg"] is None and "not stated" in d.note for d in plan.datasets)


def test_a_release_a_weibull_curve_does_not_describe_is_said_beside_its_decision_and_in_what_is_sent(room):
    # R9 (SME-gated: the behaviour is unchanged): a plateau and a very rapid release are sent as Weibull fits, said so
    from modeler_project.dataroom.assemble import release_remark
    from modeler_project.dataroom.model import DissolutionView
    from modeler_project.dataroom.rules import load_rules

    flat = DissolutionView(id="d1", product="P", batch="B1", medium="pH 6.8", times_min=(15, 30, 60), mean=(60, 80, 87),
                           plateau=True)
    fast = DissolutionView(id="d2", product="P", batch="B2", medium="0.1 N HCl", times_min=(5, 15), mean=(80, 96),
                           very_rapid=True)
    assert release_remark(flat, load_rules()) == ("pH 6.8 · batch B1 levels off at 87 %: a Weibull curve rises to 100 %; "
                                                  "the SME decides (dissolution_similarity / MS-01)")
    fast_said = release_remark(fast, load_rules())
    assert "releases ≥ 85 % within 15 min" in fast_said and fast_said.endswith("the SME decides (dissolution_similarity / MS-01)")



def test_the_population_and_meal_are_proposals_for_inputs_and_a_persons_answer_there_survives_a_resend(room, tmp_path):
    """The owner's D1 (plan 2026-11-26 §9, slice 5b): the room suggests the population, sex and meal template and
    Inputs decides. Sending is not held for them; each arm's dataset carries the suggestions with why and where from,
    and Inputs' readiness waits until a person confirms or changes each. Sending the same data again keeps the answer."""
    from modeler_project import dataset_register
    from modeler_project.dataroom.assemble import MEAL_HIGH_FAT, MEAL_STANDARD
    from modeler_project.dataroom.layout import build_layout
    from modeler_project.dataroom.publish import plan_publication, publish
    from modeler_project.inputs import waiting_proposals
    from modeler_project.store import FileProjectStore
    from modeler_project.workspace import Workspace

    said = "All subjects were healthy male volunteers, mean age 31 years (range 19-45), mean weight 72.0 kg."
    synopsis = ("dem.txt", f"{said}\n", (), [
        Fact(field="study.sex", subject="EX-01", value="male", quote=said),
        Fact(field="study.age", subject="EX-01", value="mean age 31 years (range 19-45)", quote=said),
        Fact(field="study.weight", subject="EX-01", value="mean weight 72.0 kg", quote=said)])
    view = _send_room(room, drop=("study.treatment_code",), question=FE_CARD, files=[_food_effect(), synopsis],
                      inputs_choices=False)
    left = {d.id for d in view.decisions if not d.chosen}
    assert left == {"population:EX-01", "meal:EX-01"} and all(d.on_inputs for d in view.decisions if d.id in left)
    placed = {d for g in build_layout(view) for s in g.sections for d in s.decisions}
    assert not left & placed                                          # the room's page shows them as proposals only
    plan = plan_publication(view, by="u")
    assert plan.blocked == ()                                         # not held: Inputs decides
    for d in plan.datasets:
        assert d.study["demographics"]["population"] == "Asian_Tanaka_1996"      # the suggestion, on the record
        assert d.proposed["population"] == {"value": "Asian_Tanaka_1996", "label": "Asian (Tanaka 1996)",
                                            "why": "the study's subjects are Asian",
                                            "sources": ["D/synopsis.md · body, line 4"]}
        assert d.proposed["meal"]["value"] == MEAL_HIGH_FAT and d.proposed["meal"]["sources"] == ["D/fe.txt · body, line 2"]
        assert "sex" not in d.proposed                                # every subject male: nothing to propose
    # §9's check: what is sent is what it was when the room's suggestions were taken there (the proposals aside)
    taken = plan_publication(_send_room(room, drop=("study.treatment_code",), question=FE_CARD,
                                        files=[_food_effect(), synopsis]), by="u")
    assert [d.id for d in taken.datasets] == [d.id for d in plan.datasets] and all(d.proposed is None for d in taken.datasets)

    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    publish(ws, view, hidden=BlindedSources(), by="u", reason="sent")
    landed = {d.study["study_id"]: d for d in dataset_register.datasets(ws)}
    rows = [{"study_id": sid, "proposed": d.proposed} for sid, d in landed.items()]
    assert waiting_proposals(rows) == {"EX-01-A": ["population", "meal template"], "EX-01-B": ["population", "meal template"]}
    a, b = landed["EX-01-A"], landed["EX-01-B"]
    with pytest.raises(dataset_register.DatasetError, match="nothing to confirm by the name dose"):
        dataset_register.set_study_facts(ws, a.id, changes={}, by="u", confirm=["dose"])
    with pytest.raises(dataset_register.DatasetError, match="is not one of"):
        dataset_register.set_study_facts(ws, a.id, changes={}, by="u", meal_template="Meal: Hamburger")
    confirmed = dataset_register.set_study_facts(ws, a.id, changes={}, by="u", confirm=["population", "meal"])
    assert confirmed.proposed is None and confirmed.study["meals"] == a.study["meals"]
    changed = dataset_register.set_study_facts(ws, b.id, changes={}, by="u", confirm=["population"],
                                               meal_template=MEAL_STANDARD)
    assert changed.proposed is None
    assert {(m["template"], m["name"]) for m in changed.study["meals"]} == {(MEAL_STANDARD, MEAL_STANDARD.split(": ", 1)[1])}
    again = publish(ws, view, hidden=BlindedSources(), by="u", reason="again")
    assert again["datasets"] == 0 and again["superseded"] == 0       # the same data: what a person chose stays
    kept = {d.study["study_id"]: d for d in dataset_register.datasets(ws)}
    assert kept["EX-01-A"].proposed is None and kept["EX-01-B"].study["meals"] == changed.study["meals"]


def test_the_provenance_says_why_a_model_handed_over_as_what_it_was():
    """The audit of 2026-11-28: a model switch caused by a 404 (a model its provider does not serve) read "its service did
    not answer" in the report's "How this report was made". A model not served and a key refused are said as such."""
    from modeler_project.dataroom import made_by

    authors = [{"stage": "extract", "file": "a.csv", "model": "Nemotron Ultra", "identity": "nvidia/nemotron", "at": "x"}]
    steps = [{"type": "model_switch", "stage": "extract", "file": "a.csv", "from": "Claude Sonnet", "to": "Nemotron Ultra",
              "why": "The Claude API does not serve the model 'anthropic.claude-sonnet-5-5': not found"},
             {"type": "model_switch", "stage": "extract", "file": "a.csv", "from": "GroqCloud", "to": "Nemotron Ultra",
              "why": "groq rejected the key (HTTP 401: invalid)"},
             {"type": "model_switch", "stage": "extract", "file": "a.csv", "from": "Qwen", "to": "Nemotron Ultra",
              "why": "HTTP 503"}]
    (made,) = made_by(authors, steps)
    assert made.switches == ("Claude Sonnet → Nemotron Ultra (its provider does not serve the model)",
                             "GroqCloud → Nemotron Ultra (its key was refused)",
                             "Qwen → Nemotron Ultra (its service did not answer)")


def test_the_provenance_reads_a_switchs_kind_so_a_refused_request_never_reads_as_a_refused_key():
    """Plan 2026-11-28-one-journey P21: a 400 is said "refused the request (400)", which the word match read as "its key
    was refused". A switch records its kind; the provenance reads that, and the words only for a record without one."""
    from modeler_project.dataroom import made_by

    authors = [{"stage": "extract", "file": "a.csv", "model": "Nemotron Ultra", "identity": "nvidia/nemotron", "at": "x"}]
    steps = [{"type": "model_switch", "stage": "extract", "file": "a.csv", "from": "Claude Haiku", "to": "Nemotron Ultra",
              "why": "The Claude API refused the request (400): effort is not supported", "kind": "request"},
             {"type": "model_switch", "stage": "extract", "file": "a.csv", "from": "Claude Sonnet", "to": "Nemotron Ultra",
              "why": "The Claude API refused the request (400): your credit balance is too low", "kind": "quota"},
             {"type": "model_switch", "stage": "extract", "file": "a.csv", "from": "GroqCloud", "to": "Nemotron Ultra",
              "why": "groq refused the key (HTTP 401)", "kind": "key"},
             {"type": "model_switch", "stage": "extract", "file": "a.csv", "from": "Qwen", "to": "Nemotron Ultra",
              "why": "refused the request (400)"}]
    (made,) = made_by(authors, steps)
    assert made.switches == ("Claude Haiku → Nemotron Ultra (its provider refused the request as it is set up)",
                             "Claude Sonnet → Nemotron Ultra (the account's spend limit was reached)",
                             "GroqCloud → Nemotron Ultra (its key was refused)",
                             "Qwen → Nemotron Ultra (its service did not answer)")


def test_a_renal_clearance_in_the_files_reaches_the_cpf_as_a_gfr_fraction_once_a_person_confirms_it(room, tmp_path):
    """T1b (the owner's rules, 2026-12-07): CLr and fu from the files give PK-Sim's GFR fraction, CLr / (fu x 120 ml/min),
    as one decision a person confirms; once sent, the CPF places it on Glomerular Filtration with the derivation."""
    from modeler_project.dataroom.publish import plan_publication, publish
    from modeler_project.inputs import InputChoices, assemble_cpf
    from modeler_project.store import FileProjectStore
    from modeler_project.workspace import Workspace

    label = ("Fraction unbound in plasma: 1.0 (negligible protein binding).\n"
             "Renal clearance (CLr) is approximately 510 mL/min.\n")
    view = _published_room(room, extra_facts=(
        ("label.md", label, Fact(field="adme.fu", value="1.0", quote="Fraction unbound in plasma: 1.0")),
        ("label2.md", label, Fact(field="adme.cl", value="510", unit="mL/min",
                                  quote="Renal clearance (CLr) is approximately 510 mL/min"))))
    choice = next(d for d in view.decisions if d.id == "elimination")
    assert choice.chosen == "derive" and "GFR fraction = CLr / (fu x GFR)" in choice.why
    row = next(r for r in view.inputs if r.name == "elim.renal.gfr_fraction")
    assert (row.value, row.status) == (4.25, "calculated")
    assert plan_publication(view, by="user:m").blocked == ()
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    publish(ws, view, hidden=BlindedSources(), by="user:m", reason="inputs confirmed")
    cpf, _report, _used = assemble_cpf(ws, "Exampleamide", InputChoices())
    gfr = cpf.get("elim.renal.gfr_fraction")
    assert gfr.value == pytest.approx(4.25) and gfr.engine_binding.process == "GlomerularFiltration"
    from modeler_project import evidence_register
    item = next(e for e in evidence_register.items(ws) if e.target == "elim.renal.gfr_fraction")
    assert "GFR fraction = CLr / (fu x GFR)" in item.note and "tubular secretion" in item.note


def test_a_person_may_keep_the_derived_elimination_out_of_the_send(room):
    label = "Renal clearance (CLr) is approximately 510 mL/min.\nFraction unbound in plasma: 1.0.\n"
    view = _published_room(room, extra_facts=(
        ("label.md", label, Fact(field="adme.fu", value="1.0", quote="Fraction unbound in plasma: 1.0")),
        ("label2.md", label, Fact(field="adme.cl", value="510", unit="mL/min",
                                  quote="Renal clearance (CLr) is approximately 510 mL/min"))))
    files, docs, extractions = _published_room.last  # type: ignore[attr-defined]
    _f, _d, question, _e = room
    decisions = {d.id: {"chosen": "inputs" if d.id == "elimination" else d.chosen, "reason": "from Inputs", "by": "user:m"}
                 for d in view.decisions}
    kept = assemble(Inputs(files=files, docs=docs, question=question, question_confirmed=True, extractions=extractions,
                           decisions=decisions))
    assert not any(r.name.startswith("elim.") for r in kept.inputs)


def test_a_clearance_the_room_cannot_use_is_said_in_a_data_request(room):
    # T1b review: CL/F without F derives nothing; the room's request says why instead of staying silent
    label = "Apparent oral clearance (CL/F) is 42.9 L/h.\n"
    view = _published_room(room, extra_facts=(
        ("label.md", label, Fact(field="adme.cl", value="42.9", unit="L/h", quote="Apparent oral clearance (CL/F) is 42.9 L/h")),))
    assert not any(d.id == "elimination" for d in view.decisions)
    asked = next(r for r in view.requests if r.title == "Elimination pathway from the files' clearances")
    assert "not the bioavailability F" in asked.why


# --- the reference solubility and its pH always reach the send (T26: T3-M1, T3-M2) ------------------------------------

_SOL_FILE = ("sol_more.txt", "Solubility in water: 350 mg/mL\nSolubility in 0.1 N HCl: > 300 mg/mL\n", (), [
    Fact(field="substance.solubility", subject="water", value="350", unit="mg/mL", quote="Solubility in water: 350 mg/mL"),
    Fact(field="substance.solubility", subject="0.1 N HCl", value="> 300", unit="mg/mL",
         quote="Solubility in 0.1 N HCl: > 300 mg/mL")])


def _entered(key: str, value: float, unit: str = "") -> object:
    from modeler_project.dataroom.model import Value

    return Value(key=key, label=key, value=value, unit=unit, as_written=f"{value:g}", status="entered",
                 note="Agreed with the client")


def _sol_index(view, as_written: str) -> str:
    return f"sol-{next(i for i, r in enumerate(view.solubility) if r.as_written == as_written)}"


def test_an_entered_solubility_asks_for_its_ph_and_an_entered_ph_is_read(room):
    # T3-M1: an entered solubility hid the Reference pH row, so the send stayed blocked for good, and an entered pH was
    # never read
    from modeler_project.dataroom.publish import plan_publication

    view = _send_room(room, entered=[_entered("phys.solubility.ref", 300.0, "mg/ml")])
    rows = {r.name: r for r in view.inputs if r.block == "compound"}
    assert (rows["phys.solubility.ref"].value, rows["phys.solubility.ref"].status) == (300.0, "entered")
    ph = rows["phys.solubility.ref_ph"]
    assert ph.status == "missing" and ph.value is None and "enter the pH" in ph.note
    assert any("has no pH" in b for b in plan_publication(view, by="u").blocked)

    view = _send_room(room, entered=[_entered("phys.solubility.ref", 300.0, "mg/ml"),
                                     _entered("phys.solubility.ref_ph", 1.2)])
    ph = next(r for r in view.inputs if r.name == "phys.solubility.ref_ph")
    assert (ph.value, ph.status) == (1.2, "entered")
    plan = plan_publication(view, by="u")
    assert not any("pH" in b for b in plan.blocked)
    sent = next(e for e in plan.evidence if e.target == "phys.solubility.ref_ph")
    assert (sent.value, sent.source_type, sent.extraction) == (1.2, "ASSUMPTION", "MANUAL")

    # beside a chosen solubility that states its pH (water, pH 6.5), an entered pH that agrees is read; one that differs
    # is never sent with it: the row says so and the send waits
    view = _send_room(room, entered=[_entered("phys.solubility.ref_ph", 6.5)])
    ph = next(r for r in view.inputs if r.name == "phys.solubility.ref_ph")
    assert (ph.value, ph.status) == (6.5, "entered") and not plan_publication(view, by="u").blocked
    view = _send_room(room, entered=[_entered("phys.solubility.ref_ph", 6.8)])
    ph = next(r for r in view.inputs if r.name == "phys.solubility.ref_ph")
    assert ph.status == "conflict" and "differs from the chosen solubility's pH 6.5 (stated)" in ph.note
    assert any(b.startswith("Reference pH: the entered pH 6.8 differs") and "withdraw the entered pH" in b
               for b in plan_publication(view, by="u").blocked)


def test_a_water_solubility_with_no_ph_offers_its_ph_choices(room):
    # T3-M2: water with no pH (the suggestion) blocked the send, and the Reference pH row had no way through
    from modeler_project.dataroom.publish import plan_publication

    probe = _send_room(room, files=[_SOL_FILE])
    water = _sol_index(probe, "350 mg/mL")
    view = _send_room(room, files=[_SOL_FILE], decisions={"solubility-ref": {"chosen": water, "by": "u", "reason": "x"}})
    ph = next(r for r in view.inputs if r.name == "phys.solubility.ref_ph")
    assert ph.status == "missing" and ph.value is None
    # the ways through, in words: the pH entered, or a solubility that states its pH (water has no convention)
    assert "enter the pH it was measured at" in ph.note and "a solubility that states its pH" in ph.note
    assert "by convention" not in ph.note
    assert any("has no pH" in b for b in plan_publication(view, by="u").blocked)
    view = _send_room(room, files=[_SOL_FILE], entered=[_entered("phys.solubility.ref_ph", 7.0)],
                      decisions={"solubility-ref": {"chosen": water, "by": "u", "reason": "x"}})
    plan = plan_publication(view, by="u")
    assert not any("pH" in b for b in plan.blocked)
    sent = {e.target: e.value for e in plan.evidence}
    assert (sent["phys.solubility.ref"], sent["phys.solubility.ref_ph"]) == (350.0, 7.0)

    # a medium with a pH by convention, the convention left: the row names the convention as a third way
    bound = _sol_index(probe, "> 300 mg/mL")
    view = _send_room(room, files=[_SOL_FILE], decisions={
        "solubility-ref": {"chosen": bound, "by": "u", "reason": "x"},
        "media-ph-convention": {"chosen": "leave", "by": "u", "reason": "x"}})
    ph = next(r for r in view.inputs if r.name == "phys.solubility.ref_ph")
    assert ph.status == "missing" and "pH 1.2 by convention" in ph.note


def test_a_lower_bound_is_used_only_labelled_and_never_sent_as_missing(room):
    # T3-M2: a "> 300 mg/mL" row was sent as no value, and nothing blocked: the send went without a solubility
    from modeler_project.dataroom.assemble import bound_decision_id
    from modeler_project.dataroom.publish import plan_publication

    probe = _send_room(room, files=[_SOL_FILE])
    bound = _sol_index(probe, "> 300 mg/mL")
    row = probe.solubility[int(bound.split("-")[1])]
    assert (row.solubility_mg_ml, row.lower_bound_mg_ml) == (None, 300.0)
    chose = {"solubility-ref": {"chosen": bound, "by": "u", "reason": "x"}}
    asked_id = bound_decision_id(row)

    view = _send_room(room, files=[_SOL_FILE], decisions={**chose, asked_id: {"chosen": "leave", "by": "u", "reason": "x"}})
    asked = next(d for d in view.decisions if d.id == asked_id)
    # the dose (100 mg) dissolves in 250 mL even at the bound: the value above it does not change absorption
    assert asked.suggested == "use" and "dose number" in asked.why
    ref = next(r for r in view.inputs if r.name == "phys.solubility.ref")
    assert ref.status == "missing" and "a lower bound" in ref.note
    plan = plan_publication(view, by="u")
    assert any("the reference solubility has no value" in b and "> 300 mg/mL" in b for b in plan.blocked)
    assert not any(e.target == "phys.solubility.ref" for e in plan.evidence)

    view = _send_room(room, files=[_SOL_FILE], decisions={**chose, asked_id: {"chosen": "use", "by": "user:sme", "reason": "x"}})
    ref = next(r for r in view.inputs if r.name == "phys.solubility.ref")
    assert (ref.value, ref.status, ref.origin) == (300.0, "sponsor", "lower bound")
    assert "a lower bound" in ref.label and "> 300 mg/mL" in ref.note and "user:sme" in ref.note
    plan = plan_publication(view, by="u")
    assert plan.blocked == ()
    sent = next(e for e in plan.evidence if e.target == "phys.solubility.ref")
    assert sent.value == 300.0 and "a lower bound" in sent.note and "> 300 mg/mL" in sent.note
    assert "lower_bound" in sent.flags
    assert next(e for e in plan.evidence if e.target == "phys.solubility.ref_ph").value == 1.2     # by convention


def test_a_choice_on_one_bound_is_not_applied_to_another_and_an_entered_solubility_is_not_asked_about(room):
    from modeler_project.dataroom.assemble import bound_decision_id

    other = ("sol_fassif.txt", "Solubility in FaSSIF: > 5 mg/mL\n", (), [
        Fact(field="substance.solubility", subject="FaSSIF", value="> 5", unit="mg/mL", quote="Solubility in FaSSIF: > 5 mg/mL")])
    probe = _send_room(room, files=[_SOL_FILE, other])
    hcl, fassif = (probe.solubility[int(_sol_index(probe, w).split("-")[1])] for w in ("> 300 mg/mL", "> 5 mg/mL"))
    assert bound_decision_id(hcl) != bound_decision_id(fassif)
    view = _send_room(room, files=[_SOL_FILE, other], decisions={
        "solubility-ref": {"chosen": _sol_index(probe, "> 5 mg/mL"), "by": "u", "reason": "x"},
        bound_decision_id(hcl): {"chosen": "use", "by": "u", "reason": "x"},
        bound_decision_id(fassif): {"chosen": "leave", "by": "u", "reason": "x"}})
    ref = next(r for r in view.inputs if r.name == "phys.solubility.ref")
    assert ref.status == "missing" and ref.value is None                  # FaSSIF's own choice stands, not HCl's
    view = _send_room(room, files=[_SOL_FILE], entered=[_entered("phys.solubility.ref", 250.0, "mg/ml")], decisions={
        "solubility-ref": {"chosen": _sol_index(probe, "> 300 mg/mL"), "by": "u", "reason": "x"}})
    assert not any(d.id.startswith("solubility-bound") for d in view.decisions)


def test_a_bound_reads_the_unit_written_beside_it():
    from modeler_project.dataroom.invitro import lower_bound_mg_ml

    assert lower_bound_mg_ml("> 300", "mg/mL") == 300.0
    assert lower_bound_mg_ml("≥ 300 mg/mL", "") == 300.0
    assert lower_bound_mg_ml("> 300 µg/mL", "mg/mL") is None             # another unit than the column's: no bound
    assert lower_bound_mg_ml("< 0.1", "mg/mL") is None                    # an upper bound is not one
    assert lower_bound_mg_ml("freely soluble", "mg/mL") is None


def test_a_bound_with_no_dose_is_not_suggested_as_the_value():
    from modeler_project.dataroom.assemble import _bound_decision
    from modeler_project.dataroom.model import SolubilityRow

    row = SolubilityRow(medium="0.1 N HCl", as_written="> 300 mg/mL", lower_bound_mg_ml=300.0)
    assert _bound_decision({}, row, dose_mg=None, glass_ml=250.0).suggested == "leave"
    assert _bound_decision({}, row, dose_mg=100_000.0, glass_ml=250.0).suggested == "leave"     # Do 1.33 at the bound
    assert _bound_decision({}, row, dose_mg=500.0, glass_ml=250.0).suggested == "use"

def test_a_salt_dose_reaches_pk_sim_as_the_free_base_and_a_person_can_correct_its_basis():
    """T25 (T3-M6): "500 mg metformin hydrochloride (equivalent to 390 mg metformin)" was sent as 500 mg of the base."""
    line = "One tablet of 500 mg metformin hydrochloride (equivalent to 390 mg metformin)"
    notes = f"# Study EX-01 synopsis\n\n{line}.\nMolecular weight: 165.62 g/mol (hydrochloride), 129.16 g/mol (free base).\n"
    files, docs = [], {}
    for name, data in (("conc.tsv", CONC), ("synopsis.md", notes)):
        view, doc = _file(name, data.encode())
        files.append(view)
        docs[view.sha256] = doc
    part = document_parts(docs[files[0].sha256])[0].name
    extractions = [Extraction(file="D/conc.tsv", tables=[_conc_description(part)]),
                   Extraction(file="D/synopsis.md", facts=[
                       Fact(field="study.dose", subject="EX-01", value="500", unit="mg", quote=line),
                       Fact(field="substance.mw", subject="metformin hydrochloride", value="165.62", unit="g/mol",
                            quote="165.62 g/mol (hydrochloride)"),
                       Fact(field="substance.mw", subject="metformin free base", value="129.16", unit="g/mol",
                            quote="129.16 g/mol (free base)")])]

    def room(decisions=None):
        return assemble(Inputs(files=files, docs=docs, extractions=extractions, decisions=decisions or {}))

    view = room()
    card = view.dose_card
    assert card.basis == "salt" and card.dose_as_base_mg == pytest.approx(389.9, abs=0.5) and card.basis_by == ""
    assert any(c.file == "D/synopsis.md" and c.line == 3 for c in card.sources)
    doses = [r for r in view.inputs if r.name == "InputDose"]
    assert doses and all(r.value == pytest.approx(389.93, abs=0.01) and r.unit == "mg" for r in doses)
    ask = next(d for d in view.decisions if d.id == "dose-basis")
    assert ask.suggested == "salt" and ask.chosen is None                 # a person confirms what PK-Sim is given
    # the person says the dose is the free base's: the card and the send follow, recorded as theirs
    view = room({"dose-basis": {"chosen": "base", "by": "u1", "reason": "the protocol doses 500 mg of the base"}})
    assert view.dose_card.basis == "base" and view.dose_card.basis_by == "u1" and view.dose_card.dose_as_base_mg == 500
    assert next(d for d in view.decisions if d.id == "dose-basis").by == "u1"
    assert all(r.value == 500.0 for r in view.inputs if r.name == "InputDose")


# --- T69: a salt dose with no free-base value never reaches the send ---------------------------------------------------
# T66 (validation project 1): the reading gave "MW 165.62" with no salt or base word and no salt fact; the dose card took
# it for the base's, found no salt MW, and InputDose went out as written, 500 mg of metformin hydrochloride, beside the
# CPF's free-base MW 129.16 (the slot review's): a 28 % overdose.

SALT_DOSE = "Each subject received 500 mg metformin hydrochloride with 240 mL of water after an overnight fast."
# T66's line: the file states both forms, the reading kept the first number with no word of its form
T66_MW = ("Molecular weight: 165.62 g/mol (hydrochloride); 129.16 g/mol (free base).", "Molecular weight: 165.62 g/mol",
          "165.62", "metformin")


def _salt_room(room, mws):
    """The room fixture with project 1's dose, 500 mg of the hydrochloride, and the molecular weights `mws` (each: the
    line written, the fact's quote, value and subject) as the reading gave them."""
    files, docs, question, extractions = room
    old = next(f for f in files if f.name == "synopsis.md")
    notes = NOTES.replace("Each subject received 100 mg with 240 mL of water after an overnight fast.", SALT_DOSE)
    notes += "".join(f"{line}\n" for line in dict.fromkeys(m[0] for m in mws))
    synopsis, doc = _file("synopsis.md", notes.encode())
    files = [synopsis if f.name == "synopsis.md" else f for f in files]
    docs = {**{k: v for k, v in docs.items() if k != old.sha256}, synopsis.sha256: doc}
    facts = [f for f in extractions[3].facts if f.field not in ("study.dose", "study.water")] + [
        Fact(field="study.dose", subject="EX-01", value="500", unit="mg",
             quote="Each subject received 500 mg metformin hydrochloride"),
        Fact(field="study.water", subject="EX-01", value="240", unit="mL", quote="metformin hydrochloride with 240 mL of water"),
    ] + [Fact(field="substance.mw", subject=m[3], value=m[2], unit="g/mol", quote=m[1], note=m[4] if len(m) > 4 else "")
         for m in mws]          # (the line written, the quote, the value, the subject[, the note])
    return files, docs, question, [*extractions[:3], Extraction(file="D/synopsis.md", facts=facts)]


@pytest.mark.req("T-69")
@pytest.mark.parametrize("mws", [
    [T66_MW],                                                                               # T66: no form word
    [("MW of the hydrochloride: 165.62 g/mol.", "MW of the hydrochloride: 165.62 g/mol", "165.62",
      "metformin hydrochloride")],                                                          # the base's MW missing
    [("MW of the free base: 129.16 g/mol.", "MW of the free base: 129.16 g/mol", "129.16", "metformin free base")],
], ids=["t66-no-form-word", "no-base-mw", "no-salt-mw"])
def test_a_salt_dose_with_no_free_base_value_blocks_the_send(room, mws):
    view = _published_room(_salt_room(room, mws))
    card = view.dose_card
    assert card.basis == "salt" and card.dose_as_base_mg is None               # the person chose "the salt's" (suggested)
    doses = [r for r in view.inputs if r.name == "InputDose"]
    assert doses and all(r.value is None and r.status == "missing" and "free base" in r.note for r in doses)
    plan = plan_publication(view, by="user:m")
    assert plan.datasets == ()                                                  # no 500 mg dataset: nothing is sent
    said = [b for b in plan.blocked if "dose" in b.lower()]
    assert said and all("free base" in b and "500 mg" in b for b in said)


def _salt_store(tmp_path, room, mws):
    """`_salt_room` as a project's Data room store (files, read documents, extractions, the question confirmed and every
    decision taken as suggested), so the room is assembled as the API assembles it, with the slot review beside it."""
    from modeler_project.dataroom.store import DataRoomStore

    view = _published_room(_salt_room(room, mws))
    files, docs, extractions = _published_room.last  # type: ignore[attr-defined]
    store = DataRoomStore(_t52_ws(tmp_path))
    store.set_files(list(files))
    for sha, doc in docs.items():
        store.put_doc(sha, doc)
    merged: dict[str, Extraction] = {}
    for e in extractions:
        got = merged.get(e.file)
        merged[e.file] = e if got is None else got.model_copy(update={"tables": [*got.tables, *e.tables],
                                                                      "facts": [*got.facts, *e.facts]})
    sha_of = {f.path: f.sha256 for f in files}
    for path, e in merged.items():
        store.put_extraction(e, sha_of[path], agent={"agent": "test", "model": "recorded"})
    store.set_question(room[2], by="user:m", confirmed=True)
    for d in view.decisions:
        if d.chosen:
            store.decide(d.id, d.chosen, by="user:m", reason="as suggested")
    return store, sha_of["D/synopsis.md"]


@pytest.mark.req("T-69")
def test_the_slot_reviews_base_mw_with_a_salt_basis_sends_the_free_base_dose(room, tmp_path):
    from modeler_project.dataroom import room_view

    store, synopsis = _salt_store(tmp_path, room, [T66_MW])
    before = plan_publication(room_view(store), by="user:m")
    assert before.datasets == ()                       # T66's reading alone: the salt's MW is not known, nothing is sent
    # the slot review's free-base MW, accepted (the CPF's MW): the dose card works with the pair the CPF will hold
    _slot_choice(store.ws, target="phys.mw", sha=synopsis, value=129.16, unit="g/mol", quote="129.16 g/mol (free base)")
    view = room_view(store)
    card = view.dose_card
    assert card.mw_base == 129.16 and card.mw_salt == 165.62 and card.dose_as_base_mg == pytest.approx(389.93, abs=0.01)
    assert "slot review" in card.rule
    assert not [p for p in view.problems if p.code == "DOSE_BASIS_NEEDS_MW"]
    doses = [r for r in view.inputs if r.name == "InputDose"]
    assert doses and all(r.value == pytest.approx(389.93, abs=0.01) and r.status == "calculated" for r in doses)
    # the slot agents' dose (T66: 389.9288 mg of the free base) agrees with the records now: the study guard is quiet
    store.put_slot_candidates("administration", [DOSE_CANDIDATE | {
        "value": 389.9288, "quote": "500 mg metformin hydrochloride", "stated_value": 500, "stated_unit": "mg",
        "stated_form": "salt", "salt": "hydrochloride"}], agent={"model": "recorded", "label": "recorded", "prompt": "t"})
    plan = plan_publication(view, by="user:m", ws=store.ws)
    assert plan.datasets and all(d.study["dose_mg"] == pytest.approx(389.93, abs=0.01) for d in plan.datasets)
    assert not [b for b in plan.blocked if "dose" in b.lower()]


DOSE_CANDIDATE = {"slot_id": "administration.dose", "unit": "mg", "file": "synopsis.md", "reason": "test", "form": "base"}


# --- T85 + N-01 (owner, 2026-12-11; T66 re-run): the dose card takes the salt's MW the room has read ------------------------
# Project 1's line states both forms. With the base's MW accepted in the slot review (129.16) and the basis "the salt's",
# the re-run's card read "salt not known", and the send was blocked on both arms by "the dose is missing", while the room
# held 165.62 g/mol as the compound's. Each reading of the line below is one the room may hold.
P1_MW = "Molecular weight: 165.62 g/mol (hydrochloride); 129.16 g/mol (free base)."
P1_READINGS = {
    # the frozen reading: code reads both, each with its form's words (T76)
    "code-read": [(P1_MW, "165.62 g/mol (hydrochloride)", "165.62", "", "hydrochloride"),
                  (P1_MW, "129.16 g/mol (free base)", "129.16", "", "free base")],
    # an older reading: both numbers, no form word on either
    "no-form-words": [(P1_MW, "Molecular weight: 165.62 g/mol", "165.62", "metformin"),
                      (P1_MW, "129.16 g/mol (free base)", "129.16", "metformin")],
    # an older reading: the salt's number alone, its note naming the free base too (read as the base's by its words)
    "salt-filed-as-base": [(P1_MW, "Molecular weight: 165.62 g/mol", "165.62", "metformin",
                            "hydrochloride; 129.16 g/mol is the free base")],
    "t66-no-form-word": [T66_MW],
}


@pytest.mark.req("T85")
@pytest.mark.parametrize("reading", list(P1_READINGS))
def test_the_dose_card_takes_the_salts_mw_the_room_has_read_and_the_send_is_not_blocked(room, tmp_path, reading):
    from modeler_project.dataroom import room_view

    store, synopsis = _salt_store(tmp_path, room, P1_READINGS[reading])
    _slot_choice(store.ws, target="phys.mw", sha=synopsis, value=129.16, unit="g/mol", quote="129.16 g/mol (free base)")
    view = room_view(store)
    card = view.dose_card
    assert card.basis == "salt" and card.mw_base == 129.16 and card.mw_salt == 165.62          # not "salt not known"
    assert card.dose_as_base_mg == pytest.approx(389.93, abs=0.01) and card.dose_as_salt_mg == 500
    doses = [r for r in view.inputs if r.name == "InputDose"]
    assert doses and all(r.value == pytest.approx(389.93, abs=0.01) and r.status == "calculated" for r in doses)
    plan = plan_publication(view, by="user:m", ws=store.ws)
    assert not [b for b in plan.blocked if "dose is missing" in b or "dose" in b.lower() and "molecular weight" in b]
    assert len({d.id for d in plan.datasets}) == len(doses) >= 2                 # every arm sent, none held back
    assert all(d.study["dose_mg"] == pytest.approx(389.93, abs=0.01) for d in plan.datasets)


@pytest.mark.req("T85")
def test_the_frozen_reading_alone_converts_project_1s_dose(room):
    view = _published_room(_salt_room(room, P1_READINGS["code-read"]))
    card = view.dose_card
    assert (card.mw_base, card.mw_salt) == (129.16, 165.62) and card.dose_as_base_mg == pytest.approx(389.93, abs=0.01)
    assert not [b for b in plan_publication(view, by="user:m").blocked if "dose" in b.lower()]


_WAY_OUT = re.compile(r"(?i)dose basis to|set the (?:dose )?basis|free base's, set|choose the free base")


@pytest.mark.req("T85")
@pytest.mark.parametrize("accepted", [False, True], ids=["files-only", "base-mw-accepted"])
def test_free_base_is_never_offered_as_the_way_out_for_a_salt_dose(room, tmp_path, accepted):
    from modeler_project.dataroom import room_view

    # project 1's dose with the base's MW only: the salt's is truly not known, so the dose is held back
    store, synopsis = _salt_store(tmp_path, room, [("MW of the free base: 129.16 g/mol.", "MW of the free base: 129.16 g/mol",
                                                    "129.16", "metformin free base")])
    if accepted:
        _slot_choice(store.ws, target="phys.mw", sha=synopsis, value=129.16, unit="g/mol", quote="129.16 g/mol")
    view = room_view(store)
    card = view.dose_card
    assert card.basis == "salt" and card.dose_as_base_mg is None and card.mw_salt is None
    doses = [r for r in view.inputs if r.name == "InputDose"]
    plan = plan_publication(view, by="user:m", ws=store.ws)
    said = [r.note for r in doses] + list(plan.blocked) + [p.message for p in view.problems if p.code.startswith("DOSE")]
    assert doses and all(r.status == "missing" for r in doses) and plan.datasets == ()
    assert said and not [s for s in said if _WAY_OUT.search(s)]               # never "set the dose basis to the free base"
    assert all("salt's molecular weight" in r.note for r in doses)            # what is missing, said as it is
    # the basis question itself stays, its free-base option saying what it would send
    ask = next(d for d in view.decisions if d.id == "dose-basis")
    assert ask.suggested == "salt"
    base = next(o for o in ask.options if o.id == "base")
    assert "500 mg" in base.detail and "salt" in base.detail


@pytest.mark.req("T-69")
def test_the_slot_agents_dose_that_the_study_record_does_not_hold_blocks_the_send(room, tmp_path):
    # T43's guard, now for the dose too: the slot agents' dose is compared with each arm's record before anyone accepts it
    from modeler_project.dataroom.slot_review import STUDY, choose, reviews
    from modeler_project.dataroom.store import DataRoomStore

    view = _published_room(room)                                             # the arms are sent with 100 mg
    store = DataRoomStore(_t52_ws(tmp_path))
    agent = {"model": "recorded", "label": "recorded", "prompt": "test", "by": "u1"}
    store.put_slot_candidates("administration", [DOSE_CANDIDATE | {"value": 100, "quote": "received 100 mg"}], agent=agent)
    assert not [b for b in plan_publication(view, by="user:m", ws=store.ws).blocked if "slot review" in b]
    store.put_slot_candidates("administration", [DOSE_CANDIDATE | {"value": 80, "quote": "received 80 mg"}], agent=agent)
    records = [d.study for d in plan_publication(view, by="user:m", ws=store.ws, study_guard=False).datasets]
    row = reviews(store, records)["administration.dose"]
    assert row.lands == "decision" and row.chosen is None and row.study_differs
    blocked = [b for b in plan_publication(view, by="user:m", ws=store.ws).blocked if "slot review" in b]
    assert len(blocked) == 1 and "Dose (free base): 80 mg" in blocked[0] and "EX-01-A: 100" in blocked[0]
    # the person keeps the study record's dose, saying why: the send no longer waits on it
    choose(store, "administration.dose", STUDY, by="u1", reason="the CSR doses 100 mg", records=records)
    assert not [b for b in plan_publication(view, by="user:m", ws=store.ws).blocked if "slot review" in b]


@pytest.mark.req("T-69")
def test_the_slot_agents_dose_from_a_withheld_file_neither_blocks_nor_says_it_differs(tmp_path):
    from modeler_intake.room import read_file
    from modeler_project.dataroom.slot_review import reviews_with_files, study_differences
    from modeler_project.dataroom.store import DataRoomStore
    from modeler_project.dataroom.withheld import withhold_review

    store = DataRoomStore(_t52_ws(tmp_path))
    doc = read_file("csr.txt", b"Each subject received 80 mg.\n").document
    store.set_files([FileView(path="D/csr.txt", name="csr.txt", sha256=doc.file_sha256, kind="text")])
    store.put_doc(doc.file_sha256, doc)
    store.put_slot_candidates("administration", [DOSE_CANDIDATE | {"value": 80, "quote": "received 80 mg", "file": "D/csr.txt"}],
                              agent={"name": "administration", "version": "1"})
    records = [{"study_id": "S1-A", "route": "oral", "dose_mg": 100.0}]
    assert study_differences(store, records)                             # the agents' dose blocks while its file is seen
    w = RoomWithheld({"ZZ-99": "why"}, {doc.file_sha256: ("ZZ-99",)})
    assert study_differences(store, records, withheld=w) == []
    review, sha = reviews_with_files(store, records)["administration.dose"]
    shown = withhold_review(review, sha, w)
    assert not shown.study_differs and shown.study == () and "80" not in shown.model_dump_json()


@pytest.mark.req("T-41")
def test_a_route_accepted_in_the_slot_review_that_the_study_record_does_not_hold_blocks_the_send(room, tmp_path):
    # T43: the arms are sent as oral; a person accepted an IV bolus in the slot review: both are shown, the send waits
    from modeler_project.dataroom.publish import plan_publication
    from modeler_project.dataroom.slot_review import STUDY, choose
    from modeler_project.dataroom.store import DataRoomStore
    from modeler_project.store import FileProjectStore
    from modeler_project.workspace import Workspace

    view = _published_room(room)
    store = DataRoomStore(Workspace(FileProjectStore(tmp_path), "t1", "p1"))
    store.put_slot_candidates("administration", [{"slot_id": "administration.route", "value": "iv_bolus", "unit": "",
                                                  "quote": "an IV bolus", "file": "synopsis.md", "reason": "test"}],
                              agent={"model": "recorded", "label": "recorded", "prompt": "test", "by": "u1"})
    choose(store, "administration.route", "file", by="u1")
    blocked = [b for b in plan_publication(view, by="user:m", ws=store.ws).blocked if "slot review" in b]
    assert len(blocked) == 1 and "iv_bolus" in blocked[0] and "EX-01-A: oral" in blocked[0]
    records = [d.study for d in plan_publication(view, by="user:m", ws=store.ws, study_guard=False).datasets]
    choose(store, "administration.route", STUDY, by="u1", reason="the CSR's arms are oral", records=records)
    assert not [b for b in plan_publication(view, by="user:m", ws=store.ws).blocked if "slot review" in b]


@pytest.mark.req("T-48")
def test_a_study_blocked_for_multiple_dose_is_a_map_limitation_with_the_sends_reason(room):
    """T48 (owner 2026-12-09, iii): the MAP names a study the send blocks for multiple dose, with the send's own reason;
    a single-dose room names none; a blinded study (D-15) is named without its id or reason."""
    from modeler_project.dataroom.publish import plan_publication
    from modeler_project.plan import room_limitations
    from modeler_project.room_basis import basis_from_view

    single = basis_from_view(_send_room(room))
    assert single.multiple_dose == () and not [x for x in room_limitations(single) if "multiple-dose" in x]

    md_view = _send_room(room, files=[("regimen.txt", "Dosing: 100 mg once daily for 7 days.\n", (), [Fact(
        field="study.regimen", subject="EX-01", value="100 mg once daily for 7 days", quote="100 mg once daily for 7 days")])])
    (block,) = [b for b in plan_publication(md_view, by="u").blocked if b.startswith("EX-01: multiple-dose")]
    lines = [x for x in room_limitations(basis_from_view(md_view)) if "multiple-dose" in x]
    assert lines == [f"Data room: study EX-01 is not in the model: {block.removeprefix('EX-01: ')}"]

    hidden = [x for x in room_limitations(basis_from_view(md_view, blinded=["ex 01"])) if "multiple-dose" in x]
    assert len(hidden) == 1 and "EX-01" not in hidden[0] and "once daily" not in hidden[0] and "D-15" in hidden[0]



# --- T52: D-15 at write time ------------------------------------------------------------------------------------------
# The send (`dataroom.publish`, by the one rule `BlindedSources`) writes no arm profile of a blinded study as an accepted
# dataset; a blinded study's open decision still blocks the send, but the message names nothing of it; a study id is
# matched by the blinding key's normal form (case, separators, spaces), so '230/25' and '230 25' are the study '230-25'.


def _listed(spelling: str) -> BlindedSources:
    """The project's blinding list holding the room's study EX-01 under another spelling (as `blinded_sources` builds it)."""
    return BlindedSources(names=frozenset({"study:EX01"}), listed={spelling: "kept for external validation"})


def _t52_ws(tmp_path):
    from modeler_project.store import FileProjectStore
    from modeler_project.workspace import Workspace

    return Workspace(FileProjectStore(tmp_path), "t1", "p1")


@pytest.mark.req("T-52")
def test_a_blinded_arms_profiles_are_not_written_at_the_send(room, tmp_path):
    view = _published_room(room)
    hidden = _listed("EX/01")
    plan = plan_publication(view, by="u", hidden=hidden)
    assert plan.blocked == () and plan.datasets == ()
    assert plan.evidence                                                  # the compound and release values still go
    assert not any("EX" in n and "01" in n for n in plan.notes)
    assert any("withheld until the MAP is signed (D-15)" in n for n in plan.notes)
    ws = _t52_ws(tmp_path)
    written = publish(ws, view, by="u", reason="sent", hidden=hidden)
    assert written["datasets"] == 0 and written["evidence"] > 0
    assert dataset_register.datasets(ws) == []
    assert all(e.state == "ACCEPTED" for e in evidence_register.items(ws))


@pytest.mark.req("T-52")
def test_a_study_read_from_a_withheld_file_is_not_written(room):
    view = _published_room(room)
    conc = next(f for f in view.files if f.name == "conc.tsv")
    hidden = BlindedSources(files=frozenset({conc.sha256}), by={conc.sha256: frozenset({"another study"})})
    assert plan_publication(view, by="u", hidden=hidden).datasets == ()


@pytest.mark.req("T-52")
@pytest.mark.parametrize("spelling", ["EX-01", "ex 01", "EX/01", "EX_01", "EX01"])
def test_the_blinding_key_catches_every_spelling_of_the_study(room, spelling):
    assert plan_publication(_published_room(room), by="u", hidden=_listed(spelling)).datasets == ()


@pytest.mark.req("T-52")
def test_230_slash_25_and_230_space_25_are_caught_for_230_dash_25():
    w = RoomWithheld({"230-25": "why"}, {})
    for text in ("230/25", "230 25", "study 230 / 25 arm A", "analysis-set:230_25", "23025", "230-25-REF"):
        assert w.names(text), text
    assert w.study("230/25") and w.study("230 25") and w.study("230-25")
    for text in ("230-251", "1230-25", "230-2", "230 - - - - 25", "doses of 230, 25 and 50 mg", ""):
        assert not w.names(text), text
    assert not w.study("230-251")
    # a separator only where the id has one, and never a comma (review, T52): "EX-01" is not "E X 0 1"
    assert not RoomWithheld({"EX-01": "why"}, {}).names("E X 0 1")
    # a room study whose id names a blinded one is held, as the room leaves it out
    assert RoomWithheld({"EX-01": "why"}, {}).held("EX-01 fed") and not RoomWithheld({"EX-01": "why"}, {}).held("EX-02")


@pytest.mark.req("T-52")
def test_a_file_sorted_to_another_spelling_of_a_blinded_study_is_withheld():
    view = DataRoomView(rules="t", files=(
        FileView(path="d/a.pdf", name="a.pdf", sha256="a" * 64, kind="pdf", triage=FileTriage(path="d/x.pdf", purpose="used", reason="r", study="230/25")),
        FileView(path="d/b.pdf", name="b.pdf", sha256="b" * 64, kind="pdf", triage=FileTriage(path="d/x.pdf", purpose="used", reason="r", study="230-26"))))
    w = withheld_of(view, BlindedSources(names=frozenset({"study:23025"}), listed={"230 25": "external"}))
    assert w.file("a" * 64) and not w.file("b" * 64)


@pytest.mark.req("T-52")
def test_a_blinded_studys_open_decision_blocks_the_send_without_naming_it(room):
    view = _published_room(room)
    opened = [d.id for d in view.decisions if d.id.endswith(":EX-01") and not d.on_inputs]
    assert opened
    view = view.model_copy(update={"decisions": tuple(d.model_copy(update={"chosen": None}) if d.id in opened else d
                                                      for d in view.decisions)})
    titles = [d.title for d in view.decisions if d.id in opened]
    plan = plan_publication(view, by="u", hidden=_listed("EX 01"))
    (line,) = [b for b in plan.blocked if b.startswith("decisions waiting")]
    assert f"{len(opened)} open decision" in line and "withheld until the MAP is signed (D-15)" in line
    assert "EX" not in line and not any(t in line for t in titles)
    # unblinded, the same decisions block by their titles, as before
    (line,) = [b for b in plan_publication(view, by="u").blocked if b.startswith("decisions waiting")]
    assert all(t in line for t in titles)


@pytest.mark.req("T-52")
def test_unblinded_behaviour_is_unchanged(room, tmp_path):
    view = _published_room(room)
    before = plan_publication(view, by="u")
    for hidden in (None, BlindedSources(), BlindedSources(names=frozenset({"study:ZZ99"}), listed={"ZZ-99": "external"})):
        plan = plan_publication(view, by="u", hidden=hidden)
        assert (plan.blocked, plan.notes) == (before.blocked, before.notes)
        assert [d.id for d in plan.datasets] == [d.id for d in before.datasets] and len(plan.datasets) == 2
    written = publish(_t52_ws(tmp_path), view, by="u", reason="sent", hidden=BlindedSources())
    assert written["datasets"] == 2


# --- T50: the individual's sex and the study's sex share (owner decision (ii), 2026-12-09; UNVERIFIED) --------------
# The individual is one sex, the study's majority, stated with its reason (a person chooses at 50 %); the study's share
# of women (a Population's ProportionOfFemales, %) is carried on the record for its population runs. Neither is derived
# from the other; no stated share keeps today's all-one-sex population, and the MAP lists it.


def _with_demographics(room, sexes: dict[str, str], chosen: dict[str, str] | None = None):
    """The room with a demographics table for EX-01 (the modeling set is subjects 1, 2, 5 and 6), every decision taken as
    suggested, as `_published_room` does."""
    _published_room(room)
    files, docs, extractions = (list(x) if not isinstance(x, dict) else dict(x) for x in _published_room.last)
    text = "Subject\tSex\tAge\tWeight\n" + "".join(f"{s}\t{x}\t{30 + int(s)}\t{70 + int(s)}\n" for s, x in sexes.items())
    view, doc = _file("dm.tsv", text.encode())
    files.append(view)
    docs[view.sha256] = doc
    extractions.append(Extraction(file="D/dm.tsv", tables=[TableDescription(
        file="D/dm.tsv", kind="demographics", about="EX-01", part=document_parts(doc)[0].name, header_lines=[1],
        first_line=2, last_line=len(sexes) + 1,
        columns=[C(index=1, role="subject"), C(index=2, role="sex"), C(index=3, role="age"), C(index=4, role="weight", unit="kg")])]))
    question = room[2]
    first = assemble(Inputs(files=files, docs=docs, question=question, question_confirmed=True, extractions=extractions))
    decisions = {d.id: {"chosen": d.suggested, "reason": "as suggested", "by": "user:m"}
                 for d in first.decisions if d.suggested and not d.on_inputs}
    decisions |= {k: {"chosen": v, "reason": "the study's lead arm", "by": "user:m"} for k, v in (chosen or {}).items()}
    return assemble(Inputs(files=files, docs=docs, question=question, question_confirmed=True, extractions=extractions,
                           decisions=decisions))


def _rows(view):
    return {r.name: r for r in view.inputs if r.block == "individual"}


@pytest.mark.req("T-50")
def test_the_individual_is_the_majority_sex_with_its_reason():
    assert _sex_why(5, 1, "") == "male, the majority: 5 men and 1 woman in the modeling set"
    assert _sex_why(1, 3, "") == "female, the majority: 1 man and 3 women in the modeling set"
    assert _sex_why(3, 3, "") == "3 men and 3 women in the modeling set: no majority, so a person chooses"


@pytest.mark.req("T-50")
def test_a_mixed_study_sends_the_majority_sex_with_its_reason_and_its_share_of_women(room):
    from modeler_project.dataroom.publish import _individual

    view = _with_demographics(room, {"1": "M", "2": "M", "3": "F", "4": "F", "5": "M", "6": "F"})   # modeling: 3 M, 1 F
    d = next(x for x in view.decisions if x.id == "sex:EX-01")
    assert d.suggested == "MALE" and d.why == "male, the majority: 3 men and 1 woman in the modeling set"
    rows = _rows(view)
    assert rows["Gender"].value == "MALE" and rows["Gender"].note == d.why
    share = rows["ProportionOfFemales"]
    assert (share.value, share.unit, share.status) == (25.0, "%", "calculated")
    study = next(s for s in view.studies if s.study_id == "EX-01")
    demographics, _note, blocked = _individual(study, {r.name: r for r in view.inputs
                                                       if r.block == "individual" and r.owner == "EX-01"})
    assert blocked == ""
    assert demographics["sex"] == "MALE" and demographics["proportion_of_females"] == 25.0
    assert demographics["sex_reason"] == "male, the majority: 3 men and 1 woman in the modeling set"


@pytest.mark.req("T-50")
def test_a_study_at_fifty_percent_asks_a_person_for_the_sex_in_the_room(room):
    from modeler_project.dataroom.publish import _individual, plan_publication

    sexes = {"1": "M", "2": "F", "5": "M", "6": "F"}
    view = _with_demographics(room, sexes)
    d = next(x for x in view.decisions if x.id == "sex:EX-01")
    assert d.suggested == "" and not d.on_inputs and "no majority, so a person chooses" in d.why
    rows = _rows(view)
    assert rows["Gender"].value is None and rows["Gender"].status == "missing"
    assert rows["ProportionOfFemales"].value == 50.0
    assert "decisions waiting: Sex of EX-01's individual" in " ".join(plan_publication(view, by="user:m").blocked)
    study = next(s for s in view.studies if s.study_id == "EX-01")
    _demo, _note, blocked = _individual(study, {r.name: r for r in view.inputs
                                                if r.block == "individual" and r.owner == "EX-01"})
    assert blocked == "EX-01: the individual's sex is not known"

    view = _with_demographics(room, sexes, chosen={"sex:EX-01": "FEMALE"})                 # a person chooses
    study = next(s for s in view.studies if s.study_id == "EX-01")
    demographics, _note, blocked = _individual(study, {r.name: r for r in view.inputs
                                                       if r.block == "individual" and r.owner == "EX-01"})
    assert blocked == "" and demographics["sex"] == "FEMALE" and demographics["proportion_of_females"] == 50.0
    assert demographics["sex_reason"].startswith("chosen by user:m: the study's lead arm (2 men and 2 women")


@pytest.mark.req("T-50")
def test_a_study_whose_files_name_one_sex_has_that_share_and_no_limitation(room):
    from modeler_intake.room_specs import Fact

    view = _published_room(room, extra_facts=[("sex.txt", "Healthy male volunteers were enrolled.\n", Fact(
        field="study.sex", subject="EX-01", value="male", quote="Healthy male volunteers"))])
    rows = _rows(view)
    assert rows["Gender"].value == "MALE" and rows["ProportionOfFemales"].value == 0.0
    assert rows["Gender"].note == rows["ProportionOfFemales"].note == "the files say 'male'"


@pytest.mark.req("T-50")
def test_a_study_with_no_stated_share_is_a_map_limitation_and_one_with_a_share_is_not():
    from modeler_project.plan import sex_share_limitations

    rows = [{"study_id": "a", "demographics": {"population": "European_ICRP_2002", "sex": "FEMALE", "age_years": 30}},
            {"study_id": "b", "demographics": {"sex": "MALE", "age_years": 30, "proportion_of_females": 16.7}},
            {"study_id": "c", "demographics": None, "demographics_choice": "healthy_adult_default"},
            {"study_id": "d", "demographics": None},                                  # not given yet: Inputs asks (D-29)
            {"study_id": "e", "demographics": None, "published_individual": {"name": "x"}}]
    assert sex_share_limitations(rows) == (
        "a: sex split not on the study record: its population runs (VPC, virtual BE) are all female",
        "c: sex split not on the study record: its population runs (VPC, virtual BE) are all male")


# --- T61: D-15 write side, the remainders; values from a withheld file are not sent (owner, 2026-12-09) ---------------
# A value read only from a withheld file is not sent (a second, visible source sends it from there); the signed basis
# records no blinded study's NCA, BLQ, BE or decision reasons; the slot review's study records leave a blinded arm out; a
# dataset sent before its study was blinded is superseded at the next send; short ids keep their token boundaries.


def _withheld_file(view, name: str) -> BlindedSources:
    """The rule withholding one room file (it holds another, blinded study's values)."""
    sha = next(f.sha256 for f in view.files if f.name == name)
    return BlindedSources(files=frozenset({sha}), by={sha: frozenset({"ZZ-99"})})


@pytest.mark.req("F-402")
def test_a_compound_value_read_only_from_a_withheld_file_is_not_sent(room):
    view = _published_room(room)
    assert {"phys.solubility.ref", "phys.solubility.ref_ph"} <= {e.target for e in plan_publication(view, by="u").evidence}
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "sol.tsv"))
    assert not {e.target for e in plan.evidence} & {"phys.solubility.ref", "phys.solubility.ref_ph"}
    said = [n for n in plan.notes if "available only in a withheld file" in n]
    assert said and all("0.2" not in n and "6.5" not in n for n in said)        # no value, no quote
    assert not any("0.2" in b for b in plan.blocked)
    assert any(e.target.startswith("form.") for e in plan.evidence)            # the visible files' values still go


@pytest.mark.req("F-402")
def test_a_value_with_a_second_visible_source_is_sent_from_that_source(room):
    from modeler_project.dataroom.model import Chip

    view = _published_room(room)
    synopsis = next(f for f in view.files if f.name == "synopsis.md")
    seen = Chip(file=synopsis.path, sha256=synopsis.sha256, part="p1", line=1, text="solubility 0.2 mg/mL at pH 6.5")

    def also(names):
        return view.model_copy(update={"inputs": tuple(r.model_copy(update={"sources": (*r.sources, seen)})
                                                       if r.name in names else r for r in view.inputs)})

    hidden = _withheld_file(view, "sol.tsv")
    plan = plan_publication(also({"phys.solubility.ref", "phys.solubility.ref_ph"}), by="u", hidden=hidden)
    (ref,) = [e for e in plan.evidence if e.target == "phys.solubility.ref"]
    assert ref.source.doc_sha256 == synopsis.sha256 and ref.quote == seen.text
    assert {e.target for e in plan.evidence} >= {"phys.solubility.ref", "phys.solubility.ref_ph"}
    # the solubility and its pH go together: the pH only a withheld file gives keeps the solubility back too, said so
    plan = plan_publication(also({"phys.solubility.ref"}), by="u", hidden=hidden)
    assert not {e.target for e in plan.evidence} & {"phys.solubility.ref", "phys.solubility.ref_ph"}
    assert not any("has no pH" in b for b in plan.blocked)
    assert any("available only in a withheld file" in n for n in plan.notes)


@pytest.mark.req("F-402")
def test_a_release_read_only_from_a_withheld_file_is_not_sent(room):
    view = _published_room(room)
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "diss.tsv"))
    assert not any(e.target.startswith("form.Exampleamide_100_mg") for e in plan.evidence)
    assert any(e.target.startswith("form.Refamide_100_mg") for e in plan.evidence)
    assert any("Exampleamide 100 mg" in b and "available only in a withheld file" in b for b in plan.blocked)


@pytest.mark.req("F-402")
def test_the_slot_says_available_only_in_a_withheld_file_without_the_value():
    from modeler_project.dataroom.slot_review import SlotOption, SlotReview
    from modeler_project.dataroom.withheld import withhold_review

    review = SlotReview(slot_id="compound.molecular_weight", reason="the CSR states 412.5 g/mol", suggested="file",
                        options=(SlotOption(id="file", value=412.5, unit="g/mol", kind="client", source="csr.pdf p 3",
                                            quote="MW 412.5 g/mol"),))
    shown = withhold_review(review, "a" * 64, RoomWithheld({"ZZ-99": "why"}, {"a" * 64: ("ZZ-99",)}))
    assert "available only in a withheld file" in shown.reason
    assert shown.options == () and shown.suggested is None and "412.5" not in shown.model_dump_json()
    assert any("Reveal for this check" in f for f in shown.flags)
    # a visible value offered beside it: the slot does not say "only"
    public = SlotOption(id="public-0", value=410.0, unit="g/mol", kind="public", source="PubChem")
    shown = withhold_review(review.model_copy(update={"options": (*review.options, public)}), "a" * 64,
                            RoomWithheld({"ZZ-99": "why"}, {"a" * 64: ("ZZ-99",)}))
    assert "available only" not in shown.reason and [o.id for o in shown.options] == ["public-0"]


@pytest.mark.req("F-402")
def test_the_signed_basis_records_no_blinded_studys_nca_blq_or_decision_reasons(room):
    import json

    from modeler_project.dataroom.model import NcaReproduction, NcaSettings
    from modeler_project.dataroom.publish import publication_basis

    view = _published_room(room)
    rep = NcaReproduction(settings=NcaSettings(integration="lin", time_basis="nominal", blq="0", lambda_z="r2"),
                          compared=10, differ=2, summary="EX-01: 2 of 10 not reproduced (Cmax 35.6 ng/mL)")
    view = view.model_copy(update={"studies": tuple(s.model_copy(update={"nca_reproduction": rep}) for s in view.studies)})
    open_basis = publication_basis(view, plan_publication(view, by="u"), hidden=None, readings={})
    assert open_basis["blq"] and open_basis["nca_reproduction"] and open_basis["blinded_studies"] == 0
    hidden = _listed("EX-01")
    basis = publication_basis(view, plan_publication(view, by="u", hidden=hidden), hidden=hidden, readings={})
    assert basis["blq"] == [] and basis["nca_differ"] == [] and basis["nca_reproduction"] == []
    assert not any("EX-01" in d["id"] or "EX-01" in d["title"] for d in basis["decisions"])
    assert basis["blinded_studies"] == 1
    room_basis = basis["room_basis"]
    assert room_basis["blq"] == [] and room_basis["nca_differ"] == [] and room_basis["be"] == []
    for d in room_basis["decisions"]:
        if "EX-01" in d["id"]:
            assert d["reason"] == "" and d["why"] == ""
    text = json.dumps({k: v for k, v in basis.items() if k != "room_basis"})
    assert "EX-01" not in text and "35.6" not in text
    # a study held because its concentrations are in a withheld file (not on the list) is left out the same way
    hidden = _withheld_file(view, "conc.tsv")
    basis = publication_basis(view, plan_publication(view, by="u", hidden=hidden), hidden=hidden, readings={})
    assert basis["blinded_studies"] == 1 and not any("EX-01" in d["id"] for d in basis["decisions"])
    # no quote from a withheld file, anywhere in the signed basis
    for name in ("synopsis.md", "conc.tsv", "diss.tsv"):
        hidden = _withheld_file(view, name)
        sha = next(f.sha256 for f in view.files if f.name == name)
        assert sha not in json.dumps(publication_basis(view, plan_publication(view, by="u", hidden=hidden),
                                                       hidden=hidden, readings={})["room_basis"]), name
    # a product whose release only a withheld file gives is not recorded as sent
    hidden = _withheld_file(view, "diss.tsv")
    products = publication_basis(view, plan_publication(view, by="u", hidden=hidden), hidden=hidden, readings={})["room_basis"]["products"]
    assert {p["name"]: p["sent"] for p in products} == {"Refamide 100 mg": True, "Exampleamide 100 mg": False}


@pytest.mark.req("F-402")
def test_a_dataset_sent_before_its_study_was_blinded_is_superseded_at_the_next_send(room, tmp_path):
    from modeler_project.evidence import EvidenceState

    view = _published_room(room)
    ws = _t52_ws(tmp_path)
    assert publish(ws, view, by="u", reason="first", hidden=BlindedSources())["datasets"] == 2
    hidden = _listed("EX-01")
    assert any("blinded after it was sent" in n for n in plan_publication(view, by="u", ws=ws, hidden=hidden).notes)
    written = publish(ws, view, by="u", reason="second", hidden=hidden, publication="pub-2")
    assert len(written["superseded_datasets"]) == 2
    for d in dataset_register.datasets(ws):
        assert d.state is EvidenceState.REJECTED and "blinded after it was sent" in d.decision_reason
        assert "pub-2" in d.decision_reason
    # once the MAP is signed (nothing withheld), the next send accepts them again
    publish(ws, view, by="u", reason="third", hidden=BlindedSources(), publication="pub-3")
    assert all(d.state is EvidenceState.ACCEPTED for d in dataset_register.datasets(ws))


@pytest.mark.req("F-402")
def test_a_value_sent_before_its_file_was_withheld_is_superseded_at_the_next_send(room, tmp_path):
    from modeler_project.evidence import EvidenceState

    view = _published_room(room)
    ws = _t52_ws(tmp_path)
    publish(ws, view, by="u", reason="first", hidden=BlindedSources())
    hidden = _withheld_file(view, "sol.tsv")
    written = publish(ws, view, by="u", reason="second", hidden=hidden, publication="pub-2")
    sol = next(f.sha256 for f in view.files if f.name == "sol.tsv")
    old = [i for i in evidence_register.items(ws) if i.source.doc_sha256 == sol]
    assert old and {i.id for i in old} <= set(written["superseded_evidence"])
    assert all(i.state is EvidenceState.REJECTED and "withheld after it was sent" in i.decision_reason for i in old)
    assert all(i.state is EvidenceState.ACCEPTED for i in evidence_register.items(ws) if i.source.doc_sha256 != sol)


@pytest.mark.req("F-402")
def test_short_blinding_ids_keep_their_token_boundaries():
    w = RoomWithheld({"A-1": "why"}, {})
    for text in ("A 1", "a-1", "A/1", "A-1", "a1", "arm A/1 fed"):
        assert w.names(text) and w.held(text), text
    for text in ("a1b", "EX-A-12", "A-11", "A-1B"):
        assert not w.names(text) and not w.held(text), text
    # the words of a sentence are not the id: "a 1" there is the article and a number (T52 parked)
    for text in ("give a 1 h infusion", "a 1:1 mix", "in a 1-day window"):
        assert not w.names(text), text
    assert w.names("give a 1 h infusion; arm A 1 fed")         # the id written in the same line still counts
    assert w.held("a 1")                                       # a study id field is compared by its key
    assert not RoomWithheld({"B": "why"}, {}).names("a b c")   # a one-letter id is never a lower-case word


@pytest.mark.req("F-402")
def test_the_slot_reviews_study_records_leave_a_blinded_arm_out(room, tmp_path, monkeypatch):
    from modeler_project import dataroom
    from modeler_project.dataroom.slot_review import study_records
    from modeler_project.dataroom.store import DataRoomStore

    view = _published_room(room)
    monkeypatch.setattr(dataroom, "room_view", lambda _store: view)
    store = DataRoomStore(_t52_ws(tmp_path))
    assert len(study_records(store, hidden=None)) == 2
    assert study_records(store, hidden=_listed("EX 01")) == []


# --- T62: D-15, two more write-side gaps (T61 parked): values read from a withheld file are not sent (owner, 2026-12-09) -
# (1) a value a person chose in the slot review from a file withheld since no longer keeps the room's visible value out
# and is no longer accepted at the next send (audited); (2) a visible study's own row (fed or fasted, water, meals, dose)
# read only from a withheld file is not sent: the row is left out and said without its value; a visible source is used.


def _slot_choice(ws, *, target: str, sha: str, value: float, unit: str, quote: str, title: str = "synopsis.md") -> str:
    """A value a person chose in the slot review (T17: an accepted `ev-sr` item) read from the room file `sha`; a value
    with no unit is accepted as PK-Sim's, as `slot_review.choose` does."""
    from modeler_project.evidence import EvidenceItem, EvidenceState, SourceRef, SourceType

    item = EvidenceItem(id=f"ev-sr-{target}", target=target, value=value, unit=unit or None,
                        source_type=SourceType.CLIENT_REPORT, source=SourceRef(doc_sha256=sha, title=title), quote=quote,
                        provider="CLIENT", proposed_by="u", note="chosen in the Data room review by u")
    evidence_register.propose(ws, item, actor="u")
    evidence_register.decide(ws, item.id, state=EvidenceState.ACCEPTED, reason="chosen in the Data room review", by="u",
                             value_pksim=None if unit else value)
    return item.id


@pytest.mark.req("F-402")
def test_a_slot_choice_from_a_file_withheld_since_is_not_sent_and_no_longer_accepted(room, tmp_path):
    from modeler_project.evidence import EvidenceState

    view = _published_room(room)
    ws = _t52_ws(tmp_path)
    synopsis = next(f.sha256 for f in view.files if f.name == "synopsis.md")
    chosen = _slot_choice(ws, target="phys.solubility.ref", sha=synopsis, value=0.31, unit="mg/mL",
                          quote="solubility 0.31 mg/mL")
    # while nothing is withheld, the person's choice stands: the room's own value is not sent beside it
    open_plan = plan_publication(view, by="u", ws=ws)
    assert "phys.solubility.ref" not in {e.target for e in open_plan.evidence}
    hidden = _withheld_file(view, "synopsis.md")
    plan = plan_publication(view, by="u", ws=ws, hidden=hidden)
    # the choice from the withheld file no longer keeps the room's visible value (sol.tsv) out
    (ref,) = [e for e in plan.evidence if e.target == "phys.solubility.ref"]
    assert ref.source.doc_sha256 != synopsis and ref.value != 0.31
    said = [n for n in plan.notes if "chosen in the slot review" in n and "withheld" in n]
    assert said and all("0.31" not in n for n in said)
    assert not any("stands" in n and "phys.solubility.ref" in n for n in plan.notes)
    written = publish(ws, view, by="u", reason="send", hidden=hidden, publication="pub-62")
    assert chosen in written["superseded_evidence"]
    item = next(i for i in evidence_register.items(ws) if i.id == chosen)
    assert item.state is EvidenceState.REJECTED
    assert "pub-62" in item.decision_reason and "withheld after it was chosen" in item.decision_reason


@pytest.mark.req("F-402")
def test_a_study_slot_choice_from_a_withheld_file_neither_blocks_nor_says_its_value(tmp_path):
    from modeler_intake.room import read_file
    from modeler_project.dataroom.slot_review import choose, reviews_with_files, study_differences
    from modeler_project.dataroom.store import DataRoomStore
    from modeler_project.dataroom.withheld import withhold_review

    store = DataRoomStore(_t52_ws(tmp_path))
    doc = read_file("csr.txt", b"Each subject received the dose by IV infusion over 30 min.\n").document
    store.set_files([FileView(path="D/csr.txt", name="csr.txt", sha256=doc.file_sha256, kind="text")])
    store.put_doc(doc.file_sha256, doc)
    store.put_slot_candidates("administration", [
        {"slot_id": "administration.route", "value": "iv_infusion", "unit": "", "quote": "IV infusion over 30 min",
         "file": "D/csr.txt", "reason": "CSR"}], agent={"name": "administration", "version": "1"})
    choose(store, "administration.route", "file", by="u1")
    records = [{"study_id": "S1-A", "route": "oral"}]
    assert study_differences(store, records)                                   # the choice blocks while it is visible
    w = RoomWithheld({"ZZ-99": "why"}, {doc.file_sha256: ("ZZ-99",)})
    assert study_differences(store, records, withheld=w) == []
    review, sha = reviews_with_files(store, records)["administration.route"]
    shown = withhold_review(review, sha, w)
    assert shown.chosen is None and not shown.study_differs and shown.study == ()
    assert "iv_infusion" not in shown.model_dump_json()


@pytest.mark.req("F-402")
def test_the_rooms_value_a_slot_choice_replaced_is_sent_again_when_the_choice_is_withheld(room, tmp_path):
    from modeler_project.evidence import EvidenceState

    view = _published_room(room)
    ws = _t52_ws(tmp_path)
    publish(ws, view, by="u", reason="first", hidden=BlindedSources(), publication="pub-1")
    (room_value,) = [i for i in evidence_register.items(ws) if i.target == "phys.solubility.ref"]
    synopsis = next(f.sha256 for f in view.files if f.name == "synopsis.md")
    _slot_choice(ws, target="phys.solubility.ref", sha=synopsis, value=0.31, unit="mg/mL", quote="solubility 0.31 mg/mL")
    # as the slot review does (`slot_review.choose`): every other standing value of the CPF id is not chosen
    evidence_register.decide(ws, room_value.id, state=EvidenceState.REJECTED, by="u", reason="not chosen: u took 0.31 mg/mL")
    publish(ws, view, by="u", reason="second", hidden=_withheld_file(view, "synopsis.md"), publication="pub-2")
    standing = [i for i in evidence_register.items(ws) if i.target == "phys.solubility.ref" and i.state is EvidenceState.ACCEPTED]
    assert [i.id for i in standing] == [room_value.id]                       # the CPF id keeps a value: the visible one


def _protocol_room(room, **rows):
    """The published room with a protocol file no study value cites, and the study's rows (by name) read only from it, or
    from it and the synopsis (`both`), each with the given value and status."""
    from modeler_project.dataroom.model import Chip

    view = _published_room(room)
    protocol, _doc = _file("protocol.txt", b"Dosed fasted with 4.2 mL/kg of water.\n")
    synopsis = next(f for f in view.files if f.name == "synopsis.md")
    hidden_chip = Chip(file=protocol.path, sha256=protocol.sha256, part="body", line=1, text="Dosed fasted with 4.2 mL/kg")
    seen_chip = Chip(file=synopsis.path, sha256=synopsis.sha256, part="body", line=1, text="after an overnight fast")

    def changed(r):
        if r.name not in rows or not r.owner.startswith("EX-01"):
            return r
        value, status, both = rows[r.name]
        return r.model_copy(update={"value": value, "status": status, "note": "",
                                    "sources": (hidden_chip, seen_chip) if both else (hidden_chip,)})

    return view.model_copy(update={"files": (*view.files, protocol), "inputs": tuple(changed(r) for r in view.inputs)})


@pytest.mark.req("F-402")
def test_a_visible_studys_water_read_only_from_a_withheld_file_is_not_sent(room):
    view = _protocol_room(room, **{"Volume of water/body weight": (4.2, "calculated", False)})
    sent = plan_publication(view, by="u")
    assert sent.datasets and all(d.study["water_ml_per_kg"] == 4.2 for d in sent.datasets)
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert plan.blocked == () and len(plan.datasets) == 2                     # the study is visible: its arms still go
    assert all(d.study["water_ml_per_kg"] is None and "4.2" not in d.note for d in plan.datasets)
    said = [n for n in plan.notes if "Water with the dose" in n and "available only in a withheld file" in n]
    assert said and all("4.2" not in n for n in said)


@pytest.mark.req("F-402")
def test_a_visible_studys_food_state_read_only_from_a_withheld_file_is_not_sent(room):
    view = _protocol_room(room, **{"Food state": ("fasted", "sponsor", False)})
    assert {d.study["food_state"] for d in plan_publication(view, by="u").datasets} == {"fasted"}
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert plan.datasets == ()
    said = [b for b in plan.blocked if "fed or fasted" in b.lower() and "available only in a withheld file" in b]
    assert said and all("fasted" not in b.replace("fed or fasted", "") for b in said)
    assert not any("does not say fed or fasted" in b for b in plan.blocked)
    # a proposal no one chose yet waits for the choice, as before: never "decided"
    view = _two_files_room(room, {"Food state": {"value": None, "status": "missing", "decision": "food:EX-01",
                                                 "sources": [("hidden", "after breakfast")]}},
                           {"food:EX-01": (None, [("hidden", "after breakfast")], "fed")})
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert any("decisions waiting" in b for b in plan.blocked)
    assert not any("decided on evidence" in x for x in (*plan.notes, *plan.blocked))
    # a visible source of the same row: sent from there
    view = _protocol_room(room, **{"Food state": ("fasted", "sponsor", True)})
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert plan.blocked == () and {d.study["food_state"] for d in plan.datasets} == {"fasted"}



# --- T63: D-15 at row level (T62 parked): a row read from a visible and a withheld file is sent from the visible one alone,
# with its value; a row that follows a room decision whose evidence only a withheld file gives waits for visible evidence


def _two_files_room(room, rows: dict, decisions: dict | None = None):
    """The published room with a protocol file (withheld in these tests) beside the synopsis. `rows`: EX-01's rows by name ->
    the fields to set, where `sources` names chips as ("hidden" | "seen", text) and `choices` sides as (value, unit, chip);
    `decisions`: room decisions by id -> their chosen option and evidence (and a suggestion), as chips are named; rows["+"]:
    rows to add."""
    from modeler_project.dataroom.model import Chip, InputChoice, InputRow

    view = _published_room(room)
    protocol, _doc = _file("protocol.txt", b"Dosed fasted with 250 mg.\n")
    synopsis = next(f for f in view.files if f.name == "synopsis.md")

    def chip(where: str, text: str) -> Chip:
        f = protocol if where == "hidden" else synopsis
        return Chip(file=f.path, sha256=f.sha256, part="body", line=1, text=text)

    def changed(r):
        if r.name not in rows or not (r.owner.startswith("EX-01") or r.block == "compound"):
            return r
        update = dict(rows[r.name])
        update["sources"] = tuple(chip(*c) for c in update.get("sources", ()))
        update["choices"] = tuple(InputChoice(value=v, unit=u, sources=(chip(*c),)) for v, u, c in update.get("choices", ()))
        return r.model_copy(update=update)

    added = tuple(InputRow(**{**fields, "sources": tuple(chip(*c) for c in fields.get("sources", ()))})
                  for fields in rows.get("+", ()))
    out = view.model_copy(update={"files": (*view.files, protocol),
                                  "inputs": tuple(changed(r) for r in view.inputs) + added})
    if decisions:
        template = next(d for d in view.decisions if d.id == "population:EX-01")
        known = {d.id: d for d in view.decisions}
        made = {i: (known.get(i) or template.model_copy(update={"id": i, "on_inputs": False})).model_copy(update={
            "chosen": chosen, "suggested": suggested or chosen, "evidence": tuple(chip(*c) for c in evidence)})
            for i, (chosen, evidence, *rest) in decisions.items() for suggested in [rest[0] if rest else None]}
        out = out.model_copy(update={"decisions": tuple(made.pop(d.id, d) for d in out.decisions) + tuple(made.values())})
    return out


@pytest.mark.req("F-402")
def test_a_mixed_study_row_is_sent_from_its_visible_source_with_that_sources_value(room):
    # the two files differ (sides read apart): the visible one's 100 mg is sent; nothing says the withheld 250 mg
    view = _two_files_room(room, {"InputDose": {
        "value": 250.0, "unit": "mg", "status": "conflict", "sources": [("hidden", "250 mg"), ("seen", "100 mg")],
        "choices": [(250.0, "mg", ("hidden", "250 mg")), (100.0, "mg", ("seen", "100 mg"))]}})
    assert {d.study["dose_mg"] for d in plan_publication(view, by="u").datasets} == {250.0}      # unblinded: as before
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert plan.blocked == () and len(plan.datasets) == 2
    assert {d.study["dose_mg"] for d in plan.datasets} == {100.0}
    assert not any("250" in x for x in (*plan.notes, *plan.blocked))
    # the files agree and the visible file writes the number: sent, from the visible file
    view = _two_files_room(room, {"InputDose": {
        "value": 100.0, "unit": "mg", "status": "verified", "sources": [("hidden", "100 mg"), ("seen", "a single 100.0 mg dose")]}})
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert plan.blocked == () and {d.study["dose_mg"] for d in plan.datasets} == {100.0}
    # merged as agreeing, but no visible word writes the row's number (it may be the withheld file's): it waits, as a row
    # read only from a withheld file does (T61 item 1), without its value
    view = _two_files_room(room, {"InputDose": {
        "value": 102.0, "unit": "mg", "status": "verified", "sources": [("hidden", "102 mg"), ("seen", "the planned dose")]}})
    assert {d.study["dose_mg"] for d in plan_publication(view, by="u").datasets} == {102.0}
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert plan.datasets == ()
    said = [b for b in plan.blocked if "Dose" in b and "available only in a withheld file" in b]
    assert len(said) == 2 and not any("102" in x for x in (*plan.notes, *plan.blocked))
    # the same row following a decision whose evidence is visible (or none): still not sent from the withheld file
    view = _two_files_room(room, {"InputDose": {
        "value": 102.0, "unit": "mg", "status": "verified", "decision": "analysis-set:EX-01",
        "sources": [("hidden", "102 mg"), ("seen", "the planned dose")]}})
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert plan.datasets == () and not any("102" in x for x in (*plan.notes, *plan.blocked))
    # meal times are numbers in words: sent only where a visible file writes each one; here the withheld file gives 4, 10
    meal = {"block": "event", "owner": "EX-01", "name": "Meal: Standard (Human)", "label": "Meal", "value": "-0.5; 4; 10",
            "unit": "h", "status": "sponsor", "decision": "meal:EX-01",
            "sources": [("hidden", "meals at 4 h and 10 h"), ("seen", "a breakfast 30 minutes before dosing")]}
    view = _two_files_room(room, {"+": [meal]})
    assert not any("meal times are" in b for b in plan_publication(view, by="u").blocked)
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert plan.datasets == ()
    assert any("EX-01: its meal times are available only in a withheld file" in b for b in plan.blocked)
    assert not any(re.search(r"\b(4|10) h\b|4; 10", x) for x in (*plan.notes, *plan.blocked))
    view = _two_files_room(room, {"+": [{**meal, "sources": [("hidden", "meals at 4 h and 10 h"),
                                                              ("seen", "meals at -0.5, 4 and 10 h")]}]})
    assert not any("meal times are" in b for b in plan_publication(view, by="u",
                                                                    hidden=_withheld_file(view, "protocol.txt")).blocked)
    # a text value merged as one statement (fed, fasted) is the visible file's too: sent (T62's test, kept)
    view = _two_files_room(room, {"Food state": {
        "value": "fasted", "status": "verified", "sources": [("hidden", "Dosed fasted"), ("seen", "after an overnight fast")]}})
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert plan.blocked == () and {d.study["food_state"] for d in plan.datasets} == {"fasted"}


@pytest.mark.req("F-402")
def test_a_mixed_compound_value_is_sent_from_its_visible_side(room):
    view = _two_files_room(room, {
        "phys.solubility.ref": {"value": 0.2, "status": "conflict", "sources": [("hidden", "0.2 mg/mL"), ("seen", "0.3 mg/mL")],
                                "choices": [(0.2, "mg/ml", ("hidden", "0.2 mg/mL")), (0.3, "mg/ml", ("seen", "0.3 mg/mL"))]},
        "phys.solubility.ref_ph": {"value": 6.5, "sources": [("hidden", "pH 6.5"), ("seen", "at pH 6.5")]}})
    assert any("the sources disagree" in b for b in plan_publication(view, by="u").blocked)
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    (ref,) = [e for e in plan.evidence if e.target == "phys.solubility.ref"]
    synopsis = next(f.sha256 for f in view.files if f.name == "synopsis.md")
    assert ref.value == 0.3 and ref.source.doc_sha256 == synopsis and "0.2" not in ref.quote
    assert not any("disagree" in b for b in plan.blocked)
    assert not any("0.2" in x for x in (*plan.notes, *plan.blocked))


@pytest.mark.req("F-402")
def test_a_row_following_a_decision_on_withheld_evidence_waits_for_visible_evidence(room):
    hidden_ev = [("hidden", "Asian subjects were dosed")]
    view = _two_files_room(room, {}, {"population:EX-01": ("Asian_Tanaka_1996", hidden_ev)})
    assert len(plan_publication(view, by="u").datasets) == 2                                   # unblinded: as before
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert plan.datasets == ()
    said = [b for b in plan.blocked if "Population database" in b]
    assert len(said) == 2 and all("decided on evidence only in a withheld file" in b and "Reveal for this check" in b
                                  and "Asian" not in b for b in said)
    # the decision given visible evidence: the row goes again
    view = _two_files_room(room, {}, {"population:EX-01": ("Asian_Tanaka_1996", [*hidden_ev, ("seen", "Asian subjects")])})
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert plan.blocked == () and len(plan.datasets) == 2
    # a person's choice in the room (fed or fasted, no file says it) resting on a withheld file's evidence only: it waits
    view = _two_files_room(room, {"Food state": {"value": "fed", "status": "entered", "decision": "food:EX-01",
                                                 "sources": [("hidden", "after breakfast")]}},
                           {"food:EX-01": ("fed", [("hidden", "after breakfast")])})
    assert {d.study["food_state"] for d in plan_publication(view, by="u").datasets} == {"fed"}
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert plan.datasets == ()
    said = [b for b in plan.blocked if "fed or fasted is decided on evidence only in a withheld file" in b]
    assert len(said) == 2 and not any("breakfast" in x for x in (*plan.notes, *plan.blocked))
    assert not any("does not say fed or fasted" in b for b in plan.blocked)
    # a proposal no one chose yet waits for the choice, as before: never "decided"
    view = _two_files_room(room, {"Food state": {"value": None, "status": "missing", "decision": "food:EX-01",
                                                 "sources": [("hidden", "after breakfast")]}},
                           {"food:EX-01": (None, [("hidden", "after breakfast")], "fed")})
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert any("decisions waiting" in b for b in plan.blocked)
    assert not any("decided on evidence" in x for x in (*plan.notes, *plan.blocked))


@pytest.mark.req("F-402")
def test_a_compound_value_following_a_decision_on_withheld_evidence_is_not_sent(room):
    # the reference solubility entered by a person on the room's decision, whose evidence only the withheld file gives
    view = _two_files_room(room, {
        "phys.solubility.ref": {"status": "entered", "sources": []},
        "phys.solubility.ref_ph": {"status": "entered", "sources": []}},
        {"solubility-ref": ("sol-0", [("hidden", "0.2 mg/mL at pH 6.5")])})
    assert {"phys.solubility.ref", "phys.solubility.ref_ph"} <= {e.target for e in plan_publication(view, by="u").evidence}
    plan = plan_publication(view, by="u", hidden=_withheld_file(view, "protocol.txt"))
    assert not {e.target for e in plan.evidence} & {"phys.solubility.ref", "phys.solubility.ref_ph"}
    said = [n for n in plan.notes if "decided on evidence only in a withheld file" in n]
    assert said and not any("0.2" in n or "6.5" in n for n in said)


# --- T71: one CPF value has one writer (T66 R-21, validation project 1) -------------------------------------------------
# On project 1 the person accepted the slot agent's reference solubility (350 mg/mL in water, no pH) in the slot review
# and, in the room, chose "> 300 mg/mL in phosphate buffer pH 6.8" with T26's bound (use 300 mg/mL). The send kept the
# slot review's 350 (T17: it "stands") and sent the room's pH 6.8 beside it: a value with another medium's pH. And the
# room's own suggestion (the water solubility, which has no pH) blocked the send. Project 1's two solubilities, as its
# drug substance summary states them (software test data in the made-up Exampleamide's room):

_P1_SUMMARY = "drug substance summary.md"
_P1_SOL = (_P1_SUMMARY, "Solubility in water: 350 mg/mL\nSolubility in phosphate buffer pH 6.8: > 300 mg/mL\n", (), [
    Fact(field="substance.solubility", subject="water", value="350", unit="mg/mL", quote="Solubility in water: 350 mg/mL"),
    Fact(field="substance.solubility", subject="phosphate buffer pH 6.8", value="> 300", unit="mg/mL",
         quote="Solubility in phosphate buffer pH 6.8: > 300 mg/mL")])


def _p1_room(room, *, decisions=None, entered=()):
    """The room with project 1's solubilities only (the fixture's solubility table left unread)."""
    return _send_room(room, files=[_P1_SOL], without=("D/sol.tsv",), decisions=decisions, entered=entered)


def _p1_chosen(room, as_written: str, *, entered=()):
    probe = _p1_room(room)
    return _p1_room(room, entered=entered,
                    decisions={"solubility-ref": {"chosen": _sol_index(probe, as_written), "by": "u", "reason": "x"}})


def _p1_slot_choice(ws, view, *, target="phys.solubility.ref", value=350.0, unit="mg/mL",
                    quote="Solubility in water: 350 mg/mL") -> str:
    """The slot review's choice on project 1: the slot agent's water solubility, accepted by the person (T17)."""
    summary = next(f.sha256 for f in view.files if f.name == _P1_SUMMARY)
    return _slot_choice(ws, target=target, sha=summary, value=value, unit=unit, quote=quote, title=_P1_SUMMARY)


@pytest.mark.req("T-71")
def test_project_1_the_rooms_suggested_reference_solubility_states_its_ph_and_is_sendable(room):
    view = _p1_room(room)
    decision = next(d for d in view.decisions if d.id == "solubility-ref")
    suggested = view.solubility[int(decision.suggested.split("-")[1])]
    assert (suggested.as_written, suggested.ph) == ("> 300 mg/mL", 6.8)      # not the water solubility: it has no pH
    (bound,) = [d for d in view.decisions if d.id.startswith("solubility-bound:")]
    assert bound.suggested == "use"                                         # the dose dissolves even at the bound
    plan = plan_publication(view, by="u")
    assert plan.blocked == ()
    sent = {e.target: e for e in plan.evidence}
    ref, ph = sent["phys.solubility.ref"], sent["phys.solubility.ref_ph"]
    assert (ref.value, ph.value) == (300.0, 6.8) and "lower_bound" in ref.flags
    assert ref.source.doc_sha256 == ph.source.doc_sha256 and ref.source.locator == ph.source.locator   # one line, one pair


@pytest.mark.req("T-71")
def test_a_room_whose_solubilities_state_no_ph_asks_for_it_in_the_reference_solubility_card(room):
    water_only = (_P1_SUMMARY, "Solubility in water: 350 mg/mL\n", (), [_P1_SOL[3][0]])
    view = _send_room(room, files=[water_only], without=("D/sol.tsv",))
    decision = next(d for d in view.decisions if d.id == "solubility-ref")
    assert "pH" in decision.question and "Reference pH" in decision.question and "no pH" in decision.why
    assert "PK-Sim inputs" in decision.question and "Values to enter or settle before the send" in decision.question  # T92


# --- T91: the room suggests a reference solubility only with its pH (T66 re-run N-04) -----------------------------------
# On the re-run the dose was not known yet (N-01), so the pH 6.8 bound's dose number could not be computed and the room
# fell back to "350 mg/mL in Water", which states no pH and blocks the send.

@pytest.mark.req("T-91")
def test_project_1_with_no_dose_known_the_room_still_suggests_the_solubility_that_states_its_ph(room):
    from modeler_project.dataroom.assemble import _suggested_solubility

    rows = _p1_room(room).solubility
    i, why, with_ph = _suggested_solubility(rows, None, dose_mg=None, glass_ml=250.0)
    assert (rows[i].as_written, rows[i].ph, with_ph) == ("> 300 mg/mL", 6.8, True)     # never the water line: no pH
    assert "dose" in why and "bound" in why                                             # its use is the bound card's
    # a dose the bound may not dissolve at: still the pH-stated line, the bound card decides its use
    i, why, with_ph = _suggested_solubility(rows, None, dose_mg=1e6, glass_ml=250.0)
    assert rows[i].ph == 6.8 and with_ph and "dose number" in why
    # a medium whose pH comes only by convention (D4): suggested, saying the pH waits for the convention's card
    fassif = rows[0].model_copy(update={"medium": "FaSSIF", "ph": None, "ph_convention": 6.5})
    i, why, with_ph = _suggested_solubility([fassif], None, dose_mg=None, glass_ml=250.0)
    assert (i, with_ph) == (0, True) and "6.5 by convention" in why and "once confirmed" in why


@pytest.mark.req("T-91")
def test_a_room_whose_solubilities_state_no_ph_suggests_none_and_asks_for_the_choice_and_its_ph(room):
    water_only = (_P1_SUMMARY, "Solubility in water: 350 mg/mL\n", (), [_P1_SOL[3][0]])
    view = _send_room(room, files=[water_only], without=("D/sol.tsv",),       # (left unchosen, not picked as the test's)
                      decisions={"solubility-ref": {"chosen": "", "by": "", "reason": ""}})
    decision = next(d for d in view.decisions if d.id == "solubility-ref")
    assert decision.suggested == "" and decision.chosen is None                         # the choice stays the person's
    assert "no pH" in decision.why and "Reference pH" in decision.question
    ref = next(r for r in view.inputs if r.name == "phys.solubility.ref")
    assert ref.status == "missing" and ref.decision == "solubility-ref" and "pH" in ref.note
    assert "not in the delivery" not in ref.note                                        # the files do give one
    assert any("phys.solubility.ref" in b or "solubility" in b.lower() for b in plan_publication(view, by="u").blocked)
    # the person chooses it and enters its pH in the room: one pair, sent
    chosen = _send_room(room, files=[water_only], without=("D/sol.tsv",), entered=[_entered("phys.solubility.ref_ph", 7.0)],
                        decisions={"solubility-ref": {"chosen": "sol-0", "by": "u", "reason": "the water value"}})
    plan = plan_publication(chosen, by="u")
    assert not any("solubility" in b.lower() for b in plan.blocked), plan.blocked
    sent = {e.target: e.value for e in plan.evidence}
    assert (sent["phys.solubility.ref"], sent["phys.solubility.ref_ph"]) == (350.0, 7.0)


@pytest.mark.req("T-71")
def test_project_1_the_slot_reviews_water_solubility_and_the_rooms_ph_6_8_cannot_be_sent_together(room, tmp_path):
    from modeler_project.evidence import EvidenceState

    view = _p1_chosen(room, "> 300 mg/mL")
    assert next(d for d in view.decisions if d.id.startswith("solubility-bound:")).chosen == "use"
    ws = _t52_ws(tmp_path)
    chosen = _p1_slot_choice(ws, view)
    plan = plan_publication(view, by="u", ws=ws)
    (said,) = [b for b in plan.blocked if "phys.solubility.ref" in b and "slot review" in b]
    assert "350 mg/ml" in said.lower() and "300 mg/ml" in said.lower()       # both values named
    assert "reject" in said and "Inputs" in said                             # and how either one wins
    # before the send, where the person settles it: the slot map's row, and Inputs as before (T92, the owner's hold)
    assert "reject the slot review's choice on its row of the slot map" in said and "or on Inputs" in said
    assert not any("stands" in n and "phys.solubility.ref" in n for n in plan.notes)
    with pytest.raises(ValueError, match="slot review"):
        publish(ws, view, by="u", reason="send", hidden=BlindedSources(), publication="pub-71")
    # the room's pair wins once the slot review's choice is rejected (on Inputs, or its slot map row): 300 mg/mL, pH 6.8
    evidence_register.decide(ws, chosen, state=EvidenceState.REJECTED, by="u", reason="the room's decision is the one")
    plan = plan_publication(view, by="u", ws=ws)
    assert not any("slot review" in b or "solubility" in b for b in plan.blocked)
    sent = {e.target: e.value for e in plan.evidence}
    assert (sent["phys.solubility.ref"], sent["phys.solubility.ref_ph"]) == (300.0, 6.8)


@pytest.mark.req("T-71")
def test_a_slot_review_solubility_the_room_agrees_with_goes_with_the_rooms_ph_for_it(room, tmp_path):
    # the slot review's choice wins the other way: the room chooses the same water solubility and the person enters its pH
    view = _p1_chosen(room, "350 mg/mL", entered=[_entered("phys.solubility.ref_ph", 7.0)])
    ws = _t52_ws(tmp_path)
    _p1_slot_choice(ws, view)
    plan = plan_publication(view, by="u", ws=ws)
    assert not any("solubility" in b or "slot review" in b for b in plan.blocked), plan.blocked
    sent = {e.target: e.value for e in plan.evidence}
    assert "phys.solubility.ref" not in sent and sent["phys.solubility.ref_ph"] == 7.0       # the slot review's 350 stands
    assert any(n.startswith("phys.solubility.ref: not sent, the value chosen in the slot review") for n in plan.notes)


@pytest.mark.req("T-71")
def test_the_reference_solubility_and_its_ph_never_come_from_two_writers(room, tmp_path):
    # the slot review's pH beside the room's solubility of another medium (water, no pH): not one pair
    view = _p1_chosen(room, "350 mg/mL")
    ws = _t52_ws(tmp_path / "ph")
    _p1_slot_choice(ws, view, target="phys.solubility.ref_ph", value=6.8, unit="",
                    quote="Solubility in phosphate buffer pH 6.8: > 300 mg/mL")
    plan = plan_publication(view, by="u", ws=ws)
    (said,) = [b for b in plan.blocked if "not one pair" in b]
    assert "350 mg/ml" in said.lower() and "6.8" in said
    assert "reject the slot review's choice on its row of the slot map" in said and "or on Inputs" in said    # T92
    assert not any("has no pH" in b for b in plan.blocked)                   # the pH is there, from the other writer
    # the slot review's solubility beside the room's pH of a bound left unused: not one pair either
    made = {d.id: {"chosen": d.chosen, "by": "u", "reason": "x"} for d in _p1_chosen(room, "> 300 mg/mL").decisions}
    view = _p1_room(room, decisions={k: v | {"chosen": "leave"} if k.startswith("solubility-bound:") else v
                                     for k, v in made.items()})
    assert next(r for r in view.inputs if r.name == "phys.solubility.ref").value is None       # the bound is not used
    ws = _t52_ws(tmp_path / "bound")
    _p1_slot_choice(ws, view)
    plan = plan_publication(view, by="u", ws=ws)
    (said,) = [b for b in plan.blocked if "not one pair" in b]
    assert "350 mg/ml" in said.lower() and "6.8" in said
    # the slot review's solubility and no pH anywhere: never sent without one
    view = _send_room(room, without=("D/sol.tsv",))
    assert not view.solubility
    ws = _t52_ws(tmp_path / "none")
    _slot_choice(ws, target="phys.solubility.ref", sha=next(f.sha256 for f in view.files if f.name == "synopsis.md"),
                 value=350.0, unit="mg/mL", quote="solubility 350 mg/mL")
    plan = plan_publication(view, by="u", ws=ws)
    assert any("has no pH" in b and "slot review" in b for b in plan.blocked)
    assert any("has no pH" in b and "Every input, by building block" in b for b in plan.blocked)          # T92: the room's place
    # the pH the person enters in the room for it: theirs, one pair
    view = _send_room(room, without=("D/sol.tsv",), entered=[_entered("phys.solubility.ref_ph", 7.0)])
    plan = plan_publication(view, by="u", ws=ws)
    assert not any("pH" in b for b in plan.blocked), plan.blocked
    assert {e.target: e.value for e in plan.evidence}["phys.solubility.ref_ph"] == 7.0


@pytest.mark.req("T-71")
def test_a_slot_review_choice_and_a_persons_value_in_the_room_that_differ_block_the_send_naming_both(room, tmp_path):
    from modeler_project.evidence import EvidenceState

    def slot_fu(ws, view):
        return _slot_choice(ws, target="bind.fu", sha=next(f.sha256 for f in view.files if f.name == "synopsis.md"),
                            value=0.62, unit="", quote="fu 0.62")

    # a value a person entered in the room: two choices of one value, so the send asks which
    view = _send_room(room, entered=[_entered("bind.fu", 0.5)])
    ws = _t52_ws(tmp_path / "entered")
    slot_fu(ws, view)
    plan = plan_publication(view, by="u", ws=ws)
    (said,) = [b for b in plan.blocked if "bind.fu" in b]
    assert "0.62" in said and "0.5" in said and "slot review" in said
    assert "reject the slot review's choice on its row of the slot map" in said and "or on Inputs" in said    # T92
    # a value only read from a file (no one chose it in the room): the slot review's choice stands, both values said
    label = "Fraction unbound in plasma: 0.5\n"
    view = _published_room(room, extra_facts=(
        ("label.md", label, Fact(field="adme.fu", value="0.5", quote="Fraction unbound in plasma: 0.5")),))
    ws = _t52_ws(tmp_path / "read")
    item = slot_fu(ws, view)
    plan = plan_publication(view, by="u", ws=ws)
    assert not any("bind.fu" in b for b in plan.blocked)
    (said,) = [n for n in plan.notes if n.startswith("bind.fu")]
    assert "0.5" in said and "0.62" in said and "stands" in said
    assert "bind.fu" not in {e.target for e in plan.evidence}
    # rejected since (on Inputs, or its slot map row): the room's value is sent
    evidence_register.decide(ws, item, state=EvidenceState.REJECTED, by="u", reason="x")
    assert next(e for e in plan_publication(view, by="u", ws=ws).evidence if e.target == "bind.fu").value == 0.5


@pytest.mark.req("T-71")
def test_a_slot_review_solubility_equal_in_number_but_from_another_file_is_not_the_rooms_pair(room, tmp_path):
    # review finding: 350 mg/mL read elsewhere (another medium) only coincides with the room's water 350 mg/mL
    view = _p1_chosen(room, "350 mg/mL", entered=[_entered("phys.solubility.ref_ph", 7.0)])
    ws = _t52_ws(tmp_path)
    synopsis = next(f.sha256 for f in view.files if f.name == "synopsis.md")
    _slot_choice(ws, target="phys.solubility.ref", sha=synopsis, value=350.0, unit="mg/mL", quote="350 mg/mL in FaSSIF")
    plan = plan_publication(view, by="u", ws=ws)
    (said,) = [b for b in plan.blocked if "not one pair" in b]
    assert "synopsis.md" in said and "7" in said
