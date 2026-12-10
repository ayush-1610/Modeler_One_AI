"""The verifier (T15; plan 2026-12-05 slot-first Data room, decisions 4 and 5): each Compound/ADME candidate is checked
against a public source within its slot's tolerance (the slot catalog's `check`), and both values are checked against
the registry's physical bounds. The lookups are scripted; nothing is fetched. The values are synthetic test data
(metformin's published molecular weights, an invented permeability); none is a simulation result."""

from __future__ import annotations

import pytest

from modeler_agents.slots import verify
from modeler_agents.slots.compound import SlotCandidate
from modeler_agents.slots.verify import PublicValue

pytestmark = pytest.mark.req("T-47")


def _lookup(table: dict[str, list[PublicValue]]):
    asked: list[tuple[str, str]] = []

    def lookup(slot, compound):
        asked.append((slot.id, compound))
        return table.get(slot.id, [])

    lookup.asked = asked  # type: ignore[attr-defined]
    return lookup


def _cand(slot_id: str, value, unit: str) -> SlotCandidate:
    return SlotCandidate(slot_id=slot_id, value=value, unit=unit, quote=f"{value} {unit}", file="delivery.md",
                         page="p1", reason="stated in the delivery")


PUBCHEM_MW = PublicValue(value=129.16, unit="g/mol", source="PubChem CID 4091",
                         url="https://pubchem.ncbi.nlm.nih.gov/compound/4091", quote='"MolecularWeight": "129.16"')


def test_mw_off_beyond_tolerance_differs_with_both_values_and_sources():
    got = verify.verify([_cand("compound.molecular_weight", 165.62, "g/mol")], "metformin",
                        _lookup({"compound.molecular_weight": [PUBCHEM_MW]}))
    (v,) = got
    assert v.outcome == "differs"
    assert (v.candidate_value, v.candidate_unit, v.candidate_source) == (165.62, "g/mol", "delivery.md p1")
    (p,) = v.public
    assert (p.value, p.unit, p.source, p.url) == (129.16, "g/mol", "PubChem CID 4091", PUBCHEM_MW.url)
    assert not p.within
    assert "165.62" in v.reason and "129.16" in v.reason and "PubChem CID 4091" in v.reason and "1%" in v.reason


def test_mw_within_the_catalogs_tolerance_matches():
    (v,) = verify.verify([_cand("compound.molecular_weight", 129.2, "g/mol")], "metformin",
                         _lookup({"compound.molecular_weight": [PUBCHEM_MW]}))
    assert v.outcome == "matched" and v.public[0].within and not v.flags


def test_permeability_off_by_ten_to_the_eight_is_flagged_out_of_bounds():
    public = PublicValue(value=5.8e-8, unit="cm/min", source="Europe PMC PMC123", url="https://europepmc.org/PMC123")
    (v,) = verify.verify([_cand("compound.intestinal_permeability", 5.8, "cm/min")], "drug-x",
                         _lookup({"compound.intestinal_permeability": [public]}))
    assert v.outcome == "differs"
    assert any("outside the physical bounds" in f and "5.8 cm/min" in f for f in v.flags)
    assert any("10^8" in f for f in v.flags)
    assert not v.public[0].flags                       # the public value itself is plausible


def test_units_are_converted_before_the_comparison():
    # 1e-4 cm/s is 6e-3 cm/min: the same value, two units
    public = PublicValue(value=1e-4, unit="cm/s", source="FDA review")
    (v,) = verify.verify([_cand("compound.intestinal_permeability", 6e-3, "cm/min")], "drug-x",
                         _lookup({"compound.intestinal_permeability": [public]}))
    assert v.outcome == "matched"
    assert v.public[0].stored == pytest.approx(6e-3)


def test_not_found_still_checks_the_candidates_bounds():
    (v,) = verify.verify([_cand("compound.lipophilicity", 25.0, "dimensionless")], "drug-x", _lookup({}))
    assert v.outcome == "not_found" and not v.public
    assert any("outside the physical bounds" in f for f in v.flags)


def test_a_unit_code_cannot_convert_is_not_compared_and_says_why():
    # a fraction unbound of 17 stated without % : the unit check refuses it, so no comparison is made
    public = PublicValue(value=0.17, unit="fraction", source="FDA label")
    (v,) = verify.verify([_cand("compound.fraction_unbound", 17, "fraction")], "drug-x",
                         _lookup({"compound.fraction_unbound": [public]}))
    assert v.outcome == "not_checked" and any("percentage" in f for f in v.flags)


def test_a_failing_lookup_is_not_found_with_its_reason():
    def broken(slot, compound):
        raise verify.LookupFailed("PubChem unreachable")

    (v,) = verify.verify([_cand("compound.molecular_weight", 129.16, "g/mol")], "metformin", broken)
    assert v.outcome == "not_found" and "PubChem unreachable" in v.reason


def test_product_specific_and_empty_slots_are_not_looked_up():
    lookup = _lookup({"administration.dose": [PublicValue(value=850, unit="mg", source="label")]})
    got = verify.verify([_cand("administration.dose", 500, "mg"),
                         SlotCandidate(slot_id="compound.lipophilicity", value=None, reason="not given")],
                        "metformin", lookup)
    assert [v.outcome for v in got] == ["not_checked", "not_checked"]
    assert lookup.asked == []


def test_one_differing_source_of_two_makes_it_differ():
    other = PublicValue(value=165.62, unit="g/mol", source="DrugBank (the salt)")
    (v,) = verify.verify([_cand("compound.molecular_weight", 129.16, "g/mol")], "metformin",
                         _lookup({"compound.molecular_weight": [PUBCHEM_MW, other]}))
    assert v.outcome == "differs"
    assert [p.within for p in v.public] == [True, False]


def test_pubchem_lookup_reads_the_molecular_weight():
    class FakePubChem:
        def properties(self, name):
            from modeler_agents.structured_sources import PubChemProperties
            text = '{"PropertyTable": {"Properties": [{"CID": 4091, "MolecularWeight": "129.16"}]}}'
            return PubChemProperties(cid=4091, url="https://pubchem/x", text=text,
                                     properties={"CID": 4091, "MolecularWeight": "129.16"})

    from pbpk_domain import slots
    got = verify.pubchem_lookup(FakePubChem())(slots.get("compound.molecular_weight"), "metformin")
    assert [(p.value, p.unit, p.source) for p in got] == [(129.16, "g/mol", "PubChem CID 4091")]
    assert verify.pubchem_lookup(FakePubChem())(slots.get("compound.fraction_unbound"), "metformin") == []


def test_the_catalogs_mw_tolerance_decides_not_a_fixed_gram_per_mole():
    # the brief's "off by > 0.1": the catalog's relative 1 % is the rule (0.5 g/mol on 129 is within; 2 g/mol is not)
    lookup = _lookup({"compound.molecular_weight": [PUBCHEM_MW]})
    assert verify.verify([_cand("compound.molecular_weight", 129.66, "g/mol")], "metformin", lookup)[0].outcome == "matched"
    assert verify.verify([_cand("compound.molecular_weight", 131.2, "g/mol")], "metformin", lookup)[0].outcome == "differs"


def test_a_pka_matches_one_of_the_compounds_pkas():
    pkas = [PublicValue(value=2.8, source="paper A"), PublicValue(value=9.5, source="paper A")]
    lookup = _lookup({"compound.pka": pkas})
    (v,) = verify.verify([_cand("compound.pka", 9.4, "")], "drug-x", lookup)
    assert v.outcome == "matched" and "9.5" in v.reason and "2.8" not in v.reason
    (w,) = verify.verify([_cand("compound.pka", 6.0, "")], "drug-x", lookup)
    assert w.outcome == "differs" and not any("10^" in f for f in w.flags)


def test_log_values_get_no_power_of_ten_hint():
    (v,) = verify.verify([_cand("compound.lipophilicity", 2.0, "")], "drug-x",
                         _lookup({"compound.lipophilicity": [PublicValue(value=0.02, source="x")]}))
    assert v.outcome == "differs" and not any("10^" in f for f in v.flags)


@pytest.mark.parametrize("value", ["nan", "inf", float("nan"), "0,85", "129,16"])
def test_values_code_will_not_read_are_not_checked_and_the_batch_goes_on(value):
    got = verify.verify([_cand("compound.molecular_weight", value, "g/mol"),
                         _cand("compound.molecular_weight", 129.16, "g/mol")], "metformin",
                        _lookup({"compound.molecular_weight": [PUBCHEM_MW]}))
    assert [v.outcome for v in got] == ["not_checked", "matched"]
    assert "not a number" in got[0].reason


def test_a_word_value_is_not_compared_and_says_so():
    (v,) = verify.verify([_cand("compound.partition_method", "Rodgers and Rowland", "")], "drug-x", _lookup({}))
    assert v.outcome == "not_checked" and "word value" in v.reason


def test_any_lookup_error_is_that_candidates_not_found_only():
    def broken(slot, compound):
        if slot.id == "compound.lipophilicity":
            raise ValueError("boom")
        return [PUBCHEM_MW]

    got = verify.verify([_cand("compound.lipophilicity", 1.0, ""), _cand("compound.molecular_weight", 129.16, "g/mol")],
                        "metformin", broken)
    assert [v.outcome for v in got] == ["not_found", "matched"] and "ValueError: boom" in got[0].reason


def test_a_mw_difference_says_to_check_salt_against_base():
    salt = PublicValue(value=165.62, unit="g/mol", source="a salt's record")
    (v,) = verify.verify([_cand("compound.molecular_weight", 129.16, "g/mol")], "metformin",
                         _lookup({"compound.molecular_weight": [salt]}))
    assert v.outcome == "differs" and any("salt" in f for f in v.flags)


def test_pubchem_lookup_refuses_a_salts_name():
    from pbpk_domain import slots

    with pytest.raises(verify.LookupFailed, match="salt"):
        verify.pubchem_lookup(object())(slots.get("compound.molecular_weight"), "metformin hydrochloride")


# T44: the GFR fraction's upper bound is the computed ceiling 1 / (FF × fu) where one is computed; [0, 10] otherwise.
# 34.78 is the OSP metformin individual's ceiling (FF 0.144, read from PK-Sim 2026-12-08) for a compound with fu 0.2.
GFR_CEILING_FU_0_2 = 34.78


def test_a_sourced_gfr_fraction_below_the_computed_ceiling_is_not_flagged():
    public = PublicValue(value=15.0, unit="dimensionless", source="FDA review")
    (v,) = verify.verify([_cand("adme.gfr_fraction", 15.0, "dimensionless")], "drug-x",
                         _lookup({"adme.gfr_fraction": [public]}), gfr_ceiling=GFR_CEILING_FU_0_2)
    assert v.outcome == "matched" and not v.flags and not v.public[0].flags
    (above,) = verify.verify([_cand("adme.gfr_fraction", 40.0, "dimensionless")], "drug-x", _lookup({}),
                             gfr_ceiling=GFR_CEILING_FU_0_2)
    assert any("outside the physical bounds (above 0, at most 34.78)" in f and "1 / (FF × fu)" in f for f in above.flags)


def test_without_a_ceiling_a_gfr_fraction_of_15_is_still_flagged():
    public = PublicValue(value=15.0, unit="dimensionless", source="FDA review")
    (v,) = verify.verify([_cand("adme.gfr_fraction", 15.0, "dimensionless")], "drug-x",
                         _lookup({"adme.gfr_fraction": [public]}))
    assert any("outside the physical bounds (above 0, at most 10)" in f for f in v.flags)
    assert any("outside the physical bounds (above 0, at most 10)" in f for f in v.public[0].flags)


def test_metformin_s_gfr_fraction_is_unchanged():
    (v,) = verify.verify([_cand("adme.gfr_fraction", 4.25, "dimensionless")], "metformin", _lookup({}), gfr_ceiling=6.9555)
    (w,) = verify.verify([_cand("adme.gfr_fraction", 4.25, "dimensionless")], "metformin", _lookup({}))
    assert not v.flags and not w.flags


def test_the_ceiling_bounds_the_gfr_fraction_only():
    (v,) = verify.verify([_cand("compound.lipophilicity", 25.0, "dimensionless")], "drug-x", _lookup({}), gfr_ceiling=100.0)
    assert any("outside the physical bounds" in f for f in v.flags)


# T45: the flag text names the exclusive lower bound; a GFR fraction flagged before the kidney reading is re-checked
# once the ceiling exists (17.39: the OSP metformin individual's ceiling for a compound with fu 0.4).
class _Room:
    def __init__(self):
        self.candidates = {"adme": {"candidates": [], "at": "t0"}}
        self.verdicts: dict[str, dict] = {}

    def slot_candidates(self, block):
        return self.candidates.get(block)

    def put_slot_verdicts(self, block, verdicts, *, compound, candidates_at):
        self.verdicts[block] = {"block": block, "verdicts": verdicts, "compound": compound, "candidates_at": candidates_at}

    def slot_verdicts(self, block):
        return self.verdicts.get(block)


def test_the_bounds_flag_reads_above_the_lower_bound_at_most_the_upper():
    (v,) = verify.verify([_cand("adme.gfr_fraction", 12.0, "dimensionless")], "drug-x", _lookup({}))
    assert any("outside the physical bounds (above 0, at most 10)" in f for f in v.flags)


def test_a_gfr_fraction_flagged_before_the_kidney_reading_is_rechecked_after_it():
    room = _Room()
    room.candidates["adme"]["candidates"] = [_cand("adme.gfr_fraction", 12.0, "dimensionless").model_dump(mode="json"),
                                             _cand("compound.lipophilicity", 25.0, "dimensionless").model_dump(mode="json")]
    public = PublicValue(value=20.0, unit="dimensionless", source="FDA review")
    verify.verify_room(room, _lookup({"adme.gfr_fraction": [public]}), compound="drug-x")
    gfr, logp = room.verdicts["adme"]["verdicts"]
    assert any("at most 10" in f for f in gfr["flags"]) and any("at most 10" in f for f in gfr["public"][0]["flags"])
    assert verify.recheck_bounds(room, gfr_ceiling=17.39) == ["adme.gfr_fraction"]
    gfr2, logp2 = room.verdicts["adme"]["verdicts"]
    assert not any("physical bounds" in f for f in gfr2["flags"])                   # 12 is below the ceiling now
    assert any("above 0, at most 17.39" in f and "1 / (FF × fu)" in f for f in gfr2["public"][0]["flags"])  # 20 is not
    assert logp2 == logp and room.verdicts["adme"]["candidates_at"] == "t0"         # other slots and freshness kept
    assert verify.recheck_bounds(room, gfr_ceiling=17.39) == []


def test_a_reworded_bounds_flag_alone_is_not_rewritten():
    """T45 review: a verdict stored before T45 ("0–10") with the same bounds is left as it was."""
    room = _Room()
    old = "the candidate 12 dimensionless is outside the physical bounds 0–10 of elim.renal.gfr_fraction: check the unit"
    room.put_slot_verdicts("adme", [{"slot_id": "adme.gfr_fraction", "outcome": "not_found", "candidate_stored": 12.0,
                                     "storage_unit": "", "flags": [old], "public": [], "reason": "none"}],
                           compound="x", candidates_at="t0")
    assert verify.recheck_bounds(room, gfr_ceiling=None) == []
    assert room.verdicts["adme"]["verdicts"][0]["flags"] == [old]
    assert verify.recheck_bounds(room, gfr_ceiling=17.39) == ["adme.gfr_fraction"]


# --- the public checks' time limit (T59) -----------------------------------------------------------------------------

def test_a_lookup_that_does_not_finish_is_pending_by_name_and_does_not_block_the_other_slots():
    import threading

    gate = threading.Event()

    def lookup(slot, compound):
        if slot.id == "compound.lipophilicity":
            gate.wait(5)                                   # never answers within its time
        return [PUBCHEM_MW] if slot.id == "compound.molecular_weight" else []

    try:
        got = verify.verify([_cand("compound.lipophilicity", 1.2, "dimensionless"),
                             _cand("compound.molecular_weight", 129.2, "g/mol")], "metformin",
                            verify.timed(lookup, each_s=0.05, total_s=5))
    finally:
        gate.set()
    slow, fast = got
    assert slow.outcome == "pending" and "compound.lipophilicity" in slow.reason and "did not finish" in slow.reason
    assert slow.outcome not in ("matched", "not_found") and not slow.public
    assert fast.outcome == "matched"                       # the next slot was still checked
    assert verify.pending_slots({"compound": got}) == ["compound.lipophilicity"]


def test_once_the_checks_total_time_is_used_up_later_slots_are_pending_without_being_asked():
    clock = iter([0.0, 10.0])                            # the first call at 0 s, the second at 10 s of the 5 s allowed
    asked = []

    def lookup(slot, compound):
        asked.append(slot.id)
        return []

    got = verify.verify([_cand("compound.molecular_weight", 129.2, "g/mol"), _cand("compound.lipophilicity", 1.2, "dimensionless")],
                        "metformin", verify.timed(lookup, each_s=1, total_s=5, clock=lambda: next(clock)))
    assert [v.outcome for v in got] == ["not_found", "pending"] and asked == ["compound.molecular_weight"]
    assert "compound.lipophilicity" in got[1].reason and "not started" in got[1].reason


def test_a_failure_inside_the_time_limit_keeps_its_own_outcome():
    def broken(slot, compound):
        raise verify.LookupUnavailable("lookup unavailable: no model")

    (v,) = verify.verify([_cand("compound.molecular_weight", 129.2, "g/mol")], "metformin", verify.timed(broken))
    assert v.outcome == "unavailable"
