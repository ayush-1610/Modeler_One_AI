"""A deterministic corpus of study sets and questions for the split's no-change test (FS-23).

`tests/data/split_golden_fs23.json` holds the splits of this corpus computed by `split_studies` on `origin/main` before
the "selection" role existed (cd56cb6). Regenerate it only for an approved change to the split rules:
    uv run python packages/pbpk-domain/tests/split_corpus.py > packages/pbpk-domain/tests/data/split_golden_fs23.json
"""

from __future__ import annotations

import json
import random
from typing import Any

from pbpk_domain.campaign.split import (
    FoodState,
    FormulationKind,
    QuestionOfInterest,
    Route,
    SpecialPopulation,
    Statistic,
    StudyClass,
    StudyRecord,
    split_studies,
)

SEED = 20261211
N_CASES = 400
_DOSES = (10.0, 50.0, 100.0, 250.0, 500.0)
_FLAGGED = (StudyClass.DDI, StudyClass.PGX, StudyClass.SPECIAL, StudyClass.PRECLINICAL)


def _study(rng: random.Random, i: int, analyte: str | None) -> StudyRecord:
    kw: dict[str, Any] = {
        "study_id": f"S{i:02d}", "n": rng.randint(1, 30), "n_timepoints": rng.randint(1, 20),
        "dose_mg": rng.choice(_DOSES), "dose_per_kg": rng.random() < 0.1,
        "route": rng.choice([Route.ORAL] * 4 + [Route.IV_BOLUS, Route.IV_INFUSION, Route.OTHER]),
        "food_state": rng.choice([FoodState.FASTED] * 3 + [FoodState.FED]),
        "formulation": rng.choice(list(FormulationKind)), "statistic": rng.choice(list(Statistic)),
        "multiple_dose_levels": rng.random() < 0.2, "analyte": analyte,
        "matrices": frozenset(rng.sample(["plasma", "urine", "feces"], rng.randint(1, 3))),
    }
    if kw["route"] is Route.IV_INFUSION:
        kw["infusion_time_min"] = 30.0
    if rng.random() < 0.2:
        kw.update(design="MD", dosing_interval_h=12.0, n_doses=rng.randint(2, 10))
    flag = rng.random()
    if flag < 0.04:
        kw["species"] = "Rat"
    elif flag < 0.08:
        kw["special_population"] = rng.choice(list(SpecialPopulation))
    elif flag < 0.10:
        kw["population_type"] = "patient"
    elif flag < 0.14:
        kw["genotype"] = "CYP2D6 PM"
    elif flag < 0.18:
        kw["co_medication"] = "itraconazole"
    return StudyRecord(**kw)


def cases() -> list[tuple[list[StudyRecord], QuestionOfInterest]]:
    rng = random.Random(SEED)
    out = []
    for _ in range(N_CASES):
        analytes = [None] if rng.random() < 0.85 else ["parent", "metabolite"]
        studies = [_study(rng, i, rng.choice(analytes)) for i in range(rng.randint(1, 9))]
        question = QuestionOfInterest(
            food_effect=rng.random() < 0.25, measured_fed_solubility=rng.random() < 0.25,
            planned_applications=frozenset(c for c in _FLAGGED if rng.random() < 0.3))
        out.append((studies, question))
    return out


def splits() -> list[dict[str, Any]]:
    return [split_studies(studies, question).model_dump(mode="json") for studies, question in cases()]


if __name__ == "__main__":
    print(json.dumps(splits(), separators=(",", ":"), sort_keys=True))
