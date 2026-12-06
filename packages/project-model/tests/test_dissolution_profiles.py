"""T13: dissolution splits into one profile per distinct condition, each mapped to the Formulation building block it
feeds (docs/plans/2026-12-05-slot-first-data-room.md, decision 6; the dimensions are `pbpk_domain.slots.metadata`'s)."""

from __future__ import annotations

import io

import numpy as np
import pytest
from openpyxl import load_workbook

from modeler_intake.client_template import build_template
from modeler_project import FileProjectStore, Workspace
from modeler_project.client_data import ingest
from modeler_project.dissolution_register import condition_profiles, profile_id, profiles
from modeler_project.documents import DocumentLibrary
from pbpk_domain.dissolution import ProfileKey, weibull_fraction
from pbpk_domain.slots.metadata import dimensions

pytestmark = pytest.mark.req("T-48")
TIMES = (5, 10, 15, 20, 30, 45, 60)
PRODUCTS = (("Test 10 mg", "TEST"), ("Brand 10 mg", "RLD"))
MEDIA = (("HCl", 1.2), ("acetate", 4.5), ("phosphate", 6.8))


def _row(product: str, role: str, medium: str, ph: float | None, t: float, mean: float, **more) -> dict:
    return {"values": {"product": product, "role": role, "strength_mg": 10, "batch": "B1", "apparatus": "USP 2 paddle",
                       "rpm": 50, "medium": medium, "ph": ph, "volume_ml": 900, "time": t, "time_unit": "min",
                       "mean": mean, "sd": 2.0, "n": 12, **more}, "cells": {}}


def _six() -> list[dict]:
    return [_row(product, role, medium, ph, t, 100 * float(f))
            for product, role in PRODUCTS for medium, ph in MEDIA
            for t, f in zip(TIMES, weibull_fraction(np.array(TIMES), 18.0 + ph, 1.3), strict=True)]


def test_two_products_in_three_media_give_six_profiles_each_with_its_dimensions_and_formulation():
    found, problems = condition_profiles(_six())
    assert not problems and len(found) == 6
    allowed = {d.id for d in dimensions("dissolution").dimensions}
    for profile in found:
        dims = profile.dimensions()
        assert set(dims) <= allowed                                            # the catalog's ids, none invented
        assert {"product", "medium", "strength", "batch", "apparatus", "agitation", "volume"} <= set(dims)
        assert profile.formulation and "." not in profile.formulation            # form.<name>.* takes no dots
    assert {(p.dimensions()["product"], p.dimensions()["medium"]) for p in found} == {
        (product, f"{medium} pH {ph:g}") for product, _r in PRODUCTS for medium, ph in MEDIA}
    assert len({p.formulation for p in found}) == 6 and len({p.id for p in found}) == 6


def test_a_ph_shift_profile_keeps_both_stages_in_one_profile():
    rows = [_row("Test 10 mg", "TEST", "HCl", 1.2, t, m, ph_shift="acid stage then buffer", stage=1)
            for t, m in ((30, 5.0), (60, 8.0), (120, 10.0))]
    rows += [_row("Test 10 mg", "TEST", "phosphate", 6.8, t, m, ph_shift="acid stage then buffer", stage=2)
             for t, m in ((135, 40.0), (150, 70.0), (180, 90.0))]
    (profile,), problems = condition_profiles(rows)
    assert not problems
    assert profile.profile.times_min == (30, 60, 120, 135, 150, 180)
    assert [(s.stage, s.medium, s.from_min) for s in profile.stages] == [("1", "HCl pH 1.2", 30), ("2", "phosphate pH 6.8", 135)]
    assert profile.dimensions()["medium"] == "HCl pH 1.2 → phosphate pH 6.8"
    assert profile.dimensions()["ph_shift"] == "acid stage then buffer"


def test_two_shift_protocols_stay_two_profiles_and_a_shift_without_a_product_keeps_its_stages():
    rows = [_row(None, "TEST", medium, ph, t, m, ph_shift=name, stage=stage)
            for name in ("protocol A", "protocol B")
            for medium, ph, stage, points in (("HCl", 1.2, 1, ((30, 5.0), (120, 10.0))), ("phosphate", 6.8, 2, ((150, 70.0), (180, 90.0))))
            for t, m in points]
    found, problems = condition_profiles(rows)
    assert not problems and len(found) == 2
    assert all([s.stage for s in p.stages] == ["1", "2"] for p in found)


def test_a_surfactant_or_stability_time_point_is_its_own_profile_and_an_old_profile_keeps_its_id():
    base = [_row("Test 10 mg", "TEST", "phosphate", 6.8, t, m) for t, m in ((10, 40.0), (20, 70.0), (30, 90.0))]
    sls = [_row("Test 10 mg", "TEST", "phosphate", 6.8, t, m, surfactant="SLS", surfactant_percent=0.5)
           for t, m in ((10, 60.0), (20, 85.0), (30, 95.0))]
    aged = [_row("Test 10 mg", "TEST", "phosphate", 6.8, t, m, stability_time_point="6 months 40 °C/75 % RH")
            for t, m in ((10, 30.0), (20, 60.0), (30, 85.0))]
    found, _p = condition_profiles(base + sls + aged)
    assert len(found) == 3
    plain = next(p for p in found if "surfactant" not in p.dimensions() and "stability_time_point" not in p.dimensions())
    # a profile without the new dimensions keeps the id it had (the register's artifacts are not renamed)
    assert plain.id == profile_id(plain.profile.key)
    assert next(p for p in found if "surfactant" in p.dimensions()).dimensions()["surfactant_percent"] == "0.5"


def _workbook() -> bytes:
    wb = load_workbook(io.BytesIO(build_template()))
    for product, role in PRODUCTS:
        for medium, ph in MEDIA:
            for t, f in zip(TIMES, weibull_fraction(np.array(TIMES), 18.0 + ph, 1.3), strict=True):
                vessels = [round(100 * float(f) + d, 3) for d in np.linspace(-1.5, 1.5, 12)]
                wb["Dissolution"].append([product, role, 10, "B1", "USP 2 paddle", 50, medium, ph, 900, 37, None, t, "min",
                                          *vessels])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_f2_pairs_test_and_reference_under_the_same_surfactant_whatever_the_batch_kind():
    from modeler_project.dissolution_register import compared_on

    def one(role: str, **more) -> object:
        (found,), _p = condition_profiles([_row("X", role, "phosphate", 6.8, t, m, **more)
                                           for t, m in ((10, 40.0), (20, 70.0), (30, 90.0))])
        return compared_on(found)

    assert one("TEST", batch_kind="biobatch", surfactant="SLS") == one("RLD", surfactant="sls")
    assert one("TEST", surfactant="SLS") != one("RLD")


def test_the_register_keeps_each_profiles_dimensions_and_formulation(tmp_path):
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    ingest(ws, DocumentLibrary(ws), _workbook(), "dissolution.xlsx", by="u")
    found = profiles(ws)
    assert len(found) == 6
    assert all(p["formulation"] and p["dimensions"]["product"] in {"Test 10 mg", "Brand 10 mg"} for p in found)
    assert len({p["formulation"] for p in found}) == 6
    assert all(p["id"] == profile_id(ProfileKey(**p["key"])) for p in found)
    assert all(p["formulation"] == "form-" + p["id"].removeprefix("diss-") for p in found)


def test_a_profile_stored_before_its_surfactant_split_keeps_its_id(tmp_path):
    from modeler_project import ArtifactKind
    from modeler_project.dissolution_register import _ids, identity

    (found,), _p = condition_profiles([_row("X", "TEST", "phosphate", 6.8, t, m, surfactant="SLS")
                                       for t, m in ((10, 40.0), (20, 70.0), (30, 90.0))])
    ws = Workspace(FileProjectStore(tmp_path), "t1", "p1")
    same = identity(found.key, {}, found.extra)
    assert _ids(ws, {same: found})[same] == found.id != profile_id(found.key)      # nothing stored: the new id
    ws.commit(ArtifactKind.DISSOLUTION, profile_id(found.key), {"key": {}, "label": "before T13"}, actor="u", reason="old")
    assert _ids(ws, {same: found})[same] == profile_id(found.key)                  # stored before T13: its id is kept
