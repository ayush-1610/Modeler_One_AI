"""T1a: an intestinal permeability PK-Sim calculates (the client gives none) is a DERIVED record with no value of ours.

The snapshot keeps PK-Sim's own calculated alternative (from lipophilicity and molecular weight) (owner's decision
2026-12-06, T1)."""

from __future__ import annotations

import pytest

from pbpk_domain.cpf import CPF, ParameterRecord, ParameterStatus, Provenance
from pbpk_domain.cpf.build import _compound_from_cpf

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
