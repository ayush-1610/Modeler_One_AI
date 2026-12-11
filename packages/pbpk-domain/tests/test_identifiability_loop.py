"""FS-17: sensitivity and identifiability inside the fit loop (design §6.6). The numbers below are hand-made inputs for
the rules, not simulation results."""

import math

import pytest

from pbpk_domain.campaign.identifiability import (
    IdentifiabilityResult,
    absorption_sensitivity,
    identifiable_set,
    profile_flat,
)
from pbpk_domain.campaign.prediction import SensitivityRow, parse_sensitivity

PERM = "Drug|Specific intestinal permeability (transcellular)"
LIPO = "Drug|Lipophilicity"
FU = "Drug|Fraction unbound (plasma, reference value)"


def _rows(values: dict[str, dict[str, float]]) -> list[SensitivityRow]:
    return [SensitivityRow(parameter=p, pk_parameter=pk, value=v) for p, by_pk in values.items() for pk, v in by_pk.items()]


@pytest.mark.req("FS-17")
def test_insensitive_parameter_excluded():
    rows = _rows({PERM: {"AUC_inf": 0.02, "C_max": -0.6}, LIPO: {"AUC_inf": 0.004, "C_max": -0.003}})
    result = identifiable_set(rows, [], min_sensitivity=0.05)
    assert isinstance(result, IdentifiabilityResult)
    assert result.identifiable == (PERM,)          # its largest |S| over the PK parameters (0.6) decides
    assert result.insensitive == (LIPO,)
    assert result.correlated == ()


@pytest.mark.req("FS-17")
def test_correlated_pair_reported_not_both_fitted():
    rows = _rows({PERM: {"C_max": 0.4}, LIPO: {"AUC_inf": -0.9}, FU: {"AUC_inf": 0.3}})
    result = identifiable_set(rows, [(PERM, LIPO, 0.97), (PERM, FU, 0.5)], min_sensitivity=0.05)
    assert result.correlated == ((PERM, LIPO, 0.97),)
    assert LIPO in result.identifiable and PERM not in result.identifiable   # the more sensitive of the pair stays
    assert result.identifiable == (LIPO, FU)
    # at the threshold the pair is not "beyond" it (MS-01 §5: |r| > 0.95), and a negative r counts by magnitude
    assert identifiable_set(rows, [(PERM, LIPO, 0.95)], min_sensitivity=0.05).correlated == ()
    assert identifiable_set(rows, [(LIPO, PERM, -0.99)], min_sensitivity=0.05).identifiable == (LIPO, FU)


@pytest.mark.req("FS-17")
def test_identifiable_set_rejects_what_it_cannot_judge():
    rows = _rows({PERM: {"C_max": math.nan}})
    with pytest.raises(ValueError, match="not finite"):
        identifiable_set(rows, [], min_sensitivity=0.05)
    with pytest.raises(ValueError, match="min_sensitivity"):
        identifiable_set(_rows({PERM: {"C_max": 0.4}}), [], min_sensitivity=-1.0)


@pytest.mark.req("FS-17")
def test_profile_flat_detects_non_identifiable():
    assert profile_flat([10.0, 10.01, 10.0, 10.02, 10.01], delta=1.92) is True       # flat: the data do not pin it
    assert profile_flat([30.0, 14.0, 10.0, 13.5, 25.0], delta=1.92) is False         # rises past delta on both sides
    assert profile_flat([30.0, 14.0, 10.0, 10.5, 10.9], delta=1.92) is True          # one side flat: practically not
    assert profile_flat([10.0, 14.0, 30.0], delta=1.92) is True                       # minimum at the grid's edge
    with pytest.raises(ValueError, match="at least 3"):
        profile_flat([10.0, 20.0], delta=1.92)
    with pytest.raises(ValueError, match="not finite"):
        profile_flat([10.0, math.inf, 12.0], delta=1.92)


@pytest.mark.req("FS-17")
def test_absorption_sensitivity_reads_the_terminal_half_life():
    csv = ("QuantityPath,Parameter,PKParameter,Value\n"
           f"Organism|PeripheralVenousBlood|Drug|Plasma (Peripheral Venous Blood),{PERM},Thalf,-0.8\n"
           f"Organism|PeripheralVenousBlood|Drug|Plasma (Peripheral Venous Blood),{PERM},C_max,0.5\n"
           f"Organism|PeripheralVenousBlood|Drug|Plasma (Peripheral Venous Blood),{LIPO},Thalf,0.1\n").encode()
    assert {r.pk_parameter for r in parse_sensitivity(csv)} == {"C_max"}              # S6's default is unchanged
    rows = parse_sensitivity(csv, pk_parameters=("Thalf",))
    assert absorption_sensitivity(rows) == {PERM: 0.8, LIPO: 0.1}
    assert absorption_sensitivity(rows, absorption_parameters={PERM}) == {PERM: 0.8}


@pytest.mark.req("FS-17")
def test_correlations_by_cpf_id_meet_rows_by_engine_path():
    rows = _rows({PERM: {"C_max": 0.4}, LIPO: {"AUC_inf": -0.9}})
    names = {PERM: "perm.intestinal", LIPO: "phys.logp"}
    result = identifiable_set(rows, [("perm.intestinal", "phys.logp", 0.98)], min_sensitivity=0.05, names=names)
    assert result.identifiable == ("phys.logp",) and result.correlated == (("perm.intestinal", "phys.logp", 0.98),)
    with pytest.raises(ValueError, match="no sensitivity row"):      # unmapped: an error, never ignored
        identifiable_set(rows, [("perm.intestinal", "phys.logp", 0.98)], min_sensitivity=0.05)
    with pytest.raises(ValueError, match="no usable sensitivity"):   # a candidate the engine returned nothing for
        identifiable_set(rows, [], min_sensitivity=0.05, names=names, candidates={"perm.intestinal", "bind.fu"})
    with pytest.raises(TypeError):
        parse_sensitivity(b"", pk_parameters="Thalf")
