"""T37: the simulated individual's kidney, read from the engine's parameters.json, by PK-Sim's harvested names."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pbpk_domain.kidney import BLOOD_FLOW_PATH, GFR_PATH, HEMATOCRIT_PATH, READ_PARAMETERS, gfr_fraction_ceiling, readings

pytestmark = pytest.mark.req("T-50")
RECORDED = (Path(__file__).resolve().parents[3] / "services" / "orchestrator" / "tests" / "fixtures" / "engine"
            / "kidney-parameters-2026-12-08" / "kidney-parameters.json")


def test_the_names_are_the_ones_pk_sim_answered():
    recorded = json.loads(RECORDED.read_text(encoding="utf-8"))
    for values in recorded.values():
        for asked in READ_PARAMETERS:
            assert values[asked["path"]]["unit"] == asked["unit"]    # PK-Sim's base unit is the one asked


def test_each_simulation_s_kidney_is_read_and_a_wrong_unit_or_a_missing_path_is_said():
    entry = {GFR_PATH: {"value": 0.1166, "unit": "l/min"}, BLOOD_FLOW_PATH: {"value": 1.327, "unit": "l/min"},
             HEMATOCRIT_PATH: {"value": 0.47, "unit": ""}}
    found, problems = readings({"IV": entry, "PO": {**entry, GFR_PATH: {"value": 116.6, "unit": "ml/min"}},
                                "X": {BLOOD_FLOW_PATH: entry[BLOOD_FLOW_PATH]}, "missing": ["Organism|Kidney|GFR"]})
    assert [k.simulation for k in found] == ["IV"] and found[0].filtration_fraction == pytest.approx(0.1658, rel=1e-3)
    assert any("PO" in p and "'ml/min'" in p for p in problems) and any("X: no Organism|Kidney|GFR" in p for p in problems)
    assert any(p.startswith("missing") for p in problems)
    bad, why = readings({"B": {**entry, HEMATOCRIT_PATH: {"value": 0.99, "unit": ""}}})   # RPF below GFR: no kidney
    assert bad == () and "describe no kidney" in why[0]


def test_no_ceiling_without_an_individual_or_a_usable_fu():
    (kidney,), _ = readings({"IV": json.loads(RECORDED.read_text(encoding="utf-8"))["snapshot-IV.pkml"]})
    assert gfr_fraction_ceiling((), 1.0) is None
    assert gfr_fraction_ceiling((kidney,), None) is None and gfr_fraction_ceiling((kidney,), 0.0) is None
    assert gfr_fraction_ceiling((kidney,), 1.5) is None
    upper, which = gfr_fraction_ceiling((kidney,), 0.5)
    assert which is kidney and upper == pytest.approx(2 / kidney.filtration_fraction)
