"""Dissolution profiles for the validation deliveries: a batch's mean release follows a Weibull curve, each vessel
scattering around it, as a QC laboratory's USP 2 data do; f2 by the FDA/EMA rule."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Weibull:
    td: float                     # min: the time to 63.2 % of fmax
    beta: float                   # shape
    fmax: float = 100.0           # % of label claim at the plateau
    tlag: float = 0.0             # min

    def at(self, t: float) -> float:
        if t <= self.tlag:
            return 0.0
        return self.fmax * (1 - math.exp(-(((t - self.tlag) / self.td) ** self.beta)))


def vessels(curve: Weibull, times: list[float], n: int, rng: np.random.Generator, *, td_cv: float = 0.08,
            noise_sd: float = 1.2, decimals: int = 0) -> list[list[float]]:
    """n vessels' % dissolved at each time: each vessel's own td (log-normal), a reading error, never above 105 % nor
    falling over time (cumulative release)."""
    out = []
    for _ in range(n):
        own = Weibull(curve.td * math.exp(rng.normal(0.0, td_cv)), curve.beta, curve.fmax + rng.normal(0.0, 1.0), curve.tlag)
        row: list[float] = []
        for t in times:
            v = min(105.0, max(0.0, own.at(t) + rng.normal(0.0, noise_sd)))
            if row:
                v = max(v, row[-1] - 0.6)          # a small dip is real reading noise; no real fall
            row.append(round(v, decimals) if decimals else float(round(v)))
        out.append(row)
    return out


def mean(profile: list[list[float]]) -> list[float]:
    return [round(sum(v[i] for v in profile) / len(profile), 1) for i in range(len(profile[0]))]


def sd(profile: list[list[float]]) -> list[float]:
    m = mean(profile)
    n = len(profile)
    return [round(math.sqrt(sum((v[i] - m[i]) ** 2 for v in profile) / (n - 1)), 1) for i in range(len(m))]


def f2(test: list[float], ref: list[float], times: list[float]) -> tuple[float | None, str]:
    """f2 over the points up to the first at which both are at or above 85 % (that point included), zero excluded;
    None with the reason when f2 does not apply (both at or above 85 % by 15 min: very rapid, f2 not needed)."""
    if any(t == 15 for t in times):
        i15 = times.index(15)
        if test[i15] >= 85 and ref[i15] >= 85:
            return None, "both release 85 % or more within 15 min: f2 not needed"
    pts = []
    for t, a, b in zip(times, test, ref, strict=True):
        if t == 0:
            continue
        pts.append((a, b))
        if a >= 85 and b >= 85:
            break
    msd = sum((a - b) ** 2 for a, b in pts) / len(pts)
    return round(50 * math.log10(100 / math.sqrt(1 + msd)), 1), f"{len(pts)} time points"
