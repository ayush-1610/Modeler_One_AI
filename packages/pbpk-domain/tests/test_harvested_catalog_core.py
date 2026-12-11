"""FS-13: the committed engine catalog covers the core structures (Hill transport, partition and permeability methods).

Names are never typed here: the expected method / process names are read from the committed golden snapshots, and the
"before" baseline is a derived dump of the catalog as it stood before FS-13 (fixtures/catalog_names_before_fs13.json).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
GOLDEN = ROOT / "services" / "engine-worker" / "golden"
CATALOG = json.loads((GOLDEN / "catalog.json").read_text(encoding="utf-8"))
BEFORE = json.loads((Path(__file__).parent / "fixtures" / "catalog_names_before_fs13.json").read_text(encoding="utf-8"))
SNAPSHOTS = sorted((GOLDEN / "fixtures").glob("*-Model.json"))


def _snapshot_names(pattern: str) -> set[str]:
    found: set[str] = set()
    for f in SNAPSHOTS:
        found.update(re.findall(pattern, f.read_text(encoding="utf-8")))
    return found


@pytest.mark.req("FS-13")
def test_catalog_has_hill_transport() -> None:
    procs = {p["internal_name"]: p for p in CATALOG["process_types"]}
    assert "ActiveTransportSpecific_Hill" in procs
    assert procs["ActiveTransportSpecific_Hill"]["parameters"], "Hill process must carry its parameter names"


@pytest.mark.req("FS-13")
def test_catalog_has_partition_methods() -> None:
    expected = _snapshot_names(r'"(Cellular partition coefficient method[^"]*)"')
    assert len(expected) >= 4
    assert expected <= set(CATALOG["calculation_methods"]["compound"])


@pytest.mark.req("FS-13")
def test_catalog_has_cellular_permeability_methods() -> None:
    expected = _snapshot_names(r'"(Cellular permeability[^"]*)"')
    assert len(expected) >= 2
    assert expected <= set(CATALOG["calculation_methods"]["compound"])


@pytest.mark.req("FS-13")
def test_every_process_in_the_golden_snapshots_is_in_the_catalog() -> None:
    expected = _snapshot_names(r'"(ActiveTransportSpecific_\w+)"')
    assert expected <= {p["internal_name"] for p in CATALOG["process_types"]}


@pytest.mark.req("FS-13")
def test_existing_entries_unchanged() -> None:
    for key in ("process_types", "formulation_types"):
        now = {p["internal_name"]: [q["name"] for q in p["parameters"]] for p in CATALOG[key]}
        for name, params in BEFORE[key].items():
            assert name in now, f"{key}: {name} dropped"
            assert now[name] == params, f"{key}: {name} parameters changed"
    for scope in ("compound", "individual"):
        assert set(BEFORE["calculation_methods"][scope]) <= set(CATALOG["calculation_methods"][scope])
    assert set(BEFORE["expression_types"]) <= {e["type"] for e in CATALOG["expression_types"]}
    assert set(BEFORE["species"]) <= set(CATALOG["species"])
    assert set(BEFORE["dimensions"]) <= {d["name"] for d in CATALOG["dimensions"]}
    assert set(BEFORE["pk_parameters"]) <= set(CATALOG["pk_parameters"])


@pytest.mark.req("FS-13")
def test_engine_version_and_date_recorded() -> None:
    assert CATALOG["engine"]["ospsuite"] == "12.4.4"
    assert CATALOG["engine"]["harvested_at"]
