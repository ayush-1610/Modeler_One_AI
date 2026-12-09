"""The simulated individual's kidney, read from PK-Sim, and the GFR-fraction ceiling it sets (T37).

PK-Sim's Glomerular Filtration process clears GFR fraction × fu × GFR of plasma; the kidney cannot clear more than the
plasma that flows through it (CL_renal ≤ RPF), so GFR fraction ≤ RPF / (fu × GFR) = 1 / (FF × fu), with RPF the kidney
blood flow × (1 − hematocrit) and FF = GFR / RPF (owner's decision 2026-12-08; `docs/sme/2026-12-review-pack-p1.md` §1;
UNVERIFIED until the SME confirms it). The B:P form of the ceiling is an open SME question and is not built.

The names and units below are PK-Sim's own, harvested from simulations the engine built (2026-12-08,
`services/orchestrator/tests/fixtures/engine/kidney-parameters-2026-12-08/`): never typed from memory. The values are
read back from the model PK-Sim builds for each individual (`run_job.R` `read_parameters`); nothing here assumes one.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict

GFR_PATH = "Organism|Kidney|GFR"                       # the individual's total GFR, a formula of its physiology
BLOOD_FLOW_PATH = "Organism|Kidney|Blood flow rate"    # the kidney's blood flow, a formula of its physiology
HEMATOCRIT_PATH = "Organism|Hematocrit"
FLOW_UNIT = "l/min"                                    # PK-Sim's base unit for both flows, as harvested
# what a simulate job asks the engine to read back (`options.read_parameters`): each path in the unit it is reported in
READ_PARAMETERS: tuple[dict[str, str], ...] = (
    {"path": GFR_PATH, "unit": FLOW_UNIT},
    {"path": BLOOD_FLOW_PATH, "unit": FLOW_UNIT},
    {"path": HEMATOCRIT_PATH, "unit": ""},
)


class KidneyReading(BaseModel):
    """One simulated individual's kidney as PK-Sim built it: total GFR and kidney blood flow in l/min, hematocrit."""

    model_config = ConfigDict(frozen=True)

    simulation: str
    gfr_l_min: float
    blood_flow_l_min: float
    hematocrit: float

    @property
    def renal_plasma_flow_l_min(self) -> float:
        return self.blood_flow_l_min * (1.0 - self.hematocrit)

    @property
    def filtration_fraction(self) -> float:
        return self.gfr_l_min / self.renal_plasma_flow_l_min

    def ceiling(self, fu: float) -> float:
        """The highest GFR fraction this individual's kidney allows for a compound with this fraction unbound:
        RPF / (fu × GFR) = 1 / (FF × fu)."""
        return self.renal_plasma_flow_l_min / (fu * self.gfr_l_min)


def _number(entry: Any) -> float | None:
    value = entry.get("value") if isinstance(entry, Mapping) else None
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return float(value)


def readings(parameters: Mapping[str, Any]) -> tuple[tuple[KidneyReading, ...], tuple[str, ...]]:
    """The kidney of each simulation in the engine's `parameters.json` ({simulation: {path: {value, unit, ...}}}), and
    what could not be read (a simulation without one of the paths, a unit other than the one asked, a value no kidney
    has). Nothing is computed beyond reading: every number is the engine's."""
    found: list[KidneyReading] = []
    problems: list[str] = []
    for simulation, values in sorted(parameters.items()):
        if not isinstance(values, Mapping):
            problems.append(f"{simulation}: nothing read")
            continue
        got: dict[str, float] = {}
        for asked in READ_PARAMETERS:
            entry = values.get(asked["path"])
            number = _number(entry)
            unit = (entry or {}).get("unit", "") if isinstance(entry, Mapping) else ""
            if number is None:
                problems.append(f"{simulation}: no {asked['path']}")
            elif (unit or "") != asked["unit"]:
                problems.append(f"{simulation}: {asked['path']} in {unit!r}, not {asked['unit']!r}")
            else:
                got[asked["path"]] = number
        if len(got) < len(READ_PARAMETERS):
            continue
        reading = KidneyReading(simulation=simulation, gfr_l_min=got[GFR_PATH], blood_flow_l_min=got[BLOOD_FLOW_PATH],
                                hematocrit=got[HEMATOCRIT_PATH])
        if not (reading.gfr_l_min > 0 and 0 <= reading.hematocrit < 1 and reading.renal_plasma_flow_l_min > reading.gfr_l_min):
            problems.append(f"{simulation}: GFR {reading.gfr_l_min:g} l/min, blood flow {reading.blood_flow_l_min:g} l/min, "
                            f"hematocrit {reading.hematocrit:g} describe no kidney")
            continue
        found.append(reading)
    return tuple(found), tuple(problems)


def gfr_fraction_ceiling(kidneys: tuple[KidneyReading, ...], fu: float | None) -> tuple[float, KidneyReading] | None:
    """The ceiling every simulated individual allows (the lowest of theirs) and the individual that sets it; None with
    no individual or no usable fu (0 < fu ≤ 1): then no ceiling is computed and a person sets the bound."""
    if not kidneys or fu is None or isinstance(fu, bool) or not 0 < fu <= 1:
        return None
    lowest = min(kidneys, key=lambda k: k.ceiling(fu))
    return lowest.ceiling(fu), lowest
