"""T9: what each slot holds today (docs/plans/2026-12-05-slot-first-data-room.md, decision 3). A pure function of the
CPF and the slot catalog: matched, differs, literature, calculated, to be fitted, PK-Sim default, or empty."""

from __future__ import annotations

import pytest

from pbpk_domain import slots
from pbpk_domain.cpf.models import CPF, FitPolicy, ParameterRecord, ParameterStatus, Provenance
from pbpk_domain.slots.state import SlotState, slot_states

pytestmark = pytest.mark.req("T-25")

_CLIENT = Provenance(source_type="measured", reference="client report p. 4", evidence="ev-1@v1")


def _rec(pid: str, value, unit: str | None = None, *, status=ParameterStatus.FIXED, source: Provenance | None = _CLIENT,
         fit: FitPolicy | None = None) -> ParameterRecord:
    return ParameterRecord(id=pid, value=value, unit=unit, status=status, provenance=source, fit_policy=fit)


def _states(*records: ParameterRecord) -> dict[str, SlotState]:
    return {s.slot_id: s for s in slot_states(CPF(compound="X", parameters=records), slots.catalog())}


def test_missing_intestinal_permeability_is_empty():
    state = _states(_rec("phys.mw", 300.0, "g/mol"))["compound.intestinal_permeability"]
    assert state.state == "empty"
    assert state.value is None
    assert "perm.intestinal" in state.reason and "calculated" in state.reason


def test_literature_fu_is_literature():
    for label in ("Publication", "literature"):
        state = _states(_rec("bind.fu", 0.12, "fraction", source=Provenance(source_type=label, reference="Smith 2010")))
        fu = state["compound.fraction_unbound"]
        assert (fu.state, fu.value, fu.unit, fu.source_ref, fu.ids) == ("literature", 0.12, "fraction", "Smith 2010",
                                                                        ("bind.fu",))


def test_record_marked_to_fit_is_to_be_fitted():
    fit = FitPolicy(stage=("S1",), lower=1e-6, upper=1e-3, scale="log")
    perm = _states(_rec("perm.intestinal", 1e-5, "cm/min", status=ParameterStatus.PREDICTED, fit=fit))
    assert perm["compound.intestinal_permeability"].state == "to_be_fitted"
    missing = _states(_rec("perm.intestinal", None, status=ParameterStatus.MISSING, source=None, fit=fit))
    assert missing["compound.intestinal_permeability"].state == "to_be_fitted"
    fitted = _states(_rec("perm.intestinal", 2e-5, "cm/min", status=ParameterStatus.FITTED))
    assert fitted["compound.intestinal_permeability"].state == "to_be_fitted"


def test_order_follows_the_catalog():
    out = slot_states(CPF(compound="X", parameters=(_rec("bind.fu", 0.1, "fraction"), _rec("phys.mw", 300.0, "g/mol"))),
                      slots.catalog())
    assert tuple(s.slot_id for s in out) == tuple(s.id for s in slots.catalog().slots)


def test_client_value_is_matched_and_derived_is_calculated():
    out = _states(_rec("phys.mw", 300.0, "g/mol"), _rec("phys.logp", 2.1, status=ParameterStatus.DERIVED))
    assert out["compound.molecular_weight"].state == "matched"
    assert out["compound.molecular_weight"].source_ref == "ev-1@v1"
    assert out["compound.lipophilicity"].state == "calculated"


def test_a_permeability_pk_sim_calculates_is_calculated_not_empty():
    # T1a: the DERIVED record with no value of ours (PK-Sim's calculated permeability) fills its slot as "calculated"
    calculated = Provenance(source_type="calculated", reference="PK-Sim's calculated transcellular intestinal permeability")
    out = _states(_rec("perm.intestinal", None, "cm/min", status=ParameterStatus.DERIVED, source=calculated))
    assert out["compound.intestinal_permeability"].state == "calculated"


def test_value_without_source_and_missing_record_are_empty():
    out = _states(_rec("phys.mw", 300.0, "g/mol", source=None),
                  _rec("bind.fu", None, status=ParameterStatus.MISSING, source=None))
    assert out["compound.molecular_weight"].state == "empty"
    assert "without a source" in out["compound.molecular_weight"].reason
    assert out["compound.fraction_unbound"].state == "empty"


def test_pksim_default_slot_without_a_value_is_default():
    assert _states()["compound.cellular_permeability"].state == "default"


def test_alias_and_key_beyond_the_check_differ():
    # elim.hepatic.total_cl is an alias of elim.hepatic.total.plasma_clearance; the slot's check is relative 0.3
    out = _states(_rec("elim.hepatic.total.plasma_clearance", 10.0, "ml/min/kg"),
                  _rec("elim.hepatic.total_cl", 20.0, "ml/min/kg"))
    state = out["adme.hepatic_plasma_clearance"]
    assert state.state == "differs"
    assert state.value == (10.0, 20.0)
    close = _states(_rec("elim.hepatic.total.plasma_clearance", 10.0, "ml/min/kg"),
                    _rec("elim.hepatic.total_cl", 12.0, "ml/min/kg"))
    assert close["adme.hepatic_plasma_clearance"].state == "matched"


def test_family_with_mixed_sources_shows_the_one_to_review():
    out = _states(_rec("phys.pka.acid.1", 4.2),
                  _rec("phys.pka.base.1", 8.9, source=Provenance(source_type="Publication", reference="Jones 2001")))
    pka = out["compound.pka"]
    assert pka.state == "literature"
    assert pka.ids == ("phys.pka.acid.1", "phys.pka.base.1")
    assert pka.value == (4.2, 8.9)


def test_pure():
    cpf = CPF(compound="X", parameters=(_rec("bind.fu", 0.1, "fraction"),))
    assert slot_states(cpf, slots.catalog()) == slot_states(cpf, slots.catalog())


def test_differs_keeps_the_slots_other_values_and_names_each_conflict():
    out = _states(_rec("elim.hepatic.total.plasma_clearance", 10.0, "ml/min/kg"),
                  _rec("elim.hepatic.total_cl", 10.0),  # same number, no unit: a unit conflict, not a tolerance one
                  _rec("elim.hepatic.total.plasma_clearance@lit", 30.0, "ml/min/kg"))
    state = out["adme.hepatic_plasma_clearance"]
    assert state.state == "differs"
    assert len(state.ids) == 3
    assert "units differ" in state.reason and "beyond" not in state.reason


def test_a_number_written_as_text_agrees_with_the_number():
    out = _states(_rec("elim.hepatic.total.plasma_clearance", 10.0, "ml/min/kg"),
                  _rec("elim.hepatic.total_cl", "10", "ml/min/kg"))
    assert out["adme.hepatic_plasma_clearance"].state == "matched"


def test_an_assumption_says_so_and_a_prediction_is_calculated():
    out = _states(_rec("bind.fu", 0.1, "fraction", source=Provenance(source_type="assumed")),
                  _rec("phys.logp", 2.0, source=Provenance(source_type="IVIVE")))
    assert out["compound.fraction_unbound"].state == "assumed"
    assert "an assumption, not client data" in out["compound.fraction_unbound"].reason
    assert out["compound.lipophilicity"].state == "calculated"


def test_assumption_is_assumed_not_matched():
    by_method = Provenance(source_type="measured", method="Assumption", reference="team assumption")
    by_source = Provenance(source_type="assumed", reference="team assumption")
    for prov in (by_method, by_source):
        mw = _states(_rec("phys.mw", 300.0, "g/mol", source=prov))["compound.molecular_weight"]
        assert mw.state == "assumed"
        assert "an assumption, not client data" in mw.reason
    # a client value beside an assumption: the slot shows the one needing a reviewer's eye
    both = _states(_rec("phys.mw", 300.0, "g/mol"), _rec("phys.mw@alt", 300.0, "g/mol", source=by_source))
    assert both["compound.molecular_weight"].state in {"assumed", "differs"}
