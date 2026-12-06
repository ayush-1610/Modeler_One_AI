"""T8: observed-data and dissolution split dimensions (docs/plans/2026-12-05-slot-first-data-room.md, decision 6). Every
dimension of decision 6 is present; each has a harvested PK-Sim extended-property name or is marked custom."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import pytest
from pydantic import ValidationError

from pbpk_domain.slots import metadata

pytestmark = pytest.mark.req("T-25")

_ROOT = Path(__file__).resolve().parents[3]
_GOLDEN = _ROOT / "services" / "engine-worker" / "golden"
_PKSIM_PY = _ROOT / "packages" / "data-intake" / "src" / "modeler_intake" / "pksim.py"
_CLIENT_TEMPLATE = _ROOT / "packages" / "data-intake" / "src" / "modeler_intake" / "client_template.py"

# Decision 6, term by term -> the dimension id(s) that carry it.
_OBSERVED_DECISION = {
    "agency": ["agency"], "study id": ["study_id"], "site": ["site"],
    "role test/reference/comparator": ["product_role", "client_product_role"], "batch": ["batch"], "dosage form": ["dosage_form"],
    "release": ["release"], "manufacturing scale": ["manufacturing_scale"], "pre/post-change": ["change_status"],
    "dose": ["dose"], "regimen SD/MD/QD/BID": ["dosing_design", "dosing_frequency"], "day": ["day"], "route": ["route"],
    "prandial state": ["food_state"], "meal type": ["meal_type"], "sprinkled": ["sprinkled"],
    "co-administration": ["co_administration"],
    "aggregation mean arithmetic/geometric, median": ["data_type", "aggregation"], "individual id": ["individual_id"],
    "species": ["species"], "population": ["population"], "organ impairment": ["organ_impairment"],
    "age group": ["age_group"], "sex": ["sex"], "genotype": ["genotype"],
    "matrix": ["organ", "compartment"], "analyte: parent/metabolite": ["molecule", "analyte_type"],
    "unbound/total": ["binding"],
    "N (not in decision 6; pksim.py writes it, the T8 brief keeps it)": ["n_subjects"],
}
_DISSOLUTION_DECISION = {
    "medium": ["medium"], "apparatus": ["apparatus"], "rpm or flow": ["agitation"], "volume": ["volume"],
    "surfactant and %": ["surfactant", "surfactant_percent"], "product/strength": ["product", "strength"],
    "batch/lot": ["batch", "batch_kind"], "stability time point": ["stability_time_point"],
    "multi-stage pH shift": ["ph_shift"],
}
# Decision 6's listed values, by dimension.
_DECISION_VALUES = {
    ("observed", "product_role"): {"test", "reference", "comparator"},
    ("observed", "change_status"): {"pre-change", "post-change"},
    ("observed", "dosing_design"): {"SD", "MD"},
    ("observed", "dosing_frequency"): {"QD", "BID"},
    ("observed", "co_administration"): {"water", "acidic beverage", "PPI", "DDI perpetrator"},
    ("observed", "aggregation"): {"arithmetic_mean", "geometric_mean", "median"},
    ("observed", "analyte_type"): {"parent", "metabolite"},
    ("observed", "binding"): {"unbound", "total"},
    ("dissolution", "medium"): {"pH 1.2", "pH 4.5", "pH 6.8", "water", "FaSSGF", "FeSSGF", "FaSSIF-V1", "FaSSIF-V2",
                                "FeSSIF-V1", "FeSSIF-V2"},
    ("dissolution", "batch_kind"): {"biobatch", "commercial", "slow", "fast"},
}
# The names pksim.py writes that are split dimensions (T8 brief); Grouping, Source and Comment are not.
_PKSIM_PY_NAMES = {"Study Id", "Dose", "Route", "Food state", "Formulation", "Molecule", "Organ", "Compartment",
                   "Species", "N", "Data type"}


def _pksim_py_names() -> set[str]:
    return set(re.findall(r'_property\("([^"]+)"', _PKSIM_PY.read_text(encoding="utf-8")))


@lru_cache
def _golden_names(relative: str) -> set[str]:
    found: set[str] = set()

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for prop in node.get("ExtendedProperties") or []:
                if isinstance(prop, dict) and "Name" in prop:
                    found.add(prop["Name"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(json.loads((_GOLDEN / relative).read_text(encoding="utf-8")))
    return found


def test_header_is_unverified_and_versioned():
    split = metadata.split_dimensions()
    assert split.status == "UNVERIFIED"
    assert split.version == "0.2"


def test_what_each_list_splits_into():
    assert metadata.dimensions("observed").splits_into == "curve"
    assert metadata.dimensions("dissolution").splits_into == "formulation_building_block"


@pytest.mark.parametrize(("kind", "decision"), [("observed", _OBSERVED_DECISION), ("dissolution", _DISSOLUTION_DECISION)])
def test_every_decision_6_dimension_is_present(kind, decision):
    ids = {d.id for d in metadata.dimensions(kind).dimensions}
    missing = {term: [i for i in wanted if i not in ids] for term, wanted in decision.items()}
    assert not {t: m for t, m in missing.items() if m}
    assert ids == {i for wanted in decision.values() for i in wanted}, "a dimension decision 6 does not name"


@pytest.mark.parametrize(("kind", "dimension_id"), sorted(_DECISION_VALUES))
def test_decision_6_values_are_the_allowed_values(kind, dimension_id):
    assert set(metadata.dimensions(kind).get(dimension_id).values) == _DECISION_VALUES[(kind, dimension_id)]


@pytest.mark.parametrize("kind", ["observed", "dissolution"])
def test_each_dimension_has_a_harvested_name_or_is_custom(kind):
    pksim_py = _pksim_py_names()
    for d in metadata.dimensions(kind).dimensions:
        if d.custom:
            assert d.pksim_name is None and d.property_name == d.id
            continue
        if d.name_from == "pksim.py":
            assert d.pksim_name in pksim_py, f"{d.id}: pksim.py does not write {d.pksim_name!r}"
        else:
            assert d.pksim_name in _golden_names(d.name_from), f"{d.id}: {d.name_from} has no {d.pksim_name!r}"


def test_names_pksim_py_writes_map_to_themselves():
    assert _PKSIM_PY_NAMES <= _pksim_py_names()
    observed = {d.pksim_name for d in metadata.dimensions("observed").dimensions if d.name_from == "pksim.py"}
    assert observed == _PKSIM_PY_NAMES
    for name in _PKSIM_PY_NAMES:
        (dimension,) = [d for d in metadata.dimensions("observed").dimensions if d.pksim_name == name]
        assert dimension.property_name == name


def test_values_pksim_py_writes_are_allowed():
    source = _PKSIM_PY.read_text(encoding="utf-8")
    assert '"individual" if statistic == "individual" else "aggregated"' in source
    assert set(metadata.dimensions("observed").get("data_type").values) == {"individual", "aggregated"}


def test_aggregation_values_are_the_statistic_keys_pksim_py_reads():
    source = _PKSIM_PY.read_text(encoding="utf-8")
    keys = set(re.findall(r'"(\w+)": "\w+"', re.search(r"_STATISTIC_PATH = \{[^}]*\}", source).group(0)))
    assert set(metadata.dimensions("observed").get("aggregation").values) == keys - {"individual"}


def test_intake_product_roles_map_as_the_owner_decided():
    roles = re.search(r"^ROLES = \(([^)]*)\)", _CLIENT_TEMPLATE.read_text(encoding="utf-8"), re.MULTILINE).group(1)
    intake = set(re.findall(r'"([^"]+)"', roles))
    role = metadata.dimensions("observed").get("product_role")
    assert set(role.maps_from) == intake
    assert {r: role.normalise(r) for r in intake} == {"TEST": "test", "RLD": "reference", "REFERENCE": "reference",
                                                     "SOLUTION": "comparator", "OTHER": "comparator"}
    original = metadata.dimensions("observed").get("client_product_role")
    assert original.custom and not original.values  # the client's role, kept as given


def test_a_mapping_ends_in_an_allowed_value():
    with pytest.raises(ValidationError):
        metadata.Dimension(id="x", group="g", label="X", custom=True, values=("a",), maps_from={"B": "b"})


def test_an_unknown_kind_raises():
    with pytest.raises(KeyError):
        metadata.dimensions("version")


def test_a_dimension_needs_a_name_or_custom():
    with pytest.raises(ValidationError):
        metadata.Dimension(id="x", group="g", label="X")
    with pytest.raises(ValidationError):
        metadata.Dimension(id="x", group="g", label="X", custom=True, pksim_name="Dose", name_from="pksim.py")
    with pytest.raises(ValidationError):
        metadata.Dimension(id="x", group="g", label="X", pksim_name="Dose")
    with pytest.raises(ValidationError):
        metadata.Dimension(id="x", group="g", label="X", pksim_name="", name_from="pksim.py")
