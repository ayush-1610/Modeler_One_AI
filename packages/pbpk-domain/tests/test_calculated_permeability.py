"""T1a: an intestinal permeability PK-Sim calculates (the client gives none) is a DERIVED record with no value of ours.

The snapshot keeps PK-Sim's own calculated alternative (from lipophilicity and molecular weight). The fit spec gives no
start, so a run on the spec's own start keeps the value PK-Sim calculates in that simulation; a multi-start round draws
its starts within the bounds, as for every parameter (owner's decision 2026-12-06, T1)."""

from __future__ import annotations

import pytest

from pbpk_domain.cpf import CPF, FitPolicy, ParameterRecord, ParameterStatus, Provenance
from pbpk_domain.cpf.build import _compound_from_cpf
from pbpk_domain.fit_spec import FitSimulation, build_fit_spec, pi_observed

pytestmark = pytest.mark.req("T-13")
PROV = Provenance(source_type="measured", reference="x")
CALCULATED = Provenance(source_type="calculated", reference="PK-Sim's calculated transcellular intestinal permeability")


def _calculated(**kw) -> ParameterRecord:
    return ParameterRecord(id="perm.intestinal", unit="cm/min", status=ParameterStatus.DERIVED, provenance=CALCULATED, **kw)


def _cpf(*extra: ParameterRecord) -> CPF:
    return CPF(compound="Drug-A", parameters=(
        ParameterRecord(id="phys.mw", value=129.16, unit="g/mol", status=ParameterStatus.FIXED, provenance=PROV),
        ParameterRecord(id="phys.logp", value=-1.4, unit="Log Units", status=ParameterStatus.FIXED, provenance=PROV),
        ParameterRecord(id="bind.fu", value=1.0, status=ParameterStatus.FIXED, provenance=PROV),
        *extra,
    ))


def test_a_derived_record_may_leave_its_value_to_pk_sim_and_only_a_derived_one():
    assert _calculated().value is None
    with pytest.raises(ValueError, match="must carry a value"):
        ParameterRecord(id="perm.intestinal", unit="cm/min", status=ParameterStatus.FIXED, provenance=PROV)
    with pytest.raises(ValueError, match="must carry a value"):
        ParameterRecord(id="perm.intestinal", unit="cm/min", status=ParameterStatus.PREDICTED, provenance=PROV)


def test_the_snapshot_keeps_pk_sims_calculated_permeability():
    spec, used, _ = _compound_from_cpf(_cpf(_calculated()))
    assert spec.intestinal_permeability is None and not spec.intestinal_permeability_alternatives
    assert "perm.intestinal" not in used


def test_a_fit_of_a_calculated_permeability_gives_no_start_of_ours():
    obs = pi_observed("obs", [0.5, 1, 4], [12.0, 20.0, 5.0], time_unit="h", unit="ng/ml", mol_weight=129.16, sd=[1, 2, 0.5],
                      lloq=0.1)
    sim = FitSimulation(study_id="po", pkml="po.pkml",
                        output_path="Organism|PeripheralVenousBlood|Drug-A|Plasma (Peripheral Venous Blood)", observed=obs)
    cpf = _cpf(_calculated(fit_policy=FitPolicy(stage=("S2",), lower=1e-7, upper=1e-2, scale="log")))
    spec = build_fit_spec(cpf, ["perm.intestinal"], [sim])
    (entry,) = spec["parameters"]
    assert "start" not in entry                      # run_pi.R keeps the simulation's own (calculated) value
    assert (entry["min"], entry["max"], entry["unit"], entry["scale"]) == (1e-7, 1e-2, "cm/min", "log")
    assert entry["paths"] == [{"simulation": "po", "path": "Drug-A|Specific intestinal permeability (transcellular)"}]
