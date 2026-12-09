"""T37: the GFR fraction's upper bound is a per-compound ceiling, 1 / (FF × fu), from the simulated individuals' GFR and
renal plasma flow read from PK-Sim (the owner's decision 2026-12-08; MS-01 v1.4 §2.2, UNVERIFIED until the SME signs).

The individuals' kidneys are the recorded engine output of real PK-Sim (12.4.4, 2026-12-08; see
services/orchestrator/tests/fixtures/engine/kidney-parameters-2026-12-08/SOURCES.md): nothing here assumes a GFR."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from modeler_project.estimation import NO_CEILING, KidneyRead, ms01_default, plan_ceiling, proposed_bounds
from pbpk_domain.cpf.models import CPF, ParameterRecord, ParameterStatus, Provenance
from pbpk_domain.kidney import readings

pytestmark = pytest.mark.req("T-50")
RECORDED = (Path(__file__).resolve().parents[3] / "services" / "orchestrator" / "tests" / "fixtures" / "engine"
            / "kidney-parameters-2026-12-08" / "kidney-parameters.json")
METFORMIN_SIM = "snapshot-iv 1000 mg, Sirtori 1978, n=5.pkml"
PROV = Provenance(source_type="Publication", reference="review")


def _kidney(name: str = METFORMIN_SIM):
    (kidney,), problems = readings({name: json.loads(RECORDED.read_text(encoding="utf-8"))[name]})
    assert not problems
    return kidney


def _read(studies, *, kidney=None, engine_kind="pksim", problems=()):
    kidney = kidney or _kidney()
    return KidneyRead(studies=tuple(studies), individuals={s: kidney for s in studies}, problems=problems,
                      engine_kind=engine_kind, engine="modeler-engine:ospsuite-12.4.4", read_at="2026-12-08T00:00:00Z")


def _cpf(gfr_fraction: float = 4.25, fu: float | None = 1.0) -> CPF:
    def r(pid, value, unit=None):
        return ParameterRecord(id=pid, value=value, unit=unit, status=ParameterStatus.FIXED, provenance=PROV)

    return CPF(compound="Metformin", parameters=(
        r("phys.mw", 129.16, "g/mol"), r("phys.logp", -1.43, "Log Units"),
        *((r("bind.fu", fu),) if fu is not None else ()), r("elim.renal.gfr_fraction", gfr_fraction)))


def test_metformin_s_individual_read_from_pk_sim_sets_a_ceiling_of_about_7_and_4_25_is_fittable():
    kidney = _kidney()
    # PK-Sim's own numbers for the OSP metformin model's individual: GFR 93.9 ml/min, kidney blood flow 1233 ml/min,
    # hematocrit 0.47 -> renal plasma flow 653 ml/min, FF 0.144
    assert kidney.gfr_l_min * 1000 == pytest.approx(93.933, rel=1e-4)
    assert kidney.renal_plasma_flow_l_min * 1000 == pytest.approx(653.35, rel=1e-4)
    assert kidney.filtration_fraction == pytest.approx(0.14377, rel=1e-4)
    ceiling = plan_ceiling(_read(["iv-1"]), ("iv-1",), _cpf())
    assert ceiling is not None and ceiling.upper == pytest.approx(6.9555, rel=1e-4)   # 1 / (0.144 × 1)
    assert "GFR 93.93 ml/min" in ceiling.basis and "fu 1" in ceiling.basis
    default = ms01_default(_cpf().get("elim.renal.gfr_fraction"), ceiling)   # the start value 4.25 lies inside
    assert default is not None and (default.lower, default.upper) == (0.0, pytest.approx(6.9555, rel=1e-4))
    # [0, 3] kept 4.25 fixed; without a reading nothing is proposed, so it stays fixed unless a person frees it
    assert ms01_default(_cpf().get("elim.renal.gfr_fraction")) is None


def test_the_ceiling_is_the_lowest_of_the_individuals_and_scales_with_fu():
    metformin, example = _kidney(), _kidney("snapshot-IV.pkml")   # the example's "Adult male": FF 0.166
    read = KidneyRead(studies=("a", "b"), individuals={"a": metformin, "b": example}, engine_kind="pksim")
    ceiling = plan_ceiling(read, ("a", "b"), _cpf(fu=0.2))
    assert ceiling.upper == pytest.approx(example.ceiling(0.2)) and ceiling.upper == pytest.approx(30.157, rel=1e-4)
    assert "the individual of b" in ceiling.basis


def test_no_fu_or_no_individual_means_no_ceiling_and_the_person_sets_the_bound_with_a_reason():
    record = _cpf().get("elim.renal.gfr_fraction")
    assert plan_ceiling(_read(["iv-1"]), ("iv-1",), _cpf(fu=None)) is None                 # no fu
    assert plan_ceiling(None, ("iv-1",), _cpf()) is None                                   # not read
    assert plan_ceiling(_read(["iv-1"]), ("iv-1", "po-1"), _cpf()) is None                 # the studies changed since
    assert plan_ceiling(_read(["iv-1"], problems=("po-1: not built",)), ("iv-1",), _cpf()) is None
    # a software fixture's numbers are never PBPK evidence (CLAUDE.md)
    assert plan_ceiling(_read(["iv-1"], engine_kind="software-fixture"), ("iv-1",), _cpf()) is None
    proposal = proposed_bounds(record)
    assert proposal.lower is None and proposal.note == NO_CEILING


def test_a_fitted_fu_takes_the_highest_fu_it_may_reach():
    """T37 review: when fu itself may be fitted, the ceiling takes its upper bound, so renal clearance stays below renal
    plasma flow wherever the fit leaves fu."""
    cpf = _cpf(fu=0.4)
    at_start = plan_ceiling(_read(["iv-1"]), ("iv-1",), cpf)
    fitted = plan_ceiling(_read(["iv-1"]), ("iv-1",), cpf, fu_upper=0.8)
    assert fitted.upper == pytest.approx(at_start.upper / 2, rel=1e-5) and "fu 0.8" in fitted.basis
    assert plan_ceiling(_read(["iv-1"]), ("iv-1",), cpf, fu_upper=3.0).upper == pytest.approx(at_start.upper * 0.4, rel=1e-5)  # fu ≤ 1


def test_a_gfr_fraction_in_another_unit_gets_no_ceiling():
    record = ParameterRecord(id="elim.renal.gfr_fraction", value=425.0, unit="%", status=ParameterStatus.FIXED,
                             provenance=PROV)
    from modeler_project.estimation import Ceiling

    proposal = proposed_bounds(record, Ceiling(6.96, "x"))
    assert proposal.lower is None and "this value is in %" in proposal.note
    from modeler_project.estimation import fit_findings

    assert "fit-ceiling" not in [r for _, r, _ in fit_findings(record, 100.0, 800.0, Ceiling(6.96, "x"))]   # % vs –


def test_a_computed_ceiling_replaces_the_registry_s_physical_bound_of_10():
    """T42 (owner, 2026-12-09): where a ceiling is computed it is the check; the registry's [0, 10] is only the fallback.
    fu 0.2 on the metformin individual sets a ceiling of about 35, so a fit up to 20 is allowed and not clipped to 10."""
    from modeler_project.estimation import fit_findings

    cpf = _cpf(gfr_fraction=4.25, fu=0.2)
    record = cpf.get("elim.renal.gfr_fraction")
    ceiling = plan_ceiling(_read(["iv-1"]), ("iv-1",), cpf)
    assert ceiling.upper == pytest.approx(34.778, rel=1e-4)
    assert fit_findings(record, 0.0, 20.0, ceiling) == []
    proposal = proposed_bounds(record, ceiling)
    assert (proposal.lower, proposal.upper) == (0.0, pytest.approx(34.778, rel=1e-4)) and "clipped" not in proposal.note
    # above the ceiling: one error, the ceiling's (not also the registry's 10)
    assert [r for _, r, _ in fit_findings(record, 0.0, 40.0, ceiling)] == ["fit-ceiling"]


def test_without_a_ceiling_the_registry_s_bound_of_10_still_refuses_12():
    from modeler_project.estimation import fit_findings

    record = _cpf(fu=0.2).get("elim.renal.gfr_fraction")
    assert [(s, r) for s, r, _ in fit_findings(record, 0.0, 12.0)] == [("error", "fit-plausible")]
    assert [(s, r) for s, r, _ in fit_findings(record, 0.0, 12.0, None)] == [("error", "fit-plausible")]


def test_metformin_s_ceiling_below_10_is_unchanged():
    from modeler_project.estimation import fit_findings

    ceiling = plan_ceiling(_read(["iv-1"]), ("iv-1",), _cpf())
    record = _cpf().get("elim.renal.gfr_fraction")
    assert ceiling.upper == pytest.approx(6.96, abs=0.01)
    assert proposed_bounds(record, ceiling).upper == pytest.approx(6.9555, rel=1e-4)
    assert [r for _, r, _ in fit_findings(record, 0.0, 8.0, ceiling)] == ["fit-ceiling"]
    assert fit_findings(record, 0.0, 6.9, ceiling) == []


# --- T44: the evidence check and the cross-check use the same ceiling ------------------------------------------------


def _sourced(value: float):
    from modeler_project.evidence import EvidenceItem, SourceRef, SourceType

    return EvidenceItem(id="ev-t44", target="elim.renal.gfr_fraction", value=value, unit="", source_type=SourceType.PUBLICATION,
                        source=SourceRef(title="a secreted drug's renal clearance"), quote=f"GFR fraction {value}")


def _outside(item) -> list[str]:
    return [f for f in item.flags if f.startswith("outside_physical_range")]


def test_a_sourced_gfr_fraction_below_the_computed_ceiling_is_not_outside_the_physical_range():
    from modeler_project.evidence import assess

    ceiling = plan_ceiling(_read(["iv-1"]), ("iv-1",), _cpf(fu=0.2))
    assert ceiling is not None and ceiling.upper == pytest.approx(34.78, rel=1e-3)   # 1 / (0.144 × 0.2)
    assert not _outside(assess(_sourced(15), gfr_ceiling=ceiling.upper))
    (above,) = _outside(assess(_sourced(40), gfr_ceiling=ceiling.upper))
    assert above.startswith("outside_physical_range above 0, at most 34.7")
    # no ceiling computed: the registry's [0, 10] is the fallback, and 15 is still flagged
    assert _outside(assess(_sourced(15))) == ["outside_physical_range above 0, at most 10"]


def test_metformin_s_gfr_fraction_is_unchanged_by_its_ceiling():
    from modeler_project.evidence import assess

    ceiling = plan_ceiling(_read(["iv-1"]), ("iv-1",), _cpf())                  # fu 1 -> about 6.96
    assert ceiling is not None
    assert not _outside(assess(_sourced(4.25), gfr_ceiling=ceiling.upper)) and not _outside(assess(_sourced(4.25)))


def test_a_proposal_is_checked_against_the_plan_s_ceiling(tmp_path):
    from modeler_project import FileProjectStore, Workspace
    from modeler_project.evidence_register import propose
    from modeler_project.plan import workspace_gfr_ceiling

    ws = Workspace(FileProjectStore(tmp_path), "t", "p")
    assert workspace_gfr_ceiling(ws) is None                                   # no plan, no CPF: the fallback
    assert _outside(propose(ws, _sourced(15), actor="a")) == ["outside_physical_range above 0, at most 10"]
