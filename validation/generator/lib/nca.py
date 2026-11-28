"""Non-compartmental analysis and bioequivalence statistics written for the validation set, independent of the platform's
own (`pbpk_domain`): what the client's CRO would have reported, so the Data room's reproduction of it is a real check.

NCA rules (stated in each delivery's CSR, as a CRO states them):
- concentrations below the LLOQ before the first measurable one count as 0; later ones are left out;
- Cmax and tmax are the observed maximum and its time (the first, on a tie);
- AUC0-t by the linear trapezoidal rule, or linear-up/log-down (`method`);
- lambda_z by log-linear regression on the last three or more points after Cmax, the fit with the best adjusted R²
  (within 1e-4 of it, the one with more points); AUC0-inf = AUC0-t + Clast / lambda_z; t1/2 = ln 2 / lambda_z.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import numpy as np
from scipy import stats


@dataclass(frozen=True)
class Nca:
    cmax: float
    tmax: float
    auc_t: float
    auc_inf: float | None
    t_half: float | None
    lambda_z: float | None
    n_lambda: int


def nca(times: list[float], conc: list[float | None], *, method: str = "linear-up/log-down") -> Nca | None:
    """NCA of one profile (None for a profile with no measurable concentration)."""
    pts: list[tuple[float, float]] = []
    seen = False
    for t, c in zip(times, conc, strict=True):
        if c is None:
            if not seen:
                pts.append((t, 0.0))
            continue
        seen = True
        pts.append((t, float(c)))
    if not seen:
        return None
    cmax = max(c for _t, c in pts)
    tmax = next(t for t, c in pts if c == cmax)
    auc = 0.0
    for (t1, c1), (t2, c2) in itertools.pairwise(pts):
        dt = t2 - t1
        if method == "linear-up/log-down" and c2 < c1 and c2 > 0 and c1 > 0:
            auc += dt * (c1 - c2) / math.log(c1 / c2)
        else:
            auc += dt * (c1 + c2) / 2
    after = [(t, c) for t, c in pts if t > tmax and c > 0]
    best: tuple[float, float, int] | None = None                 # (adjusted R², lambda, n)
    for n in range(3, len(after) + 1):
        tail = after[-n:]
        x = np.array([t for t, _c in tail])
        y = np.log([c for _t, c in tail])
        fit = stats.linregress(x, y)
        if fit.slope >= 0:
            continue
        r2 = fit.rvalue ** 2
        adj = 1 - (1 - r2) * (n - 1) / (n - 2) if n > 2 else r2
        if best is None or adj > best[0] + 1e-4 or (abs(adj - best[0]) <= 1e-4 and n > best[2]):
            best = (adj, -fit.slope, n)
    if best is None:
        return Nca(cmax, tmax, auc, None, None, None, 0)
    lam = best[1]
    clast = next(c for _t, c in reversed(pts) if c > 0)
    return Nca(cmax, tmax, auc, auc + clast / lam, math.log(2) / lam, lam, best[2])


@dataclass(frozen=True)
class Be:
    gmr: float                    # %
    ci_low: float                 # %
    ci_high: float                # %
    cv_w: float                   # % within-subject CV
    n: int


def crossover_be(rows: list[tuple[str, float, float]]) -> Be:
    """The standard 2x2 crossover analysis of (sequence, test, reference) per subject on the log scale: the treatment
    difference is the mean of the two sequences' mean log differences; the MSE is their pooled within-sequence variance
    over 2, on n - 2 degrees of freedom; the 90 % CI from Student's t."""
    by: dict[str, list[float]] = {}
    for seq, test, ref in rows:
        by.setdefault(seq, []).append(math.log(test) - math.log(ref))
    groups = [np.array(v) for v in by.values()]
    n = sum(len(g) for g in groups)
    diff = float(np.mean([g.mean() for g in groups]))
    pooled = sum(((g - g.mean()) ** 2).sum() for g in groups) / (n - len(groups))
    mse = pooled / 2
    se = math.sqrt(mse / 2 * sum(1 / len(g) for g in groups))
    t = stats.t.ppf(0.95, n - len(groups))
    return Be(100 * math.exp(diff), 100 * math.exp(diff - t * se), 100 * math.exp(diff + t * se),
              100 * math.sqrt(math.exp(mse) - 1), n)


def paired_ratio(rows: list[tuple[float, float]]) -> Be:
    """A fixed-sequence (or paired) comparison of (test, reference) per subject: the geometric mean ratio of the pairs
    with the 90 % CI of the mean log difference (n - 1 degrees of freedom). CVw is that of the differences."""
    d = np.array([math.log(a) - math.log(b) for a, b in rows])
    n = len(d)
    se = d.std(ddof=1) / math.sqrt(n)
    t = stats.t.ppf(0.95, n - 1)
    mse = d.var(ddof=1) / 2
    return Be(100 * math.exp(d.mean()), 100 * math.exp(d.mean() - t * se), 100 * math.exp(d.mean() + t * se),
              100 * math.sqrt(math.exp(mse) - 1), n)


def geomean(values: list[float]) -> float:
    return math.exp(sum(math.log(v) for v in values) / len(values))
