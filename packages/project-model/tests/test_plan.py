"""T-50: the model plan — MS-01 default exactly as generate_map, every §3.3 rule on the canvas, locks, diff, MAP."""

from __future__ import annotations

from pathlib import Path

import pytest

from modeler_project.brief import FieldRecord
from modeler_project.plan import (
    PlanError,
    Structure,
    acknowledge,
    add_proposal,
    blocking,
    build_default,
    campaign_cpf,
    decide_proposal,
    default_fit_limitation,
    default_map,
    diff,
    hold_fixed,
    kidney_lines,
    map_from_plan,
    place,
    rebase,
    release,
    set_fit,
    set_structure,
    slot_limitations,
    unlock,
    validate,
    with_kidney,
)
from pbpk_domain.campaign.map import MapRiskAssessment
from pbpk_domain.cpf.models import (
    CPF,
    EngineBinding,
    FitPolicy,
    ParameterRecord,
    ParameterStatus,
    Plausibility,
    Provenance,
    Scale,
)

pytestmark = pytest.mark.req("T-50")
PROV = Provenance(source_type="Publication", reference="review")


def _compound() -> CPF:
    """The compound's own values, no intestinal permeability."""
    def r(pid, value, unit=None, binding=None):
        return ParameterRecord(id=pid, value=value, unit=unit, status=ParameterStatus.FIXED, provenance=PROV, engine_binding=binding)

    return CPF(compound="Renaldrug", parameters=(
        r("phys.mw", 225.2, "g/mol"), r("phys.logp", -1.56, "Log Units"), r("bind.fu", 0.85),
        r("phys.solubility.ref", 1.3, "mg/ml"), r("phys.pka.base.0", 2.3),
        r("elim.renal.gfr_fraction", 1.0, binding=EngineBinding(building_block="Compound", process="GlomerularFiltration",
                                                                parameter="GFR fraction", data_source="Literature"))))


RECORDED_KIDNEYS = (Path(__file__).resolve().parents[3] / "services" / "orchestrator" / "tests" / "fixtures" / "engine"
                    / "kidney-parameters-2026-12-08" / "kidney-parameters.json")


def _read(plan, engine_kind: str = "pksim"):
    """The plan with every study's simulated individual read from PK-Sim (T37): the OSP metformin model's individual as
    PK-Sim built it (the recorded engine output), for each study."""
    import json

    from modeler_project.estimation import KidneyRead
    from pbpk_domain.kidney import readings

    raw = json.loads(RECORDED_KIDNEYS.read_text(encoding="utf-8"))
    (metformin,), problems = readings({"m": raw["snapshot-iv 1000 mg, Sirtori 1978, n=5.pkml"]})
    assert not problems
    ids = tuple(s.study_id for s in plan.studies)
    return with_kidney(plan, KidneyRead(studies=ids, individuals={sid: metformin for sid in ids}, engine_kind=engine_kind,
                                        engine="modeler-engine:ospsuite-12.4.4", read_at="2026-12-08T00:00:00Z"))


def _cpf() -> CPF:
    """With PK-Sim's calculated permeability, as Inputs assembles it when no one gives one (T1a); without it the MAP
    check refuses an oral project (T11)."""
    from modeler_project.inputs import calculated_permeability

    base = _compound()
    return CPF(compound=base.compound, parameters=(*base.parameters, calculated_permeability()))


def _row(sid, route="oral", dose=10.0, food="fasted", *, profile=True, **extra):
    row = {"study_id": sid, "n": 12, "route": route, "dose_mg": dose, "formulation": "solution", "food_state": food,
           "n_timepoints": 6, "origin": "LITERATURE", "evaluable": profile, "design": "SD",
           **({"infusion_time_min": 60} if route == "iv_infusion" else {}), **extra}
    if profile:
        row["profile"] = {"times": [0.5, 1, 2, 4, 8, 12], "values": [5, 9, 7, 4, 1, 0.3], "time_unit": "h", "unit": "µmol/l"}
    return row


ROWS = [_row("iv-1", "iv_infusion", 250), _row("iv-2", "iv_infusion", 500), _row("po-10", dose=10), _row("po-50", dose=50),
        _row("po-100", dose=100), _row("po-100b", dose=100), _row("fed-50", food="fed", dose=50), _row("fed-100", food="fed", dose=100)]


def test_the_default_plan_is_ms01_and_its_map_equals_generate_map_on_its_campaign_cpf():
    cpf, structure = _cpf(), Structure(model_risk="medium")
    plan = build_default(cpf, ROWS, structure)
    roles = {s: p.role for s, p in plan.placements.items()}
    assert roles["iv-1"] == "S1" and roles["iv-2"] == "S5" and roles["po-10"] == "S2" and roles["po-100"] in ("S2", "S5")
    assert sum(r == "S3" for r in roles.values()) == 1 and plan.fit_candidates["S1"] and plan.budgets["S1"] == 5760 and plan.budgets["SJ"] == 4320  # 20 % and 15 % of 8 h
    assert not blocking(validate(plan, cpf, ROWS))
    # the campaign CPF bounds MS-01's candidates by MS-01's defaults (D-37), and the MAP says so in its limitations
    # with no target set, the default applies (the owner, 2026-11-06)
    expected, _ = default_map(campaign_cpf(plan, cpf), ROWS, structure, internal_target_pe=10.0)
    doc = map_from_plan(plan, cpf, ROWS)
    assert doc.split_limitations == (*expected.split_limitations, *default_fit_limitation(plan, cpf),
                                     *kidney_lines(plan, cpf), *slot_limitations(plan, cpf, ROWS))
    assert doc.model_copy(update={"split_limitations": expected.split_limitations}).content_sha256() == expected.content_sha256()


def test_ms01_candidates_are_fitted_within_ms01_defaults_unless_a_person_holds_them_fixed():
    """D-37: every MS-01 fit candidate a person neither estimates nor holds fixed gets MS-01 §2.2's default bounds and
    scale as its fit policy at the stages it is a candidate at, so the diagnosis may fit it there."""
    cpf, structure = _cpf(), Structure(model_risk="medium")
    plan = build_default(cpf, ROWS, structure)
    run = campaign_cpf(plan, cpf)
    assert run.get("phys.logp").fit_policy == FitPolicy(stage=("S1",), lower=-3.06, upper=-0.06, scale=Scale.LINEAR)  # ±1.5
    assert run.get("phys.solubility.ref").fit_policy == FitPolicy(stage=("S2",), lower=1.3, upper=130, scale=Scale.LOG)
    assert run.get("bind.fu").fit_policy is None        # a measured fu: MS-01 §2.2 keeps it fixed
    assert run.get("phys.mw").fit_policy is None        # not a candidate
    doc = map_from_plan(plan, cpf, ROWS)
    logp = next(p for p in doc.cpf_parameters if p.id == "phys.logp")
    assert logp.fittable_stages == ("S1",) and logp.bounds is not None and logp.bounds.lower == -3.06
    assert any("D-37" in line and "phys.logp in S1 [-3.06, -0.06] linear" in line and "UNVERIFIED" in line
               for line in doc.split_limitations)
    # held fixed: no fit policy; the diff and the MAP's rationale say who and why
    held = hold_fixed(plan, "phys.logp", by="u", reason="logP measured twice; keep it")
    assert campaign_cpf(held, cpf).get("phys.logp").fit_policy is None
    assert {"kind": "fit", "target": "phys.logp", "from": "MS-01 default", "to": "held fixed", "by": "u",
            "reason": "logP measured twice; keep it", "status": "APPLIED"} in diff(held)
    assert any("Plan change: phys.logp MS-01 default → held fixed by u" in r for r in map_from_plan(held, cpf, ROWS).split_rationale)
    with pytest.raises(PlanError, match="not an MS-01 fit candidate"):
        hold_fixed(plan, "phys.mw", by="u", reason="x")
    assert release(held, "phys.logp").held_fixed == {}
    # the hold survives a rebase while it is still a candidate
    assert set(rebase(held, build_default(cpf, ROWS, structure)).held_fixed) == {"phys.logp"}
    # a person's fit replaces the hold; taking the fit back leaves MS-01's default again
    fitted = set_fit(held, "phys.logp", {"stages": ("S1",), "lower": -2.5, "upper": -0.5, "scale": "linear"}, by="u",
                     reason="narrower than MS-01")
    assert not fitted.held_fixed and campaign_cpf(fitted, cpf).get("phys.logp").fit_policy.lower == -2.5
    unfitted = set_fit(fitted, "phys.logp", None, by="u", reason="back")
    assert campaign_cpf(unfitted, cpf).get("phys.logp").fit_policy.lower == -3.06
    # holding a candidate with a person's fit removes that fit
    assert "phys.logp" not in hold_fixed(fitted, "phys.logp", by="u", reason="fixed after all").fits
    # a candidate the CPF already bounds keeps its own range
    bounded = cpf.model_copy(update={"parameters": tuple(
        r.model_copy(update={"plausibility": Plausibility(lower=-2, upper=0, source="SME")}) if r.id == "phys.logp" else r
        for r in cpf.parameters)})
    assert campaign_cpf(plan, bounded).get("phys.logp").fit_policy is None


def test_every_ms01_rule_is_enforced_on_the_canvas():
    cpf = _cpf()
    rows = [*ROWS, _row("ddi-itra", dose=50, co_medication="itraconazole"), _row("nca-only", dose=50, profile=False)]
    plan = build_default(cpf, rows, Structure(model_risk="medium"))

    def errors(p):
        return {(v.rule, v.target) for v in validate(p, cpf, rows) if v.severity == "error"}

    with pytest.raises(PlanError, match="reason"):
        place(plan, "po-10", "S5", by="u", reason=" ")
    assert ("rule-4", "ddi-itra") in errors(place(plan, "ddi-itra", "S2", by="u", reason="try"))       # rule 4
    assert ("stage", "iv-2") in errors(place(plan, "iv-2", "S2", by="u", reason="try"))               # IV trains S1
    assert ("profile", "nca-only") in errors(place(plan, "nca-only", "S2", by="u", reason="try"))     # NCA only
    assert ("rule-4", "po-50") in errors(place(plan, "po-50", "S6", by="u", reason="try"))            # core study in S6
    food = build_default(cpf, rows, Structure(model_risk="medium", food_effect_in_question=True))
    assert ("rule-5", "fed-50") in errors(place(food, "fed-50", "S3", by="u", reason="try"))           # rule 5
    # removing the only trained IV study asks for an acknowledged consequence (rule 1, decision tree §6.1)
    no_iv = place(place(plan, "iv-1", "S5", by="u", reason="keep both IV external"), "iv-2", "S5", by="u", reason="same")
    warning = next(v for v in validate(no_iv, cpf, rows) if v.rule == "rule-1" and v.target == "S1")
    assert warning in blocking(validate(no_iv, cpf, rows))
    with pytest.raises(PlanError, match="open rule violations"):
        map_from_plan(no_iv, cpf, rows)
    # external coverage (rule 3): every fasted oral study trained leaves no external fasted study
    all_in = plan
    for sid in ("po-10", "po-50", "po-100", "po-100b"):
        all_in = place(all_in, sid, "S2", by="u", reason="use every dose level")
    assert any(v.rule == "rule-3" and v.target == "fasted oral" for v in validate(all_in, cpf, rows))
    # acknowledged warnings no longer block, and travel into the MAP's limitations with their reason
    acked = no_iv
    for v in blocking(validate(no_iv, cpf, rows)):
        assert v.severity == "warning"
        acked = acknowledge(acked, v.id, by="u", reason="IV data are for validation only in this project")
    doc = map_from_plan(acked, cpf, rows)
    assert any("Plan change: iv-1 S1 → S5 by u: keep both IV external" in r for r in doc.split_rationale)
    assert any("acknowledged: IV data are for validation only" in lim for lim in doc.split_limitations)
    assert not any(sc.stage == "S1" for sc in doc.scenarios)


def test_a_persons_choices_are_locked_against_agent_passes_and_rebases():
    cpf = _cpf()
    plan = place(build_default(cpf, ROWS, Structure(model_risk="medium")), "po-10", "S5", by="u", reason="keep the low dose external")
    assert plan.placements["po-10"].userLocked and plan.study("po-10").default_role == "S2"
    plan, answer = add_proposal(plan, "role", "po-10", {"role": "S2"}, reason="more training data", by="agent:a5")
    assert answer.startswith("REFUSED") and "placed by a person" in answer
    plan, answer = add_proposal(plan, "role", "fed-100", {"role": "S5"}, reason="keep fed external", by="agent:a5")
    pending = [d for d in diff(plan) if d["status"] == "PENDING"]
    assert answer.startswith("PROPOSED") and pending[0]["target"] == "fed-100" and pending[0]["reason"] == "keep fed external"
    plan = decide_proposal(plan, answer.split()[1], accept=False, by="u", reason="fed effect must be fitted")
    assert not [d for d in diff(plan) if d["status"] == "PENDING"]
    applied = [d for d in diff(plan) if d["status"] == "APPLIED"]
    assert applied == [{"kind": "role", "target": "po-10", "from": "S2", "to": "S5", "by": "u",
                        "reason": "keep the low dose external", "status": "APPLIED"}]
    # new data: the default is recomputed, the locked choice kept, the new study marked
    fresh = build_default(cpf, [*ROWS, _row("po-25", dose=25)], Structure(model_risk="medium"))
    rebased = rebase(plan, fresh)
    assert rebased.placements["po-10"].role == "S5" and rebased.study("po-25").new
    assert unlock(rebased, "po-10").placements["po-10"].role == rebased.study("po-10").default_role


def test_fit_choices_become_fit_policies_of_the_campaign_cpf():
    cpf = _cpf()
    plan = set_fit(build_default(cpf, ROWS, Structure(model_risk="medium")), "elim.renal.gfr_fraction",
                   {"stages": ("S1",), "lower": 0.1, "upper": 3.0, "scale": "log"}, by="u", reason="renal clearance uncertain")
    assert not blocking(validate(plan, cpf, ROWS))
    wider = set_fit(plan, "elim.renal.gfr_fraction", {"stages": ("S1",), "lower": 0.1, "upper": 10.0, "scale": "log"},
                    by="u", reason="wider")      # no ceiling read (T37): a person's bounds, with their reason
    assert not blocking(validate(wider, cpf, ROWS))
    # read from PK-Sim, the ceiling 1 / (FF × fu) = 6.96 / 0.85 = 8.18 refuses an upper bound of 10 (MS-01 v1.4 §2.2)
    assert [v.rule for v in blocking(validate(_read(wider), cpf, ROWS))] == ["fit-ceiling"]
    doc = map_from_plan(plan, cpf, ROWS)
    gfr = next(p for p in doc.cpf_parameters if p.id == "elim.renal.gfr_fraction")
    assert gfr.fittable_stages == ("S1",)
    bad = set_fit(plan, "phys.logp", {"stages": ("S4",), "lower": -3, "upper": 0}, by="u", reason="x")
    assert any(v.rule == "fit" and "S1–S3" in v.message for v in validate(bad, cpf, ROWS))


def test_a_group_of_estimated_parameters_reaches_the_campaign_cpf_and_is_signed_in_the_map():
    """PI-4 B2: a person fits estimated parameters as one, through one factor, with why and where their split comes
    from; the campaign CPF carries the group and the MAP signs it. The validator stops a group that cannot be fitted."""
    from modeler_project.plan import PlanError, acknowledge, set_group

    cpf = _cpf()
    plan = build_default(cpf, ROWS, Structure(model_risk="medium"))
    for pid in ("elim.renal.gfr_fraction", "phys.solubility.ref"):
        plan = set_fit(plan, pid, {"stages": ("S1",), "lower": 0.1, "upper": 3.0, "scale": "log"}, by="u", reason="uncertain")
    for v in blocking(validate(plan, cpf, ROWS)):      # the solubility's bounds and stage: said, and acknowledged
        plan = acknowledge(plan, v.id, by="u", reason="a test pair")
    grouped = set_group(plan, "pair", {"members": ("elim.renal.gfr_fraction", "phys.solubility.ref"),
                                      "split_source": "the review's ratio"}, by="u", reason="one IV profile")
    assert not blocking(validate(grouped, cpf, ROWS))
    [group] = campaign_cpf(grouped, cpf).fit_groups
    assert group.members == ("elim.renal.gfr_fraction", "phys.solubility.ref") and group.split_source == "the review's ratio"
    doc = map_from_plan(grouped, cpf, ROWS)
    assert [g.name for g in doc.fit_groups] == ["pair"] and doc.fit_groups[0].reason == "one IV profile"
    assert map_from_plan(plan, cpf, ROWS).fit_groups == ()
    with pytest.raises(PlanError, match="estimate phys.logp first"):
        set_group(plan, "other", {"members": ("phys.logp", "phys.solubility.ref"), "split_source": "x"}, by="u", reason="x")
    # a member estimated at another stage only: never fitted together, so the MAP cannot be signed
    apart = set_fit(grouped, "phys.solubility.ref", {"stages": ("S2",), "lower": 0.1, "upper": 3.0, "scale": "log"},
                    by="u", reason="oral")
    assert any(v.rule == "fit-group" and "common stage" in v.message for v in blocking(validate(apart, cpf, ROWS)))
    ungrouped = set_group(grouped, "pair", None, by="u", reason="separable after all")
    assert ungrouped.fit_groups == {} and campaign_cpf(ungrouped, cpf).fit_groups == ()


@pytest.mark.req("T-31")
def test_the_briefs_vbe_application_waits_for_the_persons_inputs_before_the_map():
    from modeler_project.plan import set_structure, structure_from_brief
    from pbpk_domain.campaign.map import MapApplication

    class Brief:  # the brief fields the structure reads here
        def value(self, key):
            return {"qoi.applications": ["APP-14 virtual bioequivalence"], "acceptance.tier": "medium"}.get(key)

        def get(self, key):  # the records (the M15 assessment reads the ratings' times)
            return FieldRecord(value=self.value(key))

    structure = structure_from_brief(Brief())  # type: ignore[arg-type]
    assert structure.applications == (MapApplication.pinned("vbe-crossover"),)  # started with no inputs, none invented
    cpf = _cpf()
    plan = build_default(cpf, ROWS, structure)
    named = [v.message for v in blocking(validate(plan, cpf, ROWS)) if v.rule == "application"]
    assert any("Intra-subject variability" in m and "never defaulted" in m for m in named)
    with pytest.raises(PlanError, match="Virtual trials: not given"):
        map_from_plan(plan, cpf, ROWS)

    inputs = {"test_formulation": "Test", "reference_formulation": "Ref", "n_subjects": 24, "n_trials": 100, "seed": 7,
              "pos_threshold": 0.8,
              "variability": [{"parameter": "Organism|Stomach|Gastric emptying time", "cv_percent": 30, "source": "cited"}]}
    given = set_structure(plan, "applications", [{"template": "vbe-crossover", "inputs": inputs}], by="u1", reason="design")
    assert [v.message for v in validate(given, cpf, ROWS) if v.rule == "application"] == [
        ("vbe-crossover: TEST formulation (a CPF formulation, form.{name}.*): 'Test' is not a CPF formulation (the CPF "
         "defines none)"),
        "vbe-crossover: Reference (RLD) formulation (a CPF formulation): 'Ref' is not a CPF formulation (the CPF defines none)"]
    tablets = tuple(ParameterRecord(id=f"form.{n}.weibull.t50", value=30.0, unit="min", status=ParameterStatus.FIXED,
                                    provenance=PROV) for n in ("Test", "Ref"))
    with_tablets = cpf.model_copy(update={"parameters": (*cpf.parameters, *tablets)})
    assert not [v for v in validate(given, with_tablets, ROWS) if v.rule == "application"]
    assert map_from_plan(given, with_tablets, ROWS).applications[0].inputs == inputs
    row = next(r for r in diff(given) if r["target"] == "applications")
    assert row["to"] == [f"vbe-crossover {structure.applications[0].template_version}"]
    with pytest.raises(PlanError, match="known analysis template"):
        set_structure(plan, "applications", [{"template": "no-such"}], by="u1", reason="x")


def test_the_model_risk_is_never_assumed_and_the_budget_is_the_persons():
    # ICH M15: the tier decides the acceptance criteria, so an unset one blocks the signature instead of defaulting to
    # medium. The campaign's time budget is a structure choice; MS-01's fractions split it across the stages.
    cpf = _cpf()
    unrated = build_default(cpf, ROWS, Structure())
    assert [v.rule for v in blocking(validate(unrated, cpf, ROWS))] == ["risk"]
    with pytest.raises(PlanError, match="model risk"):
        map_from_plan(unrated, cpf, ROWS)
    two_hours = build_default(cpf, ROWS, Structure(model_risk="high", campaign_budget_seconds=2 * 3600))
    doc = map_from_plan(two_hours, cpf, ROWS)
    assert doc.model_risk.value == "high"
    assert {p.stage: p.budget_seconds for p in doc.stage_plan}["S1"] == 1440  # 20 % of 2 h
    # a fit keeps 15 min of its stage's share in reserve: a budget that leaves S3 less is said at signing, not at run time
    fit = {"stages": ("S3",), "lower": 0.1, "upper": 10.0, "scale": "log"}
    short = set_fit(two_hours, "elim.renal.gfr_fraction", fit, by="u", reason="the tablet's exposure is uncertain")
    (warning,) = [v for v in validate(short, cpf, ROWS) if v.rule == "budget"]
    assert warning.target == "S3" and warning.severity == "warning" and "8 min of the 2 h budget" in warning.message
    assert "More than 3.6 h" in warning.message
    roomy = set_fit(build_default(cpf, ROWS, Structure(model_risk="high")), "elim.renal.gfr_fraction", fit, by="u", reason="x")
    assert not [v for v in validate(roomy, cpf, ROWS) if v.rule == "budget"]  # 8 h: S3 has 34 min


def test_a_fit_s_bounds_are_checked_against_ms01_and_plausibility_and_inverted_bounds_are_refused():
    """R4b (D-34): MS-01 §2.2's defaults may be narrowed, never widened beyond plausibility; a start value on a bound is
    inside the bounds; a measured fu, which MS-01 keeps fixed, is said when estimated."""
    cpf = _cpf()
    plan = build_default(cpf, ROWS, Structure(model_risk="medium"))
    fit = {"stages": ("S1",), "scale": "linear"}
    with pytest.raises(PlanError, match="must be below the upper bound"):
        set_fit(plan, "elim.renal.gfr_fraction", {**fit, "lower": 2.0, "upper": 0.5}, by="u", reason="r")
    on_bound = set_fit(plan, "elim.renal.gfr_fraction", {**fit, "lower": 0.0, "upper": 1.0}, by="u", reason="r")
    assert not [v for v in validate(on_bound, cpf, ROWS) if v.target == "elim.renal.gfr_fraction"]
    beyond = set_fit(plan, "elim.renal.gfr_fraction", {**fit, "lower": 0.0, "upper": 12.0}, by="u", reason="r")
    assert {v.rule for v in validate(beyond, cpf, ROWS) if v.target == "elim.renal.gfr_fraction"} == {"fit-plausible"}
    assert {v.rule for v in validate(_read(beyond), cpf, ROWS)
            if v.target == "elim.renal.gfr_fraction"} == {"fit-ceiling"}   # T42: the ceiling replaces the 10
    fu = set_fit(plan, "bind.fu", {**fit, "lower": 0.5, "upper": 1.0}, by="u", reason="r")
    assert [v.rule for v in validate(fu, cpf, ROWS) if v.target == "bind.fu"] == ["fit-fixed"]


def test_an_internal_target_must_be_stricter_than_the_tier_and_the_signed_map_carries_it():
    """MS-01 §8: a project may judge more strictly than its tier, never more loosely. At medium (1.5-fold) a ratio within
    ±t % stays inside [1/1.5, 1.5] only for t ≤ 33.3 %. The MAP records the target and the verdicts apply it (R4d), so it
    is a criterion, no longer a limitation."""
    from modeler_project.plan import map_limitations, set_structure, structure_from_brief
    from pbpk_domain.acceptance import loosest_internal_target

    class Brief:
        def value(self, key):
            return {"acceptance.tier": "medium", "acceptance.internal_target_pe": 20}.get(key)

        def get(self, key):  # the records (the M15 assessment reads the ratings' times)
            return FieldRecord(value=self.value(key))

    structure = structure_from_brief(Brief())  # type: ignore[arg-type]
    assert structure.internal_target_pe == 20 and loosest_internal_target("medium") == pytest.approx(100 / 3)
    cpf = _cpf()
    plan = build_default(cpf, ROWS, structure)
    assert not [v for v in validate(plan, cpf, ROWS) if v.rule == "target"]
    assert not any("Internal target" in line for line in map_limitations(plan, []))
    assert map_from_plan(plan, cpf, ROWS).acceptance.internal_target_pe == 20
    loose = set_structure(plan, "internal_target_pe", 40, by="u", reason="r")
    [target] = [v for v in validate(loose, cpf, ROWS) if v.rule == "target"]
    assert target.severity == "error" and "at most 33.3 %" in target.message
    high = set_structure(loose, "model_risk", "high", by="u", reason="r")
    assert "at most 20.0 %" in next(v.message for v in validate(high, cpf, ROWS) if v.rule == "target")


def test_the_default_internal_target_applies_where_no_one_set_one():
    """The owner, 2026-11-06: "apply the 10 % target automatically without saving". A target set on Start or on the plan
    wins; a person may say there is none (Start's NOT_APPLICABLE, or emptied on the plan); with no tier there is none."""
    from modeler_project.brief import FieldStatus, empty_brief
    from modeler_project.brief_ops import edit_field
    from modeler_project.plan import applied_internal_target, set_structure, structure_from_brief

    brief = empty_brief("Drugol", by="u")
    assert applied_internal_target(structure_from_brief(brief)) == (None, "none")          # no tier yet
    brief = edit_field(brief, "acceptance.tier", value="high", status=FieldStatus.EDITED, by="u")
    assert applied_internal_target(structure_from_brief(brief)) == (10.0, "default")
    stated = edit_field(brief, "acceptance.internal_target_pe", value=15, status=FieldStatus.EDITED, by="u")
    assert applied_internal_target(structure_from_brief(stated)) == (15.0, "set")
    none = edit_field(brief, "acceptance.internal_target_pe", status=FieldStatus.NOT_APPLICABLE, by="u")
    assert applied_internal_target(structure_from_brief(none)) == (None, "none")
    back = edit_field(none, "acceptance.internal_target_pe", status=FieldStatus.MISSING, by="u")
    assert applied_internal_target(structure_from_brief(back)) == (10.0, "default")
    # a tier set on the plan gets the default too; the MAP records it; emptied on the plan, there is none
    cpf = _cpf()
    plan = set_structure(build_default(cpf, ROWS, structure_from_brief(empty_brief("Drugol", by="u"))), "model_risk", "medium",
                         by="u", reason="r")
    assert applied_internal_target(plan.structure) == (10.0, "default")
    assert map_from_plan(plan, cpf, ROWS).acceptance.internal_target_pe == 10.0
    emptied = set_structure(plan, "internal_target_pe", None, by="u", reason="the tier alone")
    assert applied_internal_target(emptied.structure) == (None, "none")
    assert map_from_plan(emptied, cpf, ROWS).acceptance.internal_target_pe is None


def test_applications_the_campaign_cannot_run_are_said_at_signing_and_named_among_the_limitations():
    """R4c (owner 2026-10-19): an application S6 does not run is a warning at signing; acknowledged, the MAP names it as
    a limitation. A VBE crossover needs two subjects per trial, and each of its problems is its own line."""
    from modeler_project.plan import acknowledge, map_limitations, set_structure, structure_from_brief

    class Brief:
        def value(self, key):
            return {"qoi.applications": ["APP-01 model build and verification", "APP-03 enzyme DDI", "APP-12 food effect",
                                         "APP-14 virtual bioequivalence"], "acceptance.tier": "medium"}.get(key)

        def get(self, key):  # the records (the M15 assessment reads the ratings' times)
            return FieldRecord(value=self.value(key))

    structure = structure_from_brief(Brief())  # type: ignore[arg-type]
    assert structure.application_codes == ("APP-01", "APP-03", "APP-12", "APP-14")
    cpf = _cpf()
    plan = build_default(cpf, ROWS, structure)
    unsupported = {v.target: v for v in validate(plan, cpf, ROWS) if v.rule == "application-unsupported"}
    assert set(unsupported) == {"APP-03", "APP-12"}                      # APP-01: the campaign; APP-14: S6 runs it
    assert unsupported["APP-03"].severity == "warning"
    assert unsupported["APP-03"].message.startswith("APP-03 enzyme DDI: not supported yet — S6 runs no DDI template")
    assert unsupported["APP-12"].message.startswith("APP-12 food effect: partly supported — fed studies are judged at S5")
    acknowledged = acknowledge(plan, unsupported["APP-03"].id, by="u1", reason="the DDI question is answered elsewhere")
    lines = map_limitations(acknowledged, validate(acknowledged, cpf, ROWS))
    assert any(line.startswith("APP-03 enzyme DDI: not supported yet") and "answered elsewhere" in line for line in lines)

    ids = [v.id for v in validate(plan, cpf, ROWS) if v.rule == "application"]
    assert len(ids) > 1 and len(ids) == len(set(ids))                    # one id per problem, never shared
    one = {"test_formulation": "Test", "reference_formulation": "Ref", "n_subjects": 1, "n_trials": 100, "seed": 7,
           "pos_threshold": 0.8, "variability": [{"parameter": "Organism|Lumen|Stomach|Gastric emptying time",
                                                  "cv_percent": 30, "source": "cited"}]}
    tablets = tuple(ParameterRecord(id=f"form.{n}.weibull.t50", value=30.0, unit="min", status=ParameterStatus.FIXED,
                                    provenance=PROV) for n in ("Test", "Ref"))
    with_tablets = cpf.model_copy(update={"parameters": (*cpf.parameters, *tablets)})
    single = set_structure(plan, "applications", [{"template": "vbe-crossover", "inputs": one}], by="u1", reason="design")
    assert [v.message for v in validate(single, with_tablets, ROWS) if v.rule == "application"] == [
        ("vbe-crossover: Subjects per trial: at least 2 (a crossover's 90 % confidence interval needs two subjects; the "
         "engine refuses fewer)")]


def test_the_signed_map_carries_starts_m15_assessment_and_says_what_a_log_scale_does():
    # the owner's items 5 and 2 of 2026-11-02: why each rating is what it is, under the MAP's hash; and a log-scaled fit
    # said for what it is today (docs/plans/2026-11-02-log-scale-review.md)
    from modeler_project.brief import FieldStatus, empty_brief
    from modeler_project.brief_ops import agent_set, edit_field
    from modeler_project.plan import structure_from_brief

    brief = empty_brief("Drugol", by="u")
    brief = agent_set(brief, "m15.influence_suggested", value="medium", unit=None, citations=(), status=FieldStatus.DRAFTED,
                      confidence=None, by="agent:a1")
    brief = agent_set(brief, "m15.consequence", value="a wrong dose harms patients", unit=None, citations=(),
                      status=FieldStatus.DRAFTED, confidence=None, by="agent:a1")    # a draft no person confirmed
    for path, value in (("m15.influence_rating", "high"), ("m15.consequence_rating", "high"), ("acceptance.tier", "high"),
                        ("m15.influence", "the model alone sets the paediatric dose"),
                        ("m15.influence_differs", "no clinical study confirms the dose")):
        brief = edit_field(brief, path, value=value, status=FieldStatus.EDITED, by="u")
    cpf = _cpf()
    plan = build_default(cpf, ROWS, structure_from_brief(brief))
    doc = map_from_plan(plan, cpf, ROWS)
    assert doc.risk_assessment == MapRiskAssessment(
        influence="high", influence_why="the model alone sets the paediatric dose", consequence="high",
        consequence_why="",                                                   # an unconfirmed draft is not signed
        kept_against_suggestion=(("influence rated high; the intake agent suggested medium; kept because no clinical "
                                  "study confirms the dose"),))
    assert doc.content_sha256() != doc.model_copy(update={"risk_assessment": None}).content_sha256()
    # a log scale is what the engine does since PI-4 B1b (it optimises log(value)): no longer a limitation of the MAP
    assert any(r.fit_policy and r.fit_policy.scale.value == "log" for r in campaign_cpf(plan, cpf).parameters)
    assert not any("log scale" in line for line in doc.split_limitations)
    assert structure_from_brief(None).risk_assessment is None                # no Start: none, and the hash as before


@pytest.mark.req("T-50")
def test_structure_reads_the_codes_recorded_as_on_start():
    from modeler_intake.room_specs import QuestionCard
    from modeler_project.brief import FieldStatus, empty_brief
    from modeler_project.brief_ops import edit_field
    from modeler_project.plan import structure_from_brief
    from modeler_project.room_basis import RoomBasis

    basis = RoomBasis(card=QuestionCard(question="Effect of food on the drug"), confirmed=True,
                      applications=("as-on-start:APP-05+APP-12",), applications_chosen=True)
    assert basis.codes == ("APP-05", "APP-12")
    brief = edit_field(empty_brief("Exampleamide", by="u1"), "qoi.applications", value=["APP-05", "APP-12"],
                       status=FieldStatus.EDITED, by="u1")
    structure = structure_from_brief(brief, room=basis).model_copy(update={"model_risk": "medium"})
    assert structure.room_applications == structure.application_codes == ("APP-05", "APP-12")
    cpf = _cpf()
    assert not [v for v in validate(build_default(cpf, ROWS, structure), cpf, ROWS) if v.rule == "room-applications"]


@pytest.mark.req("T-50")
def test_the_basis_of_an_as_on_start_choice_holds_exactly_its_codes():
    """The note §3.4: the room's chosen `as-on-start:<codes>` is read from an assembled room (`basis_from_view`, so
    `_card_part`'s as-on-start branch runs) as exactly Start's codes, labelled with their brief labels, not as the room
    applications the codes cover (APP-12 alone would give `food_effect`, and APP-05 has no room application)."""
    from modeler_intake.room_specs import QuestionCard
    from modeler_project.dataroom.checklist import applications_decision
    from modeler_project.dataroom.model import DataRoomView
    from modeler_project.room_basis import basis_from_view

    card = QuestionCard(question="Effect of food on the drug")
    kept = {"applications": {"id": "applications", "chosen": "as-on-start:APP-05+APP-12", "reason": "kept Start's value",
                             "by": "u1", "at": "t1"}}
    view = DataRoomView(rules="", question=card, question_confirmed=True, decisions=(applications_decision(card, kept),))
    basis = basis_from_view(view)
    assert basis is not None and basis.applications_chosen
    assert basis.applications == ("as-on-start:APP-05+APP-12",)
    assert basis.codes == ("APP-05", "APP-12")
    assert basis.application_labels == ("APP-05 pharmacogenomics", "APP-12 food effect")


def test_the_map_lets_s2_fit_a_permeability_pk_sim_calculates_within_ms01_bounds():
    """T1a (the owner's decision 2026-12-06): with no permeability from the client, S2 may fit PK-Sim's calculated one
    within MS-01 §2.2's default [1e-7, 1e-2] cm/min; it starts from the value PK-Sim calculates."""
    from modeler_project.inputs import calculated_permeability

    base = _compound()
    cpf = CPF(compound=base.compound, parameters=(*base.parameters, calculated_permeability()))
    plan = build_default(cpf, ROWS, Structure(model_risk="medium"))
    assert "perm.intestinal" in plan.fit_candidates.get("S2", ())
    policy = campaign_cpf(plan, cpf).get("perm.intestinal").fit_policy
    assert policy == FitPolicy(stage=("S2",), lower=1e-7, upper=1e-2, scale=Scale.LOG)


def test_a_person_may_narrow_the_calculated_permeability_and_the_review_shows_it():
    """T1a review: the calculated permeability (no start of ours) may be fitted with a person's own bounds, and the
    estimation table shows it with MS-01's default, so the person signing sees what S2 may fit."""
    from modeler_project.inputs import calculated_permeability
    from modeler_project.review import estimation_rows

    base = _compound()
    cpf = CPF(compound=base.compound, parameters=(*base.parameters, calculated_permeability()))
    plan = set_fit(build_default(cpf, ROWS, Structure(model_risk="medium")), "perm.intestinal",
                   {"stages": ("S2",), "lower": 1e-6, "upper": 1e-3, "scale": "log"}, by="u", reason="BCS III, narrower")
    assert not blocking(validate(plan, cpf, ROWS))
    assert campaign_cpf(plan, cpf).get("perm.intestinal").fit_policy.lower == 1e-6
    row = next(r for r in estimation_rows(build_default(cpf, ROWS, Structure(model_risk="medium")), cpf, [])
               if r["id"] == "perm.intestinal")
    assert (row["value"], row["status"]) == (None, "DERIVED")
    assert row["diagnosis_may_fit"] == {"stages": ["S2"], "lower": 1e-7, "upper": 1e-2, "scale": "log"}


ORAL_ONLY = [r for r in ROWS if r["route"] != "iv_infusion"]


def test_s2_fits_no_clearance_after_iv_disposition_unless_a_person_switches_it_on():
    """T1c (the owner's decision 2026-12-06): clearance is fitted on IV disposition data at S1; S2 fits none by default
    (hepatic Km and Vmax, first-pass, stay). A person may allow it, with a reason, for calibration; the MAP says so."""
    from pbpk_domain.campaign.map import S2_ELIMINATION, STAGE_PLAN

    assert not {"elim.hepatic.{enzyme}.clspec", "elim.hepatic.{enzyme}.kcat"} & set(STAGE_PLAN["S2"]["fit_candidates"])
    assert {"elim.hepatic.{enzyme}.km", "elim.hepatic.{enzyme}.vmax"} <= set(STAGE_PLAN["S2"]["fit_candidates"])
    assert "elim.renal.gfr_fraction" in S2_ELIMINATION
    cpf = _cpf()
    plan = _read(build_default(cpf, ROWS, Structure(model_risk="medium")))    # IV studies train S1
    assert "elim.renal.gfr_fraction" not in plan.fit_candidates["S2"]
    assert campaign_cpf(plan, cpf).get("elim.renal.gfr_fraction").fit_policy.stage == ("S1",)
    on = set_structure(plan, "s2_elimination", True, by="u", reason="calibration: oral exposure off after S1")
    on = _read(rebase(on, build_default(cpf, ROWS, on.structure)).model_copy(update={"structure": on.structure}))
    assert "elim.renal.gfr_fraction" in on.fit_candidates["S2"]
    assert campaign_cpf(on, cpf).get("elim.renal.gfr_fraction").fit_policy.stage == ("S1", "S2")
    doc = map_from_plan(on, cpf, ROWS)
    assert any(line.startswith("S2 may also fit elimination") and "calibration" in line for line in doc.split_limitations)


def test_without_an_iv_study_s2_may_fit_elimination_by_default():
    """T1c: with no IV study nothing at S1 identifies clearance, so S2 may fit it by default, and the MAP says why; a
    person may switch it off."""
    cpf = _cpf()
    plan = _read(build_default(cpf, ORAL_ONLY, Structure(model_risk="medium")))
    assert "elim.renal.gfr_fraction" in plan.fit_candidates["S2"]
    assert "S2" in campaign_cpf(plan, cpf).get("elim.renal.gfr_fraction").fit_policy.stage
    doc = map_from_plan(plan, cpf, ORAL_ONLY)
    assert any(line.startswith("S2 may also fit elimination") and "no IV study" in line for line in doc.split_limitations)
    off = set_structure(plan, "s2_elimination", False, by="u", reason="clearance from the literature, held")
    off = rebase(off, build_default(cpf, ORAL_ONLY, off.structure)).model_copy(update={"structure": off.structure})
    assert "elim.renal.gfr_fraction" not in off.fit_candidates["S2"]


def test_moving_the_only_iv_studies_out_of_s1_lets_s2_fit_elimination_at_once():
    """T1c review: S2's elimination candidates follow the plan's current placements, not those it was built with."""
    cpf = _cpf()
    plan = _read(build_default(cpf, ROWS, Structure(model_risk="medium")))
    assert "elim.renal.gfr_fraction" not in plan.fit_candidates["S2"]
    for sid in ("iv-1", "iv-2"):
        plan = place(plan, sid, "SUPPORTIVE", by="u", reason="infusion records unreliable")
    assert "elim.renal.gfr_fraction" in plan.fit_candidates["S2"]
    assert "S2" in campaign_cpf(plan, cpf).get("elim.renal.gfr_fraction").fit_policy.stage
    assert "elim.renal.gfr_fraction" not in unlock(plan, "iv-1").fit_candidates["S2"]


def test_a_total_hepatic_clearance_may_be_fitted_at_s2_without_an_iv_study():
    """The owner's decision 2026-12-07 (T1): an oral-only project with PK-Sim's Total Hepatic Clearance gets it as an S2
    candidate (S2 may fit elimination by default), with MS-01's default bounds [0.01, 30] ml/min/kg."""
    base = _cpf()
    liver = ParameterRecord(id="elim.hepatic.total.plasma_clearance", value=4.2, unit="ml/min/kg", status=ParameterStatus.FIXED,
                            provenance=PROV, engine_binding=EngineBinding(building_block="Compound", process="LiverClearance",
                                                                          parameter="Plasma clearance", data_source="Literature"))
    cpf = CPF(compound=base.compound, parameters=(*base.parameters, liver))
    plan = build_default(cpf, ORAL_ONLY, Structure(model_risk="medium"))
    assert "elim.hepatic.total.plasma_clearance" in plan.fit_candidates["S2"]
    policy = campaign_cpf(plan, cpf).get("elim.hepatic.total.plasma_clearance").fit_policy
    assert "S2" in policy.stage and (policy.lower, policy.upper) == (0.01, 30.0)


PERMEABILITY_EMPTY = ("Specific intestinal permeability (transcellular): not given. Choose: literature, calculated, or "
                      "to be fitted at S2")


@pytest.mark.req("T-25")
def test_the_map_check_refuses_an_empty_permeability_until_it_has_a_how_filled_state():
    """T11 (decision 3 of the slot-first plan): with oral studies and no perm.intestinal, the MAP check fails with one
    plain line; PK-Sim's calculated permeability, to be fitted at S2, makes it pass."""
    from modeler_project.inputs import calculated_permeability

    cpf = _compound()
    plan = build_default(cpf, ROWS, Structure(model_risk="medium"))
    errors = [v for v in validate(plan, cpf, ROWS) if v.severity == "error"]
    assert [(v.rule, v.target, v.message) for v in errors if v.rule == "slot"] == [
        ("slot", "compound.intestinal_permeability", PERMEABILITY_EMPTY)]
    with_perm = CPF(compound=cpf.compound, parameters=(*cpf.parameters, calculated_permeability()))
    plan = build_default(with_perm, ROWS, Structure(model_risk="medium"))
    assert campaign_cpf(plan, with_perm).get("perm.intestinal").fit_policy.stage == ("S2",)   # to be fitted at S2
    assert not [v for v in validate(plan, with_perm, ROWS) if v.rule == "slot"]
    # what nobody chose (a builder default) is named among the MAP's limitations, never blocking
    limits = map_from_plan(plan, with_perm, ROWS).split_limitations
    assert any(lim.startswith("Not chosen from the data: ") and "pH 7" in lim for lim in limits)


def test_a_fit_cannot_exceed_the_gfr_fraction_ceiling():
    """T37 (MS-01 v1.4 §2.2): with the individuals read from PK-Sim, an upper bound above 1 / (FF × fu) blocks the MAP."""
    cpf = _cpf()
    plan = _read(build_default(cpf, ROWS, Structure(model_risk="medium")))
    fit = {"stages": ("S1",), "scale": "linear", "lower": 0.0}
    over = set_fit(plan, "elim.renal.gfr_fraction", {**fit, "upper": 9.0}, by="u", reason="secretion")   # ceiling 8.18
    errors = [v for v in validate(over, cpf, ROWS) if v.rule == "fit-ceiling"]
    assert errors and errors[0].severity == "error" and "8.18" in errors[0].message
    with pytest.raises(PlanError, match="above the ceiling"):
        map_from_plan(over, cpf, ROWS)
    within = set_fit(plan, "elim.renal.gfr_fraction", {**fit, "upper": 8.0}, by="u", reason="secretion")
    assert not [v for v in validate(within, cpf, ROWS) if v.target == "elim.renal.gfr_fraction"]
    doc = map_from_plan(within, cpf, ROWS)
    line = next(x for x in doc.split_limitations if x.startswith("GFR fraction ceiling"))
    assert "8.18" in line and "fu 0.85" in line and "GFR 93.93 ml/min" in line and "pksim" in line


def test_a_predicted_fu_the_diagnosis_may_fit_lowers_the_ceiling():
    """T37 review: a predicted fu is an S1 candidate fitted within [0.5×, 2×]; the ceiling takes the highest fu."""
    from modeler_project.plan import gfr_ceiling

    base = _cpf()
    predicted = CPF(compound=base.compound, parameters=tuple(
        r.model_copy(update={"status": ParameterStatus.PREDICTED, "value": 0.4}) if r.id == "bind.fu" else r
        for r in base.parameters))
    plan = _read(build_default(predicted, ROWS, Structure(model_risk="medium")))
    assert gfr_ceiling(plan, predicted).upper == pytest.approx(6.9555 / 0.8, rel=1e-4)
    held = hold_fixed(plan, "bind.fu", by="u", reason="measured after all")
    assert gfr_ceiling(held, predicted).upper == pytest.approx(6.9555 / 0.4, rel=1e-4)


def test_a_sourced_gfr_fraction_is_checked_against_the_plan_s_ceiling(tmp_path):
    """T44: the evidence check takes the ceiling the plan computes (fu 0.85 -> about 8.18), not the registry's 10."""
    from modeler_project import ArtifactKind, FileProjectStore, Workspace
    from modeler_project.evidence import EvidenceItem, SourceType
    from modeler_project.evidence_register import propose
    from modeler_project.plan import save, target_gfr_ceiling, workspace_gfr_ceiling

    ws = Workspace(FileProjectStore(tmp_path), "t", "p")
    cpf = _cpf()
    ws.commit(ArtifactKind.CPF, "main", {"cpf": cpf.model_dump(mode="json")}, actor="u", reason="assembled")
    save(ws, _read(build_default(cpf, ROWS, Structure(model_risk="medium"))), by="u", reason="plan")
    assert workspace_gfr_ceiling(ws) == pytest.approx(8.183, rel=1e-3)
    # the one lookup the proposal and the landing preview share: the GFR fraction only
    assert target_gfr_ceiling(ws, "elim.renal.gfr_fraction") == workspace_gfr_ceiling(ws)
    assert target_gfr_ceiling(ws, "bind.fu") is None

    def sourced(value):
        return EvidenceItem(id=f"ev-{value}", target="elim.renal.gfr_fraction", value=value, unit="",
                            source_type=SourceType.PUBLICATION, quote=f"GFR fraction {value}")

    (above,) = [f for f in propose(ws, sourced(9.0), actor="a").flags if f.startswith("outside")]
    assert above.startswith("outside_physical_range above 0, at most 8.18")      # not the registry's 10
    assert not [f for f in propose(ws, sourced(8.0), actor="a").flags if f.startswith("outside")]


# --- T45: the checks use the compound's own fu; flags raised before the reading are re-checked after it -------------


def _predicted_ws(tmp_path, *, read: bool):
    """fu 0.4 (predicted, so the diagnosis may fit it up to 0.8): the fit's ceiling 6.9555 / 0.8 ≈ 8.69, the compound's
    own 6.9555 / 0.4 ≈ 17.39."""
    from modeler_project import ArtifactKind, FileProjectStore, Workspace
    from modeler_project.plan import save

    base = _cpf()
    cpf = CPF(compound=base.compound, parameters=tuple(
        r.model_copy(update={"status": ParameterStatus.PREDICTED, "value": 0.4}) if r.id == "bind.fu" else r
        for r in base.parameters))
    ws = Workspace(FileProjectStore(tmp_path), "t", "p")
    ws.commit(ArtifactKind.CPF, "main", {"cpf": cpf.model_dump(mode="json")}, actor="u", reason="assembled")
    plan = build_default(cpf, ROWS, Structure(model_risk="medium"))
    save(ws, _read(plan) if read else plan, by="u", reason="plan")
    return ws, cpf


def _gfr(value: float, n: str = ""):
    from modeler_project.evidence import EvidenceItem, SourceType

    return EvidenceItem(id=f"ev-gfr{n}-{value}", target="elim.renal.gfr_fraction", value=value, unit="",
                        source_type=SourceType.PUBLICATION, quote=f"GFR fraction {value}")


def _outside(item) -> list[str]:
    return [f for f in item.flags if f.startswith("outside_physical_range")]


def test_a_published_gfr_fraction_is_checked_with_the_compound_s_own_fu_and_the_fit_keeps_its_ceiling(tmp_path):
    from modeler_project.evidence_register import propose
    from modeler_project.plan import current, gfr_ceiling, workspace_gfr_ceiling

    ws, cpf = _predicted_ws(tmp_path, read=True)
    assert workspace_gfr_ceiling(ws) == pytest.approx(6.9555 / 0.4, rel=1e-3)      # ≈ 17.39, the compound's own fu
    assert not _outside(propose(ws, _gfr(12.0), actor="a"))                          # a published 12: not flagged
    (above,) = _outside(propose(ws, _gfr(20.0), actor="a"))
    assert above == "outside_physical_range above 0, at most 17.3887"
    # the fit keeps the highest fu it may reach: its ceiling ≈ 8.69, and an upper bound of 12 is refused
    _, plan = current(ws)
    assert gfr_ceiling(plan, cpf).upper == pytest.approx(6.9555 / 0.8, rel=1e-4)
    over = set_fit(plan, "elim.renal.gfr_fraction", {"stages": ("S1",), "scale": "linear", "lower": 0.0, "upper": 12.0},
                   by="u", reason="secretion")
    with pytest.raises(PlanError, match="above the ceiling"):
        map_from_plan(over, cpf, ROWS)


def test_a_gfr_fraction_flagged_before_the_kidney_reading_loses_the_flag_after_it(tmp_path):
    from modeler_project.evidence_register import items, propose, recheck_gfr_fraction
    from modeler_project.plan import current, save

    ws, _ = _predicted_ws(tmp_path, read=False)
    assert _outside(propose(ws, _gfr(12.0), actor="a")) == ["outside_physical_range above 0, at most 10"]
    propose(ws, _gfr(20.0, "b"), actor="a")
    propose(ws, _gfr(4.0, "c"), actor="a")
    _, plan = current(ws)
    save(ws, _read(plan), by="u", reason="kidneys read")
    changed = recheck_gfr_fraction(ws, by="u")
    assert changed == ["ev-gfr-12.0", "ev-gfrb-20.0"]          # 12 loses its flag, 20 is re-flagged; 4 never was
    by_id = {i.id: i for i in items(ws)}
    assert not _outside(by_id["ev-gfr-12.0"])
    assert _outside(by_id["ev-gfrb-20.0"]) == ["outside_physical_range above 0, at most 17.3887"]
    assert recheck_gfr_fraction(ws, by="u") == []                                    # nothing left to change


def test_the_recheck_leaves_a_rejected_item_and_a_reworded_flag_alone(tmp_path):
    """T45 review: a rejected value is not re-versioned; a flag in the wording before T45 ("0–10") with the same bounds
    is not a change (no new version, so an approved register is not made stale by wording alone)."""
    from modeler_project import ArtifactKind
    from modeler_project.evidence import EvidenceState
    from modeler_project.evidence_register import decide, propose, recheck_gfr_fraction
    from modeler_project.plan import current, save

    ws, _ = _predicted_ws(tmp_path, read=False)
    old = propose(ws, _gfr(15.0), actor="a")
    ws.commit(ArtifactKind.EVIDENCE, old.id, old.model_copy(update={"flags": ("outside_physical_range 0–10",)}).to_content(),
              actor="a", reason="as stored before T45")
    rejected = propose(ws, _gfr(12.0, "r"), actor="a")
    decide(ws, rejected.id, state=EvidenceState.REJECTED, reason="not this drug", by="a")
    before = {i: len(ws.versions(ArtifactKind.EVIDENCE, i)) for i in (old.id, rejected.id)}
    assert recheck_gfr_fraction(ws, by="u") == []                                    # no reading: still [0, 10]
    assert {i: len(ws.versions(ArtifactKind.EVIDENCE, i)) for i in before} == before
    _, plan = current(ws)
    save(ws, _read(plan), by="u", reason="kidneys read")
    assert recheck_gfr_fraction(ws, by="u") == [old.id]                              # 15 < 17.39; the rejected 12 left
    assert len(ws.versions(ArtifactKind.EVIDENCE, rejected.id)) == before[rejected.id]


@pytest.mark.req("FS-23")
def test_a_selection_study_reaches_the_map_apart_from_final_validation():
    cpf = _cpf()
    plan = build_default(cpf, ROWS, Structure(model_risk="medium"))
    held_out = [s for s, p in plan.placements.items() if p.role in ("S5", "S6")]
    assert held_out and not any(p.role == "SELECTION" for p in plan.placements.values())  # the default never selects
    # a core study chooses between alternatives: it stays SELECTION in the MAP and is simulated in S5
    chosen = place(plan, held_out[0], "SELECTION", by="u", reason="decides between the two absorption alternatives")
    assert not {v.rule for v in validate(chosen, cpf, ROWS)} & {"selection", "no-final-validation"}
    doc = map_from_plan(chosen, cpf, ROWS)
    assert {s.study_id: s.assignment for s in doc.studies}[held_out[0]] == "SELECTION"
    assert [sc.stage for sc in doc.scenarios if sc.study_id == held_out[0]] == ["S5"]
    # spending every held-out study on the tie-break is a warning the signer acknowledges
    every = plan
    for sid in held_out:
        every = place(every, sid, "SELECTION", by="u", reason="tie-break")
    assert any(v.rule == "no-final-validation" for v in blocking(validate(every, cpf, ROWS)))
    # a flagged study cannot select: it is never simulated in S5
    rows = [*ROWS, _row("ddi-itra", dose=50, co_medication="itraconazole")]
    flagged = place(build_default(cpf, rows, Structure(model_risk="medium")), "ddi-itra", "SELECTION", by="u", reason="try")
    assert ("selection", "ddi-itra") in {(v.rule, v.target) for v in validate(flagged, cpf, rows) if v.severity == "error"}
