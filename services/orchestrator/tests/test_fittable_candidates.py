"""Only propose fit candidates this CPF can actually fit (moved from pbpk-domain's CPF tests in phase 8c, so the domain's
tests no longer reach into the orchestrator)."""

from __future__ import annotations

from modeler_orchestrator.campaign_activities import _fittable_candidates
from pbpk_domain.cpf.models import CPF, EngineBinding, FitPolicy, ParameterRecord, ParameterStatus, Provenance


def test_fit_candidates_are_filtered_to_what_the_cpf_can_fit():
    """A hepatic-enzyme candidate on a renally cleared compound resolves to nothing, so offering it would
    burn a round on a no-op and can exhaust the budget before the candidate that works is tried."""
    prov = Provenance(source_type="measured", reference="x")
    cpf = CPF(compound="Renal", parameters=(
        ParameterRecord(id="phys.mw", value=225.2, unit="g/mol", status=ParameterStatus.FIXED, provenance=prov),
        ParameterRecord(id="phys.logp", value=-1.5, unit="Log Units", status=ParameterStatus.FIXED, provenance=prov,
                        fit_policy=FitPolicy(stage=("S1",), lower=-3.0, upper=0.0)),
        ParameterRecord(id="bind.fu", value=0.85, status=ParameterStatus.FIXED, provenance=prov),  # no bounds
        ParameterRecord(id="phys.solubility.ref", value=1.3, unit="mg/ml", status=ParameterStatus.FIXED,
                        provenance=prov, fit_policy=FitPolicy(stage=("S2",), lower=1.3, upper=130.0)),
        ParameterRecord(id="elim.renal.gfr_fraction", value=1.0, status=ParameterStatus.FIXED, provenance=prov,
                        engine_binding=EngineBinding(building_block="Compound", parameter="GFR fraction",
                                                     process="GlomerularFiltration", data_source="Literature"),
                        fit_policy=FitPolicy(stage=("S1",), lower=0.0, upper=3.0)),
    ))
    candidates = ("elim.hepatic.{enzyme}.clspec", "phys.logp", "elim.renal.gfr_fraction",
                  "perm.cellular", "bind.fu", "phys.solubility.ref")

    usable = _fittable_candidates(cpf, candidates, "S1")

    assert "elim.renal.gfr_fraction" in usable and "phys.logp" in usable
    assert "elim.hepatic.{enzyme}.clspec" not in usable   # no such parameter in this CPF
    assert "perm.cellular" not in usable                  # absent
    assert "bind.fu" not in usable                        # present but has no bounds to fit within
    assert "phys.solubility.ref" not in usable            # fittable, but only at S2


def test_a_permeability_pk_sim_calculates_is_fittable_and_offered_at_s2():
    """T1 (2026-12-06): a Data-room project whose client gives no permeability reached S2 with perm.intestinal "not
    fittable in this CPF" and escalated. PK-Sim's calculated value is the start (a DERIVED record with no value of ours,
    bounded by MS-01's default), so S2 keeps it and its diagnosis offers it."""
    from pbpk_domain.campaign.map import STAGE_PLAN
    from pbpk_domain.diagnostics import StudyResidual, diagnose

    prov = Provenance(source_type="measured", reference="x")
    cpf = CPF(compound="Metformin", parameters=(
        ParameterRecord(id="phys.mw", value=129.16, unit="g/mol", status=ParameterStatus.FIXED, provenance=prov),
        ParameterRecord(id="phys.logp", value=-1.4, unit="Log Units", status=ParameterStatus.FIXED, provenance=prov),
        ParameterRecord(id="perm.intestinal", unit="cm/min", status=ParameterStatus.DERIVED,
                        provenance=Provenance(source_type="calculated", reference="PK-Sim calculated"),
                        fit_policy=FitPolicy(stage=("S2",), lower=1e-7, upper=1e-2, scale="log")),
    ))
    usable = _fittable_candidates(cpf, STAGE_PLAN["S2"]["fit_candidates"], "S2")
    assert usable == ("perm.intestinal",)
    under = StudyResidual(study_id="po", role="fitting", route="oral", dose_mg=500, observed_auc=200, auc_ratio=0.15)
    found = diagnose([under], stage="S2", stage_candidates=usable)
    assert "fit perm.intestinal" in found.permitted_actions and not found.escalate


def test_s2_offers_elimination_only_where_the_signed_cpf_lets_s2_fit_it():
    """T1c: S2's candidates are MS-01's plus each elimination token the signed CPF's fit policies allow at S2 (the
    plan's switch, signed with the MAP); without it S2 fits no clearance."""
    from modeler_orchestrator.campaign_activities import _stage_candidates

    prov = Provenance(source_type="measured", reference="x")
    gfr = EngineBinding(building_block="Compound", parameter="GFR fraction", process="GlomerularFiltration", data_source="Literature")

    def cpf(stages):
        return CPF(compound="Metformin", parameters=(
            ParameterRecord(id="phys.mw", value=129.16, unit="g/mol", status=ParameterStatus.FIXED, provenance=prov),
            ParameterRecord(id="elim.renal.gfr_fraction", value=2.0, status=ParameterStatus.FIXED, provenance=prov,
                            engine_binding=gfr, fit_policy=FitPolicy(stage=stages, lower=0.0, upper=3.0)),
        ))

    assert "elim.renal.gfr_fraction" not in _stage_candidates("S2", cpf(("S1",)))
    on = _stage_candidates("S2", cpf(("S1", "S2")))
    assert "elim.renal.gfr_fraction" in on and "perm.intestinal" in on
    assert "elim.hepatic.{enzyme}.clspec" not in on      # no such parameter allowed at S2 in this CPF
    assert _stage_candidates("S1", cpf(("S1",))) == _stage_candidates("S1", None)
