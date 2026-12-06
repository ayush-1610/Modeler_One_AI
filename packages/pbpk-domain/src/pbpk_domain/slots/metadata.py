"""Split dimensions for observed data and dissolution (docs/plans/2026-12-05-slot-first-data-room.md, decision 6;
task T8).

Any metadata column that differs splits the data: observed data into curves, dissolution into profiles, each its own
Formulation building block. Each dimension carries the PK-Sim observed-data extended-property name where pksim.py or
an OSP reference model uses one (harvested, never invented), else it is a custom extended property named by its id. The
data is ``metadata.yaml`` (science content: UNVERIFIED, versioned, owner approval); this module reads it.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

Kind = Literal["observed", "dissolution"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Dimension(_Frozen):
    id: str
    group: str
    label: str
    values: tuple[str, ...] = ()  # empty: open
    pksim_name: str | None = Field(default=None, min_length=1)
    name_from: str | None = Field(default=None, min_length=1)  # "pksim.py" or a file under services/engine-worker/golden/
    custom: bool = False
    maps_from: dict[str, str] = Field(default_factory=dict)  # a source vocabulary's value -> one of `values`

    @model_validator(mode="after")
    def _named(self) -> Dimension:
        if self.custom == (self.pksim_name is not None):
            raise ValueError(f"{self.id}: a dimension has a harvested PK-Sim name or is custom, not both or neither")
        if (self.pksim_name is None) != (self.name_from is None):
            raise ValueError(f"{self.id}: a harvested PK-Sim name cites where it comes from, and only it")
        if len(set(self.values)) != len(self.values):
            raise ValueError(f"{self.id}: a value is listed twice")
        if not set(self.maps_from.values()) <= set(self.values):
            raise ValueError(f"{self.id}: a mapping ends in an allowed value")
        return self

    def normalise(self, value: str) -> str:
        """The allowed value a source value stands for (via `maps_from`); an unmapped value is returned as given."""
        return self.maps_from.get(value, value)

    @property
    def property_name(self) -> str:
        """The extended-property name the dimension is written under: the PK-Sim name, else its id."""
        return self.pksim_name or self.id


class DimensionList(_Frozen):
    splits_into: Literal["curve", "formulation_building_block"]
    dimensions: tuple[Dimension, ...]

    @model_validator(mode="after")
    def _unique(self) -> DimensionList:
        for name, values in (("dimension id", [d.id for d in self.dimensions]),
                             ("property name", [d.property_name for d in self.dimensions])):
            twice = sorted({v for v in values if values.count(v) > 1})
            if twice:
                raise ValueError(f"{name} listed twice: {', '.join(twice)}")
        return self

    def get(self, dimension_id: str) -> Dimension:
        for dimension in self.dimensions:
            if dimension.id == dimension_id:
                return dimension
        raise KeyError(dimension_id)


class SplitDimensions(_Frozen):
    id: str
    version: str
    status: str
    observed: DimensionList
    dissolution: DimensionList

    @model_validator(mode="after")
    def _targets(self) -> SplitDimensions:
        if self.observed.splits_into != "curve" or self.dissolution.splits_into != "formulation_building_block":
            raise ValueError("observed data splits into curves, dissolution into Formulation building blocks")
        return self


@lru_cache(maxsize=1)
def split_dimensions() -> SplitDimensions:
    text = resources.files("pbpk_domain.slots").joinpath("metadata.yaml").read_text(encoding="utf-8")
    return SplitDimensions.model_validate(yaml.safe_load(text))


def dimensions(kind: Kind) -> DimensionList:
    if kind not in ("observed", "dissolution"):
        raise KeyError(kind)
    return getattr(split_dimensions(), kind)
