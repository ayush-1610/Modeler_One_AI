"""The mechanism catalog (FS-10; fitting strategist design §6.2): schema, loader and checks.

The content is FS-11's; these tests build small synthetic catalogs for the checks and the matching, and run the checks
on the real (packaged) catalog against the committed engine harvest, so a bad entry fails `make test`.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from pbpk_domain.mechanisms.catalog import (
    EMPIRICAL_LABEL,
    Catalog,
    Mechanism,
    MechanismParameter,
    Realisation,
    Signature,
    Source,
    catalog,
    check_catalog,
    load_catalog,
)

pytestmark = pytest.mark.req("FS-10")

_GOLDEN = Path(__file__).parents[3] / "services" / "engine-worker" / "golden" / "catalog.json"


@pytest.fixture(scope="module")
def harvested() -> dict:
    return json.loads(_GOLDEN.read_text(encoding="utf-8"))


_SRC = Source(kind="doi", ref="10.1007/s40262-020-00896-w", quote="example")


def _param(**overrides) -> MechanismParameter:
    fields = dict(id="perm.intestinal", unit="cm/min", start_source=_SRC, lower=1e-8, upper=1e-3,
                  bound_kind="physiological", bound_source=_SRC, reason="a physiological reason")
    return MechanismParameter(**(fields | overrides))


_SIG = (Signature(signal="auc_ratio", direction="low"),)


def _mechanism(id: str = "m", *, signatures=_SIG, realisation=None, parameters=None, family="absorption") -> Mechanism:
    return Mechanism(
        id=id, family=family, name=id, signatures=signatures, reason="why", sources=(_SRC,),
        realisation=realisation or Realisation(kind="process", pksim={"process": "GlomerularFiltration",
                                                                     "parameter": "GFR fraction"}, expressible=True),
        parameters=(_param(),) if parameters is None else parameters, version="0.1")


def _catalog(*mechanisms: Mechanism) -> Catalog:
    return Catalog(version="0.1", status="UNVERIFIED", mechanisms=mechanisms)


def test_loader_reads_versioned_unverified_set():
    cat = catalog()
    assert cat.status == "UNVERIFIED"
    assert cat.version == "0.1"
    assert catalog() is cat  # cached


def test_loader_merges_family_files_and_refuses_bad_sets(tmp_path):
    (tmp_path / "catalog.yaml").write_text("version: '0.2'\nstatus: UNVERIFIED\n", encoding="utf-8")
    entry = _mechanism("a").model_dump(mode="json")
    (tmp_path / "absorption.yaml").write_text(json.dumps({"mechanisms": [entry]}), encoding="utf-8")
    cat = load_catalog(tmp_path)
    assert (cat.version, [m.id for m in cat.mechanisms]) == ("0.2", ["a"])
    assert cat.get("a").family == "absorption"
    with pytest.raises(KeyError):
        cat.get("missing")
    (tmp_path / "absorption_2.yaml").write_text(json.dumps({"mechanisms": [entry]}), encoding="utf-8")
    with pytest.raises(ValueError, match="file of its family"):
        load_catalog(tmp_path)
    (tmp_path / "absorption_2.yaml").unlink()
    (tmp_path / "absorption.yaml").write_text(json.dumps({"mechanisms": [entry, entry]}), encoding="utf-8")
    with pytest.raises(ValidationError, match="listed twice"):
        load_catalog(tmp_path)
    (tmp_path / "elimination.yaml").write_text(json.dumps({"version": "9", "mechanisms": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="only catalog.yaml"):
        load_catalog(tmp_path)


def test_check_refuses_unharvested_name(harvested):
    invented = Realisation(kind="process", pksim={"process": "HillTransport_Invented"}, expressible=True)
    unknown_parameter = Realisation(kind="process", pksim={"process": "GlomerularFiltration", "parameter": "Km"},
                                    expressible=True)
    unknown_key = Realisation(kind="parameter", pksim={"container": "Organism|Liver"}, expressible=True)
    not_yet = Realisation(kind="kinetics", pksim={"process": "HillTransport_Invented"}, expressible=False, gap="G4")
    problems = check_catalog(_catalog(_mechanism("a", realisation=invented), _mechanism("b", realisation=unknown_parameter),
                                      _mechanism("c", realisation=unknown_key), _mechanism("d", realisation=not_yet)),
                             harvested=harvested)
    assert any(p.startswith("a:") and "HillTransport_Invented" in p for p in problems)
    assert any(p.startswith("b:") and "Km" in p for p in problems)
    assert any(p.startswith("c:") and "container" in p for p in problems)
    assert not any(p.startswith("d:") for p in problems)  # not expressible: its names are the gap, not yet harvested
    empty = Realisation(kind="kinetics", pksim={}, expressible=True)
    assert any("names no harvested" in p for p in check_catalog(_catalog(_mechanism(realisation=empty)), harvested=harvested))


def test_check_refuses_entry_without_sources_or_signatures(harvested):
    bare = _mechanism().model_copy(update={"sources": (), "signatures": ()})
    problems = check_catalog(_catalog(bare), harvested=harvested)
    assert any("sources" in p for p in problems) and any("signature" in p for p in problems)


def test_realisation_gap_goes_with_not_expressible():
    with pytest.raises(ValidationError):
        Realisation(kind="process", pksim={}, expressible=False)
    with pytest.raises(ValidationError):
        Realisation(kind="process", pksim={}, expressible=True, gap="G4")


def test_check_refuses_bound_without_source(harvested):
    problems = check_catalog(_catalog(_mechanism(parameters=(_param(bound_source=Source(kind="doi", ref=" ")),))),
                             harvested=harvested)
    assert any("bound" in p and "source" in p for p in problems)
    no_start = check_catalog(_catalog(_mechanism(parameters=(_param(start_source=Source(kind="doi", ref="")),))),
                             harvested=harvested)
    assert any("start" in p and "source" in p for p in no_start)
    with pytest.raises(ValidationError):
        _param(lower=1.0, upper=1.0)


def test_empirical_bound_needs_label(harvested):
    unlabelled = _param(bound_kind="empirical", reason="EMA 2018: 30-fold for transporters")
    labelled = _param(bound_kind="empirical", reason=f"EMA 2018: 30-fold for transporters ({EMPIRICAL_LABEL})")
    assert any(EMPIRICAL_LABEL in p for p in check_catalog(_catalog(_mechanism(parameters=(unlabelled,))),
                                                            harvested=harvested))
    assert check_catalog(_catalog(_mechanism(parameters=(labelled,))), harvested=harvested) == []


def test_check_refuses_parameter_not_in_registry(harvested):
    problems = check_catalog(_catalog(_mechanism(parameters=(_param(id="perm.invented_permeability"),))),
                             harvested=harvested)
    assert any("perm.invented_permeability" in p and "registry" in p for p in problems)
    reference_only = check_catalog(_catalog(_mechanism(parameters=(_param(id="dist.bp_ratio", unit="", scale="linear",
                                                                          lower=0.1, upper=5.0),))), harvested=harvested)
    assert any("dist.bp_ratio" in p for p in reference_only)  # kept for checks, never set in PK-Sim: not fittable


def test_matching_by_signature():
    window = _mechanism("absorption_window", signatures=(
        Signature(signal="thalf_ratio", direction="high"), Signature(signal="flip_flop", direction="present")))
    clearance = _mechanism("renal_secretion", family="elimination", signatures=(
        Signature(signal="thalf_ratio", direction="high"), Signature(signal="auc_ratio", direction="high")))
    unrelated = _mechanism("food_effect", signatures=(Signature(signal="fed_fasted_shift", direction="high"),))
    cat = _catalog(clearance, unrelated, window)
    matched = cat.matching({"thalf_ratio": "high", "flip_flop": "present"})
    assert [m.id for m in matched] == ["absorption_window", "renal_secretion"]
    assert cat.matching({}) == ()


def test_matching_takes_signal_records_and_respects_size_and_observability():
    class _Sig:  # the FS-12 Signal's shape: id, direction, value, observable
        def __init__(self, id, direction, value=None, observable=True):
            self.id, self.direction, self.value, self.observable = id, direction, value, observable

    sized = _mechanism("sized", signatures=(Signature(signal="thalf_ratio", direction="high", min_size=2.0),))
    flip = _mechanism("flip", signatures=(Signature(signal="flip_flop", direction="present"),))
    cat = _catalog(sized, flip)
    assert [m.id for m in cat.matching([_Sig("thalf_ratio", "high", 3.4)])] == ["sized"]
    assert cat.matching([_Sig("thalf_ratio", "high", 1.5)]) == ()
    assert cat.matching({"thalf_ratio": "high"}) == ()  # a size is asked for and none is known: not matched
    assert cat.matching([_Sig("flip_flop", "present", observable=False)]) == ()
    # the same signal from several studies: any study showing the pattern matches, whatever the order
    assert [m.id for m in cat.matching([_Sig("thalf_ratio", "high", 3.4), _Sig("thalf_ratio", "none", 1.0)])] == ["sized"]


def test_check_runs_in_make_test_on_the_real_catalog(harvested):
    assert check_catalog(catalog(), harvested=harvested) == []
