"""Project 3: midazolam IV and oral, a model build and verification (APP-01) and the CYP3A4 DDI with itraconazole
(APP-03) for the FDA, delivered as a CRO's CDISC transfer: SDTM PC, EX, DM and PP datasets (SAS transport) pooling two
clinical pharmacology studies, with a reviewer's guide, the CSR synopses, a technical proposal, a drug substance summary
and an itraconazole prescribing-information extract.

The client (an invented biotech) runs a CYP3A4 probe programme. It wants a midazolam PBPK model built and verified on
its own data (VTX-101: 1 mg IV over 2 min against 3 mg oral syrup, a two-period crossover in 12 healthy adults) and the
exposure of oral midazolam under strong CYP3A4 inhibition predicted for a DDI label statement (VTX-102: a fixed-sequence
study, oral midazolam alone on day 1 and on day 5 one hour after the fourth daily 200 mg itraconazole dose; 14 dosed).

What the delivery holds, as a sponsor's CDISC transfer does: `pc.xpt` (both studies' concentrations line by line:
midazolam, 1'-hydroxymidazolam, itraconazole and hydroxy-itraconazole; STUDYID tells the studies apart; PCTPTREF names
each sample's reference dose), `ex.xpt` (every dose: midazolam IV or oral, itraconazole), `dm.xpt` (one line per
subject, no names or initials), `pp.xpt` (the CRO's NCA of VTX-101), `define.xml` (unsupported: the reviewer's guide is
its readable twin), the reviewer's guide (PDF), the two CSR synopses (PDF), the technical proposal (Word), the drug
substance summary (PDF) and an extract of itraconazole's prescribing information (PDF), as clients add one.

Planted on purpose (each is in the expected results): four analytes in one PC dataset, the drug first; PC names no
treatment, so each profile's comes from EX, and on day 5 of VTX-102 two products make one treatment; three itraconazole
troughs at planned time 0 on three days, told apart only by PCTPTREF (VISIT is the calendar day and never the occasion);
BLQ written "<0.100" with PCSTRESN missing; one sample NOT DONE (haemolysed); a 5-min sample in the IV period only; one
subject of VTX-102 discontinued before day 5; the CRO's NCA names the metabolite ALPHA-HYDROXYMIDAZOLAM where PC names
1'-Hydroxymidazolam (PK_ANALYTE_NOT_IN_DATA); one IV profile's lambda_z picked by the CRO's analyst over the last three
points; two log P values in one file (measured 3.1, a published model's optimised 2.90); fu a literature value; the
itraconazole extract is about the perpetrator and names midazolam (FILE_NAMES_NOT_THE_DRUG stays silent; its MW, log P
and binding are itraconazole's, never midazolam's); the proposal says itraconazole is taken "with food" (Start's code
reading drafts APP-12 from it); the day-5 midazolam dose follows a breakfast by 1 h while day 1 is fasted; the IV dose
is a 2-min injection whose duration only EXSTDTC/EXENDTC say; no dissolution (a syrup and an injection).

Truth: midazolam's published PK (IV CL about 25 L/h, Vss about 78 L, t1/2 about 2.7 h; oral F about 0.33 from gut-wall
and hepatic first pass, the liver well stirred so a subject's clearance never reaches its blood flow; 1'-hydroxymidazolam
formed from 60 % of CL and presystemically, its own clearance high), and itraconazole's inhibition, driven by each
subject's own itraconazole and hydroxy-itraconazole exposure (a simple accumulation model: day-5 trough about 330
ng/mL), cutting the typical subject's hepatic CYP3A4 intrinsic clearance by about 79 % and the gut wall's metabolism by
about 74 % (CL x 0.37, F x 2.3: oral AUC about 6-fold, Cmax about 2.6-fold; the 13 subjects observed 6.2-fold and
2.5-fold). The breakfast an hour before the day-5 dose is given no effect on the syrup. Software test data, never a PBPK
result.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from itertools import pairwise

import numpy as np
from lib import nca as nca_lib
from lib import pk
from lib import writers as w
from lib.project import Project
from scipy import stats
from scipy.integrate import solve_ivp

SEED = 303
SLUG = "03-midazolam-ddi"
TITLE = "Midazolam IV and oral: model build and CYP3A4 DDI with itraconazole (FDA)"
DELIVERY = "VTX clinical pharmacology CDISC transfer"
SPONSOR = "Veltrix Therapeutics Inc."
CRO = "Brannock Clinical Pharmacology Unit"
LAB = "Tessaly Bioanalytical Services"
STUDY_A, STUDY_B = "VTX-101", "VTX-102"
SDTM = "m5/datasets/vtx-cp-pool/tabulations/sdtm"
MW_MDZ, MW_OH = 325.78, 341.77                                  # midazolam C18H13ClFN3; 1'-OH-midazolam C18H13ClFN3O
MW_ITZ, MW_OHITZ = 705.64, 721.64
LLOQ_MDZ, LLOQ_ITZ = 0.100, 1.00                                 # ng/mL
DOSE_IV, DOSE_PO, DOSE_ITZ = 1.0, 3.0, 200.0                     # mg (midazolam base; itraconazole)
INJECTION_H = 2 / 60                                             # the 2-min IV injection
TIMES_IV = [0, 0.083, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 24]
TIMES_PO = [0, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 24]
TIMES_DDI = [0, 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 24]              # VTX-102 midazolam, days 1 and 5
TIMES_ITZ = [0, 1, 2, 3, 4, 6, 8, 12, 24]                        # VTX-102 itraconazole, day 5 (0 = the day-5 trough)
ITZ_DOSE_H = [0.0, 24.0, 48.0, 72.0, 96.0]                       # days 2-6, h after the first itraconazole dose
MDZ_DAY5_H = 73.0                                                # day 5 midazolam, 1 h after the itraconazole dose
TROUGH_H = {3: 24.0, 4: 48.0}                                    # the day-3 and day-4 troughs (day 5: the profile's 0 h)
N_A, N_B = 12, 14
DISCONTINUED = f"{STUDY_B}-2009"                                 # itraconazole on days 2-3 only; rash; left on day 4
NOT_DONE = (f"{STUDY_A}-1004", "PO", 2.0)                        # the haemolysed sample
ANALYTES = {"MDZ": "Midazolam", "OHMDZ": "1'-Hydroxymidazolam", "ITZ": "Itraconazole", "OHITZ": "Hydroxyitraconazole"}
PP_NAME = {"MDZ": "MIDAZOLAM", "OHMDZ": "ALPHA-HYDROXYMIDAZOLAM"}  # the CRO's NCA software names the metabolite so
EX_LABEL = {"IV": "MIDAZOLAM 1 mg INTRAVENOUS INJECTION", "PO": "MIDAZOLAM 3 mg ORAL SYRUP",
            "DDI": "ITRACONAZOLE 200 mg ORAL CAPSULE + MIDAZOLAM 3 mg ORAL SYRUP"}
PRODUCT_IV = "Midazolam hydrochloride injection 1 mg/mL"
PRODUCT_PO = "Midazolam hydrochloride oral syrup 2 mg/mL"
PRODUCT_ITZ = "Itraconazole capsules 100 mg"
LOTS = {"IV": "MZI-25-0611", "PO": "MZS-25-0418", "ITZ": "ITC-26-0102"}
LOGP_MEASURED, LOGP_OSP = 3.1, 2.90


# --- the truth: midazolam and its 1'-hydroxy metabolite, with first-pass formation ----------------------------------


@dataclass(frozen=True)
class Midazolam:
    """One subject's (or the typical) midazolam parameters: a two-compartment parent cleared in the liver (well
    stirred: the blood clearance and the hepatic availability from the unbound intrinsic clearance and the liver's
    blood flow, so the clearance never reaches the flow), a gut-wall availability, and the metabolite formed from a
    fraction of the systemic clearance and of the presystemic loss. Itraconazole inhibits the CYP3A4 share of the
    intrinsic clearance (`ih`) and of the gut wall's metabolism (`ig`). Volumes L, clearances and flows L/h."""

    clint: float = 65.5            # fu,blood x CLint (L/h of blood): plasma clearance 25 L/h (hepatic; renal < 1 %)
    v1: float = 33.0
    q: float = 42.0
    v2: float = 45.0
    ka: float = 3.0                # 1/h, the syrup
    tlag: float = 0.12             # h
    fg: float = 0.57               # gut-wall availability (CYP3A4)
    bp: float = 0.66               # blood-to-plasma ratio
    qh: float = 90.0               # hepatic blood flow
    fm: float = 0.60               # share of the clearance forming 1'-OH-midazolam
    qpre: float = 0.35             # share of the presystemic loss that reaches plasma as 1'-OH-midazolam
    f3a4: float = 0.94             # share of the clearance by CYP3A4 (the rest: UGT1A4 N-glucuronidation)
    clm: float = 60.0              # 1'-OH-midazolam's own clearance (glucuronidation)
    vm: float = 70.0
    ih: float = 0.0                # inhibition of hepatic CYP3A4 (itraconazole), 0-1
    ig: float = 0.0                # inhibition of gut-wall CYP3A4

    @property
    def _left(self) -> float:
        """The share of the intrinsic clearance left by the inhibition."""
        return (1 - self.f3a4) + self.f3a4 * (1 - self.ih)

    @property
    def cl_eff(self) -> float:
        """The plasma clearance (L/h), inhibited or not."""
        x = self.clint * self._left
        return self.bp * self.qh * x / (self.qh + x)

    @property
    def fh(self) -> float:
        return self.qh / (self.qh + self.clint * self._left)

    @property
    def f(self) -> float:
        return (1 - (1 - self.fg) * (1 - self.ig)) * self.fh

    @property
    def fm_eff(self) -> float:
        return self.fm * (1 - self.ih) / self._left

    @property
    def qpre_eff(self) -> float:
        share = self.f3a4 * (1 - self.ih) / ((1 - self.f3a4) + self.f3a4 * (1 - self.ih))
        return self.qpre * share / self.f3a4


def midazolam(p: Midazolam, route: str, dose_mg: float, times: list[float]) -> tuple[np.ndarray, np.ndarray]:
    """Plasma midazolam and 1'-OH-midazolam (mg/L) at `times` (h after the dose) for one dose: "iv" (the 2-min
    injection) or "oral" (after the lag)."""
    t = np.asarray(times, dtype=float)
    f, cl, fm, qpre, mw = p.f, p.cl_eff, p.fm_eff, p.qpre_eff, MW_OH / MW_MDZ

    def rhs(_t: float, y: np.ndarray, rate: float) -> list[float]:
        gut, a1, a2, am = y
        c1, c2 = a1 / p.v1, a2 / p.v2
        absorbed = p.ka * gut
        return [-absorbed, f * absorbed + rate - cl * c1 - p.q * c1 + p.q * c2, p.q * c1 - p.q * c2,
                mw * (fm * cl * c1 + qpre * (1 - f) * absorbed) - p.clm * am / p.vm]

    end = float(t.max())
    if route == "oral":
        segments = [(0.0, p.tlag, 0.0, 0.0), (p.tlag, end, 0.0, dose_mg)]
    else:
        segments = [(0.0, INJECTION_H, dose_mg / INJECTION_H, 0.0), (INJECTION_H, end, 0.0, 0.0)]
    y = np.zeros(4)
    parent, metab = np.zeros_like(t), np.zeros_like(t)
    for start, stop, rate, to_gut in segments:
        y[0] += to_gut
        sol = solve_ivp(rhs, (start, stop), y, args=(rate,), method="LSODA", rtol=1e-9, atol=1e-12, dense_output=True)
        inside = (t >= start) & (t <= stop)
        if inside.any():
            got = sol.sol(t[inside])
            parent[inside], metab[inside] = got[1] / p.v1, got[3] / p.vm
        y = sol.y[:, -1]
    return np.maximum(parent, 0.0), np.maximum(metab, 0.0)


# --- the truth: itraconazole and hydroxy-itraconazole (a simple accumulation model) ----------------------------------


@dataclass(frozen=True)
class Itraconazole:
    ka: float = 0.5
    tlag: float = 0.5
    f: float = 0.55                # capsules with food
    cl: float = 7.5                # L/h
    v: float = 550.0
    fm: float = 0.60               # share of the clearance forming hydroxy-itraconazole
    clm: float = 3.2
    vm: float = 120.0


def itraconazole(p: Itraconazole, doses_h: list[float], times: list[float] | np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Plasma itraconazole and hydroxy-itraconazole (mg/L) at `times` (h after the first dose) for 200 mg doses."""
    t = np.asarray(times, dtype=float)
    mw = MW_OHITZ / MW_ITZ

    def rhs(_t: float, y: np.ndarray) -> list[float]:
        gut, a, am = y
        return [-p.ka * gut, p.ka * gut - p.cl * a / p.v, mw * p.fm * p.cl * a / p.v - p.clm * am / p.vm]

    end = float(t.max())
    marks = sorted({0.0, end, *[d + p.tlag for d in doses_h if d + p.tlag < end]})
    y = np.zeros(3)
    out, outm = np.zeros_like(t), np.zeros_like(t)
    for start, stop in pairwise(marks):
        y[0] += sum(DOSE_ITZ * p.f for d in doses_h if math.isclose(d + p.tlag, start))
        sol = solve_ivp(rhs, (start, stop), y, method="LSODA", rtol=1e-9, atol=1e-12, dense_output=True)
        inside = (t >= start) & (t <= stop)
        if inside.any():
            got = sol.sol(t[inside])
            out[inside], outm[inside] = got[1] / p.v, got[2] / p.vm
        y = sol.y[:, -1]
    return np.maximum(out, 0.0), np.maximum(outm, 0.0)


K_HEPATIC, K_GUT = 180.0, 240.0        # ng/mL of itraconazole + 0.5 x hydroxy-itraconazole for half the inhibition


def inhibition(p: Itraconazole, k_h: float, k_g: float) -> tuple[float, float, float]:
    """The day-5 inhibition of hepatic and gut-wall CYP3A4 from the subject's itraconazole exposure over the 12 h
    after the midazolam dose: (I hepatic, I gut, the exposure in ng/mL)."""
    grid = np.linspace(MDZ_DAY5_H, MDZ_DAY5_H + 12, 121)
    c, cm = itraconazole(p, ITZ_DOSE_H, grid)
    exposure = float(np.mean(c + 0.5 * cm)) * 1000
    return exposure / (exposure + k_h), exposure / (exposure + k_g), exposure


# --- the population ----------------------------------------------------------------------------------------------------


def _ln(rng: np.random.Generator, cv: float) -> float:
    return math.exp(rng.normal(0.0, math.sqrt(math.log(1 + cv * cv))))


def _logit(rng: np.random.Generator, p: float, sd: float) -> float:
    x = math.log(p / (1 - p)) + rng.normal(0.0, sd)
    return 1 / (1 + math.exp(-x))


def _subject_mdz(rng: np.random.Generator, weight: float) -> Midazolam:
    t = Midazolam()
    size = weight / 75
    return replace(t, clint=t.clint * size ** 0.75 * _ln(rng, 0.45), v1=t.v1 * size * _ln(rng, 0.25),
                   q=t.q * size ** 0.75 * _ln(rng, 0.25), v2=t.v2 * size * _ln(rng, 0.25), ka=t.ka * _ln(rng, 0.45),
                   tlag=t.tlag * _ln(rng, 0.30), fg=_logit(rng, t.fg, 0.35), qh=t.qh * size ** 0.75 * _ln(rng, 0.10),
                   fm=_logit(rng, t.fm, 0.25), qpre=t.qpre * _ln(rng, 0.20), clm=t.clm * _ln(rng, 0.25),
                   vm=t.vm * _ln(rng, 0.20))


def _occasion(rng: np.random.Generator, p: Midazolam) -> Midazolam:
    """A dosing occasion's own clearance and absorption (between-occasion variability)."""
    return replace(p, clint=p.clint * _ln(rng, 0.12), ka=p.ka * _ln(rng, 0.25), fg=_logit(rng, p.fg, 0.10))


def _subject_itz(rng: np.random.Generator) -> Itraconazole:
    t = Itraconazole()
    return replace(t, ka=t.ka * _ln(rng, 0.40), tlag=t.tlag * _ln(rng, 0.30), f=min(0.9, t.f * _ln(rng, 0.25)),
                   cl=t.cl * _ln(rng, 0.40), v=t.v * _ln(rng, 0.30), clm=t.clm * _ln(rng, 0.30), vm=t.vm * _ln(rng, 0.20))


def _demographics(rng: np.random.Generator, n: int, first: int, study: str, n_female: int) -> dict[str, dict]:
    sexes = ["F"] * n_female + ["M"] * (n - n_female)
    rng.shuffle(sexes)
    out = {}
    for i, sex in enumerate(sexes):
        weight = round(float(rng.normal(66 if sex == "F" else 81, 8)), 1)
        out[f"{study}-{first + i}"] = {
            "sex": sex, "age": int(rng.integers(20, 50)), "weight": weight,
            "race": str(rng.choice(["WHITE", "WHITE", "WHITE", "BLACK OR AFRICAN AMERICAN", "ASIAN"])),
            "ethnic": "HISPANIC OR LATINO" if rng.random() < 0.2 else "NOT HISPANIC OR LATINO"}
    return out


@dataclass
class ProfileData:
    """One subject's sampled profile of one analyte after one reference dose, as the dataset writes it."""

    study: str
    subject: str
    analyte: str                   # PCTESTCD
    ref: str                       # PCTPTREF
    epoch: str
    occasion: str                  # IV, PO (VTX-101); D1, D5 (VTX-102 midazolam); D3, D4, D5I (itraconazole)
    dose_time: datetime
    nominal: list[float]
    actual: list[float]
    conc: list[float | None]       # ng/mL as measured; None below the LLOQ
    missing: set[float]            # nominal times NOT DONE


def build() -> Project:
    rng = np.random.default_rng(SEED)
    p = Project(slug=SLUG, title=TITLE, delivery_name=DELIVERY)

    # --- VTX-101: IV and oral in a two-period crossover -------------------------------------------------------------
    demo_a = _demographics(rng, N_A, 1001, STUDY_A, n_female=5)
    subjects_a = sorted(demo_a)
    seq = ["IV-PO"] * 6 + ["PO-IV"] * 6
    rng.shuffle(seq)
    sequence = dict(zip(subjects_a, seq, strict=True))
    start_a = datetime(2026, 3, 9, 8, 0, tzinfo=UTC)
    profiles: list[ProfileData] = []
    truth_a: dict[tuple[str, str], Midazolam] = {}
    for k, s in enumerate(subjects_a):
        base = _subject_mdz(rng, demo_a[s]["weight"])
        for period, route in enumerate(sequence[s].split("-"), start=1):
            par = _occasion(rng, base)
            truth_a[(s, route)] = par
            nominal = TIMES_IV if route == "IV" else TIMES_PO
            dose_time = start_a + timedelta(days=2 * (period - 1), minutes=6 * k)
            actual = pk.actual_times(nominal, rng)
            parent, metab = midazolam(par, "iv" if route == "IV" else "oral", DOSE_IV if route == "IV" else DOSE_PO, actual)
            ref = f"PERIOD {period} MIDAZOLAM DOSE"
            epoch = f"TREATMENT PERIOD {period}"
            for code, true, cv in (("MDZ", parent, 0.08), ("OHMDZ", metab, 0.10)):
                missing = {NOT_DONE[2]} if (s, route, code) == (NOT_DONE[0], NOT_DONE[1], "MDZ") else set()
                profiles.append(ProfileData(STUDY_A, s, code, ref, epoch, route, dose_time, nominal, actual,
                                            pk.observe(true, rng, prop_cv=cv, lloq_ng_ml=LLOQ_MDZ), missing))

    # --- VTX-102: midazolam alone (day 1), then with itraconazole (day 5) --------------------------------------------
    demo_b = _demographics(rng, N_B, 2001, STUDY_B, n_female=5)
    subjects_b = sorted(demo_b)
    start_b = datetime(2026, 5, 11, 8, 0, tzinfo=UTC)
    truth_b: dict[tuple[str, str], Midazolam] = {}
    itz_truth: dict[str, Itraconazole] = {}
    exposure: dict[str, float] = {}
    for k, s in enumerate(subjects_b):
        base = _subject_mdz(rng, demo_b[s]["weight"])
        itz_par = _subject_itz(rng)
        itz_truth[s] = itz_par
        k_h, k_g = K_HEPATIC * _ln(rng, 0.20), K_GUT * _ln(rng, 0.20)
        day1 = start_b + timedelta(minutes=6 * k)
        first_itz = day1 + timedelta(days=1)
        # day 1: midazolam alone, after an overnight fast
        par = _occasion(rng, base)
        truth_b[(s, "D1")] = par
        actual = pk.actual_times(TIMES_DDI, rng)
        parent, metab = midazolam(par, "oral", DOSE_PO, actual)
        for code, true, cv in (("MDZ", parent, 0.08), ("OHMDZ", metab, 0.10)):
            profiles.append(ProfileData(STUDY_B, s, code, "PERIOD 1 DAY 1 MIDAZOLAM DOSE", "TREATMENT PERIOD 1", "D1", day1,
                                        TIMES_DDI, actual, pk.observe(true, rng, prop_cv=cv, lloq_ng_ml=LLOQ_MDZ), set()))
        doses = ITZ_DOSE_H[:2] if s == DISCONTINUED else ITZ_DOSE_H
        # itraconazole troughs (day 3, day 4) and the day-5 profile (from the day-5 dose, 0 h = the day-5 trough)
        for day, at in TROUGH_H.items():
            if s == DISCONTINUED and day > 3:
                continue
            c, cm = itraconazole(itz_par, doses, [at])
            when = first_itz + timedelta(hours=at)
            for code, true in (("ITZ", c), ("OHITZ", cm)):
                profiles.append(ProfileData(STUDY_B, s, code, f"PERIOD 2 DAY {day} ITRACONAZOLE DOSE", "TREATMENT PERIOD 2",
                                            f"D{day}", when, [0.0], [0.0],
                                            pk.observe(true, rng, prop_cv=0.08, lloq_ng_ml=LLOQ_ITZ), set()))
        if s == DISCONTINUED:
            continue
        actual = pk.actual_times(TIMES_ITZ, rng)
        c, cm = itraconazole(itz_par, doses, [ITZ_DOSE_H[3] + x for x in actual])
        for code, true in (("ITZ", c), ("OHITZ", cm)):
            profiles.append(ProfileData(STUDY_B, s, code, "PERIOD 2 DAY 5 ITRACONAZOLE DOSE", "TREATMENT PERIOD 2", "D5I",
                                        first_itz + timedelta(hours=ITZ_DOSE_H[3]), TIMES_ITZ, actual,
                                        pk.observe(true, rng, prop_cv=0.08, lloq_ng_ml=LLOQ_ITZ), set()))
        # day 5: midazolam 1 h after itraconazole (and its breakfast): CYP3A4 inhibited by the subject's own exposure
        ih, ig, exp_ng = inhibition(itz_par, k_h, k_g)
        exposure[s] = exp_ng
        par = replace(_occasion(rng, base), ih=ih, ig=ig)     # the breakfast an hour before: no effect on the syrup
        truth_b[(s, "D5")] = par
        actual = pk.actual_times(TIMES_DDI, rng)
        parent, metab = midazolam(par, "oral", DOSE_PO, actual)
        for code, true, cv in (("MDZ", parent, 0.08), ("OHMDZ", metab, 0.10)):
            profiles.append(ProfileData(STUDY_B, s, code, "PERIOD 2 DAY 5 MIDAZOLAM DOSE", "TREATMENT PERIOD 2", "D5",
                                        first_itz + timedelta(hours=MDZ_DAY5_H), TIMES_DDI, actual,
                                        pk.observe(true, rng, prop_cv=cv, lloq_ng_ml=LLOQ_MDZ), set()))

    # --- NCA: the CRO's (nominal times, linear-up/log-down) and the analyst's one lambda_z choice ------------------
    nca_of: dict[tuple[str, str, str], nca_lib.Nca] = {}
    for prof in profiles:
        if prof.analyte in ("MDZ", "OHMDZ"):
            ts, cs = _points(prof)
            res = nca_lib.nca(ts, cs)
            if res is not None:
                nca_of[(prof.subject, prof.occasion, prof.analyte)] = res
    client_nca = dict(nca_of)
    planted = _pick_last_three(profiles, nca_of)
    client_nca[planted[0]] = planted[1]

    # --- files ------------------------------------------------------------------------------------------------------
    f_pc = p.add(f"{SDTM}/pc.xpt", _pc_xpt(profiles))
    p.add(f"{SDTM}/ex.xpt", _ex_xpt(subjects_a, sequence, subjects_b, start_a, start_b))
    p.add(f"{SDTM}/dm.xpt", _dm_xpt(demo_a, sequence, demo_b, start_a, start_b))
    f_pp = p.add(f"{SDTM}/pp.xpt", _pp_xpt(profiles, client_nca))
    p.add(f"{SDTM}/define.xml", _define_xml())
    p.add(f"{SDTM}/csdrg.pdf", _reviewers_guide_pdf())
    ddi = _ddi(subjects_b, client_nca)
    p.add(f"m5/53-clin-stud-rep/{STUDY_A} CSR synopsis.pdf", _csr_a_pdf(subjects_a, demo_a, client_nca, planted))
    p.add(f"m5/53-clin-stud-rep/{STUDY_B} CSR synopsis.pdf", _csr_b_pdf(subjects_b, demo_b, client_nca, ddi, profiles))
    p.add("m3/32-body-data/Drug substance summary midazolam.pdf", _substance_pdf())
    p.add("reference/Itraconazole prescribing information (extract).pdf", _itraconazole_pdf())
    p.add("VTX technical proposal - midazolam PBPK and itraconazole DDI.docx", _proposal_docx())

    # --- the value key ----------------------------------------------------------------------------------------------
    # The room's CDISC tables are described by code: the scorer gives each concentration its STUDYID, PCTEST, USUBJID,
    # PCTPTREF (the period) and PCTPTNUM, no arm (PC names no treatment: the room's study view takes it from EX, the
    # scorer reads the table as written) and no matrix (PCSPEC is a column, not the table's constant). The key says
    # what the files hold; each row's note names the treatment the room ties the profile to.
    for prof in profiles:
        arm = _treatment(prof)
        for t_nom, c in zip(prof.nominal, prof.conc, strict=True):
            missing = t_nom in prof.missing
            p.key(file=f_pc, where="PC", study=prof.study, analyte=ANALYTES[prof.analyte], subject=prof.subject,
                  period=prof.ref, field="concentration", time=f"{t_nom:g}", time_unit="h",
                  value="NS" if missing else "BLQ" if c is None else pk.fmt(c), unit="ng/mL",
                  note=(f"PCSTRESC {'(empty, NOT DONE)' if missing else _result(c)}; PCSPEC PLASMA; the room's treatment "
                        f"(from EX): {arm}"))
    for (s, occ, code), r in sorted(client_nca.items()):
        if not s.startswith(STUDY_A):
            continue
        prof = next(x for x in profiles if x.subject == s and x.occasion == occ and x.analyte == code)
        for fld, value, unit in _pp_values(r):
            p.key(file=f_pp, where="PP", study=STUDY_A, analyte=PP_NAME[code], subject=s, period=prof.ref, field=fld,
                  value=value, unit=unit, note=f"PPCAT {PP_NAME[code]}; the room's treatment (from EX): {EX_LABEL[occ]}")
    p.studies += [
        {"study": STUDY_A, "names": "Study VTX-101;VTX 101;VTX101", "population": "healthy", "route": "iv_infusion;oral",
         "food_state": "fasted", "application": "model build and verification"},
        {"study": STUDY_B, "names": "Study VTX-102;VTX 102;VTX102", "population": "healthy", "route": "oral",
         "food_state": "fasted;fed", "application": "DDI (CYP3A4, itraconazole)"}]

    weight_a = float(np.mean([demo_a[s]["weight"] for s in subjects_a]))
    p.expected = _expected(profiles, subjects_a, subjects_b, nca_of, client_nca, planted, ddi, truth_a, truth_b,
                           weight_a)
    p.expected_md = _expected_md(p.expected)
    p.readme_md = _readme()
    return p


# --- helpers ----------------------------------------------------------------------------------------------------------


def _points(prof: ProfileData) -> tuple[list[float], list[float | None]]:
    """A profile's NCA points on nominal times, a NOT DONE sample left out."""
    pts = [(t, c) for t, c in zip(prof.nominal, prof.conc, strict=True) if t not in prof.missing]
    return [t for t, _c in pts], [c for _t, c in pts]


def _last_three(prof: ProfileData, base: nca_lib.Nca) -> nca_lib.Nca:
    """The same profile with lambda_z over its last three quantifiable points (an analyst's manual choice)."""
    ts, cs = _points(prof)
    pts = [(t, c) for t, c in zip(ts, cs, strict=True) if c is not None and c > 0 and t > base.tmax][-3:]
    fit = stats.linregress([t for t, _c in pts], np.log([c for _t, c in pts]))
    lam = -fit.slope
    return nca_lib.Nca(base.cmax, base.tmax, base.auc_t, base.auc_t + pts[-1][1] / lam, math.log(2) / lam, lam, 3)


def _last_three_times(prof: ProfileData, base: nca_lib.Nca) -> list[float]:
    ts, cs = _points(prof)
    return [t for t, c in zip(ts, cs, strict=True) if c is not None and c > 0 and t > base.tmax][-3:]


def _pick_last_three(profiles: list[ProfileData], nca_of: dict) -> tuple[tuple[str, str, str], nca_lib.Nca, list[float]]:
    """The VTX-101 IV midazolam profile whose AUC0-inf moves most when its lambda_z is taken over the last three points
    (deterministic): the CRO's analyst chose those points for it."""
    best: tuple[float, tuple[str, str, str], nca_lib.Nca, list[float]] | None = None
    for prof in profiles:
        key = (prof.subject, prof.occasion, prof.analyte)
        if prof.study != STUDY_A or prof.occasion != "IV" or prof.analyte != "MDZ" or key not in nca_of:
            continue
        base = nca_of[key]
        if base.n_lambda == 3:
            continue
        alt = _last_three(prof, base)
        change = abs(alt.auc_inf / base.auc_inf - 1)
        if best is None or change > best[0]:
            best = (change, key, alt, _last_three_times(prof, base))
    assert best is not None
    return best[1], best[2], best[3]


def _result(c: float | None) -> str:
    return f"<{LLOQ_MDZ:.3f}" if c is None else pk.fmt(c)


def _treatment(prof: ProfileData) -> str:
    """The treatment the room ties a profile to from EX (`clinical.assignments`: the products given on the occasion's
    period, each with its dose, route and dosage form, joined by " + ")."""
    if prof.study == STUDY_A:
        return EX_LABEL[prof.occasion]
    if prof.occasion == "D1":
        return EX_LABEL["PO"]
    if prof.subject == DISCONTINUED:
        return "ITRACONAZOLE 200 mg ORAL CAPSULE"
    return EX_LABEL["DDI"]


def _pp_values(r: nca_lib.Nca) -> list[tuple[str, str, str]]:
    out = [("pk.Cmax", pk.fmt(r.cmax), "ng/mL"), ("pk.tmax", f"{r.tmax:g}", "h"), ("pk.AUC_last", pk.fmt(r.auc_t, 4), "h*ng/mL")]
    if r.auc_inf is not None:
        out += [("pk.AUC_inf", pk.fmt(r.auc_inf, 4), "h*ng/mL"), ("pk.t_half", f"{r.t_half:.2f}", "h")]
    return out


def _iso(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M")


def _visit(study: str, when: datetime, start: datetime) -> tuple[int, str]:
    day = (when.date() - start.date()).days + 1
    if study == STUDY_A:
        period = 1 if day <= 2 else 2
        return 10 * period + (day - (0 if period == 1 else 2)), f"PERIOD {period} DAY {day - (0 if period == 1 else 2)}"
    return day, f"DAY {day}"


def _pc_xpt(profiles: list[ProfileData]) -> bytes:
    columns = [("STUDYID", "Study Identifier", "char"), ("DOMAIN", "Domain Abbreviation", "char"),
               ("USUBJID", "Unique Subject Identifier", "char"), ("PCSEQ", "Sequence Number", "num"),
               ("PCTESTCD", "Pharmacokinetic Test Short Name", "char"), ("PCTEST", "Pharmacokinetic Test Name", "char"),
               ("PCORRES", "Result or Finding in Original Units", "char"), ("PCORRESU", "Original Units", "char"),
               ("PCSTRESC", "Character Result/Finding in Std Format", "char"),
               ("PCSTRESN", "Numeric Result/Finding in Standard Units", "num"), ("PCSTRESU", "Standard Units", "char"),
               ("PCSTAT", "Completion Status", "char"), ("PCREASND", "Reason Test Not Done", "char"),
               ("PCNAM", "Vendor Name", "char"), ("PCSPEC", "Specimen Material Type", "char"),
               ("PCLLOQ", "Lower Limit of Quantitation", "num"), ("VISITNUM", "Visit Number", "num"),
               ("VISIT", "Visit Name", "char"), ("EPOCH", "Epoch", "char"),
               ("PCDTC", "Date/Time of Specimen Collection", "char"), ("PCTPT", "Planned Time Point Name", "char"),
               ("PCTPTNUM", "Planned Time Point Number", "num"), ("PCELTM", "Planned Elapsed Time from Time Point Ref", "char"),
               ("PCTPTREF", "Time Point Reference", "char")]
    order = {"IV": 0, "PO": 0, "D1": 0, "D3": 1, "D4": 2, "D5I": 3, "D5": 3}
    starts = {STUDY_A: datetime(2026, 3, 9, tzinfo=UTC), STUDY_B: datetime(2026, 5, 11, tzinfo=UTC)}
    lines = []
    for prof in profiles:
        lloq = LLOQ_ITZ if prof.analyte in ("ITZ", "OHITZ") else LLOQ_MDZ
        for t_nom, t_act, c in zip(prof.nominal, prof.actual, prof.conc, strict=True):
            when = prof.dose_time + timedelta(hours=t_act)
            visitnum, visit = _visit(prof.study, when, starts[prof.study])
            missing = t_nom in prof.missing
            text = "" if missing else f"<{lloq:.3f}" if c is None and lloq < 1 else f"<{lloq:.2f}" if c is None else pk.fmt(c)
            sort = (prof.study, prof.subject, prof.dose_time if prof.study == STUDY_A else order[prof.occasion],
                    prof.analyte, t_nom)
            lines.append((sort, [prof.study, "PC", prof.subject, None, prof.analyte, ANALYTES[prof.analyte], text,
                                 "" if missing else "ng/mL", text, None if missing or c is None else float(c),
                                 "" if missing else "ng/mL", "NOT DONE" if missing else "",
                                 "SAMPLE HAEMOLYSED" if missing else "", LAB.upper(), "PLASMA", lloq, visitnum, visit,
                                 prof.epoch, _iso(when), "PRE-DOSE" if t_nom == 0 else f"{t_nom:g} H POST-DOSE",
                                 float(t_nom), "" if t_nom == 0 else f"PT{t_nom:g}H", prof.ref]))
    lines.sort(key=lambda x: x[0])
    rows, seq = [], {}
    for _sort, row in lines:
        seq[row[2]] = seq.get(row[2], 0) + 1
        row[3] = seq[row[2]]
        rows.append(row)
    return w.xpt("PC", columns, rows, label="Pharmacokinetic Concentrations")


def _ex_xpt(subjects_a, sequence, subjects_b, start_a: datetime, start_b: datetime) -> bytes:
    columns = [("STUDYID", "Study Identifier", "char"), ("DOMAIN", "Domain Abbreviation", "char"),
               ("USUBJID", "Unique Subject Identifier", "char"), ("EXSEQ", "Sequence Number", "num"),
               ("EXTRT", "Name of Treatment", "char"), ("EXDOSE", "Dose", "num"), ("EXDOSU", "Dose Units", "char"),
               ("EXDOSFRM", "Dose Form", "char"), ("EXDOSFRQ", "Dosing Frequency per Interval", "char"),
               ("EXROUTE", "Route of Administration", "char"), ("EXLOT", "Lot Number", "char"),
               ("VISITNUM", "Visit Number", "num"), ("VISIT", "Visit Name", "char"), ("EPOCH", "Epoch", "char"),
               ("EXSTDTC", "Start Date/Time of Treatment", "char"), ("EXENDTC", "End Date/Time of Treatment", "char"),
               ("EXSTDY", "Study Day of Start of Treatment", "num")]
    rows = []
    for k, s in enumerate(subjects_a):
        for period, route in enumerate(sequence[s].split("-"), start=1):
            at = start_a + timedelta(days=2 * (period - 1), minutes=6 * k)
            end = at + timedelta(minutes=2) if route == "IV" else at
            rows.append([STUDY_A, "EX", s, period, "MIDAZOLAM", DOSE_IV if route == "IV" else DOSE_PO, "mg",
                         "INJECTION" if route == "IV" else "SYRUP", "ONCE", "INTRAVENOUS" if route == "IV" else "ORAL",
                         LOTS[route], 10 * period + 1, f"PERIOD {period} DAY 1", f"TREATMENT PERIOD {period}", _iso(at),
                         _iso(end), 1 + 2 * (period - 1)])
    for k, s in enumerate(subjects_b):
        day1 = start_b + timedelta(minutes=6 * k)
        given = [["MIDAZOLAM", DOSE_PO, "mg", "SYRUP", "ONCE", "ORAL", LOTS["PO"], 1, "DAY 1", "TREATMENT PERIOD 1",
                  _iso(day1), _iso(day1), 1]]
        for day in range(2, 7):
            if s == DISCONTINUED and day > 3:
                break
            at = day1 + timedelta(days=day - 1)
            given.append(["ITRACONAZOLE", DOSE_ITZ, "mg", "CAPSULE", "QD", "ORAL", LOTS["ITZ"], day, f"DAY {day}",
                          "TREATMENT PERIOD 2", _iso(at), _iso(at), day])
            if day == 5:
                mdz = at + timedelta(hours=1)
                given.append(["MIDAZOLAM", DOSE_PO, "mg", "SYRUP", "ONCE", "ORAL", LOTS["PO"], 5, "DAY 5",
                              "TREATMENT PERIOD 2", _iso(mdz), _iso(mdz), 5])
        rows += [[STUDY_B, "EX", s, n, *cells] for n, cells in enumerate(given, start=1)]
    return w.xpt("EX", columns, rows, label="Exposure")


def _dm_xpt(demo_a, sequence, demo_b, start_a: datetime, start_b: datetime) -> bytes:
    columns = [("STUDYID", "Study Identifier", "char"), ("DOMAIN", "Domain Abbreviation", "char"),
               ("USUBJID", "Unique Subject Identifier", "char"), ("SUBJID", "Subject Identifier for the Study", "char"),
               ("RFSTDTC", "Subject Reference Start Date/Time", "char"), ("RFENDTC", "Subject Reference End Date/Time", "char"),
               ("SITEID", "Study Site Identifier", "char"), ("AGE", "Age", "num"), ("AGEU", "Age Units", "char"),
               ("SEX", "Sex", "char"), ("RACE", "Race", "char"), ("ETHNIC", "Ethnicity", "char"),
               ("ARMCD", "Planned Arm Code", "char"), ("ARM", "Description of Planned Arm", "char"),
               ("ACTARMCD", "Actual Arm Code", "char"), ("ACTARM", "Description of Actual Arm", "char"),
               ("COUNTRY", "Country", "char")]
    arm_text = {"IV-PO": "MIDAZOLAM 1 MG IV, THEN MIDAZOLAM 3 MG ORAL", "PO-IV": "MIDAZOLAM 3 MG ORAL, THEN MIDAZOLAM 1 MG IV"}
    rows = []
    for k, (s, d) in enumerate(sorted(demo_a.items())):
        at = start_a + timedelta(minutes=6 * k)
        rows.append([STUDY_A, "DM", s, s.rsplit("-", 1)[1], at.strftime("%Y-%m-%d"),
                     (at + timedelta(days=3)).strftime("%Y-%m-%d"),
                     "01", d["age"], "YEARS", d["sex"], d["race"], d["ethnic"], sequence[s], arm_text[sequence[s]],
                     sequence[s], arm_text[sequence[s]], "USA"])
    ddi_arm = "MIDAZOLAM 3 MG ORAL; ITRACONAZOLE 200 MG QD DAYS 2-6 + MIDAZOLAM 3 MG ORAL DAY 5"
    for k, (s, d) in enumerate(sorted(demo_b.items())):
        at = start_b + timedelta(minutes=6 * k)
        end = at + timedelta(days=3 if s == DISCONTINUED else 6)
        rows.append([STUDY_B, "DM", s, s.rsplit("-", 1)[1], at.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"), "01",
                     d["age"], "YEARS", d["sex"], d["race"], d["ethnic"], "MDZ-ITZ", ddi_arm, "MDZ-ITZ", ddi_arm, "USA"])
    return w.xpt("DM", columns, rows, label="Demographics")


def _pp_xpt(profiles: list[ProfileData], client_nca: dict) -> bytes:
    columns = [("STUDYID", "Study Identifier", "char"), ("DOMAIN", "Domain Abbreviation", "char"),
               ("USUBJID", "Unique Subject Identifier", "char"), ("PPSEQ", "Sequence Number", "num"),
               ("PPTESTCD", "Parameter Short Name", "char"), ("PPTEST", "Parameter Name", "char"),
               ("PPCAT", "Parameter Category", "char"), ("PPSCAT", "Parameter Subcategory", "char"),
               ("PPORRES", "Result or Finding in Original Units", "char"), ("PPORRESU", "Original Units", "char"),
               ("PPSTRESC", "Character Result/Finding in Std Format", "char"),
               ("PPSTRESN", "Numeric Result/Finding in Standard Units", "num"), ("PPSTRESU", "Standard Units", "char"),
               ("PPSPEC", "Specimen Material Type", "char"), ("PPTPTREF", "Time Point Reference", "char"),
               ("EPOCH", "Epoch", "char"), ("PPRFTDTC", "Date/Time of Reference Point", "char")]
    names = {"pk.Cmax": ("CMAX", "Max Conc"), "pk.tmax": ("TMAX", "Time of CMAX"),
             "pk.AUC_last": ("AUCLST", "AUC to Last Nonzero Conc"), "pk.AUC_inf": ("AUCIFO", "AUC Infinity Obs"),
             "pk.t_half": ("LAMZHL", "Half-Life Lambda z")}
    rows = []
    for s in sorted({x.subject for x in profiles if x.study == STUDY_A}):
        n = 0
        mine = [x for x in profiles if x.subject == s and x.analyte in PP_NAME]
        for prof in sorted(mine, key=lambda x: (x.dose_time, x.analyte)):
            r = client_nca.get((s, prof.occasion, prof.analyte))
            if r is None:
                continue
            for fld, value, unit in _pp_values(r):
                n += 1
                code, test = names[fld]
                rows.append([STUDY_A, "PP", s, n, code, test, PP_NAME[prof.analyte], "NON-COMPARTMENTAL", value, unit,
                             value, float(value), unit, "PLASMA", prof.ref, prof.epoch, _iso(prof.dose_time)])
    return w.xpt("PP", columns, rows, label="Pharmacokinetic Parameters")


def _define_xml() -> bytes:
    groups = [("PC", "Pharmacokinetic Concentrations", "pc.xpt"), ("EX", "Exposure", "ex.xpt"), ("DM", "Demographics", "dm.xpt"),
              ("PP", "Pharmacokinetic Parameters", "pp.xpt")]
    defs = "\n".join(
        f'    <ItemGroupDef OID="IG.{d}" Name="{d}" Domain="{d}" Repeating="{"No" if d == "DM" else "Yes"}" '
        f'SASDatasetName="{d}" def:Structure="One record per subject" def:ArchiveLocationID="LF.{d}">\n'
        f'      <Description><TranslatedText xml:lang="en">{label}</TranslatedText></Description>\n'
        f'      <def:leaf ID="LF.{d}" xlink:href="{href}"><def:title>{href}</def:title></def:leaf>\n'
        f'    </ItemGroupDef>' for d, label, href in groups)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- {w.MARK} -->
<ODM xmlns="http://www.cdisc.org/ns/odm/v1.3" xmlns:def="http://www.cdisc.org/ns/def/v2.0"
     xmlns:xlink="http://www.w3.org/1999/xlink" ODMVersion="1.3.2" FileType="Snapshot" FileOID="VTX-CP-POOL.define"
     CreationDateTime="2026-11-02T09:30:00">
  <Study OID="VTX-CP-POOL">
    <GlobalVariables><StudyName>VTX-101 and VTX-102</StudyName>
      <StudyDescription>{SPONSOR} clinical pharmacology pool (SDTM IG 3.3). {w.MARK}</StudyDescription>
      <ProtocolName>VTX-101; VTX-102</ProtocolName></GlobalVariables>
    <MetaDataVersion OID="MDV.1" Name="SDTM pool" def:DefineVersion="2.0.0">
{defs}
    </MetaDataVersion>
  </Study>
</ODM>
""".encode()


def _reviewers_guide_pdf() -> bytes:
    d = w.Doc("Clinical Study Data Reviewer's Guide: VTX-101 and VTX-102 (pooled SDTM)",
              header=f"{SPONSOR}  |  CDISC transfer  |  Confidential")
    d.h("1. Introduction", 1)
    d.p(f"This guide describes the SDTM datasets of two clinical pharmacology studies of {SPONSOR}, transferred by "
        f"{CRO} as one pool: each dataset holds both studies, the variable STUDYID telling them apart, and is sorted by "
        "STUDYID and USUBJID. SDTM IG 3.3, controlled terminology 2026-06-27. No ADaM datasets are part of this transfer.")
    d.table(["Study", "Design", "Treatments", "Subjects"],
            [[STUDY_A, "Open-label, randomised, two-period crossover; washout 2 days",
              "Midazolam 1 mg IV (2-min injection) and midazolam 3 mg oral syrup (2 mg/mL), fasted", "12"],
             [STUDY_B, "Open-label, fixed-sequence drug interaction study",
              ("Day 1: midazolam 3 mg oral syrup. Days 2-6: itraconazole 200 mg once daily after breakfast. Day 5: "
              "midazolam 3 mg oral syrup 1 h after the itraconazole dose"), "14 dosed, 13 completed"]],
            caption="Table 1. Studies in the pool")
    d.h("2. Datasets", 1)
    d.table(["Dataset", "Description", "Structure"],
            [["DM", "Demographics", "One record per subject"],
             ["EX", "Exposure", "One record per dose administered"],
             ["PC", "Pharmacokinetic concentrations", "One record per analyte per sample"],
             ["PP", "Pharmacokinetic parameters (VTX-101 only)", "One record per parameter per analyte per profile"],
             ["define.xml", "Dataset definitions (Define-XML 2.0)", ""]], caption="Table 2. Datasets")
    d.h("3. Conventions", 1)
    d.bullets([
        ("PC holds four analytes (PCTESTCD): MDZ midazolam, OHMDZ 1'-hydroxymidazolam (both studies), ITZ itraconazole "
        "and OHITZ hydroxyitraconazole (VTX-102 only), all in human plasma (PCSPEC PLASMA), by validated LC-MS/MS."),
        ("PCTPTREF names the dose each sample's planned time counts from, PCTPTNUM the planned time in hours after it, "
        "PCELTM the same as an ISO 8601 duration. VISIT is the calendar visit: a 24 h sample is on the next day's visit. "
        "Itraconazole troughs on days 3, 4 and 5 are each at planned time 0 of that day's itraconazole dose."),
        ("Results below the lower limit of quantitation are written '<0.100' (midazolam, 1'-hydroxymidazolam; LLOQ "
        "0.100 ng/mL) or '<1.00' (itraconazole, hydroxyitraconazole; LLOQ 1.00 ng/mL) in PCORRES and PCSTRESC, with "
        "PCSTRESN missing; PCLLOQ holds the LLOQ. A sample not analysed has PCSTAT 'NOT DONE' and its reason in PCREASND."),
        ("EX records every dose; the IV injection's start and end are EXSTDTC and EXENDTC (2 minutes apart). EPOCH "
        "names the treatment period in EX, PC and PP."),
        "DM holds no names, initials or dates of birth; AGE is the age at screening in years.",
        ("PP holds the non-compartmental analysis of VTX-101 (PPSCAT 'NON-COMPARTMENTAL'): CMAX, TMAX, AUCLST, AUCIFO, "
        "LAMZHL, on nominal sampling times, linear-up/log-down trapezoidal rule. PPCAT names the analyte as the NCA "
        "software does: MIDAZOLAM, and ALPHA-HYDROXYMIDAZOLAM for 1'-hydroxymidazolam. PPTPTREF names the profile's dose "
        "as PCTPTREF does. The NCA of VTX-102 is reported in its CSR only.")])
    d.h("4. Data issues", 1)
    d.bullets([f"{STUDY_A}: one sample not analysed (subject {NOT_DONE[0]}, oral period, 2 h: haemolysed).",
               (f"{STUDY_B}: subject {DISCONTINUED} discontinued on day 4 (adverse event: rash) after two itraconazole "
               "doses; no day-5 samples.")])
    return d.pdf()


def _gm_cv(values: list[float]) -> str:
    logs = np.log(values)
    cv = 100 * math.sqrt(math.exp(float(np.var(logs, ddof=1))) - 1)
    return f"{nca_lib.geomean(values):.3g} ({cv:.0f})"


def _csr_a_pdf(subjects, demo, client_nca, planted) -> bytes:
    n_f = sum(1 for s in subjects if demo[s]["sex"] == "F")
    ages = [demo[s]["age"] for s in subjects]
    weights = [demo[s]["weight"] for s in subjects]

    def vals(occ: str, code: str, attr: str) -> list[float]:
        return [getattr(client_nca[(s, occ, code)], attr) for s in subjects if (s, occ, code) in client_nca
                and getattr(client_nca[(s, occ, code)], attr) is not None]

    def med(occ: str, code: str) -> str:
        t = vals(occ, code, "tmax")
        return f"{float(np.median(t)):g} ({min(t):g}-{max(t):g})"

    cl = [DOSE_IV * 1000 / client_nca[(s, "IV", "MDZ")].auc_inf for s in subjects]
    f_ratio = nca_lib.paired_ratio([(client_nca[(s, "PO", "MDZ")].auc_inf / DOSE_PO,
                                     client_nca[(s, "IV", "MDZ")].auc_inf / DOSE_IV) for s in subjects])
    d = w.Doc(f"Clinical Study Report Synopsis: {STUDY_A}", header=f"{SPONSOR}  |  {STUDY_A}  |  Confidential")
    d.kv([("Title", ("An open-label, randomised, two-period crossover study of the pharmacokinetics and absolute "
                    "bioavailability of midazolam after a 1 mg intravenous dose and a 3 mg oral dose in healthy adults")),
          ("Sponsor", SPONSOR), ("Clinical unit", CRO), ("Study period", "09 Mar 2026 to 14 Mar 2026"),
          ("Treatments", (f"IV: {PRODUCT_IV} (equivalent to 1 mg/mL midazolam), 1 mL injected over 2 minutes, lot "
                         f"{LOTS['IV']}. Oral: {PRODUCT_PO} (equivalent to 2 mg/mL midazolam), 1.5 mL (3 mg midazolam) "
                         f"with 240 mL water, lot {LOTS['PO']}. Both after an overnight fast of at least 10 hours.")),
          ("Washout", "2 days"),
          ("Subjects", (f"12 healthy adults randomised and dosed ({n_f} female, {12 - n_f} male); age {min(ages)}-{max(ages)} "
                       f"years (mean {np.mean(ages):.1f}); body weight mean {np.mean(weights):.1f} kg "
                       f"(range {min(weights):.1f}-{max(weights):.1f}). All 12 completed both periods.")),
          ("Sampling", ("Pre-dose and 0.083 (IV only), 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12 and 24 h after "
                       "dosing; midazolam and 1'-hydroxymidazolam in plasma.")),
          ("Bioanalysis", f"Validated LC-MS/MS ({LAB}); LLOQ 0.100 ng/mL for both analytes."),
          ("PK methods", ("Non-compartmental analysis on nominal sampling times (all samples within the protocol "
                         "windows), linear-up/log-down trapezoidal rule; concentrations below the LLOQ before the first "
                         "quantifiable one set to zero, later ones excluded; lambda_z by log-linear regression of the "
                         "terminal phase (best adjusted R2, at least three points after Cmax). One sample (subject "
                         f"{NOT_DONE[0]}, oral, 2 h) was not analysed (haemolysed)."))])
    d.h("Pharmacokinetic results: midazolam (geometric mean (CV %); tmax median (range); n = 12)", 2)
    rows = []
    for occ, label in (("IV", "IV 1 mg"), ("PO", "Oral 3 mg")):
        rows.append([label, _gm_cv(vals(occ, "MDZ", "cmax")), med(occ, "MDZ"), _gm_cv(vals(occ, "MDZ", "auc_t")),
                     _gm_cv(vals(occ, "MDZ", "auc_inf")), _gm_cv(vals(occ, "MDZ", "t_half"))])
    d.table(["Treatment", "Cmax (ng/mL)", "tmax (h)", "AUC0-t (h*ng/mL)", "AUC0-inf (h*ng/mL)", "t1/2 (h)"], rows)
    d.p(f"Clearance after the IV dose: geometric mean {nca_lib.geomean(cl):.1f} L/h. Absolute bioavailability of the oral "
        f"syrup (dose-normalised AUC0-inf, oral/IV): geometric mean ratio {f_ratio.gmr:.1f} % (90 % CI {f_ratio.ci_low:.1f}-"
        f"{f_ratio.ci_high:.1f} %).")
    d.h("Pharmacokinetic results: 1'-hydroxymidazolam (geometric mean (CV %))", 2)
    rows = []
    for occ, label in (("IV", "IV 1 mg"), ("PO", "Oral 3 mg")):
        ratio = [client_nca[(s, occ, "OHMDZ")].auc_t / client_nca[(s, occ, "MDZ")].auc_t for s in subjects]
        rows.append([label, _gm_cv(vals(occ, "OHMDZ", "cmax")), _gm_cv(vals(occ, "OHMDZ", "auc_t")),
                     f"{nca_lib.geomean(ratio):.2f}"])
    d.table(["Treatment", "Cmax (ng/mL)", "AUC0-t (h*ng/mL)", "AUC0-t ratio metabolite/parent"], rows)
    last = ", ".join(f"{t:g}" for t in planted[2][:-1]) + f" and {planted[2][-1]:g} h"
    d.p(f"Note: for subject {planted[0][0]} (IV), lambda_z was estimated by the pharmacokineticist over the last three "
        f"quantifiable concentrations ({last}), as the automatic selection was judged to reach into the distribution "
        "phase.")
    d.p("Safety: sedation scores returned to baseline within 2 h in both periods; no serious adverse event.")
    return d.pdf()


def _ddi(subjects_b, client_nca) -> dict[str, nca_lib.Be]:
    done = [s for s in subjects_b if (s, "D5", "MDZ") in client_nca]
    out = {}
    for name, attr in (("Cmax", "cmax"), ("AUC0-t", "auc_t"), ("AUC0-inf", "auc_inf")):
        out[name] = nca_lib.paired_ratio([(getattr(client_nca[(s, "D5", "MDZ")], attr),
                                           getattr(client_nca[(s, "D1", "MDZ")], attr)) for s in done])
    out["metabolite AUC0-t"] = nca_lib.paired_ratio([(client_nca[(s, "D5", "OHMDZ")].auc_t, client_nca[(s, "D1", "OHMDZ")].auc_t)
                                                     for s in done])
    return out


def _troughs(profiles: list[ProfileData], code: str, occ: str, t: float = 0.0) -> list[float]:
    return [c for x in profiles if x.analyte == code and x.occasion == occ
            for tn, c in zip(x.nominal, x.conc, strict=True) if tn == t and c is not None]


def _csr_b_pdf(subjects, demo, client_nca, ddi, profiles) -> bytes:
    n_f = sum(1 for s in subjects if demo[s]["sex"] == "F")
    ages = [demo[s]["age"] for s in subjects]
    weights = [demo[s]["weight"] for s in subjects]
    done = [s for s in subjects if (s, "D5", "MDZ") in client_nca]

    def vals(occ: str, code: str, attr: str) -> list[float]:
        return [v for s in done if (v := getattr(client_nca[(s, occ, code)], attr)) is not None]

    d = w.Doc(f"Clinical Study Report Synopsis: {STUDY_B}", header=f"{SPONSOR}  |  {STUDY_B}  |  Confidential")
    d.kv([("Title", ("An open-label, fixed-sequence study of the effect of multiple doses of itraconazole, a strong "
                    "CYP3A4 inhibitor, on the pharmacokinetics of a single oral dose of midazolam in healthy adults")),
          ("Sponsor", SPONSOR), ("Clinical unit", CRO), ("Study period", "11 May 2026 to 17 May 2026"),
          ("Treatments", (f"Day 1: {PRODUCT_PO}, 3 mg midazolam after an overnight fast. Days 2-6: {PRODUCT_ITZ}, "
                         "200 mg (two capsules) once daily immediately after a standard breakfast, lot "
                         f"{LOTS['ITZ']}. Day 5: 3 mg midazolam oral syrup 1 h after the itraconazole dose.")),
          ("Subjects", (f"14 healthy adults dosed ({n_f} female, {14 - n_f} male); age {min(ages)}-{max(ages)} years "
                       f"(mean {np.mean(ages):.1f}); body weight mean {np.mean(weights):.1f} kg.")),
          ("Disposition", (f"13 completed. Subject {DISCONTINUED} discontinued on day 4 (adverse event: mild rash) after "
                          "two itraconazole doses; it has a day-1 midazolam profile and a day-3 itraconazole trough only.")),
          ("PK population", "13 subjects with midazolam profiles on days 1 and 5."),
          ("Sampling", ("Midazolam and 1'-hydroxymidazolam: pre-dose and 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12 and 24 h after "
                       "the midazolam dose on days 1 and 5. Itraconazole and hydroxyitraconazole: before the dose on days "
                       "3, 4 and 5, and 1, 2, 3, 4, 6, 8, 12 and 24 h after the day-5 dose.")),
          ("Bioanalysis", (f"Validated LC-MS/MS ({LAB}); LLOQ 0.100 ng/mL (midazolam, 1'-hydroxymidazolam), 1.00 ng/mL "
                          "(itraconazole, hydroxyitraconazole).")),
          ("PK methods", ("Non-compartmental analysis as in VTX-101 (nominal times, linear-up/log-down). Day 5 vs day 1: "
                         "ANOVA of ln-transformed parameters with subject as a random effect; the geometric mean ratio "
                         "and its 90 % CI from the paired differences."))])
    d.h("Midazolam (geometric mean (CV %), n = 13)", 2)
    d.table(["Day", "Cmax (ng/mL)", "AUC0-t (h*ng/mL)", "AUC0-inf (h*ng/mL)", "t1/2 (h)"],
            [[label, _gm_cv(vals(occ, "MDZ", "cmax")), _gm_cv(vals(occ, "MDZ", "auc_t")), _gm_cv(vals(occ, "MDZ", "auc_inf")),
              _gm_cv(vals(occ, "MDZ", "t_half"))] for occ, label in (("D1", "Day 1 (alone)"), ("D5", "Day 5 (+ itraconazole)"))])
    d.h("Effect of itraconazole: ratio day 5 / day 1 (n = 13)", 2)
    d.table(["Parameter", "Geometric mean ratio", "90 % CI"],
            [[f"Midazolam {k}" if k != "metabolite AUC0-t" else "1'-Hydroxymidazolam AUC0-t", f"{v.gmr / 100:.2f}",
              f"{v.ci_low / 100:.2f}-{v.ci_high / 100:.2f}"] for k, v in ddi.items()])
    ratio = {occ: nca_lib.geomean([client_nca[(s, occ, "OHMDZ")].auc_t / client_nca[(s, occ, "MDZ")].auc_t for s in done])
             for occ in ("D1", "D5")}
    d.p(f"The 1'-hydroxymidazolam/midazolam AUC0-t ratio fell from {ratio['D1']:.2f} (day 1) to {ratio['D5']:.2f} (day 5).")
    d.h("Itraconazole and hydroxyitraconazole (arithmetic mean (SD), ng/mL)", 2)
    rows = []
    for label, occ in (("Day 3 trough", "D3"), ("Day 4 trough", "D4"), ("Day 5 trough", "D5I")):
        a, b = _troughs(profiles, "ITZ", occ), _troughs(profiles, "OHITZ", occ)
        rows.append([label, f"{np.mean(a):.0f} ({np.std(a, ddof=1):.0f})", f"{np.mean(b):.0f} ({np.std(b, ddof=1):.0f})"])
    peak = [max(c for c in x.conc if c is not None) for x in profiles if x.analyte == "ITZ" and x.occasion == "D5I"]
    rows.append(["Day 5 Cmax", f"{np.mean(peak):.0f} ({np.std(peak, ddof=1):.0f})", ""])
    d.table(["", "Itraconazole", "Hydroxyitraconazole"], rows)
    d.p(f"Conclusion: itraconazole 200 mg once daily increased the AUC0-inf of oral midazolam "
        f"{ddi['AUC0-inf'].gmr / 100:.1f}-fold and its Cmax {ddi['Cmax'].gmr / 100:.1f}-fold: itraconazole acted as a "
        "strong CYP3A4 inhibitor in this study (AUC ratio of 5 or more).")
    return d.pdf()


def _substance_pdf() -> bytes:
    d = w.Doc("Drug substance summary: midazolam", header=f"{SPONSOR}  |  Module 3.2.S summary")
    d.kv([("INN", "Midazolam (as midazolam hydrochloride in the injection and the syrup)"),
          ("Molecular weight", f"{MW_MDZ} g/mol (free base); 362.24 g/mol (hydrochloride)"),
          ("pKa", "6.0 (basic, imidazole nitrogen)"),
          ("log P (octanol/water)", f"{LOGP_MEASURED} (measured, shake flask, neutral form)"),
          ("Fraction unbound in plasma", "0.031 (literature value: Gertz et al. 2010; not measured in house)"),
          ("Blood-to-plasma ratio", "0.66"),
          ("Aqueous solubility", "0.13 mg/mL at pH 5.0 (25 C)"),
          ("BCS class", "1 (high solubility at the doses used, high permeability)"),
          ("Metabolism", ("Mainly CYP3A4 (1'-hydroxylation to 1'-hydroxymidazolam, the major metabolite; 4-hydroxylation "
                         "minor), in the liver and the intestinal wall; direct N-glucuronidation by UGT1A4 is a minor "
                         "pathway. 1'-Hydroxymidazolam is glucuronidated and excreted in urine.")),
          ("Renal excretion", "Less than 1 % of the dose is excreted unchanged in urine")])
    d.p(f"Note: published physiologically based models of midazolam use an optimised lipophilicity of {LOGP_OSP:.2f} "
        "instead of the measured value.")
    return d.pdf()


def _itraconazole_pdf() -> bytes:
    d = w.Doc("Itraconazole capsules 100 mg: prescribing information (extract)", header="Prescribing information extract")
    d.p("This extract reproduces the sections relevant to drug interactions. It is not the full prescribing information.",
        bold=True)
    d.h("Description", 2)
    d.p(f"Itraconazole is a triazole antifungal agent. Molecular weight {MW_ITZ} g/mol; log P 5.66 (n-octanol/aqueous "
        "buffer, pH 8.1); pKa 3.70; practically insoluble in water. Each capsule contains 100 mg itraconazole.")
    d.h("Clinical pharmacology", 2)
    d.bullets([("Absorption: the oral bioavailability of the capsules is highest when they are taken immediately after a "
               "full meal; give the capsules with food."),
               "Distribution: plasma protein binding 99.8 %; fraction unbound about 0.002.",
               ("Metabolism: extensively metabolised by CYP3A4 to several metabolites, among them hydroxy-itraconazole, "
               "which has antifungal activity and circulates at concentrations about twice those of itraconazole at "
               "steady state."),
               ("Elimination: non-linear pharmacokinetics; terminal half-life about 1 to 1.5 days after single doses and "
               "longer at steady state, reached after about 15 days of once-daily dosing.")])
    d.h("Contraindications and drug interactions", 2)
    d.p("Itraconazole and hydroxy-itraconazole are strong inhibitors of CYP3A4. Coadministration with drugs mainly "
        "metabolised by CYP3A4 can increase their plasma concentrations several-fold and prolong their effects. "
        "Coadministration with oral midazolam or triazolam is contraindicated: in clinical studies itraconazole increased "
        "the exposure of oral midazolam several-fold, with prolonged sedation. Intravenous midazolam given with "
        "itraconazole needs close monitoring, as its clearance is reduced.")
    return d.pdf()


def _proposal_docx() -> bytes:
    d = w.Doc("Technical proposal: midazolam PBPK model and CYP3A4 drug-drug interaction with itraconazole",
              header=SPONSOR)
    d.h("1. Background", 1)
    d.p(f"{SPONSOR} uses midazolam as the CYP3A4 index substrate of its clinical pharmacology programme. Two studies were "
        f"run at {CRO}: {STUDY_A} (midazolam 1 mg as an intravenous injection over 2 minutes and 3 mg as an oral syrup, a "
        f"crossover in 12 healthy adults) and {STUDY_B} (oral midazolam 3 mg alone and on day 5 of itraconazole 200 mg "
        "once daily with food, 14 healthy adults).")
    d.h("2. Objectives", 1)
    d.bullets([("To build and verify a physiologically based pharmacokinetic (PBPK) model of midazolam on the intravenous "
               f"and oral data of {STUDY_A}."),
               ("To predict the exposure of oral midazolam, the victim (object) drug, under strong CYP3A4 inhibition by "
               f"itraconazole (a strong CYP3A4 inhibitor), and to compare the prediction with {STUDY_B}."),
               "To support the drug-drug interaction (DDI) section of the label, for a submission to the FDA."])
    d.h("3. Context of use", 1)
    d.p("The model predicts the change in midazolam AUC and Cmax when given with a strong CYP3A4 inhibitor, in healthy "
        "adults, to support the DDI labelling of the CYP3A4 probe programme. Regulator: FDA.")
    d.h("4. Data provided", 1)
    d.p("The SDTM datasets of both studies (PC, EX, DM and PP) with their reviewer's guide and define.xml, the CSR "
        "synopses, the midazolam drug substance summary and an extract of the itraconazole prescribing information.")
    d.h("5. Deliverables", 1)
    d.bullets(["A model analysis plan, and a PBPK model report suitable for the FDA", "The model files and simulations"])
    return d.docx()


# --- expected results -------------------------------------------------------------------------------------------------


def _expected(profiles, subjects_a, subjects_b, nca_of, client_nca, planted, ddi, truth_a, truth_b, weight_a) -> dict:
    done = [s for s in subjects_b if (s, "D5", "MDZ") in client_nca]
    typical = Midazolam()
    t_itz = Itraconazole()
    ih_t, ig_t, exp_t = inhibition(t_itz, K_HEPATIC, K_GUT)
    inhibited = replace(typical, ih=ih_t, ig=ig_t)
    grid = list(np.linspace(0, 72, 7201))
    curves = {name: midazolam(par, route, dose, grid) for name, par, route, dose in (
        ("iv", typical, "iv", DOSE_IV), ("po", typical, "oral", DOSE_PO), ("ddi", inhibited, "oral", DOSE_PO))}

    def auc(c: np.ndarray) -> float:
        return float(np.trapezoid(c, grid)) * 1000

    model_truth = {
        "typical": {"cl_l_h": round(typical.cl_eff, 2), "vss_l": typical.v1 + typical.v2, "f_oral": round(typical.f, 3),
                    "fg": typical.fg, "fh": round(typical.fh, 3), "ka_per_h": typical.ka, "tlag_h": typical.tlag,
                    "fm_1oh": typical.fm, "cl_metabolite_l_h": typical.clm,
                    "iv_cmax_ng_ml": round(float(curves["iv"][0].max()) * 1000, 2),
                    "po_cmax_ng_ml": round(float(curves["po"][0].max()) * 1000, 2),
                    "iv_auc_ng_h_ml": round(auc(curves["iv"][0]), 2), "po_auc_ng_h_ml": round(auc(curves["po"][0]), 2),
                    "metabolite_parent_auc_ratio": {"iv": round(auc(curves["iv"][1]) / auc(curves["iv"][0]), 3),
                                                    "oral": round(auc(curves["po"][1]) / auc(curves["po"][0]), 3)}},
        "ddi_typical": {"itraconazole_exposure_ng_ml": round(exp_t, 0), "inhibition_hepatic": round(ih_t, 3),
                        "inhibition_gut": round(ig_t, 3), "cl_ratio": round(inhibited.cl_eff / typical.cl_eff, 3),
                        "f_ratio": round(inhibited.f / typical.f, 3),
                        "auc_ratio": round(auc(curves["ddi"][0]) / auc(curves["po"][0]), 2),
                        "cmax_ratio": round(float(curves["ddi"][0].max() / curves["po"][0].max()), 2),
                        "metabolite_auc_ratio": round(auc(curves["ddi"][1]) / auc(curves["po"][1]), 2)},
        "subjects": {"iv_cl_l_h_geomean": round(nca_lib.geomean([truth_a[(s, "IV")].cl_eff for s in subjects_a]), 2),
                     "oral_f_geomean": round(nca_lib.geomean([truth_a[(s, "PO")].f for s in subjects_a]), 3),
                     "ddi_inhibition_hepatic_range": [round(min(truth_b[(s, "D5")].ih for s in done), 2),
                                                      round(max(truth_b[(s, "D5")].ih for s in done), 2)]}}

    def gm(occ: str, code: str, attr: str, who: list[str]) -> float:
        return round(nca_lib.geomean([getattr(nca_of[(s, occ, code)], attr) for s in who]), 3)

    trough = {occ: round(float(np.mean(_troughs(profiles, "ITZ", occ))), 0) for occ in ("D3", "D4", "D5I")}
    pk_a = {"iv": {"cmax": gm("IV", "MDZ", "cmax", subjects_a), "auc_inf": gm("IV", "MDZ", "auc_inf", subjects_a),
                   "t_half": gm("IV", "MDZ", "t_half", subjects_a),
                   "cl_l_h": round(nca_lib.geomean([DOSE_IV * 1000 / nca_of[(s, "IV", "MDZ")].auc_inf for s in subjects_a]), 2)},
            "oral": {"cmax": gm("PO", "MDZ", "cmax", subjects_a), "auc_inf": gm("PO", "MDZ", "auc_inf", subjects_a),
                     "t_half": gm("PO", "MDZ", "t_half", subjects_a)}}
    f_nca = nca_lib.paired_ratio([(nca_of[(s, "PO", "MDZ")].auc_inf / DOSE_PO, nca_of[(s, "IV", "MDZ")].auc_inf / DOSE_IV)
                                  for s in subjects_a])
    pk_a["absolute_bioavailability_pct"] = {"gmr": round(f_nca.gmr, 1), "ci": [round(f_nca.ci_low, 1), round(f_nca.ci_high, 1)]}
    ddi_true = {}
    for name, attr in (("Cmax", "cmax"), ("AUC0-t", "auc_t"), ("AUC0-inf", "auc_inf")):
        r = nca_lib.paired_ratio([(getattr(nca_of[(s, "D5", "MDZ")], attr), getattr(nca_of[(s, "D1", "MDZ")], attr))
                                  for s in done])
        ddi_true[name] = {"ratio": round(r.gmr / 100, 3), "ci": [round(r.ci_low / 100, 3), round(r.ci_high / 100, 3)], "n": r.n}
    r = ddi["metabolite AUC0-t"]
    ddi_true["1'-hydroxymidazolam AUC0-t"] = {"ratio": round(r.gmr / 100, 3), "ci": [round(r.ci_low / 100, 3),
                                                                                    round(r.ci_high / 100, 3)], "n": r.n}
    (p_subject, _occ, _code), p_alt, _times = planted
    p_true = nca_of[planted[0]]
    p_ref = next(x.ref for x in profiles if (x.subject, x.occasion, x.analyte) == planted[0])
    # the planted values the room's reproduction cannot match with its own settings: off by more than its pass tier
    # (dataroom_rules nca.reproduce.pass_percent, 1 %)
    p_off = [(label, round(getattr(p_alt, attr), 2), round(getattr(p_true, attr), 2))
             for label, attr in (("AUC0-inf", "auc_inf"), ("t1/2", "t_half"))
             if abs(getattr(p_alt, attr) / getattr(p_true, attr) - 1) > 0.01]
    # the room's exposures per arm (its NCA on the modeling set; AUC on the AUC set: here the same subjects)
    exposures = {STUDY_A: {EX_LABEL[occ]: {"cmax_gm": gm(occ, "MDZ", "cmax", subjects_a),
                                           "auc_inf_gm": gm(occ, "MDZ", "auc_inf", subjects_a), "n": len(subjects_a)}
                           for occ in ("IV", "PO")},
                 STUDY_B: {EX_LABEL[label]: {"cmax_gm": gm(occ, "MDZ", "cmax", done),
                                             "auc_inf_gm": gm(occ, "MDZ", "auc_inf", done), "n": len(done)}
                           for occ, label in (("D1", "PO"), ("D5", "DDI"))}}
    # the CSR's IV clearance over the CSR's mean weight: the hepatic plasma clearance Inputs takes (renal < 1 %)
    cl_csr = nca_lib.geomean([DOSE_IV * 1000 / client_nca[(s, "IV", "MDZ")].auc_inf for s in subjects_a])
    cl_kg = round(cl_csr * 1000 / 60 / weight_a, 2)
    # midazolam profiles whose AUC0-inf is more than 20 % extrapolated (dataroom_rules flags.auc_extrapolated_max_percent):
    # flagged by the room, AUC0-t kept (day 5: t1/2 about 6 h against 24 h of sampling)
    extrapolated = {sid: [{"subject": x.subject, "period": x.ref, "extrapolated_pct": round(share, 1)}
                          for x in profiles if x.study == sid and x.analyte == "MDZ"
                          and (r := nca_of.get((x.subject, x.occasion, "MDZ"))) is not None and r.auc_inf
                          and (share := 100 * (r.auc_inf - r.auc_t) / r.auc_inf) > 20]
                    for sid in (STUDY_A, STUDY_B)}
    counts = {code: sum(1 for x in profiles if x.analyte == code for _ in x.nominal) for code in ANALYTES}
    by_study = {sid: {ANALYTES[code]: sum(len(x.nominal) for x in profiles if x.study == sid and x.analyte == code)
                      for code in ANALYTES if any(x.study == sid and x.analyte == code for x in profiles)}
                for sid in (STUDY_A, STUDY_B)}
    files = [f"{SDTM}/pc.xpt", f"{SDTM}/ex.xpt", f"{SDTM}/dm.xpt", f"{SDTM}/pp.xpt", f"{SDTM}/define.xml",
             f"{SDTM}/csdrg.pdf", f"m5/53-clin-stud-rep/{STUDY_A} CSR synopsis.pdf",
             f"m5/53-clin-stud-rep/{STUDY_B} CSR synopsis.pdf", "m3/32-body-data/Drug substance summary midazolam.pdf",
             "reference/Itraconazole prescribing information (extract).pdf",
             "VTX technical proposal - midazolam PBPK and itraconazole DDI.docx"]
    return {
        "schema": "validation-expected/1",
        "project": SLUG,
        "drug": "midazolam",
        "applications": ["APP-01 model build and verification", "APP-03 enzyme DDI"],
        "support_today": {"APP-01": "campaign", "APP-03": "not_supported"},
        "dataroom": {
            "files": {"count": len(files), "read": len(files) - 1, "unsupported": ["m5/datasets/vtx-cp-pool/tabulations/sdtm/define.xml"], "needs_ocr": []},
            "datasets_by_code": {
                "describer": "cdisc-1",
                "files": {"pc.xpt": "SDTM PC: one concentrations table per study (VTX-101, VTX-102)",
                          "ex.xpt": "SDTM EX: one dosing table per study", "dm.xpt": "DM: one demographics table per study",
                          "pp.xpt": "SDTM PP: one long PK table (VTX-101), the non-compartmental lines"},
                "pc_roles": {"USUBJID": "subject", "PCTEST": "analyte", "PCTPTNUM": "time", "PCSTRESC": "value",
                             "PCTPTREF": "period", "PCSPEC": "matrix"},
                "pc_not_roles": ["VISIT (a 24 h sample is on the next day's visit)", "EPOCH (PCTPTREF comes first)"],
                "time_unit": "h", "value_unit": "ng/mL", "agents_asked_for_datasets": 0},
            "question": {"products": [[PRODUCT_IV, "other"], [PRODUCT_PO, "other"]], "regulator": "FDA",
                         "approach": "PBPK model build and verification; DDI prediction (CYP3A4)",
                         "application_choice": "ddi_victim",
                         "application_note": ("the card's words (DDI, CYP3A4 inhibitor, victim) read 'DDI, the drug as "
                                              "victim' (room_basis: APP-03); a card that also says 'perpetrator' reads both "
                                              "DDI sides; 'with food' copied from the proposal would add 'Food effect': "
                                              "remove it. APP-01 is the 'none of these' option's: Start adds it")},
            "analytes": {
                "per_study": by_study,
                "samples": {ANALYTES[c]: n for c, n in counts.items()},
                "decisions": {f"analyte:{STUDY_A}": {"suggested": "Midazolam", "options": list(by_study[STUDY_A])},
                              f"analyte:{STUDY_B}": {"suggested": "Midazolam", "options": list(by_study[STUDY_B])}},
                "why_midazolam": ("the drug the delivery names (the substance facts' subject, the card's products); "
                                  "with no AI model, the first analyte the data list (PC is sorted so midazolam comes "
                                  "first in each study)"),
                "other_analytes": ["1'-Hydroxymidazolam (both studies)", "Itraconazole, Hydroxyitraconazole (VTX-102)"],
                "other_analytes_note": "Supporting Evidence (Metabolites and Other Analytes), never sent to the model"},
            "dose_arms_decision": {"applies": False, "why": ("each product was given at one dose in each study (midazolam "
                                                             "IV 1 mg, oral 3 mg; itraconazole 200 mg): no dose-arms "
                                                             "decision")},
            "treatment_decisions": {
                f"treatment-product:{STUDY_A}:{EX_LABEL['IV']}": PRODUCT_IV,
                f"treatment-product:{STUDY_A}:{EX_LABEL['PO']}": PRODUCT_PO,
                f"treatment-product:{STUDY_B}:{EX_LABEL['PO']}": PRODUCT_PO,
                f"treatment-product:{STUDY_B}:{EX_LABEL['DDI']}": PRODUCT_PO,
                "note": ("asked when the card names more than one product: the EX labels are in no document. The room "
                         "proposes the product whose name gives the route and form the treatment's own words give, in "
                         "the part naming midazolam: VTX-102's day-5 treatment is the syrup, itraconazole its "
                         "co-medication (FINDINGS R5, fixed 2026-11-29; it proposed the injection before)")},
            "studies": [
                {"id": STUDY_A, "design": "two-period crossover", "route": "iv (2-min injection) and oral", "food": "fasted",
                 "arms": [[EX_LABEL["IV"], "other"], [EX_LABEL["PO"], "other"]],
                 "periods": ["PERIOD 1 MIDAZOLAM DOSE", "PERIOD 2 MIDAZOLAM DOSE"],
                 "sets": {"dosed": 12, "completed": 12, "modeling": 12, "client_statistical": 12},
                 "excluded": {}, "lloq_ng_ml": LLOQ_MDZ, "analyte": "Midazolam", "matrix": "plasma",
                 "treatment_from_dosing": True,
                 "missing_samples": [{"subject": NOT_DONE[0], "treatment": EX_LABEL["PO"], "time_h": NOT_DONE[2],
                                      "why": "NOT DONE (haemolysed)"}],
                 "nca_reproduction": {"settings": {"integration": "linear-up/log-down", "time_basis": "nominal"},
                                      "compared": 120, "passed": 119, "explained": len(p_off),
                                      "not_reproduced": [],
                                      "explained_by_another_setting": [
                                          {"subject": p_subject, "period": p_ref, "metric": label, "client": client,
                                           "best_fit": best, "setting": "lambda_z over the last 3 points, this profile only",
                                           "why": "the CRO's analyst chose those points (said in the CSR)"}
                                          for label, client, best in p_off],
                                      "compared_note": ("12 subjects x 2 periods x 5 midazolam values (Cmax, Tmax, AUC0-t, "
                                                        "AUC0-inf, t1/2); the metabolite's are not compared"),
                                      "metabolite_not_compared": ("the PP's metabolite lines name ALPHA-HYDROXYMIDAZOLAM, "
                                                                  "PC names 1'-Hydroxymidazolam: PK_ANALYTE_NOT_IN_DATA")},
                 "be_by_code": {}, "be_note": "no test and reference product: BE_NOT_COMPUTED (info)",
                 "pk_by_code": pk_a, "exposures_by_code": exposures[STUDY_A], "auc_extrapolated_flags": extrapolated[STUDY_A],
                 "dose_card": {"as_written": "1 mg IV and 3 mg oral midazolam (as hydrochloride; doses as midazolam)",
                               "basis": "base", "free_base_mg": None, "pksim_input_dose_mg": {"iv": DOSE_IV, "oral": DOSE_PO}}},
                {"id": STUDY_B, "design": "fixed sequence, two occasions (day 1 alone, day 5 with itraconazole)",
                 "route": "oral", "food": "day 1 fasted; day 5 1 h after a standard breakfast (with the itraconazole dose)",
                 "arms": [[EX_LABEL["PO"], "other"], [EX_LABEL["DDI"], "other"]],
                 "periods": ["PERIOD 1 DAY 1 MIDAZOLAM DOSE", "PERIOD 2 DAY 5 MIDAZOLAM DOSE"],
                 "sets": {"dosed": 14, "completed": 13, "modeling": 13},
                 "excluded": {DISCONTINUED: "not dosed in every period (discontinued on day 4: rash)"},
                 "lloq_ng_ml": LLOQ_MDZ, "analyte": "Midazolam", "matrix": "plasma", "treatment_from_dosing": True,
                 "nca_reproduction": None, "be_by_code": {}, "be_note": "no test and reference product: BE_NOT_COMPUTED",
                 "ddi_ratios_csr": {k: {"ratio": round(v.gmr / 100, 2),
                                        "ci": [round(v.ci_low / 100, 2), round(v.ci_high / 100, 2)],
                                        "n": v.n} for k, v in ddi.items()},
                 "ddi_ratios_by_nca_true": ddi_true, "exposures_by_code": exposures[STUDY_B],
                 "auc_extrapolated_flags": extrapolated[STUDY_B],
                 "ddi_note": ("day 5 / day 1 geometric mean ratios with 90 % CI (paired, n = 13): not a BE table "
                              "(relation.ddi_ratio, which the room's scorer does not emit), so not in the value key; "
                              "for a person to compare with the room's exposures per arm"),
                 "itraconazole_trough_mean_ng_ml": {"day 3": trough["D3"], "day 4": trough["D4"], "day 5": trough["D5I"]},
                 "dose_card": {"basis": "base", "free_base_mg": None, "pksim_input_dose_mg": DOSE_PO}}],
            "dissolution": {"profiles": 0, "note": "none: a syrup and an injection have no dissolution test"},
            "solubility": [{"medium": "aqueous, pH 5.0", "mg_ml": 0.13}],
            "substance": {"mw_base": MW_MDZ, "pka": 6.0, "logp": LOGP_MEASURED, "fu": 0.031},
            "substance_notes": {
                "logp": f"two values in one file: {LOGP_MEASURED} measured and {LOGP_OSP:.2f} (a published model's optimised): "
                        "a person chooses; the OSP Midazolam model's lipophilicity is 2.897 (fitted)",
                "fu": "0.031 is a literature value (Gertz 2010), said so in the file",
                "bp": "0.66 (dist.bp_ratio: kept for checks, PK-Sim computes its own)",
                "pka": "6.0 basic (the OSP model has 6.2 basic and 10.95 acidic)",
                "not_midazolam": (f"the itraconazole extract's MW {MW_ITZ}, log P 5.66, pKa 3.70 and fu 0.002 are "
                                  "itraconazole's: never midazolam's substance values")},
            "problems_expected": ["TREATMENT_FROM_DOSING", "PK_ANALYTE_NOT_IN_DATA", "CLIENT_NCA_METHOD", "BE_NOT_COMPUTED",
                                  *(["FLAG_AUC_EXTRAPOLATED"] if extrapolated[STUDY_B] else []),
                                  f"the client's NCA: {p_subject} IV t1/2 explained by the analyst's lambda_z, nothing differs",
                                  ("the itraconazole extract is about another drug: FILE_NAMES_NOT_THE_DRUG does not fire "
                                  "(it names midazolam); its values must not become midazolam's"),
                                  "no PERSONAL_DATA (DM has no names, initials or dates of birth)"],
            "requests_expected": ["intestinal permeability", "fraction metabolised per enzyme", "mass balance"],
            "send_blocked_before_decisions": True, "send_blocked_after_decisions": False,
            "send_why": ("checked with code only (no AI model), a confirmed card and every decision taken as suggested: "
                         "the four arms are sent, each as it was given (FINDINGS G1, fixed 2026-11-29). VTX-101's IV arm "
                         "is an IV infusion of 2 min, from EX's EXSTDTC and EXENDTC (no file's words state it), at 1 mg; "
                         "each syrup arm an oral solution (PK-Sim's Dissolved formulation: no release to fit) at 3 mg; "
                         "VTX-102's day-5 arm carries its co-medication, itraconazole, so the split classes it DDI"),
            "send_datasets": [
                {"arm": f"{STUDY_A} · {EX_LABEL['IV']}", "route": "iv_infusion", "infusion_time_min": 2.0, "dose_mg": 1.0,
                 "split_class": "IV-SD"},
                {"arm": f"{STUDY_A} · {EX_LABEL['PO']}", "route": "oral", "formulation": "solution", "dose_mg": 3.0,
                 "split_class": "PO-SOL-FASTED"},
                {"arm": f"{STUDY_B} · {EX_LABEL['DDI']}", "route": "oral", "formulation": "solution", "dose_mg": 3.0,
                 "co_medication": "ITRACONAZOLE 200 mg ORAL CAPSULE", "split_class": "DDI"},
                {"arm": f"{STUDY_B} · {EX_LABEL['PO']}", "route": "oral", "formulation": "solution", "dose_mg": 3.0,
                 "split_class": "PO-SOL-FASTED"}],
        },
        "start": {"qoi.applications": ["APP-01 model build and verification", "APP-03 enzyme DDI"], "proj.agencies": ["FDA"],
                  "scope.formulation_types": ["solution"],
                  "drafted_by_code": {"qoi.applications": ["APP-12 food effect", "APP-03 enzyme DDI"],
                                      "scope.formulation_types": [], "scenarios": [{"route": "oral", "food_state": "fed"}],
                                      "how": ("Start's code reading of the proposal (start_drafts.APPLICATIONS, FORMS, "
                                              "ROUTES, the fed and fasted words), checked on this proposal")},
                  "drafted_by_code_traps": ["APP-12 food effect from 'with food' (the itraconazole regimen): remove it",
                                            "the scenario drafted fed from the same words: midazolam was given fasted",
                                            ("the IV route: 'intravenous injection over 2 minutes' is neither 'infusion' "
                                             "nor 'bolus' to the drafter: add the IV scenario"),
                                            "no formulation type ('oral syrup' is not in its words): set solution",
                                            "APP-01 is never drafted: add it"],
                  "scenarios": [{"route": "iv_infusion", "infusion_time_min": 2, "food_state": "fasted", "dose": "1 mg"},
                                {"route": "oral", "formulation": "solution", "food_state": "fasted", "dose": "3 mg"}]},
        "inputs": {
            "missing_after_send": ["an elimination pathway", "intestinal permeability (none in the delivery)"],
            "enter": [
                {"target": "elim.hepatic.total.plasma_clearance", "value": cl_kg, "unit": "ml/min/kg",
                 "how": (f"the VTX-101 IV clearance (geometric mean {cl_csr:.1f} L/h, CSR) less the renal part (< 1 %, "
                         f"negligible), over the CSR's mean body weight {weight_a:.1f} kg; the starting value S1 fits"),
                 "why": "LiverClearance 'Plasma clearance' (harvested), the pathway Inputs lists directly"},
                {"target": "elim.hepatic.CYP3A4.* and elim.hepatic.UGT1A4.*", "value": None, "unit": "",
                 "how": ("for a later DDI (APP-03, not run today) the clearance must be CYP3A4's: the OSP Midazolam model "
                         "(services/engine-worker/golden/fixtures/Midazolam-Model.json) carries MetabolizationLiverMicrosomes_MM "
                         "CYP3A4 (Km 4.0 µmol/l, kcat 8.76 1/min) and UGT1A4 (Km 37.8 µmol/l, kcat 3.59 1/min), and "
                         "GlomerularFiltration GFR fraction 0.64"),
                 "why": "ids from the harvested process table (elim.hepatic.<enzyme>.km / .kcat); CYP3A4 and UGT1A4 are "
                        "in the expression library"}],
            "already_from_room": ["phys.mw 325.78", "phys.pka.base.0 6.0", "phys.logp (3.1, or 2.90: a person's choice)",
                                  "bind.fu 0.031", "phys.solubility.ref 0.13 mg/ml at pH 5.0", "dist.bp_ratio 0.66 (reference)"],
            "also_check": [("each arm's route: the room's Route row reads 'Oral' for every arm (assemble.py): the IV arm "
                           "is an IV infusion of 2 min"), ("VTX-102 food per arm: day 1 fasted, day 5 fed (1 h after "
                           "breakfast)"), "the individual's weight: DM has none; the CSR synopses state the means",
                           ("the day-5 arm's co-medication (itraconazole 200 mg QD): without it MS-01 classes it "
                           "PO-SOL-FASTED")]},
        "plan": {"applications_pinned": [], "food_effect_in_question": False,
                 "room_plan_note": ("the room's own plan proposes 'verification' for every arm (it calls an arm "
                                    "'calibration' only for a reference product, and this card has none): the MS-01 "
                                    "split below is what the MAP freezes"),
                 "roles_note": ("MS-01 split: VTX-101 IV trains S1 (IV-SD, the only one); VTX-101 oral trains S2 "
                                "(PO-SOL-FASTED, information score n x timepoints x 0.6 (mean ± SD) = 93.6 against "
                                "VTX-102 day 1's 85.8); "
                                "VTX-102 day 1 is external (S5); VTX-102 day 5 is DDI: never fitted, EXTERNAL for the "
                                "planned DDI application (role S6) with APP-03 on the brief, SUPPORTIVE without it"),
                 "split": {f"{STUDY_A} {EX_LABEL['IV']}": "INTERNAL (S1)", f"{STUDY_A} {EX_LABEL['PO']}": "INTERNAL (S2)",
                           f"{STUDY_B} {EX_LABEL['PO']}": "EXTERNAL (S5)",
                           f"{STUDY_B} {EX_LABEL['DDI']}": "EXTERNAL (S6, DDI; not judged: S6 runs no DDI template)"},
                 "limitations_contain": ["Only one IV-SD study", "single dose level",
                                         "APP-03 enzyme DDI: not supported yet"],
                 "warning_acknowledged": ("APP-03 enzyme DDI: not supported yet — S6 runs no DDI template: a warning a "
                                          "person acknowledges into the MAP's limitations")},
        "campaign": {
            "engine": "PK-Sim on the server; expectations, to be confirmed by the first run",
            "stages": {"S0": "PASS once the elimination pathway is entered",
                       "S1": ("PASS on AUC and t1/2 (IV CL about 25 L/h, t1/2 about 2.7 h); the IV Cmax may escalate: "
                              "the first sample is 3 min after a 2-min injection, a distribution-phase concentration, the "
                              "open SME question of docs/SME_SIGNOFF.md §1 (published models escalate at S1 on a short "
                              "IV infusion's Cmax with AUC in band)"),
                       "SM": "not achievable: the room sends one analyte; 1'-hydroxymidazolam stays Supporting Evidence",
                       "S2": "PASS (oral F about 0.33 from gut wall and liver; Cmax and AUC within the tier after fitting)",
                       "S3": "not achievable: no fed or formulation study to fit",
                       "S4": "PASS", "S5": "PASS (VTX-102 day 1, oral 3 mg alone)",
                       "S6": "not achievable: no DDI template runs (APP-03 not supported)",
                       "S7": "package with reproduction passed"},
            "ddi_for_a_person": {"observed_auc_ratio": ddi_true["AUC0-inf"]["ratio"],
                                 "observed_cmax_ratio": ddi_true["Cmax"]["ratio"],
                                 "truth_typical_auc_ratio": model_truth["ddi_typical"]["auc_ratio"],
                                 "note": ("the DDI prediction is outside the campaign today; these are what it would "
                                          "be judged on")},
        },
        "truth": model_truth,
        "planted": {
            "not_done_sample": {"subject": NOT_DONE[0], "treatment": "oral", "time_h": NOT_DONE[2]},
            "discontinued": DISCONTINUED,
            "lambda_z_last_three": {"subject": p_subject, "client_auc_inf": round(p_alt.auc_inf, 2),
                                    "best_fit_auc_inf": round(p_true.auc_inf, 2),
                                    "client_t_half": round(p_alt.t_half, 2), "best_fit_t_half": round(p_true.t_half, 2),
                                    "points_h": _times},
            "pp_metabolite_name": "ALPHA-HYDROXYMIDAZOLAM (PC: 1'-Hydroxymidazolam)",
            "itraconazole_troughs_time_0": "days 3, 4 and 5, told apart by PCTPTREF only",
            "logp_two_values": [LOGP_MEASURED, LOGP_OSP], "with_food_in_proposal": True,
            "day5_after_breakfast": True, "infusion_time_only_in_ex_dates": True},
    }


def _expected_md(e: dict) -> str:
    a, b = e["dataroom"]["studies"]
    rep = a["nca_reproduction"]["explained_by_another_setting"][0]
    exp = "\n".join(f"| {sid} | {arm} | {v['n']} | {v['cmax_gm']} | {v['auc_inf_gm']} |"
                    for sid, st in (("VTX-101", a), ("VTX-102", b)) for arm, v in st["exposures_by_code"].items())
    enter = e["inputs"]["enter"][0]
    flags = "; ".join(f"{f['subject']} ({f['period']}, {f['extrapolated_pct']} %)"
                      for st in (a, b) for f in st["auc_extrapolated_flags"])
    ddi_csr = "\n".join(f"| {k} | {v['ratio']} | {v['ci'][0]} – {v['ci'][1]} | {v['n']} |"
                        for k, v in b["ddi_ratios_csr"].items())
    t = e["truth"]
    pka = a["pk_by_code"]
    trough = b["itraconazole_trough_mean_ng_ml"]
    split = "\n".join(f"| {k} | {v} |" for k, v in e["plan"]["split"].items())
    stages = "\n".join(f"| {k} | {v} |" for k, v in e["campaign"]["stages"].items())
    per_study = "; ".join(f"{sid}: " + ", ".join(f"{n} ({c})" for n, c in an.items())
                          for sid, an in e["dataroom"]["analytes"]["per_study"].items())
    return f"""# Project 3 — expected results (midazolam IV and oral, CYP3A4 DDI with itraconazole)

Every value below is true **by construction**: the generator wrote the files from it. The campaign section holds
**expectations** to confirm on the first PK-Sim run; after an approved run, its numbers become this project's
regression baseline.

Score the Data room automatically on the server:

```bash
uv run python -m modeler_project.value_score --root ~/modeler-data/read-root --project <project id> --key validation/projects/{SLUG}/expected/value_key.xlsx --source dataroom --tolerance 0.001
```

and every stage with the checker:

```bash
uv run python validation/check_project.py --project <project id> --expected validation/projects/{SLUG}/expected/expected.json
```

The value key holds every concentration of the four analytes (study = STUDYID, analyte = PCTEST, subject = USUBJID,
period = PCTPTREF, time = PCTPTNUM in h, the value as PCSTRESC writes it: "BLQ" for "<0.100", "NS" for the sample NOT
DONE) and every PP value (analyte = PPCAT). Its arm and matrix are empty: PC names no treatment and PCSPEC is a column,
so the scorer reads none; each row's note names the treatment the room ties it to from EX.

## 1. Data room

| What | Expected |
|---|---|
| Files | {e['dataroom']['files']['count']} delivered: {e['dataroom']['files']['read']} read; `define.xml` **unsupported** (the reviewer's guide is its readable twin) |
| CDISC by code | pc, ex, dm and pp described by code (`cdisc-1`), **no agent asked**: PC and EX one table per study, PP one (VTX-101), DM one per study |
| PC roles | USUBJID subject, PCTEST analyte, PCTPTNUM time (h, checked against PCELTM), PCSTRESC value (ng/mL), **PCTPTREF period**, PCSPEC matrix; VISIT never |
| Analytes | {per_study} |
| Analyte decisions | `analyte:VTX-101` and `analyte:VTX-102`, both suggesting **Midazolam**; the others are Supporting Evidence |
| Treatments | from EX (TREATMENT_FROM_DOSING): `{EX_LABEL['IV']}`, `{EX_LABEL['PO']}`; VTX-102 day 5 `{EX_LABEL['DDI']}` |
| Dose arms | no `dose-arms` decision (one dose per product) |
| Question card | products: the injection and the syrup (role other); regulator **FDA**; applications suggested **DDI, the drug as victim** (APP-03) |
| VTX-101 sets | dosed 12, completed 12, modeling 12; one sample NOT DONE ({NOT_DONE[0]}, oral, 2 h) |
| VTX-102 sets | dosed 14, completed **13**, modeling 13; **{DISCONTINUED}** out (discontinued on day 4, no day-5 profile) |
| Client's NCA (VTX-101 PP) | **found**: linear-up/log-down, nominal times, BLQ 0 before / out after, best adjusted R²; 120 midazolam values compared, **119 reproduced, 1 explained**: {rep['subject']} IV {rep['metric']} (client {rep['client']}, best fit {rep['best_fit']}) only with lambda_z over the last 3 points, as the CSR says the analyst chose; nothing differs |
| Treatment decisions | the EX labels are in no document, so each asks for its product: the IV label → the injection, the syrup labels → the syrup. The room proposes by order and ties VTX-102's day-5 treatment to the **injection: wrong, choose the syrup** |
| Data requests | intestinal permeability; fraction metabolised per enzyme (reaction phenotyping); mass balance (radiolabelled) |
| PK_ANALYTE_NOT_IN_DATA | the PP's ALPHA-HYDROXYMIDAZOLAM is not PC's 1'-Hydroxymidazolam: the metabolite's NCA is not compared |
| Dose card | doses written as midazolam (as hydrochloride): base, PK-Sim 1 mg IV and 3 mg oral |
| Substance | MW 325.78, pKa 6.0 (base), log P **3.1 measured and 2.90 optimised (choose)**, fu 0.031 (literature), B/P 0.66, solubility 0.13 mg/mL at pH 5.0 |
| Another drug | the itraconazole extract names midazolam, so FILE_NAMES_NOT_THE_DRUG stays silent: its MW 705.64, log P 5.66, pKa 3.70 and fu 0.002 must never become midazolam's |
| Personal data | none (DM has no names, initials or dates of birth) |

The CRO's NCA by code (VTX-101, geometric means, n = 12): IV Cmax {pka['iv']['cmax']} ng/mL, AUC0-inf {pka['iv']['auc_inf']}
h·ng/mL, t½ {pka['iv']['t_half']} h, CL {pka['iv']['cl_l_h']} L/h; oral Cmax {pka['oral']['cmax']} ng/mL, AUC0-inf
{pka['oral']['auc_inf']} h·ng/mL; absolute bioavailability {pka['absolute_bioavailability_pct']['gmr']} % (90 % CI
{pka['absolute_bioavailability_pct']['ci'][0]}–{pka['absolute_bioavailability_pct']['ci'][1]} %).

VTX-102, day 5 / day 1 (the CSR's, paired, from the CRO's NCA): not a BE table, so not in the value key; compare by eye
with the room's exposures of the two arms.

| Parameter | Ratio | 90 % CI | n |
|---|---|---|---|
{ddi_csr}

The room's exposures by code (its NCA, modeling set; geometric means):

| Study | Treatment (from EX) | n | Cmax (ng/mL) | AUC0-inf (h·ng/mL) |
|---|---|---|---|---|
{exp}

FLAG_AUC_EXTRAPOLATED (more than 20 % of AUC0-inf extrapolated; AUC0-t kept): {flags or 'none'}. On day 5 midazolam's
t½ is about 6 h against 24 h of sampling, so AUC0-t is the robust ratio.

Itraconazole troughs (mean, ng/mL): day 3 {trough['day 3']:.0f}, day 4 {trough['day 4']:.0f}, day 5 {trough['day 5']:.0f}.

**Send to the model** goes through once the decisions are taken (checked with code only, every decision as
suggested; FINDINGS G1, fixed 2026-11-29). Each arm is sent as it was given:

| Arm | Sent as | Dose | MS-01 class |
|---|---|---|---|
| VTX-101 IV | IV infusion, 2 min (from EX's start and end times: no file's words state it) | 1 mg | IV-SD |
| VTX-101 oral | oral solution (PK-Sim's Dissolved formulation: no release to fit) | 3 mg | PO-SOL-FASTED |
| VTX-102 day 5 | oral solution, **with itraconazole** (its co-medication) | 3 mg | DDI (never fitted) |
| VTX-102 day 1 | oral solution | 3 mg | PO-SOL-FASTED |

Check that the day-5 arm is tied to the **syrup** (the room proposes it from the treatment's own words) and carries
the co-medication. The room's own plan calls every arm "verification" (calibration is a reference product's).

## 2. Start

Applications **APP-01 + APP-03**, agency FDA, formulation type solution; scenarios IV (2-min infusion, 1 mg) and oral
3 mg (solution), both fasted. Start's code reading of the proposal drafts something else (checked with its own
patterns): **APP-12 food effect + APP-03**, from "once daily with food" (the itraconazole regimen); one scenario, oral
and **fed**, from the same words; no formulation type ("oral syrup" is not in its words); and no IV route ("intravenous
injection over 2 minutes" is neither infusion nor bolus to it). A person removes APP-12, adds APP-01, sets fasted and
solution, and adds the IV scenario.

## 3. Inputs

Missing after the room: **an elimination pathway** (and intestinal permeability). Enter
`elim.hepatic.total.plasma_clearance = {enter['value']} ml/min/kg` ({enter['how']}); for a later DDI the clearance must be CYP3A4's (`elim.hepatic.CYP3A4.km` / `.kcat`,
`elim.hepatic.UGT1A4.km` / `.kcat`, as the OSP Midazolam model carries them: CYP3A4 Km 4.0 µmol/l, kcat 8.76 1/min;
UGT1A4 Km 37.8 µmol/l, kcat 3.59 1/min; GFR fraction 0.64). Check each arm's route (the IV arm is IV, 2 min), VTX-102's
food per arm (day 1 fasted, day 5 fed) and the day-5 arm's co-medication.

## 4. Review & sign

| Arm | MS-01 split |
|---|---|
{split}

APP-03 is a **warning acknowledged into the MAP's limitations** ("S6 runs no DDI template"). Limitations include "Only
one IV-SD study" and the single fasted oral dose level.

## 5. Campaign (expectations, PK-Sim)

| Stage | Expected |
|---|---|
{stages}

For a person (the DDI prediction is outside the campaign today): observed AUC ratio
{e['campaign']['ddi_for_a_person']['observed_auc_ratio']}, Cmax ratio {e['campaign']['ddi_for_a_person']['observed_cmax_ratio']};
the generator's typical subject {t['ddi_typical']['auc_ratio']} (AUC) and {t['ddi_typical']['cmax_ratio']} (Cmax), CYP3A4
clearance × {t['ddi_typical']['cl_ratio']}, F × {t['ddi_typical']['f_ratio']}.

## 6. The truth (typical subject)

IV CL {t['typical']['cl_l_h']} L/h, Vss {t['typical']['vss_l']} L, oral F {t['typical']['f_oral']} (Fg {t['typical']['fg']},
Fh {t['typical']['fh']}), ka {t['typical']['ka_per_h']} /h, lag {t['typical']['tlag_h']} h; 1'-OH-midazolam from
{t['typical']['fm_1oh']:.0%} of CL, its CL {t['typical']['cl_metabolite_l_h']} L/h (metabolite/parent AUC {t['typical']['metabolite_parent_auc_ratio']['iv']}
IV, {t['typical']['metabolite_parent_auc_ratio']['oral']} oral). Itraconazole exposure {t['ddi_typical']['itraconazole_exposure_ng_ml']:.0f}
ng/mL: hepatic CYP3A4 inhibited {t['ddi_typical']['inhibition_hepatic']:.0%}, gut wall {t['ddi_typical']['inhibition_gut']:.0%}.
"""


def _readme() -> str:
    return f"""# Project 3 — midazolam IV and oral: model build and CYP3A4 DDI with itraconazole (FDA)

**Applications:** APP-01 model build and verification (the campaign runs it) + APP-03 enzyme DDI (not supported yet:
S6 runs no DDI template; the MAP carries it as an acknowledged limitation).

**The client:** {SPONSOR} (invented) wants a midazolam PBPK model built and verified on its own clinical pharmacology
data and the exposure of oral midazolam under strong CYP3A4 inhibition by itraconazole predicted, for its CYP3A4 probe
programme and a DDI label statement. Its CRO sent the two studies as one CDISC transfer: {STUDY_A} (1 mg IV over 2 min
vs 3 mg oral syrup, crossover, 12 adults) and {STUDY_B} (oral midazolam alone, then on day 5 of itraconazole 200 mg
once daily, 14 dosed, 13 completed).

**Upload:** `upload/{DELIVERY}.zip` (on Start, or in the Data room).

**What it tests:** SDTM PC, EX, DM and PP (SAS transport) described by code with no AI model; two studies pooled in one
dataset; four analytes and the modeled-analyte decision; each profile's treatment from EX (two products on one
occasion); PCTPTREF as the occasion (three troughs at time 0); BLQ and NOT DONE samples; a discontinued subject; the
CRO's NCA reproduced, with one analyst's lambda_z and a metabolite named otherwise (PK_ANALYTE_NOT_IN_DATA); a document
about the perpetrator; two log P values; Start's "with food" trap; an IV study and a syrup the room cannot send yet.

**Expected results:** `expected/EXPECTED_RESULTS.md` (for a person), `expected/expected.json` (for the checker),
`expected/value_key.xlsx` (for the value scorer).

All data are synthetic, generated by `validation/generator/p3_midazolam_ddi.py` (seed {SEED}) from midazolam's and
itraconazole's published PK. They are software test data, never a real study or a PBPK result.
"""
