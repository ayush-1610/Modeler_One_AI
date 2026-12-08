"""The salt helpers the slot agents and the dose card share (T14, on T25's counterion table)."""

from __future__ import annotations

import pytest

from modeler_project.identity import SALT_PER_BASE, base_of, counterions_named, salt_mw_of, to_base

pytestmark = pytest.mark.req("T-47")


@pytest.mark.parametrize(("words", "expected"), [
    ("HCl", (("hydrochloride (HCl)", 1),)),
    ("as HCl", (("hydrochloride (HCl)", 1),)),
    ("Hydrochloride salt", (("hydrochloride (HCl)", 1),)),
    ("dihydrochloride", (("hydrochloride (HCl)", 2),)),
    ("2 HCl", (("hydrochloride (HCl)", 2),)),
    ("hydrochloride monohydrate", (("hydrate (H2O)", 1), ("hydrochloride (HCl)", 1))),
    ("monohydrate hydrochloride", (("hydrate (H2O)", 1), ("hydrochloride (HCl)", 1))),   # order does not matter
    ("hydrochloride (HCl)", (("hydrochloride (HCl)", 1),)),
    ("mesylate", (("mesylate (CH3SO3H)", 1),)),
    # not read here: never a partial sum
    ("pamoate", None), ("pamoate monohydrate", None), ("hemihydrate", None), ("metformin hydrochloride", None),
    ("free base", None),
    # ratios and fractions are not read: "1/2 H2SO4" is no two sulfates (code review, T14)
    ("1/2 H2SO4", None), ("HCl 1/2 H2O", None), ("sulfate (2:1)", None), ("2:1 sulfate", None), ("0.5 H2O", None),
    ("HCl 2", None), ("2 dihydrochloride", None),
])
def test_counterions_named(words, expected):
    assert counterions_named(words) == expected


def test_base_of_and_back():
    base, arithmetic = base_of(165.62, "HCl")
    assert base == pytest.approx(129.159, abs=1e-3) and "36.461" in arithmetic
    assert salt_mw_of(129.16, "hydrochloride") == pytest.approx(165.621, abs=1e-3)
    assert base_of(165.62, "pamoate") is None
    assert base_of(40.0, "besylate") is None                 # nothing (or less) left: not a salt of a base


def test_to_base_is_the_dose_cards_rule():
    assert to_base(500, mw_base=129.16, mw_salt=165.62) == pytest.approx(389.929, abs=1e-3)
    assert to_base(500, mw_base=165.62, mw_salt=129.16) is None   # the "salt" lighter than its base
    assert to_base(500, mw_base=100, mw_salt=100 * (SALT_PER_BASE[1] + 1)) is None
