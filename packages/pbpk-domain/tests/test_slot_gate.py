"""T11: the slot gate. A required slot left empty blocks readiness and the MAP check, in plain words; an assumed value
and a builder default are filled but listed (docs/plans/2026-12-05-slot-first-data-room.md, decision 3)."""

from __future__ import annotations

import pytest

from pbpk_domain.cpf.models import CPF, FitPolicy, ParameterRecord, ParameterStatus, Provenance, Scale
from pbpk_domain.slots.gate import slot_gate

pytestmark = pytest.mark.req("T-25")

_CLIENT = Provenance(source_type="measured", reference="client report p. 4", evidence="ev-1@v1")
PERMEABILITY = ("Specific intestinal permeability (transcellular): not given. Choose: literature, calculated, or to be "
                "fitted at S2")


def _rec(pid, value, unit=None, *, status=ParameterStatus.FIXED, source=_CLIENT, fit=None):
    return ParameterRecord(id=pid, value=value, unit=unit, status=status, provenance=source, fit_policy=fit)


def _base(*extra: ParameterRecord) -> CPF:
    return CPF(compound="X", parameters=(
        _rec("phys.mw", 225.2, "g/mol"), _rec("phys.logp", -1.56, "Log Units"), _rec("bind.fu", 0.85),
        _rec("phys.solubility.ref", 1.3, "mg/ml"), _rec("phys.pka.base.0", 2.3), _rec("elim.renal.gfr_fraction", 1.0),
        *extra))


def test_an_oral_project_without_permeability_is_blocked_with_a_plain_line():
    gate = slot_gate(_base(), routes=["oral"])
    assert not gate.ready and [b.text for b in gate.blocking] == [PERMEABILITY]


def test_permeability_to_be_fitted_or_calculated_fills_the_slot():
    fitted = _rec("perm.intestinal", 1e-5, "cm/min", fit=FitPolicy(stage=("S2",), lower=1e-7, upper=1e-2, scale=Scale.LOG))
    calculated = ParameterRecord(id="perm.intestinal", unit="cm/min", status=ParameterStatus.DERIVED,
                                 provenance=Provenance(source_type="calculated", reference="PK-Sim's calculated"))
    for record in (fitted, calculated):
        assert slot_gate(_base(record), routes=["oral"]).ready


def test_an_iv_project_does_not_need_oral_slots():
    assert slot_gate(_base(), routes=["iv_infusion"]).ready


def test_an_empty_required_compound_slot_blocks_on_any_route():
    cpf = CPF(compound="X", parameters=tuple(r for r in _base().parameters if r.id != "bind.fu"))
    gate = slot_gate(cpf, routes=["iv_bolus"])
    assert [b.text for b in gate.blocking] == [
        "Fraction unbound in plasma: not given. Choose: the client's value, literature, or to be fitted at S1"]


def test_ddi_parameters_block_only_when_the_question_is_a_ddi():
    assert slot_gate(_base(), routes=["iv_bolus"]).ready
    gate = slot_gate(_base(), routes=["iv_bolus"], questions=["ddi"])
    assert [line.text.split(":")[0] for line in gate.blocking] == ["Inhibition and induction parameters (perpetrator)"]


def test_assumed_values_and_builder_defaults_are_listed_not_blocking():
    assumed = Provenance(source_type="assumed", reference="taken as 1.0 for a renal drug", method="Assumption")
    cpf = CPF(compound="X", parameters=(*(r for r in _base().parameters if r.id != "elim.renal.gfr_fraction"),
                                        _rec("elim.renal.gfr_fraction", 1.0, source=assumed),
                                        _rec("perm.intestinal", 1e-5, "cm/min")))
    gate = slot_gate(cpf, routes=["oral"])
    assert gate.ready
    listed = [line.text for line in gate.listed]
    assert "Glomerular filtration (fraction of GFR): assumed (1.0), not client data" in listed
    defaults = " | ".join(listed)
    assert "pH 7" in defaults and "writes Albumin" in defaults and "no halogen atoms" in defaults
    # without a GFR fraction the model has no glomerular filtration: listed, not blocking
    no_gfr = CPF(compound="X", parameters=tuple(r for r in cpf.parameters if r.id != "elim.renal.gfr_fraction"))
    assert any(line.slot_id == "adme.gfr_fraction" and "no glomerular filtration" in line.text
               for line in slot_gate(no_gfr, routes=["oral"]).listed)
