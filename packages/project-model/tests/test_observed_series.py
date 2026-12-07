"""T12: the Observed slot holds mean curves keyed by the split dimensions (pbpk_domain.slots.metadata, T8); individual
rows stay in the pool and are referenced, not shown. The delivery below is synthetic software test data: a 4-period
crossover, test and reference each fasted and fed, never a real study or a PBPK result."""

from __future__ import annotations

import math

import pytest

from modeler_intake.pksim import to_observed_data
from modeler_intake.records import SourceRef
from modeler_intake.room import read_file
from modeler_intake.room_specs import ColumnSpec, Fact, TableDescription
from modeler_project.dataroom.clinical import study_view
from modeler_project.dataroom.extract import read_table
from modeler_project.dataroom.model import Arm, CheckedFact, Chip
from modeler_project.dataroom.observed import observed_series, series_records
from pbpk_domain.slots.metadata import dimensions

pytestmark = pytest.mark.req("T-47")

TIMES = (0, 0.5, 1, 2, 4, 8, 12, 24)
ARMS = (Arm(treatment="A", meaning="Test tablet 10 mg, fasted", role="test"),
        Arm(treatment="B", meaning="Reference tablet 10 mg, fasted", role="reference"),
        Arm(treatment="C", meaning="Test tablet 10 mg after a high-fat breakfast (fed)", role="test"),
        Arm(treatment="D", meaning="Reference tablet 10 mg after a high-fat breakfast (fed)", role="reference"))
SEQUENCES = {1: "ABCD", 2: "BDAC", 3: "CADB", 4: "DCBA"}


def _conc(t: float, subject: int, treatment: str) -> float:
    ka = (1.6 if treatment in "AB" else 0.8) + 0.05 * subject
    ke = 0.17 + 0.01 * subject
    return round(100 * ka / (ka - ke) * (math.exp(-ke * t) - math.exp(-ka * t)), 3)


def _delivery():
    lines = ["Subject,Period,Treatment,Time,Conc"]
    for s, seq in SEQUENCES.items():
        for p, trt in enumerate(seq, start=1):
            lines += [f"{s},{p},{trt},{t},{'BLQ' if t == 0 else _conc(t, s, trt)}" for t in TIMES]
    desc = TableDescription(file="conc.csv", kind="concentrations", part="sheet:conc", header_lines=[1], first_line=2,
                            last_line=len(lines), time_unit="h", value_unit="ng/mL",
                            columns=[ColumnSpec(index=i, role=r) for i, r in
                                     enumerate(("subject", "period", "treatment", "time", "value"), start=1)])
    f = read_file("conc.csv", ("\n".join(lines) + "\n").encode())
    table = read_table(desc, f.document, file="conc.csv", sha256=f.sha256)
    lloq = CheckedFact(fact=Fact(field="study.lloq", subject="SYN-401", value="0.5", quote="LLOQ 0.5 ng/mL"), ok=True, number=0.5,
                       chip=Chip(file="report.md", part="body", line=1, text="LLOQ 0.5 ng/mL"))
    return study_view("SYN-401", concentrations=[table], arms=ARMS, facts=[lloq])


def test_four_mean_series_each_carry_their_split_dimensions():
    study = _delivery()
    series, problems = observed_series(study, common={"species": "Human", "route": "oral", "dose": "10 mg"})
    assert not problems
    assert len(series) == 4
    keys = {(s.dimensions["product_role"], s.dimensions["food_state"]) for s in series}
    assert keys == {("test", "fasted"), ("reference", "fasted"), ("test", "fed"), ("reference", "fed")}
    known = {d.id for d in dimensions("observed").dimensions}
    for s in series:
        assert set(s.dimensions) <= known
        assert s.dimensions["study_id"] == "SYN-401" and s.dimensions["data_type"] == "aggregated"
        assert s.dimensions["aggregation"] == s.statistic == "arithmetic_mean"
        assert s.dimensions["n_subjects"] == "4" and s.n == 4
        assert s.dimensions["client_product_role"] in ("test", "reference")
        assert s.unit == "ng/mL" and s.lloq == 0.5 and s.spread == "sd"
        assert [p.time_h for p in s.points] == list(TIMES)
        assert s.points[0].value is None                           # every subject below the LLOQ at 0 h: no mean
        assert all(p.sd is not None for p in s.points[1:])
    # the curves are told apart by their dimensions alone
    assert len({tuple(sorted(s.dimensions.items())) for s in series}) == 4


def test_individuals_are_referenced_not_shown():
    study = _delivery()
    series, _ = observed_series(study)
    for s in series:
        ref = s.individuals
        assert ref.study_id == "SYN-401" and ref.treatment == s.treatment and ref.analysis_set == "modeling"
        assert ref.subjects == ("1", "2", "3", "4")
        # the reference reaches each subject's own profile in the pool (the study's NCA rows, one per profile)
        got = [r for r in study.nca if r.treatment == ref.treatment and r.subject in ref.subjects]
        assert len(got) == 4
        assert "points" not in ref.model_dump() and "values" not in ref.model_dump()
    first = next(s for s in series if s.treatment == "A")
    mean_1h = sum(_conc(1, subj, "A") for subj in SEQUENCES) / 4
    assert first.points[2].value == pytest.approx(mean_1h, rel=1e-6)


def test_geometric_series_have_no_sd_and_median_is_refused():
    study = _delivery()
    series, _ = observed_series(study, statistic="geometric_mean")
    assert {s.dimensions["aggregation"] for s in series} == {"geometric_mean"}
    assert all(s.spread == "" and all(p.sd is None for p in s.points) for s in series)
    with pytest.raises(ValueError, match="median"):
        observed_series(study, statistic="median")


def test_a_dimension_outside_the_list_or_its_values_is_refused():
    study = _delivery()
    with pytest.raises(ValueError, match="not a split dimension"):
        observed_series(study, common={"colour": "blue"})
    with pytest.raises(ValueError, match="food_state"):
        observed_series(study, common={"food_state": "snack"})


def test_series_reach_pksim_with_their_dimensions_as_extended_properties():
    study = _delivery()
    series, _ = observed_series(study, common={"species": "Human", "route": "oral", "dose": "10 mg"})
    source = SourceRef(file_sha256="a" * 64, recipe_id="room", recipe_version=1, cells={"value": "c!E2"})
    records = [r for s in series for r in series_records(s, dose=10, dose_unit="mg", source=source)]
    entries = to_observed_data(records, 408.9)
    assert len(entries) == 4
    before = ["Study Id", "Grouping", "Data type", "N", "Molecule", "Species", "Organ", "Compartment", "Route", "Dose",
              "Formulation", "Food state", "Source", "Comment"]
    for e in entries:
        props = {p["Name"]: p["Value"] for p in e["ExtendedProperties"]}
        names = [p["Name"] for p in e["ExtendedProperties"]]
        assert names[:len(before)] == before                      # the same properties as before, in the same order
        assert {"product_role", "client_product_role", "aggregation"} <= set(names[len(before):])
        assert props["Food state"] in ("fasted", "fed") and props["Route"] == "PO" and props["N"] == 4.0
        assert props["aggregation"] == "arithmetic_mean"
        assert e["Columns"][0]["DataInfo"]["LLOQ"] == 0.5
    assert {(p["product_role"], p["Food state"]) for p in
            ({q["Name"]: q["Value"] for q in e["ExtendedProperties"]} for e in entries)} == {
        ("test", "fasted"), ("reference", "fasted"), ("test", "fed"), ("reference", "fed")}


def test_a_derived_dimension_is_confirmed_never_overwritten_and_an_unknown_arm_is_refused():
    study = _delivery()
    with pytest.raises(ValueError, match="aggregation is 'arithmetic_mean' from the data"):
        observed_series(study, common={"aggregation": "geometric_mean"})
    with pytest.raises(ValueError, match="food_state is 'fasted' from the data"):
        observed_series(study, per_arm={"A": {"food_state": "fed"}})
    with pytest.raises(ValueError, match="per_arm names b"):
        observed_series(study, per_arm={"b": {"meal_type": "high-fat"}})
    with pytest.raises(ValueError, match="no analysis set"):
        observed_series(study, analysis_set="nonexistent")
    series, _ = observed_series(study, per_arm={"C": {"meal_type": "high-fat"}, "D": {"meal_type": "high-fat"}})
    assert {s.treatment: s.dimensions.get("meal_type") for s in series} == {"A": None, "B": None, "C": "high-fat",
                                                                            "D": "high-fat"}


def test_both_statistics_of_one_arm_reach_pksim_as_separate_sets_and_unsent_dimensions_are_refused():
    study = _delivery()
    source = SourceRef(file_sha256="a" * 64, recipe_id="room", recipe_version=1, cells={"value": "c!E2"})
    curves = [s for stat in ("arithmetic_mean", "geometric_mean") for s in observed_series(study, statistic=stat)[0]]
    entries = to_observed_data([r for s in curves for r in series_records(s, source=source)], 408.9)
    assert len({e["Name"] for e in entries}) == 8
    # the 0 h point: every subject below the LLOQ, a censored value, not a missing one
    assert all(e["BaseGrid"]["Values"][0] == 0.5 for e in entries)
    assert all("1 value(s) below LLOQ" in next(p["Value"] for p in e["ExtendedProperties"] if p["Name"] == "Comment")
               for e in entries)
    (rat,) = [s for s in observed_series(study, common={"species": "Rat"})[0] if s.treatment == "A"]
    with pytest.raises(ValueError, match="humans only"):
        series_records(rat, source=source)
    (dosed,) = [s for s in observed_series(study, common={"dose": "10 mg"})[0] if s.treatment == "A"]
    with pytest.raises(ValueError, match="not the dose given"):
        series_records(dosed, source=source, dose=20, dose_unit="mg")
