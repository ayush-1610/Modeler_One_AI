"""Population PK simulation for the validation deliveries: each subject's true parameters drawn around the drug's
published typical values (log-normal between-subject variability), a dosing history (oral, IV bolus, IV infusion,
repeated), and the plasma concentrations at each sample, then the assay's view of them (proportional error, the LLOQ,
three significant figures).

The model is a one- or two-compartment model with first-order absorption, a lag time, bioavailability, linear
clearance and an optional Michaelis-Menten pathway, integrated numerically (scipy LSODA). It stands in for the clinical
truth a client's study would have measured: its typical values are the drug's published population values, so a PBPK
model of the drug built on real PK-Sim should reproduce these profiles. It is software test data, never a PBPK result.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
from scipy.integrate import solve_ivp


@dataclass(frozen=True)
class Params:
    """One subject's (or the population's typical) parameters. Amounts in mg, volumes in L, time in h."""

    cl: float                      # linear clearance (L/h)
    v: float                       # central volume (L)
    ka: float = 1.0                # first-order absorption (1/h)
    tlag: float = 0.0              # absorption lag (h)
    f: float = 1.0                 # oral bioavailability
    q: float = 0.0                 # intercompartmental clearance (L/h); 0: one compartment
    v2: float = 0.0                # peripheral volume (L)
    vmax: float = 0.0              # Michaelis-Menten maximum rate (mg/h); 0: none
    km: float = 1.0                # Michaelis-Menten constant (mg/L)


@dataclass(frozen=True)
class Variability:
    """Between-subject variability as CV fractions (log-normal)."""

    cl: float = 0.25
    v: float = 0.20
    ka: float = 0.35
    tlag: float = 0.30
    f: float = 0.10
    vmax: float = 0.30


@dataclass(frozen=True)
class Dose:
    time: float                    # h after the first dose
    amount: float                  # mg of the molecule simulated
    route: str = "oral"            # oral, iv_bolus, iv_infusion
    duration: float = 0.0          # h, an infusion's


@dataclass
class Subject:
    id: str
    params: Params
    covariates: dict[str, float | str] = field(default_factory=dict)


def lognormal(rng: np.random.Generator, typical: float, cv: float) -> float:
    if cv <= 0 or typical == 0:
        return typical
    omega = math.sqrt(math.log(1 + cv * cv))
    return typical * math.exp(rng.normal(0.0, omega))


def draw(typical: Params, iiv: Variability, rng: np.random.Generator, **scale: float) -> Params:
    """A subject's parameters: the typical values times each subject's log-normal draw (and any covariate scale)."""
    p = replace(typical,
                cl=lognormal(rng, typical.cl, iiv.cl), v=lognormal(rng, typical.v, iiv.v),
                ka=lognormal(rng, typical.ka, iiv.ka), tlag=lognormal(rng, typical.tlag, iiv.tlag),
                f=min(1.0, lognormal(rng, typical.f, iiv.f)),
                vmax=lognormal(rng, typical.vmax, iiv.vmax) if typical.vmax else 0.0)
    return replace(p, **{k: getattr(p, k) * s for k, s in scale.items()})


def concentrations(p: Params, doses: list[Dose], times: np.ndarray | list[float]) -> np.ndarray:
    """Plasma concentrations (mg/L) at `times` (h) for the dosing history."""
    times = np.asarray(times, dtype=float)
    out = np.zeros_like(times)
    events = sorted(doses, key=lambda d: d.time)

    def rhs(_t: float, y: np.ndarray, rate: float) -> list[float]:
        gut, central, peripheral = y
        c = central / p.v
        mm = p.vmax * c / (p.km + c) if p.vmax else 0.0
        k12 = p.q / p.v if p.q else 0.0
        k21 = p.q / p.v2 if p.q and p.v2 else 0.0
        return [-p.ka * gut,
                p.ka * gut + rate - p.cl * c - mm - k12 * central + k21 * peripheral,
                k12 * central - k21 * peripheral]

    # the timeline split at every dose, lag and infusion end, so each segment has a constant infusion rate
    marks = {0.0, float(times.max())}
    for d in events:
        marks.add(d.time + (p.tlag if d.route == "oral" else 0.0))
        if d.route == "iv_infusion":
            marks.add(d.time + d.duration)
    marks = sorted(m for m in marks if m <= times.max())
    y = np.zeros(3)
    for start, end in zip(marks, [*marks[1:], marks[-1]], strict=True):
        for d in events:                                      # instantaneous inputs at this mark
            if d.route == "oral" and math.isclose(d.time + p.tlag, start):
                y[0] += d.amount * p.f
            elif d.route == "iv_bolus" and math.isclose(d.time, start):
                y[1] += d.amount
        rate = sum(d.amount / d.duration for d in events
                   if d.route == "iv_infusion" and d.time <= start < d.time + d.duration - 1e-12)
        inside = (times >= start) & (times <= end) if end > start else (times == start)
        if end > start:
            sol = solve_ivp(rhs, (start, end), y, args=(rate,), method="LSODA", rtol=1e-9, atol=1e-12, dense_output=True)
            if inside.any():
                out[inside] = sol.sol(times[inside])[1] / p.v
            y = sol.y[:, -1]
        elif inside.any():
            out[inside] = y[1] / p.v
    return np.maximum(out, 0.0)


def sig(x: float, n: int = 3) -> float:
    """x to n significant figures."""
    if x == 0 or not math.isfinite(x):
        return 0.0
    return round(x, n - 1 - math.floor(math.log10(abs(x))))


def fmt(x: float, n: int = 3) -> str:
    """x to n significant figures, written without an exponent and without trailing noise (1230, 12.3, 0.0123)."""
    v = sig(x, n)
    digits = n - 1 - math.floor(math.log10(abs(v))) if v else 0
    return f"{v:.{max(digits, 0)}f}"


def observe(true_mg_l: np.ndarray, rng: np.random.Generator, *, prop_cv: float = 0.10, lloq_ng_ml: float,
            scale: float = 1000.0, n_sig: int = 3) -> list[float | None]:
    """The assay's result for each true concentration (mg/L), in ng/mL (scale 1000): a proportional error, three
    significant figures, and None below the LLOQ."""
    result: list[float | None] = []
    for c in true_mg_l:
        measured = c * scale * math.exp(rng.normal(0.0, prop_cv)) if c > 0 else 0.0
        result.append(sig(measured, n_sig) if measured >= lloq_ng_ml else None)
    return result


def actual_times(nominal: list[float], rng: np.random.Generator, *, jitter_min: float = 3.0) -> list[float]:
    """Actual sampling times (h): nominal plus a few minutes, never before the nominal time 0 and never out of order."""
    out = []
    for t in nominal:
        if t == 0:
            out.append(0.0)
            continue
        late = abs(rng.normal(0.0, jitter_min)) / 60.0
        out.append(round(t + late, 3))
    for i in range(1, len(out)):
        out[i] = max(out[i], out[i - 1] + 0.001)
    return out
