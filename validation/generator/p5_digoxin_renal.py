"""Project 5: digoxin, a model built and verified on IV and oral data in healthy adults, and its predictions in renal
impairment, for Health Canada (applications APP-01 model build and verification, the campaign itself, and APP-08
renal impairment, which S6 does not run yet: an acknowledged MAP limitation).

The client (an invented Canadian generic company) makes digoxin 0.25 mg tablets. Digoxin is a narrow-therapeutic-index
drug (therapeutic serum range 0.5-0.9 ng/mL). It ran an absolute bioavailability crossover in healthy adults (IV 0.5 mg
over 5 min vs 2 x 0.25 mg tablets, serum and urine to 168 h) and a parallel renal impairment study (a single 0.25 mg
tablet in four renal function groups, serum to 240 h), and asks for a PBPK model and its predictions in moderate and
severe renal impairment to support the dosing recommendations of its product monograph.

What the delivery holds, as a North American sponsor's package does: the technical proposal (Word), a protocol synopsis
per study (PDF), the crossover's serum concentrations (Excel, a sheet per treatment, subjects down and times across
under a merged two-row header of times and units, "BQL"), its urine excretion by collection interval (CSV, amounts in
µg and the cumulative % of the dose), the renal study's serum concentrations as a LIMS export (CSV, long, a group
column, planned and actual times, a "Visit" column of study days), the demographics with renal function in Canadian
units (Excel: serum creatinine µmol/L, Cockcroft-Gault CrCl, CKD-EPI eGFR), the CRO's NCA by subject (Excel), a CSR
synopsis per study (PDF), the drug substance summary (PDF), the dissolution of the clinical batch (Excel, USP
apparatus 1, 6 vessels) and a mean-profile chart pasted as a PNG image (a figure, not data).

Planted on purpose (each is in the expected results): the matrix is serum, not plasma; BLQ is written "BQL"; the two
treatments are coded A and B in the serum workbook and the NCA, but "IV" and "PO" in the urine file; the oral dose is
two tablets (0.5 mg), the renal study's one (0.25 mg); subject 004's IV infusion ran 12 min, not 5 (a deviation the
CSR keeps in the analysis); the IV Cmax is the first sample, 10 min after a 5-min infusion; the crossover's NCA is on
nominal times by linear-up/log-down, the renal study's on actual times by the linear rule; one severe subject's
lambda_z was set by hand on its last four points; the severe group's AUC0-inf extrapolation exceeds 20 % in some
subjects; the renal study's groups are interleaved in the subject numbers and named only by a group column; a "Visit"
column of study days that is not a period; one sample not collected (NS) and one haemolysed (NR); the groups follow
CKD-EPI eGFR while the Cockcroft-Gault CrCl puts some subjects in another class; the demographics carry dates of birth
(personal data); the solubility is stated in water without a pH; digoxin is neutral (no pKa); digoxin is itself on the
lab's list of permeability reference compounds, beside metoprolol and atenolol; the blood-to-plasma ratio is from the
literature, not measured.

Truth: digoxin's published PK, tuned (SEED 505): total CL about 9 L/h in healthy adults, renal about two thirds and
proportional to Cockcroft-Gault CrCl, nonrenal 3 L/h falling with renal function (to about 45 % in severe impairment,
the uraemic loss of nonrenal clearance); Vss about 490 L per 70 kg of ideal body weight (digoxin does not distribute
into fat), lower in impairment by Jusko's saturable relation of volume to CrCl (Vd = 226 + 298 CrCl / (29.1 + CrCl) L,
about 0.8 in severe impairment); two compartments; oral F 0.7, tmax about 1 h; fe after IV about 0.6; t1/2 about 38 h
in healthy adults and 80-120 h in severe impairment. Software test data, never a PBPK result.
"""

from __future__ import annotations

import io
import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from lib import dissolution as diss
from lib import nca as nca_lib
from lib import pk
from lib import writers as w
from lib.project import Project
from scipy import optimize, stats

SEED = 505
SLUG = "05-digoxin-renal"
STUDY_IV, STUDY_RI = "NRV-DGX-101", "NRV-DGX-102"
SPONSOR = "Northriver Cardiology Inc."
CRO = "Laurentide Clinical Research Inc."
LAB = "Fraser Bioanalytical Laboratories Ltd."
PRODUCT = "Digoxin Tablets USP 0.25 mg (Northriver)"
INJECTION = "Digoxin Injection USP 0.25 mg/mL"
LOT, LOT_INJ = "NR24-0611", "DI-23-0457"
MW = 780.94
LLOQ = 0.050                                                   # ng/mL, serum
DOSE_101, DOSE_102 = 0.5, 0.25                                 # mg (IV and oral alike in 101)
INFUSION_MIN = 5.0
LONG_INFUSION_SUBJECT, LONG_INFUSION_MIN = "004", 12.0
TIMES_101 = [0, 0.25, 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 24, 48, 72, 96, 120, 144, 168]
TIMES_102 = [0, 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 24, 48, 72, 96, 120, 144, 168, 192, 216, 240]
URINE_INTERVALS = [(0, 24), (24, 48), (48, 72), (72, 96), (96, 120), (120, 168)]
# the renal function groups of NRV-DGX-102 by CKD-EPI eGFR (mL/min/1.73 m2): name, as the protocol writes the range,
# the eGFR drawn (low, high), the age range of the group's subjects
GROUPS = (("Normal", ">= 90", (92.0, 116.0), (46, 70)), ("Mild", "60-89", (62.0, 87.0), (52, 76)),
          ("Moderate", "30-59", (32.0, 57.0), (52, 78)), ("Severe", "15-29", (15.5, 23.5), (45, 74)))
PER_GROUP = 6
# truth (see the docstring): renal CL proportional to CrCl, nonrenal falling with it, Vss by Jusko's relation
CRCL_REF = 112.0                                               # mL/min: a typical healthy adult's Cockcroft-Gault CrCl
CLR_REF, CLNR_REF = 6.0, 3.0                                   # L/h at CRCL_REF
VSS_70, V1_SHARE, Q_70 = 490.0, 0.16, 75.0                     # L (7 L/kg), fraction of Vss, L/h (70 kg)
KA, TLAG, F_ORAL = 1.4, 0.20, 0.70
FU = 0.71
GFR_INDIVIDUAL = 120.0                                         # mL/min: the PK-Sim individual's GFR assumed (as project 1)
IIV = {"clr": 0.15, "clnr": 0.25, "vss": 0.15, "q": 0.25, "ka": 0.40, "tlag": 0.30, "f": 0.10}
IOV = {"cl": 0.07, "ka": 0.25, "f": 0.08}                      # between the two periods of NRV-DGX-101
MANUAL_POINTS = 4                                              # the CRO's hand-set lambda_z window, NRV-DGX-102
DISS_TIMES = [15, 30, 45, 60]
DISS_CURVE = diss.Weibull(td=20.0, beta=0.9)
TARGET_CSS = 0.7                                               # ng/mL: the middle of the therapeutic range, for the dosing check
STUDY_START_102 = date(2026, 6, 15)
FIGURE = "Figures/Figure 1 mean serum digoxin normal vs severe renal impairment.png"


def build() -> Project:
    rng = np.random.default_rng(SEED)
    p = Project(slug=SLUG, title="Digoxin IV and oral: renal impairment (Health Canada)",
                delivery_name="NRV-DGX renal programme")

    # --- NRV-DGX-101: 12 healthy adults, IV 0.5 mg (A) and 2 x 0.25 mg tablets (B), crossover ------------------------
    s101 = [f"{i:03d}" for i in range(1, 13)]
    seqs = ["AB"] * 6 + ["BA"] * 6
    rng.shuffle(seqs)
    seq = dict(zip(s101, seqs, strict=True))
    demo101 = {s: _person(rng, age=(19, 45)) for s in s101}
    truth101 = {s: _subject(demo101[s]["crcl"], demo101[s]["ibw"], rng) for s in s101}
    prof101: dict[tuple[str, str], dict] = {}
    urine101: dict[tuple[str, str], list[dict]] = {}
    for s in s101:
        t = truth101[s]
        for period, trt in ((1, seq[s][0]), (2, seq[s][1])):
            cl_occ = math.exp(rng.normal(0, IOV["cl"]))
            if trt == "A":
                minutes = LONG_INFUSION_MIN if s == LONG_INFUSION_SUBJECT else INFUSION_MIN
                par = _params(t, cl_factor=cl_occ)
                dose = [pk.Dose(0, DOSE_101, "iv_infusion", minutes / 60)]
            else:
                ka = t["ka"] * math.exp(rng.normal(0, IOV["ka"]))
                f = min(1.0, t["f"] * math.exp(rng.normal(0, IOV["f"])))
                par = _params(t, cl_factor=cl_occ, ka=ka, f=f)
                dose = [pk.Dose(0, DOSE_101)]
            true = pk.concentrations(par, dose, TIMES_101)
            meas = pk.observe(true, rng, prop_cv=0.08, lloq_ng_ml=LLOQ)
            prof101[(s, trt)] = {"period": period, "conc": meas, "par": par, "dose": dose}
            urine101[(s, trt)] = _urine(par, dose, t["clr"] * cl_occ, rng)
    nca101 = {k: _nca_101(v["conc"]) for k, v in prof101.items()}

    # --- NRV-DGX-102: 24 subjects in four renal function groups, one 0.25 mg tablet, parallel --------------------------
    numbers = [str(n) for n in range(201, 201 + PER_GROUP * len(GROUPS))]
    group_of_slot = [g[0] for g in GROUPS for _ in range(PER_GROUP)]
    rng.shuffle(group_of_slot)
    group = dict(zip(numbers, group_of_slot, strict=True))
    demo102 = {}
    for s in numbers:
        _name, _range_text, egfr_range, age_range = next(g for g in GROUPS if g[0] == group[s])
        demo102[s] = _person(rng, age=age_range, egfr=egfr_range, older=True)
    truth102 = {s: _subject(demo102[s]["crcl"], demo102[s]["ibw"], rng) for s in numbers}
    prof102: dict[str, dict] = {}
    for s in numbers:
        par = _params(truth102[s])
        actual = _clinic_times(TIMES_102, rng)
        true = pk.concentrations(par, [pk.Dose(0, DOSE_102)], actual)
        meas = pk.observe(true, rng, prop_cv=0.08, lloq_ng_ml=LLOQ)
        prof102[s] = {"actual": actual, "conc": meas, "flags": [""] * len(TIMES_102)}
    by_group = {g[0]: [s for s in numbers if group[s] == g[0]] for g in GROUPS}
    manual_subject = by_group["Severe"][0]                       # the CRO set its lambda_z by hand: the last four points
    ns_subject, nr_subject = by_group["Moderate"][1], by_group["Normal"][2]
    ns_at, nr_at = TIMES_102.index(192), TIMES_102.index(72)
    prof102[ns_subject]["conc"][ns_at], prof102[ns_subject]["flags"][ns_at] = None, "NS"
    prof102[nr_subject]["conc"][nr_at], prof102[nr_subject]["flags"][nr_at] = None, "NR"
    for s in numbers:
        prof102[s]["actual"] = [round(t, 2) for t in prof102[s]["actual"]]
        prof102[s]["written"] = [prof102[s]["flags"][i] or ("BQL" if c is None else pk.fmt(c))
                                 for i, c in enumerate(prof102[s]["conc"])]
    nca102 = {s: _nca_102(prof102[s], manual=(s == manual_subject)) for s in numbers}

    # --- the code's own statistics on the files' values ----------------------------------------------------------------
    f_by_code = nca_lib.paired_ratio([(nca101[(s, "B")]["auc_inf"], nca101[(s, "A")]["auc_inf"]) for s in s101])
    ratios = {m: _group_ratios(nca102, by_group, m) for m in ("auc_inf", "cmax")}
    regression = stats.linregress([demo102[s]["crcl"] for s in numbers], [float(_written(nca102[s])["cl"]) for s in numbers])
    diss_data = diss.vessels(DISS_CURVE, DISS_TIMES, 6, rng)

    # --- files ---------------------------------------------------------------------------------------------------------
    p.add("Technical proposal - digoxin PBPK model and renal impairment.docx", _proposal_docx())
    p.add(f"Clinical/{STUDY_IV} protocol synopsis.pdf", _protocol_101_pdf())
    p.add(f"Clinical/{STUDY_RI} protocol synopsis.pdf", _protocol_102_pdf())
    f_serum = p.add(f"Clinical/{STUDY_IV} serum digoxin concentrations.xlsx", _serum_101_xlsx(s101, seq, prof101))
    f_urine = p.add(f"Clinical/{STUDY_IV} urine digoxin excretion.csv", _urine_csv(s101, prof101, urine101))
    f_lims = p.add(f"Clinical/{STUDY_RI} LIMS export serum digoxin.csv", _lims_csv(numbers, group, prof102))
    p.add("Clinical/Demographics and renal function NRV-DGX-101 and NRV-DGX-102.xlsx",
          _demographics_xlsx(s101, demo101, seq, numbers, demo102, group))
    f_nca = p.add("Clinical/CRO NCA results NRV-DGX-101 and NRV-DGX-102.xlsx",
                  _nca_xlsx(s101, prof101, nca101, numbers, group, nca102, manual_subject))
    p.add(f"Clinical/{STUDY_IV} CSR synopsis.pdf", _csr_101_pdf(s101, demo101, nca101, urine101, f_by_code))
    p.add(f"Clinical/{STUDY_RI} CSR synopsis.pdf",
          _csr_102_pdf(numbers, demo102, by_group, nca102, ratios, regression, manual_subject, ns_subject, nr_subject))
    p.add("CMC/Drug substance summary digoxin.pdf", _substance_pdf())
    f_diss = p.add(f"CMC/Dissolution digoxin tablets 0.25 mg lot {LOT}.xlsx", _dissolution_xlsx(diss_data))
    p.add(FIGURE, _figure_png(by_group, prof102))

    # --- the value key -------------------------------------------------------------------------------------------------
    for s in s101:
        for trt in ("A", "B"):
            prof = prof101[(s, trt)]
            for t_nom, c in zip(TIMES_101, prof["conc"], strict=True):
                p.key(file=f_serum, where=_sheet_101(trt), study=STUDY_IV, arm=trt, analyte="digoxin", matrix="serum",
                      subject=s, period=str(prof["period"]), field="concentration", time=f"{t_nom:g}", time_unit="h",
                      value="BQL" if c is None else pk.fmt(c), unit="ng/mL")
            r = nca101[(s, trt)]
            for fld, v in _nca_key_values(r, oral=trt == "B"):
                p.key(file=f_nca, where=STUDY_IV, study=STUDY_IV, arm=trt, analyte="digoxin", matrix="serum", subject=s,
                      period=str(prof["period"]), field=fld, value=v, unit=_PK_UNIT[fld],
                      note="the Data room scorer does not emit CL/F yet: scores missing" if fld == "pk.CL/F" else "")
            arm = "IV" if trt == "A" else "PO"
            for row in urine101[(s, trt)]:
                cond = f"interval_start_h={row['start']:g};interval_end_h={row['end']:g}"
                note = "the Data room reads no excretion table yet (no table kind for it): scores missing"
                p.key(file=f_urine, study=STUDY_IV, arm=arm, analyte="digoxin", matrix="urine", subject=s,
                      period=str(prof["period"]), conditions=cond, field="excretion.amount", value=row["amount"], unit="µg",
                      note=note)
                p.key(file=f_urine, study=STUDY_IV, arm=arm, analyte="digoxin", matrix="urine", subject=s,
                      period=str(prof["period"]), conditions=f"{cond};cumulative=yes", field="excretion.fraction",
                      value=row["cum_pct"], unit="%", note=note)
    for s in numbers:
        prof = prof102[s]
        for t_nom, v in zip(TIMES_102, prof["written"], strict=True):
            p.key(file=f_lims, study=STUDY_RI, arm=group[s], analyte="digoxin", matrix="serum", subject=s,
                  field="concentration", time=f"{t_nom:g}", time_unit="h", value=v, unit="ng/mL",
                  note={"NS": "not sampled (missed visit): no value", "NR": "haemolysed, not reportable: no value"}.get(v, ""))
        for fld, v in _nca_key_values(nca102[s], oral=True):
            p.key(file=f_nca, where=STUDY_RI, study=STUDY_RI, arm=group[s], analyte="digoxin", matrix="serum", subject=s,
                  field=fld, value=v, unit=_PK_UNIT[fld],
                  note="the Data room scorer does not emit CL/F yet: scores missing" if fld == "pk.CL/F" else "")
    for t_min, v in zip(DISS_TIMES, diss.mean(diss_data), strict=True):
        p.key(file=f_diss, where=f"Lot {LOT}", product=PRODUCT, batch=LOT, conditions="medium=0.1 N HCl",
              field="percent_dissolved", time=str(t_min), time_unit="min", value=f"{v:.1f}", unit="%", statistic="mean", n="6")
    p.studies.append({"study": STUDY_IV, "names": "Study NRV-DGX-101;NRV DGX 101;NRVDGX101;Study 101",
                      "population": "healthy", "route": "iv_infusion; oral", "food_state": "fasted",
                      "application": "model build and verification"})
    p.studies.append({"study": STUDY_RI, "names": "Study NRV-DGX-102;NRV DGX 102;NRVDGX102;Study 102",
                      "population": "patient", "special_population": "renal_impairment", "route": "oral",
                      "food_state": "fasted", "application": "renal impairment"})
    p.not_data.append({"file": FIGURE, "where": "1", "table": "Figure 1",
                       "reason": "a chart of the mean profiles (normal vs severe): a figure, not data; its values are in the "
                                 "NRV-DGX-102 LIMS export"})

    p.expected = _expected(s101, demo101, truth101, nca101, urine101, f_by_code, numbers, demo102, truth102, group, by_group,
                           prof102, nca102, ratios, regression, (manual_subject, ns_subject, nr_subject), diss_data)
    p.expected_md = _expected_md(p.expected)
    p.readme_md = _readme()
    return p


# --- truth: renal function, each subject's PK, the urine ------------------------------------------------------------


def _ckd_epi(scr_umol: float, age: float, sex: str) -> float:
    """CKD-EPI 2021 (race-free) eGFR, mL/min/1.73 m2, from serum creatinine in µmol/L."""
    scr = scr_umol / 88.4
    kappa, alpha = (0.7, -0.241) if sex == "F" else (0.9, -0.302)
    return (142 * min(scr / kappa, 1) ** alpha * max(scr / kappa, 1) ** -1.200 * 0.9938 ** age
            * (1.012 if sex == "F" else 1.0))


def _cockcroft_gault(scr_umol: float, age: float, weight: float, sex: str) -> float:
    """Cockcroft-Gault creatinine clearance, mL/min, from serum creatinine in µmol/L (actual body weight)."""
    return (140 - age) * weight / (72 * scr_umol / 88.4) * (0.85 if sex == "F" else 1.0)


def _scr_for(egfr: float, age: float, sex: str) -> float:
    """The serum creatinine (µmol/L) at which CKD-EPI 2021 gives `egfr` (bisection: eGFR falls as creatinine rises)."""
    lo, hi = 15.0, 1500.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _ckd_epi(mid, age, sex) > egfr else (lo, mid)
    return (lo + hi) / 2


def _category(value: float) -> str:
    """The FDA renal function class of a CrCl or eGFR (mL/min or mL/min/1.73 m2)."""
    for floor, name in ((90, "Normal"), (60, "Mild"), (30, "Moderate"), (15, "Severe")):
        if value >= floor:
            return name
    return "Kidney failure"


def _person(rng: np.random.Generator, *, age: tuple[int, int], egfr: tuple[float, float] | None = None,
            older: bool = False) -> dict:
    """One subject's demographics and renal function: serum creatinine as a Canadian lab reports it (whole µmol/L), its
    CKD-EPI eGFR and Cockcroft-Gault CrCl. With `egfr`, the creatinine is the one giving an eGFR in that range."""
    sex = "F" if rng.random() < 0.42 else "M"
    years = int(rng.integers(age[0], age[1] + 1))
    weight = round(float(rng.normal((72 if older else 65) if sex == "F" else (84 if older else 79), 10 if older else 8)), 1)
    height = float(round(rng.normal(163 if sex == "F" else 176, 6)))
    if egfr is None:                                           # a healthy volunteer: CrCl >= 80 mL/min (the protocol)
        for _ in range(100):
            scr = float(round(rng.normal(66 if sex == "F" else 84, 7 if sex == "F" else 9)))
            if _cockcroft_gault(scr, years, weight, sex) >= 80:
                break
    else:
        scr = float(round(_scr_for(float(rng.uniform(*egfr)), years, sex)))
    race = str(rng.choice(["Caucasian"] * 8 + ["Black", "Asian", "South Asian", "Indigenous"]))
    ibw = (45.5 if sex == "F" else 50.0) + 0.9 * (height - 152.4)        # Devine ideal body weight, kg
    return {"sex": sex, "age": years, "weight": weight, "height": height, "ibw": ibw, "scr": scr, "race": race,
            "egfr": round(_ckd_epi(scr, years, sex)), "crcl": round(_cockcroft_gault(scr, years, weight, sex))}


def _vjusko(crcl: float) -> float:
    return 226 + 298 * crcl / (29.1 + crcl)


def _subject(crcl: float, ibw: float, rng: np.random.Generator) -> dict:
    """A subject's true PK: renal CL proportional to CrCl, nonrenal CL falling to 25 % at no renal function, Vss by
    Jusko's relation to CrCl and the ideal body weight (digoxin does not distribute into fat), a two-compartment split,
    and the oral absorption."""
    clr = pk.lognormal(rng, CLR_REF * crcl / CRCL_REF, IIV["clr"])
    clnr = pk.lognormal(rng, CLNR_REF * (0.25 + 0.75 * min(1.0, crcl / 100)), IIV["clnr"])
    vss = pk.lognormal(rng, VSS_70 * _vjusko(crcl) / _vjusko(CRCL_REF) * ibw / 70, IIV["vss"])
    return {"clr": clr, "clnr": clnr, "vss": vss, "v1": V1_SHARE * vss, "v2": (1 - V1_SHARE) * vss,
            "q": pk.lognormal(rng, Q_70 * (ibw / 70) ** 0.75, IIV["q"]), "ka": pk.lognormal(rng, KA, IIV["ka"]),
            "tlag": pk.lognormal(rng, TLAG, IIV["tlag"]), "f": min(1.0, pk.lognormal(rng, F_ORAL, IIV["f"]))}


def _params(t: dict, *, cl_factor: float = 1.0, ka: float | None = None, f: float | None = None) -> pk.Params:
    return pk.Params(cl=(t["clr"] + t["clnr"]) * cl_factor, v=t["v1"], q=t["q"], v2=t["v2"], ka=t["ka"] if ka is None else ka,
                     tlag=t["tlag"], f=t["f"] if f is None else f)


def _clinic_times(nominal: list[float], rng: np.random.Generator) -> list[float]:
    """Actual times: a few minutes late in the unit, up to an hour or so at the outpatient visits (24 h and later)."""
    out = pk.actual_times(nominal, rng, jitter_min=4.0)
    out = [t + (abs(rng.normal(0, 40)) / 60 if n >= 24 else 0.0) for t, n in zip(out, nominal, strict=True)]
    for i in range(1, len(out)):
        out[i] = max(out[i], out[i - 1] + 0.01)
    return out


def _urine(par: pk.Params, doses: list[pk.Dose], clr: float, rng: np.random.Generator) -> list[dict]:
    """Each collection interval as the lab reports it: the volume (mL), the concentration (ng/mL, three significant
    figures), the amount (µg: concentration x volume, three significant figures) and the cumulative % of the dose. The
    true amount is the renal clearance times the serum AUC of the interval."""
    grid = np.arange(0.0, 168.0 + 1e-9, 0.02)
    conc = pk.concentrations(par, doses, grid)                    # mg/L
    dose_ug = sum(d.amount for d in doses) * 1000
    out, total = [], 0.0
    for start, end in URINE_INTERVALS:
        inside = (grid >= start - 1e-9) & (grid <= end + 1e-9)
        amount_ug = clr * float(np.trapezoid(conc[inside], grid[inside])) * 1000 * math.exp(rng.normal(0, 0.06))
        volume = round(min(3000.0, max(700.0, float(rng.normal(1600, 380)))) * (end - start) / 24 / 5) * 5
        c = pk.sig(amount_ug / volume * 1000)                      # ng/mL
        amount = pk.sig(c * volume / 1000)
        total += amount
        out.append({"start": start, "end": end, "volume": int(volume), "conc": pk.fmt(c), "amount": pk.fmt(amount),
                    "amount_value": amount, "cum_pct": f"{100 * total / dose_ug:.1f}"})
    return out


# --- the CRO's NCA -----------------------------------------------------------------------------------------------------


def _nca_dict(r: nca_lib.Nca, dose_ug: float, times: list[float], conc: list[float | None]) -> dict:
    """The CRO's values of one profile, its lambda_z window (first and last point, h) and whether that window spans
    less than 1.5 half-lives (the Data room rules' flag)."""
    pts = [(t, c) for t, c in zip(times, conc, strict=True) if c is not None and t > r.tmax]
    first, last = pts[-r.n_lambda][0], pts[-1][0]
    return {"cmax": float(r.cmax), "tmax": float(r.tmax), "auc_t": float(r.auc_t), "auc_inf": float(r.auc_inf),
            "t_half": float(r.t_half), "lambda_z": float(r.lambda_z), "n_lambda": r.n_lambda,
            "extrap": float(100 * (r.auc_inf - r.auc_t) / r.auc_inf), "cl": float(dose_ug / r.auc_inf),
            "vz": float(dose_ug / r.auc_inf / r.lambda_z), "range": f"{first:.2f}-{last:.2f}",
            "short_span": last - first < 1.5 * r.t_half}


def _nca_101(conc: list[float | None]) -> dict:
    """NRV-DGX-101: nominal times, linear-up/log-down (as its CSR states)."""
    return _nca_dict(nca_lib.nca(TIMES_101, conc), DOSE_101 * 1000, TIMES_101, conc)


def _nca_102(prof: dict, *, manual: bool) -> dict:
    """NRV-DGX-102: actual times as the LIMS writes them, the linear trapezoidal rule (as its CSR states); for one
    subject the CRO fixed lambda_z on the last MANUAL_POINTS quantifiable points instead of the best fit."""
    times, conc = prof["actual"], prof["conc"]
    r = nca_lib.nca(times, conc, method="linear")
    out = _nca_dict(r, DOSE_102 * 1000, times, conc)
    out["best"] = {"t_half": out["t_half"], "auc_inf": out["auc_inf"]}
    if manual:
        tail = [(t, c) for t, c in zip(times, conc, strict=True) if c is not None and t > r.tmax][-MANUAL_POINTS:]
        fit = stats.linregress([t for t, _c in tail], np.log([c for _t, c in tail]))
        lam = float(-fit.slope)
        auc_inf = float(r.auc_t + tail[-1][1] / lam)
        out.update(lambda_z=lam, n_lambda=MANUAL_POINTS, t_half=math.log(2) / lam, auc_inf=auc_inf,
                   extrap=100 * (auc_inf - r.auc_t) / auc_inf, cl=DOSE_102 * 1000 / auc_inf,
                   vz=DOSE_102 * 1000 / auc_inf / lam, range=f"{tail[0][0]:.2f}-{tail[-1][0]:.2f}",
                   short_span=tail[-1][0] - tail[0][0] < 1.5 * math.log(2) / lam)
    return out


_PK_UNIT = {"pk.Cmax": "ng/mL", "pk.tmax": "h", "pk.AUC_last": "h*ng/mL", "pk.AUC_inf": "h*ng/mL", "pk.t_half": "h",
            "pk.CL/F": "L/h"}


def _written(r: dict) -> dict[str, str]:
    """The NCA values as the CRO's workbook writes them."""
    return {"cmax": pk.fmt(r["cmax"]), "tmax": f"{r['tmax']:.2f}", "auc_t": f"{r['auc_t']:.2f}", "auc_inf": f"{r['auc_inf']:.2f}",
            "extrap": f"{r['extrap']:.1f}", "lambda_z": f"{r['lambda_z']:.5f}", "t_half": f"{r['t_half']:.1f}",
            "cl": f"{r['cl']:.2f}", "vz": f"{r['vz']:.0f}"}


def _nca_key_values(r: dict, *, oral: bool) -> list[tuple[str, str]]:
    v = _written(r)
    rows = [("pk.Cmax", v["cmax"]), ("pk.tmax", v["tmax"]), ("pk.AUC_last", v["auc_t"]), ("pk.AUC_inf", v["auc_inf"]),
            ("pk.t_half", v["t_half"])]
    return rows + ([("pk.CL/F", v["cl"])] if oral else [])


def _group_ratios(nca102: dict, by_group: dict, metric: str) -> dict:
    """Each impaired group's geometric mean ratio to the normal group, with the 90 % CI from a one-way ANOVA on the log
    scale (the MSE pooled over the four groups, n - 4 degrees of freedom), as the CSR's statistician computes it."""
    logs = {g: np.log([float(_written(nca102[s])[metric]) for s in ids]) for g, ids in by_group.items()}
    n = sum(len(v) for v in logs.values())
    mse = sum(((v - v.mean()) ** 2).sum() for v in logs.values()) / (n - len(logs))
    t = stats.t.ppf(0.95, n - len(logs))
    out = {}
    for g in ("Mild", "Moderate", "Severe"):
        d = logs[g].mean() - logs["Normal"].mean()
        se = math.sqrt(mse * (1 / len(logs[g]) + 1 / len(logs["Normal"])))
        out[g] = {"gmr": 100 * math.exp(d), "ci": (100 * math.exp(d - t * se), 100 * math.exp(d + t * se))}
    return out


def _gm(values) -> float:
    return nca_lib.geomean([float(v) for v in values])


def _mean_range(values: list[int]) -> str:
    return f"{np.mean(values):.0f} ({min(values)}-{max(values)})"


# --- files -------------------------------------------------------------------------------------------------------------


def _sheet_101(trt: str) -> str:
    return "Treatment A (IV)" if trt == "A" else "Treatment B (oral)"


def _serum_101_xlsx(subjects, seq, prof) -> bytes:
    book = w.Book()
    last = _column(4 + len(TIMES_101))
    for trt, what in (("A", f"0.5 mg digoxin IV infusion over {INFUSION_MIN:g} min"),
                      ("B", "0.5 mg digoxin oral (2 x 0.25 mg tablets)")):
        rows = [[(f"Study {STUDY_IV}: serum digoxin concentrations, Treatment {trt}: {what}; times in hours after the "
                  "start of dosing")], [],
                ["Subject", "Sequence", "Period", "Trt", *TIMES_101],
                ["", "", "", "", *["ng/mL"] * len(TIMES_101)]]
        for s in subjects:
            got = prof[(s, trt)]
            rows.append([s, seq[s], got["period"], trt, *["BQL" if c is None else c for c in got["conc"]]])
        rows += [[], [f"BQL: below the lower limit of quantification ({LLOQ:.3f} ng/mL). Validated LC-MS/MS ({LAB})."]]
        if trt == "A":
            rows.append([(f"Subject {LONG_INFUSION_SUBJECT}: infusion duration {LONG_INFUSION_MIN:g} min (pump "
                          "occlusion alarm); see the CSR, protocol deviations.")])
        book.sheet(_sheet_101(trt), rows, merge=[f"A1:{last}1", "A3:A4", "B3:B4", "C3:C4", "D3:D4"], bold_rows=[1, 3, 4],
                   widths={"A": 10})
    return book.xlsx()


def _column(n: int) -> str:
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def _urine_csv(subjects, prof, urine) -> bytes:
    rows = [["Subject", "Treatment", "Period", "Start (h)", "End (h)", "Urine volume (mL)", "Digoxin (ng/mL)",
             "Amount excreted (µg)", "Cumulative % of dose"]]
    for s in subjects:
        for trt in ("A", "B"):
            for r in urine[(s, trt)]:
                rows.append([s, "IV" if trt == "A" else "PO", prof[(s, trt)]["period"], r["start"], r["end"], r["volume"],
                             r["conc"], r["amount"], r["cum_pct"]])
    return w.delimited(rows)


def _lims_csv(numbers, group, prof) -> bytes:
    rows = [["Sample ID", "Study", "Subject", "Renal Function Group", "Visit", "Planned Time (h)", "Actual Time (h)",
             "Analyte", "Matrix", "Result", "Units", "Result Flag", "Comment"]]
    order = sorted(numbers)
    for s in order:
        got = prof[s]
        for i, (t_nom, t_act, v) in enumerate(zip(TIMES_102, got["actual"], got["written"], strict=True)):
            visit = "Day 1 pre-dose" if t_nom == 0 else f"Day {1 + int(t_nom // 24)}"
            flag = {"BQL": "<LLOQ", "NS": "NOT COLLECTED", "NR": "REJECTED"}.get(v, "")
            comment = {"NS": "missed outpatient visit", "NR": "haemolysed: not reportable"}.get(v, "")
            rows.append([f"DGX102-{s}-{i + 1:02d}", STUDY_RI, s, group[s], visit, f"{t_nom:g}",
                         "" if v == "NS" else f"{t_act:.2f}", "Digoxin", "SERUM", v, "ng/mL", flag, comment])
    return w.delimited(rows)


def _demographics_xlsx(s101, demo101, seq, numbers, demo102, group) -> bytes:
    head = ["Subject", "Sex", "Age (years)", "Weight (kg)", "Height (cm)", "Race", "Serum creatinine (µmol/L)",
            "CrCl Cockcroft-Gault (mL/min)", "eGFR CKD-EPI 2021 (mL/min/1.73 m2)"]
    rows1 = [[f"Study {STUDY_IV}: demographics and renal function at screening (healthy adults)"], [],
             [*head, "Sequence"]]
    for s in s101:
        d = demo101[s]
        rows1.append([s, d["sex"], d["age"], d["weight"], int(d["height"]), d["race"], int(d["scr"]), d["crcl"], d["egfr"],
                      seq[s]])
    rows2 = [[f"Study {STUDY_RI}: demographics and renal function at screening; group by eGFR (CKD-EPI 2021)"], [],
             [head[0], "Date of birth", *head[1:], "Renal function group"]]
    for s in sorted(numbers):
        d = demo102[s]
        rows2.append([s, _birth(d["age"], s), d["sex"], d["age"], d["weight"], int(d["height"]), d["race"], int(d["scr"]),
                      d["crcl"], d["egfr"], group[s]])
    rows2 += [[], ["Groups: Normal eGFR >= 90; Mild 60-89; Moderate 30-59; Severe 15-29 mL/min/1.73 m2 (not on dialysis)."]]
    return (w.Book()
            .sheet(STUDY_IV, rows1, merge=["A1:J1"], bold_rows=[1, 3])
            .sheet(STUDY_RI, rows2, merge=["A1:K1"], bold_rows=[1, 3])
            .xlsx())


def _birth(age: int, subject: str) -> str:
    """A date of birth consistent with the age at screening (personal data the delivery should not hold)."""
    offset = (int(subject) * 37) % 330 + 10
    born = date(STUDY_START_102.year - age - 1, STUDY_START_102.month, STUDY_START_102.day) + timedelta(days=offset)
    return born.isoformat()


def _nca_xlsx(s101, prof101, nca101, numbers, group, nca102, manual_subject) -> bytes:
    head = ["Cmax (ng/mL)", "Tmax (h)", "AUC0-t (h*ng/mL)", "AUC0-inf (h*ng/mL)", "AUC %extrap", "Lambda_z (1/h)",
            "t1/2 (h)"]
    rows1 = [[f"{CRO}: non-compartmental analysis, study {STUDY_IV} (serum digoxin; nominal times; linear-up/log-down)"], [],
             ["Subject", "Treatment", "Period", *head, "CL (L/h)", "CL/F (L/h)", "Vz or Vz/F (L)", "N lambda_z"]]
    for s in s101:
        for trt in ("A", "B"):
            r, v = nca101[(s, trt)], _written(nca101[(s, trt)])
            rows1.append([s, trt, prof101[(s, trt)]["period"], v["cmax"], v["tmax"], v["auc_t"], v["auc_inf"], v["extrap"],
                          v["lambda_z"], v["t_half"], v["cl"] if trt == "A" else "", v["cl"] if trt == "B" else "", v["vz"],
                          r["n_lambda"]])
    rows1 += [[], ["Treatment A: 0.5 mg IV over 5 min (Cmax is the first sample, 0.25 h); B: 0.5 mg oral (2 x 0.25 mg)."]]
    rows2 = [[f"{CRO}: non-compartmental analysis, study {STUDY_RI} (serum digoxin; actual times; linear trapezoidal)"], [],
             ["Subject", "Group", *head, "CL/F (L/h)", "Vz/F (L)", "N lambda_z", "Lambda_z range (h)", "Flag"]]
    for s in sorted(numbers):
        r, v = nca102[s], _written(nca102[s])
        flag = "; ".join(x for x in (f"lambda_z manual (last {MANUAL_POINTS} points)" if s == manual_subject else "",
                                     "AUC %extrap > 20" if r["extrap"] > 20 else "") if x)
        rows2.append([s, group[s], v["cmax"], v["tmax"], v["auc_t"], v["auc_inf"], v["extrap"], v["lambda_z"], v["t_half"],
                      v["cl"], v["vz"], r["n_lambda"], r["range"], flag])
    rows2 += [[], [("lambda_z: best adjusted R2 on 3 or more points after Cmax unless flagged manual. AUC0-inf "
                    "reported when %extrap > 20, flagged.")]]
    return (w.Book()
            .sheet(STUDY_IV, rows1, merge=["A1:N1"], bold_rows=[1, 3])
            .sheet(STUDY_RI, rows2, merge=["A1:N1"], bold_rows=[1, 3])
            .xlsx())


def _ethnicity(demo: dict) -> str:
    counts: dict[str, int] = {}
    for d in demo.values():
        counts[d["race"]] = counts.get(d["race"], 0) + 1
    return ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def _csr_101_pdf(subjects, demo, nca, urine, f_by_code) -> bytes:
    def gm(trt, key):
        return _gm(_written(nca[(s, trt)])[key] for s in subjects)

    def ae(trt):
        return [sum(r["amount_value"] for r in urine[(s, trt)]) for s in subjects]

    def clr(trt):                                              # mL/min: µg / (h*ng/mL) is L/h
        return [sum(r["amount_value"] for r in urine[(s, trt)]) / float(_written(nca[(s, trt)])["auc_t"]) * 1000 / 60
                for s in subjects]

    n_f = sum(1 for s in subjects if demo[s]["sex"] == "F")
    ages = [demo[s]["age"] for s in subjects]
    weights = [demo[s]["weight"] for s in subjects]
    fe = {trt: [100 * a / (DOSE_101 * 1000) for a in ae(trt)] for trt in ("A", "B")}
    tmax_b = float(np.median([nca[(s, "B")]["tmax"] for s in subjects]))
    d = w.Doc(f"Clinical Study Report Synopsis: {STUDY_IV}", header=f"{SPONSOR}  |  {STUDY_IV}  |  Confidential")
    d.kv([("Title", ("An open-label, randomised, two-period crossover study of the absolute bioavailability of digoxin "
                    "0.25 mg tablets in healthy adults")),
          ("Sponsor", SPONSOR), ("CRO", CRO), ("Study period", "09 Mar 2026 to 24 Apr 2026"),
          ("Treatments", (f"A = digoxin 0.5 mg as an intravenous infusion over {INFUSION_MIN:g} minutes ({INJECTION}, lot "
                          f"{LOT_INJ}); B = digoxin 0.5 mg orally as 2 x 0.25 mg tablets ({PRODUCT}, lot {LOT}).")),
          ("Administration", "After a fast of at least 10 hours, with 240 mL of water (B); no food until 4 h after dosing."),
          ("Washout", "21 days"),
          ("Subjects", (f"12 healthy adults randomised and dosed ({n_f} female, {12 - n_f} male); age {min(ages)}-{max(ages)} "
                       f"years (mean {np.mean(ages):.1f}); body weight mean {np.mean(weights):.1f} kg.")),
          ("Ethnicity", _ethnicity(demo)),
          ("Disposition", "All 12 subjects completed both periods and are in the PK population."),
          ("Protocol deviations", (f"Subject {LONG_INFUSION_SUBJECT}: the infusion of Treatment A lasted "
                                   f"{LONG_INFUSION_MIN:g} minutes (pump occlusion alarm) instead of {INFUSION_MIN:g}; the "
                                   "subject was kept in the PK analysis.")),
          ("Sampling", ("Serum before dosing and 0.25, 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 24, 48, 72, 96, 120, 144 and 168 h "
                        "after the start of dosing; urine 0-24, 24-48, 48-72, 72-96, 96-120 and 120-168 h.")),
          ("Bioanalysis", f"Validated LC-MS/MS ({LAB}); LLOQ {LLOQ:.3f} ng/mL in human serum; urine LLOQ 0.50 ng/mL."),
          ("PK methods", ("Non-compartmental analysis (Phoenix WinNonlin 8.3), nominal sampling times, linear-up/log-down "
                         "trapezoidal rule; concentrations below the LLOQ before the first quantifiable one set to zero, "
                         "later ones excluded. Absolute bioavailability F = AUC0-inf(B) / AUC0-inf(A), equal doses. "
                         "Renal clearance CLR = Ae0-168 / AUC0-t."))])
    d.h("Pharmacokinetic results (geometric means, n = 12; tmax median)", 2)
    d.table(["Parameter", "A: IV 0.5 mg", "B: oral 0.5 mg"],
            [["Cmax (ng/mL)", f"{gm('A', 'cmax'):.2f} (at 0.25 h)", f"{gm('B', 'cmax'):.2f}"],
             ["tmax (h)", "0.25", f"{tmax_b:.2f}"],
             ["AUC0-t (h*ng/mL)", f"{gm('A', 'auc_t'):.1f}", f"{gm('B', 'auc_t'):.1f}"],
             ["AUC0-inf (h*ng/mL)", f"{gm('A', 'auc_inf'):.1f}", f"{gm('B', 'auc_inf'):.1f}"],
             ["t1/2 (h)", f"{gm('A', 't_half'):.1f}", f"{gm('B', 't_half'):.1f}"],
             ["CL (L/h) / CL/F (L/h)", f"{gm('A', 'cl'):.2f}", f"{gm('B', 'cl'):.2f}"],
             ["Vz (L) / Vz/F (L)", f"{gm('A', 'vz'):.0f}", f"{gm('B', 'vz'):.0f}"]])
    d.h("Absolute bioavailability (AUC0-inf, B vs A, n = 12)", 2)
    d.table(["Parameter", "Ratio B/A (%)", "90 % CI lower (%)", "90 % CI upper (%)"],
            [["F (AUC0-inf)", f"{f_by_code.gmr:.1f}", f"{f_by_code.ci_low:.1f}", f"{f_by_code.ci_high:.1f}"]])
    d.h("Urinary excretion of unchanged digoxin (0-168 h, n = 12; arithmetic mean (SD), CLR geometric mean)", 2)
    d.table(["Parameter", "A: IV", "B: oral"],
            [["Ae0-168 (µg)", f"{np.mean(ae('A')):.1f} ({np.std(ae('A'), ddof=1):.1f})",
              f"{np.mean(ae('B')):.1f} ({np.std(ae('B'), ddof=1):.1f})"],
             ["fe0-168 (% of dose)", f"{np.mean(fe['A']):.1f} ({np.std(fe['A'], ddof=1):.1f})",
              f"{np.mean(fe['B']):.1f} ({np.std(fe['B'], ddof=1):.1f})"],
             ["CLR (mL/min)", f"{_gm(clr('A')):.1f}", f"{_gm(clr('B')):.1f}"]])
    d.p("Conclusion: the absolute bioavailability of the 0.25 mg tablet is about 70 %. About 60 % of an IV dose is "
        "recovered unchanged in urine by 168 h; renal clearance is about two thirds of total clearance.")
    d.p("Safety: mild nausea (2 subjects) and headache (1 subject); no serious adverse event; no ECG finding of note.")
    return d.pdf()


def _csr_102_pdf(numbers, demo, by_group, nca, ratios, regression, manual_subject, ns_subject, nr_subject) -> bytes:
    def gm(g, key):
        return _gm(_written(nca[s])[key] for s in by_group[g])

    d = w.Doc(f"Clinical Study Report Synopsis: {STUDY_RI}", header=f"{SPONSOR}  |  {STUDY_RI}  |  Confidential")
    over20 = [s for s in sorted(numbers) if nca[s]["extrap"] > 20]
    d.kv([("Title", ("An open-label, parallel-group, single-dose study of the pharmacokinetics of digoxin 0.25 mg tablets "
                    "in subjects with mild, moderate and severe renal impairment and in matched subjects with normal renal "
                    "function")),
          ("Sponsor", SPONSOR), ("CRO", CRO), ("Study period", "15 Jun 2026 to 28 Aug 2026"),
          ("Treatment", (f"A single oral dose of 0.25 mg digoxin (one tablet of {PRODUCT}, lot {LOT}) with 240 mL of "
                         "water after a fast of at least 10 hours.")),
          ("Groups", ("Renal function by eGFR (CKD-EPI 2021, mL/min/1.73 m2): normal >= 90, mild 60-89, moderate 30-59, "
                      "severe 15-29 (not on dialysis); 6 subjects each; normal-function subjects matched for age, sex and "
                      "weight. Cockcroft-Gault creatinine clearance was also recorded.")),
          ("Ethnicity", _ethnicity(demo)),
          ("Disposition", "All 24 subjects completed the study and are in the PK population."),
          ("Missing samples", (f"Subject {ns_subject}: the 192 h sample was not collected (missed visit). Subject "
                               f"{nr_subject}: the 72 h sample was haemolysed and not reportable.")),
          ("Sampling", ("Serum before dosing and 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 24, 48, 72, 96, 120, 144, 168, 192, 216 "
                        "and 240 h after dosing.")),
          ("Bioanalysis", f"Validated LC-MS/MS ({LAB}); LLOQ {LLOQ:.3f} ng/mL in human serum."),
          ("PK methods", ("Non-compartmental analysis, actual sampling times, linear trapezoidal rule; lambda_z by the best "
                         f"adjusted R2, except subject {manual_subject} (set on the last four points by the "
                         "pharmacokineticist). AUC0-inf with more than 20 % extrapolated is reported and flagged ("
                         + (", ".join(over20) if over20 else "none") + "). Ratios to the normal group from an ANOVA on "
                         "log-transformed values; CL/F regressed on Cockcroft-Gault CrCl."))])
    d.h("Demographics by group (mean; range)", 2)
    rows = []
    for g, _w, _e, _a in GROUPS:
        ids = by_group[g]
        rows.append([g, str(len(ids)), f"{np.mean([demo[s]['age'] for s in ids]):.0f}",
                     f"{np.mean([demo[s]['weight'] for s in ids]):.1f}",
                     _mean_range([demo[s]["egfr"] for s in ids]), _mean_range([demo[s]["crcl"] for s in ids])])
    d.table(["Group", "n", "Age (years)", "Weight (kg)", "eGFR (mL/min/1.73 m2)", "CrCl (mL/min)"], rows)
    d.h("Pharmacokinetic results (geometric means, n = 6 per group)", 2)
    d.table(["Group", "Cmax (ng/mL)", "AUC0-inf (h*ng/mL)", "t1/2 (h)", "CL/F (L/h)"],
            [[g, f"{gm(g, 'cmax'):.2f}", f"{gm(g, 'auc_inf'):.1f}", f"{gm(g, 't_half'):.1f}", f"{gm(g, 'cl'):.2f}"]
             for g, _w, _e, _a in GROUPS])
    d.h("Ratios to the normal renal function group (geometric mean ratio and 90 % CI, %)", 2)
    d.table(["Group", "AUC0-inf ratio", "AUC0-inf 90 % CI", "Cmax ratio", "Cmax 90 % CI"],
            [[g, f"{ratios['auc_inf'][g]['gmr']:.1f}", f"{ratios['auc_inf'][g]['ci'][0]:.1f}-{ratios['auc_inf'][g]['ci'][1]:.1f}",
              f"{ratios['cmax'][g]['gmr']:.1f}", f"{ratios['cmax'][g]['ci'][0]:.1f}-{ratios['cmax'][g]['ci'][1]:.1f}"]
             for g in ("Mild", "Moderate", "Severe")])
    d.p(f"Regression: CL/F (L/h) = {regression.intercept:.2f} + {regression.slope:.4f} x CrCl (mL/min); "
        f"r2 = {regression.rvalue ** 2:.2f} (n = 24).")
    d.p("Conclusion: digoxin exposure rises and its half-life lengthens as renal function falls; the apparent clearance "
        "falls in proportion to creatinine clearance.")
    d.p("Safety: no serious adverse event; one subject with severe impairment had transient bradycardia (52 bpm) at 4 h.")
    return d.pdf()


def _protocol_101_pdf() -> bytes:
    d = w.Doc(f"Protocol synopsis {STUDY_IV} (version 1.1, 12 Jan 2026)", header=SPONSOR)
    d.kv([("Objective", ("To determine the absolute bioavailability of digoxin from the 0.25 mg tablet and to characterise "
                        "the disposition and urinary excretion of digoxin after intravenous administration in healthy "
                        "adults.")),
          ("Design", "Open-label, randomised, single-dose, two-period, two-sequence crossover (AB, BA); washout 21 days."),
          ("Treatments", (f"A = 0.5 mg digoxin ({INJECTION}, 2 mL diluted to 10 mL with 0.9 % sodium chloride) as an "
                          f"intravenous infusion over {INFUSION_MIN:g} minutes; B = 0.5 mg digoxin orally as 2 x 0.25 mg "
                          f"tablets ({PRODUCT}).")),
          ("Population", ("12 healthy male and female adults, 18-45 years, BMI 18.5-30.0 kg/m2, creatinine clearance "
                          "(Cockcroft-Gault) >= 80 mL/min.")),
          ("Administration", "After a fast of at least 10 hours; Treatment B with 240 mL of water; lunch 4 h after dosing."),
          ("Serum sampling", ("Pre-dose and 0.25, 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 24, 48, 72, 96, 120, 144 and 168 h after "
                              "the start of dosing (the start of the infusion for Treatment A).")),
          ("Urine collection", "0-24, 24-48, 48-72, 72-96, 96-120 and 120-168 h; volume recorded, an aliquot assayed."),
          ("Analyte and matrix", "Digoxin in serum and urine (LC-MS/MS; serum LLOQ 0.050 ng/mL)."),
          ("Endpoints", "AUC0-inf, AUC0-t, Cmax, tmax, t1/2, CL, Vz, F; Ae0-168, fe and renal clearance.")])
    return d.pdf()


def _protocol_102_pdf() -> bytes:
    d = w.Doc(f"Protocol synopsis {STUDY_RI} (version 2.0, 04 May 2026)", header=SPONSOR)
    d.kv([("Objective", ("To compare the pharmacokinetics of digoxin after a single oral 0.25 mg dose in subjects with mild, "
                        "moderate or severe renal impairment with those in matched subjects with normal renal function.")),
          ("Design", "Open-label, parallel-group, single-dose study in four renal function groups."),
          ("Treatment", f"One 0.25 mg digoxin tablet ({PRODUCT}) orally with 240 mL of water after a 10-hour fast."),
          ("Renal function groups", ("By eGFR (CKD-EPI 2021, mL/min/1.73 m2) at screening: normal >= 90, mild 60-89, "
                                     "moderate 30-59, severe 15-29 and not on dialysis; 6 subjects per group. Serum "
                                     "creatinine (µmol/L) and Cockcroft-Gault creatinine clearance are recorded.")),
          ("Population", ("Adults 45-80 years with stable renal function; normal-function subjects matched to the "
                          "impaired groups for age (+/- 10 years), sex and weight (+/- 15 %).")),
          ("Serum sampling", ("Pre-dose and 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 24, 48, 72, 96, 120, 144, 168, 192, 216 and "
                              "240 h after dosing (outpatient visits from 48 h).")),
          ("Analyte and matrix", "Digoxin in serum (LC-MS/MS; LLOQ 0.050 ng/mL)."),
          ("Endpoints", ("AUC0-inf, AUC0-t, Cmax, tmax, t1/2, CL/F, Vz/F by group; ratios to the normal group; CL/F "
                         "against creatinine clearance."))])
    return d.pdf()


def _substance_pdf() -> bytes:
    d = w.Doc("Drug substance summary: digoxin", header=f"{SPONSOR}  |  Module 3.2.S summary")
    d.kv([("INN", "Digoxin (a cardiac glycoside, cardenolide)"),
          ("Molecular formula and weight", f"C41H64O14; {MW} g/mol"),
          ("Ionisation", "Neutral: no ionisable group in the physiological pH range (no pKa)"),
          ("log P (octanol/water)", "1.26 (measured, shake-flask, 25 °C)"),
          ("Aqueous solubility", "0.0648 mg/mL in water at 25 °C"),
          ("Plasma protein binding", "29 % bound, mainly to albumin (fraction unbound 0.71)"),
          ("Blood-to-plasma ratio", "About 1.0 (literature value; not measured by Northriver)"),
          ("Transporters", "Substrate of P-glycoprotein (ABCB1) in the intestine, liver and kidney"),
          ("Metabolism", "Minor: stepwise loss of the digitoxose sugars and reduction to dihydrodigoxin; not by CYP enzymes"),
          ("Excretion", ("About 60-70 % of an intravenous dose is excreted unchanged in urine, by glomerular filtration and "
                        "tubular secretion; the rest by nonrenal routes (biliary and intestinal secretion, minor hepatic "
                        "metabolism)")),
          ("Absolute bioavailability (tablets)", "About 70 % (60-80 %)"),
          ("Elimination half-life", "About 36-40 h with normal renal function; longer in renal impairment"),
          ("Therapeutic range", "Serum 0.5-0.9 ng/mL (heart failure); narrow therapeutic index")])
    d.table(["Compound", "Papp A to B (10^-6 cm/s)", "Papp B to A (10^-6 cm/s)", "Efflux ratio"],
            [["Digoxin (10 uM)", "1.8", "25.2", "14"], ["Metoprolol (high-permeability reference)", "21.5", "19.8", "0.9"],
             ["Atenolol (low-permeability reference)", "0.35", "0.41", "1.2"]],
            caption="Table 1. Caco-2 permeability (21-day monolayers, pH 7.4, 37 °C)")
    return d.pdf()


def _dissolution_xlsx(data) -> bytes:
    rows = [[f"Dissolution of {PRODUCT}, lot {LOT} (clinical batch of {STUDY_IV} and {STUDY_RI})"],
            ["USP <711> Apparatus 1 (basket), 120 rpm, 500 mL 0.1 N HCl, 37.0 +/- 0.5 °C; HPLC; % of label claim dissolved"],
            [], ["Vessel", *[f"{t} min" for t in DISS_TIMES]]]
    for i, v in enumerate(data, start=1):
        rows.append([i, *v])
    rows += [["Mean", *diss.mean(data)], ["SD", *diss.sd(data)],
             ["Min", *[min(v[i] for v in data) for i in range(len(DISS_TIMES))]],
             ["Max", *[max(v[i] for v in data) for i in range(len(DISS_TIMES))]], [],
             ["Acceptance (USP Digoxin Tablets): Q = 65 % at 60 min. Result: complies at S1 (each unit >= Q + 5 %)."]]
    return w.Book().sheet(f"Lot {LOT}", rows, merge=["A1:E1", "A2:E2"], bold_rows=[1, 4]).xlsx()


def _proposal_docx() -> bytes:
    d = w.Doc("Technical proposal: a digoxin PBPK model and its predictions in renal impairment", header=SPONSOR)
    d.h("1. Background", 1)
    d.p(f"{SPONSOR} markets digoxin 0.25 mg tablets in Canada. Digoxin is a narrow-therapeutic-index drug: the therapeutic "
        "serum range is 0.5-0.9 ng/mL, and toxicity becomes likely above about 2 ng/mL. Its elimination is mainly renal, "
        "so exposure rises as renal function falls.")
    d.p(f"Two studies were run with our tablets: {STUDY_IV}, an absolute bioavailability crossover (0.5 mg IV over 5 "
        f"minutes and 0.5 mg orally) in 12 healthy adults, and {STUDY_RI}, a single 0.25 mg oral dose in 24 subjects with "
        "normal renal function or mild, moderate or severe renal impairment.")
    d.h("2. Question", 1)
    d.p(f"Can a PBPK model of digoxin, built and verified on the IV and oral data of {STUDY_IV} in healthy adults, predict "
        f"the exposure measured in moderate and severe renal impairment in {STUDY_RI}, and so support the dosing "
        "recommendations of our product monograph?")
    d.h("3. Context of use", 1)
    d.p("The model predicts digoxin serum exposure in adults with moderate and severe renal impairment, to support the "
        "dosing recommendations of the product monograph submitted to Health Canada.")
    d.h("4. What we ask for", 1)
    d.bullets(["A whole-body PBPK model of digoxin in PK-Sim, built on the IV and oral data in healthy adults",
               f"Its verification against the normal renal function group of {STUDY_RI}",
               "Predictions in moderate and severe renal impairment, compared with the observed data",
               "A model analysis plan and a report suitable for Health Canada"])
    d.h("5. Data provided", 1)
    d.p("The protocol synopses and CSR synopses of both studies, the serum concentrations, the urine excretion, the "
        "demographics with renal function, the CRO's NCA, the drug substance summary, the dissolution of the clinical "
        "batch and a summary figure.")
    d.h("6. Regulator", 1)
    d.p("Health Canada (product monograph update).")
    return d.docx()


# --- the figure (a chart pasted as an image) -----------------------------------------------------------------------------


def _font(size: int):
    from PIL import ImageFont

    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def _group_means(ids: list[str], prof: dict) -> list[tuple[float, float]]:
    """The mean of the quantifiable values at each nominal time after the dose (BQL, NS and NR left out)."""
    out = []
    for i, t in enumerate(TIMES_102):
        vals = [prof[s]["conc"][i] for s in ids if prof[s]["conc"][i] is not None]
        if t > 0 and vals:
            out.append((t, float(np.mean(vals))))
    return out


def _figure_png(by_group: dict, prof: dict) -> bytes:
    """Mean serum profiles, normal vs severe renal impairment, semi-log, as a sponsor pastes a chart: the two series in
    the first two categorical hues (validated pair), with different markers, a legend and direct labels."""
    from PIL import Image, ImageDraw

    width, height = 1400, 900
    left, right, top, bottom = 150, 1210, 150, 760
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    ink, muted, grid = (40, 40, 40), (110, 110, 110), (228, 228, 228)
    y_lo, y_hi = -2.0, 1.0                                      # log10 ng/mL: 0.01 to 10

    def xy(t: float, c: float) -> tuple[float, float]:
        x = left + (right - left) * t / 240
        y = bottom - (bottom - top) * (math.log10(c) - y_lo) / (y_hi - y_lo)
        return x, y

    for k in range(-2, 2):
        for m in (1, 2, 5):
            c = m * 10 ** k
            if c > 10:
                continue
            y = xy(0, c)[1]
            draw.line([(left, y), (right, y)], fill=grid if m != 1 else (205, 205, 205), width=1)
            if m == 1 or c in (0.05, 0.5, 5):
                draw.text((left - 12, y), f"{c:g}", fill=muted, font=_font(20), anchor="rm")
    for t in range(0, 241, 24):
        x = xy(t, 1)[0]
        draw.line([(x, top), (x, bottom)], fill=grid, width=1)
        draw.text((x, bottom + 14), f"{t}", fill=muted, font=_font(20), anchor="mt")
    draw.line([(left, bottom), (right, bottom)], fill=ink, width=2)
    draw.line([(left, top), (left, bottom)], fill=ink, width=2)
    lloq_y = xy(0, LLOQ)[1]
    for x0 in range(left, right, 24):
        draw.line([(x0, lloq_y), (min(x0 + 12, right), lloq_y)], fill=muted, width=2)
    draw.text((right - 4, lloq_y - 6), "LLOQ 0.050 ng/mL", fill=muted, font=_font(18), anchor="rb")
    series = (("Normal", "Normal renal function", (0x25, 0x7D, 0xE0), "circle"),
              ("Severe", "Severe renal impairment", (0xF4, 0x72, 0x30), "triangle"))
    for group, label, color, marker in series:
        pts = [xy(t, c) for t, c in _group_means(by_group[group], prof)]
        draw.line(pts, fill=color, width=3)
        for x, y in pts:
            if marker == "circle":
                draw.ellipse([x - 7, y - 7, x + 7, y + 7], fill=color, outline="white", width=2)
            else:
                draw.polygon([(x, y - 9), (x - 8, y + 6), (x + 8, y + 6)], fill=color, outline="white")
        x, y = pts[-1]
        draw.text((x + 10, y - 10), group, fill=ink, font=_font(20), anchor="lb")
    lx, ly = right - 434, top + 20
    draw.rectangle([lx - 14, ly - 14, lx + 420, ly + 74], fill="white", outline=(205, 205, 205))
    for i, (_g, label, color, marker) in enumerate(series):
        yy = ly + 10 + 40 * i
        draw.line([(lx, yy), (lx + 40, yy)], fill=color, width=3)
        if marker == "circle":
            draw.ellipse([lx + 13, yy - 7, lx + 27, yy + 7], fill=color, outline="white", width=2)
        else:
            draw.polygon([(lx + 20, yy - 9), (lx + 12, yy + 6), (lx + 28, yy + 6)], fill=color, outline="white")
        draw.text((lx + 54, yy), f"{label} (n = 6)", fill=ink, font=_font(20), anchor="lm")
    draw.text((left, 36), "Figure 1. Mean serum digoxin concentration after a single oral 0.25 mg dose", fill=ink,
              font=_font(28))
    draw.text((left, 82), f"{STUDY_RI}: arithmetic mean of the quantifiable values (BQL excluded), nominal times; "
              "semi-logarithmic scale", fill=muted, font=_font(20))
    draw.text(((left + right) / 2, bottom + 52), "Time after dose (h)", fill=ink, font=_font(22), anchor="mt")
    label_img = Image.new("RGB", (420, 34), "white")
    ImageDraw.Draw(label_img).text((210, 17), "Serum digoxin (ng/mL)", fill=ink, font=_font(22), anchor="mm")
    img.paste(label_img.rotate(90, expand=True), (40, (top + bottom) // 2 - 210))
    draw.text((left, height - 56), f"{SPONSOR}  |  Confidential", fill=muted, font=_font(18))
    draw.text((left, height - 30), w.MARK, fill=muted, font=_font(18))
    buffer = io.BytesIO()
    img.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


# --- expected results ------------------------------------------------------------------------------------------------------


def _weibull_fit(means: list[float]) -> tuple[float, float]:
    """t50 (min) and shape of a Weibull curve least-squares fitted to the mean profile (100 % plateau, no lag)."""
    def curve(t, td, beta):
        return 100 * (1 - np.exp(-((np.asarray(t) / td) ** beta)))

    (td, beta), _cov = optimize.curve_fit(curve, DISS_TIMES, means, p0=(20.0, 1.0))
    return td * math.log(2) ** (1 / beta), beta


def _expected(s101, demo101, truth101, nca101, urine101, f_by_code, numbers, demo102, truth102, group, by_group, prof102,
              nca102, ratios, regression, marked, diss_data) -> dict:
    manual_subject, ns_subject, nr_subject = marked
    def gm101(trt, key):
        return _gm(_written(nca101[(s, trt)])[key] for s in s101)

    def gm102(g, key):
        return _gm(_written(nca102[s])[key] for s in by_group[g])

    fe_obs = {trt: float(np.mean([sum(r["amount_value"] for r in urine101[(s, trt)]) / (DOSE_101 * 1000) for s in s101]))
              for trt in ("A", "B")}
    clr_obs = [sum(r["amount_value"] for r in urine101[(s, "A")]) / float(_written(nca101[(s, "A")])["auc_t"]) * 1000 / 60
               for s in s101]                                   # mL/min: µg / (h*ng/mL) = L/h
    clr_gm = _gm(clr_obs)
    cl_iv_ml_min = gm101("A", "cl") * 1000 / 60
    weight101 = float(np.mean([demo101[s]["weight"] for s in s101]))
    gfr_fraction = clr_gm / (FU * GFR_INDIVIDUAL)
    hepatic = (cl_iv_ml_min - clr_gm) / weight101
    true_fe = float(np.mean([t["clr"] / (t["clr"] + t["clnr"]) for t in truth101.values()]))
    typical = {"cl_l_h": CLR_REF + CLNR_REF, "clr_l_h": CLR_REF, "clnr_l_h": CLNR_REF, "vss_l_70kg_ibw": VSS_70, "f": F_ORAL,
               "fe_iv": round(CLR_REF / (CLR_REF + CLNR_REF), 3)}
    achieved = {
        "iv_cl_l_h": round(gm101("A", "cl"), 2), "iv_vz_l": round(gm101("A", "vz")), "iv_t_half_h": round(gm101("A", "t_half"), 1),
        "iv_cmax_0_25h_ng_ml": round(gm101("A", "cmax"), 2), "oral_cmax_ng_ml": round(gm101("B", "cmax"), 2),
        "oral_tmax_h_median": float(np.median([nca101[(s, "B")]["tmax"] for s in s101])),
        "oral_t_half_h": round(gm101("B", "t_half"), 1),
        "f_by_code_pct": round(f_by_code.gmr, 1), "f_ci_pct": [round(f_by_code.ci_low, 1), round(f_by_code.ci_high, 1)],
        "fe_0_168_iv": round(fe_obs["A"], 3), "fe_0_168_oral": round(fe_obs["B"], 3), "clr_ml_min_gm": round(clr_gm, 1),
        "true_vss_l_mean_101": round(float(np.mean([t["vss"] for t in truth101.values()]))),
        "true_fe_iv_mean_101": round(true_fe, 3)}
    groups = {}
    for g, written, _e, _a in GROUPS:
        ids = by_group[g]
        cl_f = gm102(g, "cl")
        # maintenance dose for an average steady state of TARGET_CSS: Css = F dose / (CL tau), so dose = Css CL/F tau
        groups[g] = {"egfr_range": written, "subjects": ids,
                     "egfr_mean": round(float(np.mean([demo102[s]["egfr"] for s in ids]))),
                     "crcl_mean": round(float(np.mean([demo102[s]["crcl"] for s in ids]))),
                     "cmax_gm": round(gm102(g, "cmax"), 2), "auc_inf_gm": round(gm102(g, "auc_inf"), 1),
                     "t_half_gm": round(gm102(g, "t_half"), 1), "cl_f_gm": round(cl_f, 2),
                     "true_vss_l_mean": round(float(np.mean([truth102[s]["vss"] for s in ids]))),
                     "daily_dose_for_css_0_7_mg": round(TARGET_CSS * cl_f * 24 / 1000, 3)}
    discordant = [{"subject": s, "egfr": demo102[s]["egfr"], "group": group[s], "crcl": demo102[s]["crcl"],
                   "crcl_class": _category(demo102[s]["crcl"])}
                  for s in sorted(numbers) if _category(demo102[s]["crcl"]) != group[s]]
    over20 = [s for s in sorted(numbers) if nca102[s]["extrap"] > 20]
    short = [s for s in sorted(numbers) if nca102[s]["short_span"]]
    lasts = [max(t for t, c in zip(TIMES_102, prof102[s]["conc"], strict=True) if c is not None) for s in by_group["Normal"]]
    tail_normal = f"{min(lasts):g}-{max(lasts):g}"
    severe_240 = float(np.mean([prof102[s]["conc"][-1] for s in by_group["Severe"] if prof102[s]["conc"][-1] is not None]))
    flags101 = {"auc_extrapolated_over_20_pct": [f"{s} {trt}" for s in s101 for trt in "AB" if nca101[(s, trt)]["extrap"] > 20],
                "terminal_span_under_1_5_t_half": [f"{s} {trt}" for s in s101 for trt in "AB" if nca101[(s, trt)]["short_span"]],
                "note": "by the CRO's lambda_z; the room computes its own, so a borderline subject may differ"}
    m = nca102[manual_subject]
    t50, shape = _weibull_fit(diss.mean(diss_data))
    files_total = 13
    return {
        "schema": "validation-expected/1",
        "project": SLUG,
        "drug": "digoxin",
        "applications": ["APP-01 model build and verification", "APP-08 renal impairment"],
        "support_today": {"APP-01": "campaign", "APP-08": "not_supported"},
        "dataroom": {
            "files": {"count": files_total, "read": files_total, "unsupported": [], "needs_ocr": [FIGURE],
                      "note": ("the PNG is read as a one-page scan (modeler_intake.room: images go through image_to_pdf and "
                               "OCR); its text is the chart's title, axes and legend, never a table")},
            "question": {"products": [[PRODUCT, "other"]], "regulator": "Health Canada", "approach": "PBPK (PK-Sim)",
                         "application_choice": "organ_impairment.renal_impairment",
                         "note": ("one product, no comparison; the IV injection is the bioavailability comparator, not a product "
                                  "of the question. The card's words must read 'renal impairment' only: no 'interaction', "
                                  "'P-gp', 'fed' or 'formulation' (checklist.PHRASES would add DDI, transporter DDI, food "
                                  "effect or PBBM)")},
            "studies": [{
                "id": STUDY_IV, "design": "two-period crossover", "route": "iv_infusion (A) and oral (B)", "food": "fasted",
                "arms": [["A", f"digoxin 0.5 mg IV infusion over {INFUSION_MIN:g} min ({INJECTION})"],
                         ["B", f"digoxin 0.5 mg oral, 2 x 0.25 mg tablets ({PRODUCT})"]],
                "arm_spellings": {"A": ["A", "IV"], "B": ["B", "PO"]},
                "sets": {"dosed": 12, "completed": 12, "client_statistical": 12},
                "excluded": {},
                "deviations": {LONG_INFUSION_SUBJECT: f"Treatment A infused over {LONG_INFUSION_MIN:g} min, not "
                                                      f"{INFUSION_MIN:g}; kept in the analysis"},
                "lloq_ng_ml": LLOQ, "blq_token": "BQL", "analyte": "digoxin", "matrix": "serum",
                "nca_reproduction": {"settings": {"integration": "linear-up/log-down", "time_basis": "nominal"},
                                     "not_reproduced": []},
                "exclusion_flags": flags101,
                "be_by_code": None, "be_csr": None, "be_csr_reproduced_within_pp": None,
                "bioavailability_by_code": {"metric": "AUC0-inf B/A", "gmr": round(f_by_code.gmr, 2),
                                            "ci": [round(f_by_code.ci_low, 2), round(f_by_code.ci_high, 2)], "n": 12},
                "dose_card": {"as_written": "A: 0.5 mg IV over 5 min; B: 2 x 0.25 mg tablets", "basis": "digoxin (neutral)",
                              "pksim_input_dose_mg": {"A": DOSE_101, "B": DOSE_101}, "infusion_time_min": INFUSION_MIN},
            }, {
                "id": STUDY_RI, "design": "parallel, four renal function groups", "route": "oral", "food": "fasted",
                "arms": [[g, f"{g} renal function (eGFR {written})"] for g, written, _e, _a in GROUPS],
                "sets": {"dosed": 24, "completed": 24, "client_statistical": 24},
                "excluded": {},
                "missing_samples": {ns_subject: "192 h not collected (NS)", nr_subject: "72 h haemolysed (NR)"},
                "lloq_ng_ml": LLOQ, "blq_token": "BQL", "analyte": "digoxin", "matrix": "serum",
                "nca_reproduction": {
                    "settings": {"integration": "linear", "time_basis": "actual"},
                    "not_reproduced": [{"subject": manual_subject, "metric": "t1/2 and AUC0-inf",
                                        "client": {"t_half": round(m["t_half"], 1), "auc_inf": round(m["auc_inf"], 2)},
                                        "best_fit": {"t_half": round(m["best"]["t_half"], 1),
                                                     "auc_inf": round(m["best"]["auc_inf"], 2)},
                                        "why": "the CRO set lambda_z by hand on the last four points (its flag says so)"}]},
                "exclusion_flags": {"auc_extrapolated_over_20_pct": over20, "terminal_span_under_1_5_t_half": short,
                                    "note": ("by the CRO's lambda_z; the room computes its own, so a borderline subject "
                                             "may differ. A 0.25 mg dose with a 0.050 ng/mL LLOQ leaves a short terminal "
                                             f"phase: the normal subjects' last quantifiable sample is at {tail_normal} h; "
                                             f"the severe group's mean at 240 h is still {severe_240:.3f} ng/mL")},
                "be_by_code": None, "be_csr": None, "be_csr_reproduced_within_pp": None,
                "ratios_by_code": {mt: {g: {"gmr": round(v["gmr"], 1), "ci": [round(v["ci"][0], 1), round(v["ci"][1], 1)]}
                                        for g, v in ratios[mt].items()} for mt in ratios},
                "cl_f_vs_crcl": {"intercept_l_h": round(regression.intercept, 2), "slope_l_h_per_ml_min": round(regression.slope, 4),
                                 "r2": round(regression.rvalue ** 2, 2)},
                "dose_card": {"as_written": "one 0.25 mg tablet", "basis": "digoxin (neutral)", "pksim_input_dose_mg": DOSE_102},
                "visit_column": ("'Visit' (Day 1 ... Day 11) is a study day, not a period: read as one it would split each "
                                 "subject's single profile into days (the room's multiple-dose rule)"),
            }],
            "matrix": "serum",
            "special_population": {
                "groups": groups, "classified_by": "eGFR, CKD-EPI 2021 (mL/min/1.73 m2)",
                "crcl_class_differs": discordant,
                "room_today": ("the Data room has no special-population dimension. Its demographics roles are subject, sex, age, weight, height, bmi, race, smoking and group "
                               "(room_specs.ROLES): serum creatinine, CrCl and eGFR have no role and are not read; "
                               "`egfr` and `special_population` exist in the intake vocabulary (modeler_intake.fields) but "
                               "no Data room code uses them; the concentration samples keep no group (clinical.samples_from), "
                               "so the four groups are one arm unless the group column is read as the treatment; the "
                               "published study record carries no population_type or special_population (publish._dataset), "
                               "so MS-01's split would class NRV-DGX-102 PO-IR-FASTED, a healthy study, unless a person marks "
                               "it renal_impairment on Inputs")},
            "urine": {"study": STUDY_IV, "intervals_h": [list(i) for i in URINE_INTERVALS], "unit": "µg",
                      "fe_0_168_by_data": {"IV": round(fe_obs["A"], 3), "PO": round(fe_obs["B"], 3)},
                      "fe_iv_truth_typical": typical["fe_iv"], "fe_iv_truth_mean": round(true_fe, 3),
                      "clr_ml_min_by_data": round(clr_gm, 1),
                      "room_today": ("no Data room table kind for excretion (room_specs.TableKind) and the scorer emits none "
                                     "(dataroom/scoring.py): the urine key rows score 'missing' for now; the file is read "
                                     "(state read) and kept as context")},
            "figure": {"file": FIGURE, "is_data": False,
                       "expect": "read by OCR as a one-page image; described as a figure, no table; listed under Not data"},
            "dissolution": {"profiles": 1, "f2": {"0.1 N HCl": {"f2": None, "note": "one product: f2 does not apply"}},
                            "medium_by_convention": {"0.1 N HCl": 1.2}, "apparatus": "USP 1 basket, 120 rpm, 500 mL",
                            "weibull_fit_of_means": {"t50_min": round(t50, 1), "shape": round(shape, 2)},
                            "usp_q65_at_60_min": "complies"},
            "solubility": [{"medium": "water", "mg_ml": 0.0648, "ph": None,
                            "note": "no pH stated: Inputs and the send wait for the reference pH"}],
            "substance": {"mw": MW, "pka": "neutral (no pKa)", "logp": 1.26, "fu": FU, "bp_ratio": "about 1.0, literature, not measured",
                          "fe_stated": "60-70 % of an IV dose unchanged in urine"},
            "permeability": {"drug": "Caco-2 1.8e-6 cm/s A to B, efflux ratio 14: the drug's own (digoxin is on the lab's "
                                     "reference-compound list, but the product names digoxin, so it stays the drug's); a raw "
                                     "cell-assay value, never PK-Sim's specific intestinal permeability",
                             "reference_compounds": ["metoprolol", "atenolol"]},
            "problems_expected": ["PERSONAL_DATA (dates of birth in the NRV-DGX-102 demographics)",
                                  f"NCA value not reproduced (subject {manual_subject} t1/2 and AUC0-inf: manual lambda_z)",
                                  "permeability: raw Caco-2 value (cell assay), not PK-Sim's permeability",
                                  "the reference solubility states no pH"],
            "requests_expected": ["the reference pH of the solubility (or the statement that it does not depend on pH)",
                                  "the blood-to-plasma ratio measured (only a literature value is given)",
                                  ("renal impairment drafts: mass balance and metabolite profile; filtration versus "
                                   "secretion and the renal transporters; uraemic effects on nonrenal clearance (draft "
                                   "items, UNVERIFIED: check their coverage, not a pass/fail)")],
            "send_blocked_before_decisions": True, "send_blocked_after_decisions": True,
            "send_blocked_why": [
                (f"{STUDY_RI}: the files describe a special population (…): the room does not keep such groups, and one "
                 "mean over them would be sent as a healthy study and fitted. Not sent from here yet: enter each "
                 "group's data on Inputs (it is classed apart there, never fitted) (SPECIAL_POPULATION, since "
                 "2026-11-29; FINDINGS R8)"),
                "the reference solubility has no pH, until a person enters it"],
            "send_would_go": {
                f"{STUDY_IV} · A": "an IV infusion of 5 min ('0.5 mg digoxin IV over 5 min'), 0.5 mg (FINDINGS G1, fixed)",
                f"{STUDY_IV} · B": "oral tablet with its Weibull release, 0.5 mg (two 0.25 mg tablets)",
                "note": (f"{STUDY_IV} is ready to go, but any held study stops the whole send (FINDINGS G3): until the "
                         f"room sends what it can and holds the rest, {STUDY_IV}'s arms are entered on Inputs too")},
            "population_decision": {STUDY_IV: "European_ICRP_2002 (the CSR's ethnicity names Caucasian first)",
                                    STUDY_RI: "European_ICRP_2002 (the same); no renal impairment database exists in "
                                              "PK-Sim's list (catalog populations: Human only)",
                                    "sex": "both studies have men and women: a sex decision each, the majority suggested"},
        },
        "start": {"qoi.applications": ["APP-01 model build and verification", "APP-08 renal impairment"],
                  "note": ("the room drafts APP-08 only (room_basis.ROOM_TO_BRIEF maps renal impairment to APP-08); the "
                           "person adds APP-01 on Start. Start's own reading of the proposal may draft APP-11 first (it "
                           "names the dissolution data); the room's draft replaces it"),
                  "proj.agencies": ["Health Canada"], "scope.formulation_types": ["ir_tablet"],
                  "scenarios": [{"route": "iv_infusion", "dose": "0.5 mg", "infusion_time_min": INFUSION_MIN},
                                {"route": "oral", "food_state": "fasted", "dose": "0.5 mg"},
                                {"route": "oral", "food_state": "fasted", "dose": "0.25 mg"}]},
        "inputs": {
            "missing_after_send": ["the pKa statement (neutral)", "the reference solubility's pH", "the elimination pathways",
                                   "NRV-DGX-102's special population (renal_impairment) on its study card"],
            "enter": [
                {"target": "phys.pka", "value": "neutral", "unit": "",
                 "why": "the summary states no ionisable group: filed as phys.pka.neutral (inputs._pka_kind)"},
                {"target": "phys.solubility.ref_ph", "value": 7.0, "unit": "",
                 "why": ("neutral, so solubility does not change with pH; 7.0 as the OSP Digoxin model's Reference pH "
                         "(golden/fixtures/Digoxin-Model.json)")},
                {"target": "elim.renal.gfr_fraction", "value": round(gfr_fraction, 2), "unit": "",
                 "why": (f"renal clearance {clr_gm:.1f} mL/min (Ae0-168 / AUC0-t, IV arm, geometric mean) / (fu {FU} x GFR "
                         f"{GFR_INDIVIDUAL:g} mL/min) = {gfr_fraction:.2f}: filtration plus net tubular secretion. The OSP "
                         "model instead keeps GFR fraction 1.0 and adds P-gp in the kidney")},
                {"target": "elim.hepatic.total.plasma_clearance", "value": round(hepatic, 2), "unit": "ml/min/kg",
                 "why": (f"nonrenal clearance = CL(IV) {cl_iv_ml_min:.1f} - CLR {clr_gm:.1f} = {cl_iv_ml_min - clr_gm:.1f} "
                         f"mL/min, / mean weight {weight101:.1f} kg = {hepatic:.2f} mL/min/kg (biliary and intestinal "
                         "secretion included: an approximation filed as total hepatic clearance)")},
                {"target": "elim.fe_urine", "value": round(fe_obs["A"], 2), "unit": "",
                 "why": "Ae0-168 / dose after IV (reference only: a check of the renal pathway, not set in PK-Sim)"}],
        },
        "plan": {"applications_pinned": [], "food_effect_in_question": False,
                 "roles_note": (f"{STUDY_IV} A (IV) trains S1 (distribution and clearance), {STUDY_IV} B (oral) trains S2 "
                                f"(absorption); {STUDY_RI} cannot train the healthy model: a special population, EXTERNAL "
                                "for the planned SPECIAL application (S6) or SUPPORTIVE, never INTERNAL"),
                 "limitations_contain": ["APP-08 renal impairment: S6 simulates no population other than the studies' own",
                                         "a single dose level per route", "Data room decision"],
                 "vbe_suggested": None},
        "campaign": {
            "engine": "PK-Sim on the server; expectations, to be confirmed by the first run",
            "stages": {"S0": "PASS once the pKa statement, the solubility pH and the elimination pathways are entered",
                       "S1": ("IV arm A: AUC and t1/2 within band after fitting distribution and clearance; the IV Cmax "
                              "(the 0.25 h sample, 10 min after a 5-min infusion) may escalate alone: the open question "
                              "of docs/SME_SIGNOFF.md §1 (short IV infusion Cmax), not a model failure. PK-Sim's "
                              "partition coefficients from log P 1.26 and fu 0.71 are unlikely to reach a Vss of about "
                              f"{VSS_70:.0f} L: the OSP Digoxin model gets it with specific binding to ATP1A2 (SpecificBinding, Kd "
                              "and koff) and a fitted lipophilicity (1.40), so expect S1 to fit or escalate on volume"),
                       "S2": "oral arm B: F about 0.7 and tmax about 1 h after fitting the intestinal permeability",
                       "S3": f"Weibull release from the dissolution (t50 about {t50:.0f} min): release is not rate-limiting",
                       "S4": "not achievable: both arms of the only healthy study train S1 and S2",
                       "S5": f"not achievable: no external healthy study ({STUDY_RI} is a special population)",
                       "S6": "APP-08 not run: an acknowledged limitation in the MAP",
                       "S7": "package with reproduction passed; the limitations list APP-08"},
            "sampling": (f"168 h covers about {168 / achieved['iv_t_half_h']:.1f} half-lives in healthy adults (0.5 mg: "
                         f"AUC0-inf extrapolated over 20 % in {len(flags101['auc_extrapolated_over_20_pct'])} of 24 "
                         f"profiles); 240 h is about {240 / groups['Severe']['t_half_gm']:.1f} half-lives in severe "
                         "impairment, and 0.25 mg with a 0.050 ng/mL LLOQ leaves a short terminal phase: AUC0-inf "
                         f"extrapolated over 20 % in {len(over20)} of 24 NRV-DGX-102 subjects. A model is compared on the "
                         "observed points (AUC0-t), not on extrapolated AUCs"),
            "vbe": None,
            "renal": {"auc_ratio_by_code": {g: round(ratios["auc_inf"][g]["gmr"], 1) for g in ("Mild", "Moderate", "Severe")},
                      "t_half_gm_h": {g: groups[g]["t_half_gm"] for g in groups},
                      "daily_dose_for_css_0_7_mg": {g: groups[g]["daily_dose_for_css_0_7_mg"] for g in groups},
                      "today": "not run: APP-08 is not supported; these are the observed values a renal model must match"},
            "pk_truth": {"typical": typical, "achieved": achieved,
                         "vss_severe_vs_normal": round(groups["Severe"]["true_vss_l_mean"] / groups["Normal"]["true_vss_l_mean"], 2)},
        },
    }


def _expected_md(e: dict) -> str:
    s1, s2 = e["dataroom"]["studies"]
    sp = e["dataroom"]["special_population"]
    a = e["campaign"]["pk_truth"]["achieved"]
    groups = "\n".join(f"| {g} | {v['egfr_range']} | {v['egfr_mean']} | {v['crcl_mean']} | {v['cmax_gm']} | {v['auc_inf_gm']} | "
                       f"{v['t_half_gm']} | {v['cl_f_gm']} | {v['daily_dose_for_css_0_7_mg']:.3f} |" for g, v in sp["groups"].items())
    ratio_lines = "\n".join(f"| {g} | {v['gmr']} | {v['ci'][0]} – {v['ci'][1]} | {s2['ratios_by_code']['cmax'][g]['gmr']} |"
                            for g, v in s2["ratios_by_code"]["auc_inf"].items())
    disc = "; ".join(f"{d['subject']} (eGFR {d['egfr']}: {d['group']}; CrCl {d['crcl']}: {d['crcl_class']})"
                     for d in sp["crcl_class_differs"]) or "none"
    nr = s2["nca_reproduction"]["not_reproduced"][0]
    enter = "\n".join(f"- `{x['target']} = {x['value']}`{' ' + x['unit'] if x['unit'] else ''}: {x['why']}." for x in e["inputs"]["enter"])
    stages = "\n".join(f"| {k} | {v} |" for k, v in e["campaign"]["stages"].items())
    blocked = "\n".join(f"- {x}" for x in e["dataroom"]["send_blocked_why"])
    over20 = ", ".join(s2["exclusion_flags"]["auc_extrapolated_over_20_pct"]) or "none"
    t = e["campaign"]["pk_truth"]["typical"]
    return f"""# Project 5 — expected results (digoxin, IV and oral, renal impairment, Health Canada)

Every value below is true **by construction**: the generator wrote the files from it. The campaign section holds
**expectations** to confirm on the first PK-Sim run; after an approved run, its numbers become this project's
regression baseline.

Score the Data room automatically on the server:

```bash
uv run python -m modeler_project.value_score --root ~/modeler-data/read-root --project <project id> --key validation/projects/05-digoxin-renal/expected/value_key.xlsx --source dataroom --tolerance 0.001
```

and every stage with the checker:

```bash
uv run python validation/check_project.py --project <project id> --expected validation/projects/05-digoxin-renal/expected/expected.json
```

The urine rows (`excretion.amount`, `excretion.fraction`) and the `pk.CL/F` rows score **missing** for now: the Data
room has no excretion table kind and its scorer emits neither (`dataroom/scoring.py`).

## 1. Data room

| What | Expected |
|---|---|
| Files | 13 delivered, 13 read; the PNG figure read by OCR as a one-page image, a figure (Not data), never a table |
| Question card | one product, {PRODUCT} (role other: no comparison); regulator **Health Canada**; approach PBPK (PK-Sim) |
| Applications decision | suggested **Renal impairment** (`organ_impairment.renal_impairment`) only |
| Study {s1['id']} | 2x2 crossover; **A** = 0.5 mg IV over 5 min, **B** = 2 x 0.25 mg tablets; the urine file writes them **IV** and **PO** |
| Study {s2['id']} | parallel, four renal function groups of 6 (Normal, Mild, Moderate, Severe), named only by the LIMS's group column; subject numbers interleaved |
| Analysis sets | 101: dosed 12, completed 12; 102: dosed 24, completed 24 (one NS at 192 h, one NR at 72 h: missing, not BLQ) |
| Matrix / BLQ / LLOQ | **serum** (not plasma) / **BQL** / 0.050 ng/mL |
| Deviation | subject {LONG_INFUSION_SUBJECT}'s infusion ran 12 min (kept in the analysis); the room holds no per-subject infusion time |
| Client's NCA, 101 | linear-up/log-down on **nominal** times: reproduced |
| Client's NCA, 102 | linear trapezoidal on **actual** times; **subject {nr['subject']} not reproduced** under the study's settings: t1/2 {nr['client']['t_half']} h and AUC0-inf {nr['client']['auc_inf']} (manual λz, last four points) against {nr['best_fit']['t_half']} h and {nr['best_fit']['auc_inf']} by the best fit |
| Exclusion flags (CRO's λz) | 101: AUC extrapolated > 20 %: {', '.join(s1['exclusion_flags']['auc_extrapolated_over_20_pct']) or 'none'}; span < 1.5 t½: {', '.join(s1['exclusion_flags']['terminal_span_under_1_5_t_half']) or 'none'}. 102: AUC extrapolated > 20 %: {over20}; span < 1.5 t½: {', '.join(s2['exclusion_flags']['terminal_span_under_1_5_t_half']) or 'none'} |
| Visit column | "Day 1 … Day 11" is a study day, **not a period** |
| Dose card | 101 A and B 0.5 mg (B is two tablets), A infused over 5 min; 102 0.25 mg; digoxin is neutral (no salt) |
| Absolute F by code | {s1['bioavailability_by_code']['gmr']} % (90 % CI {s1['bioavailability_by_code']['ci'][0]} – {s1['bioavailability_by_code']['ci'][1]}) |

Renal function groups (by CKD-EPI eGFR), geometric means from the CRO's NCA, and the daily dose that gives an average
steady state of 0.7 ng/mL (dose = 0.7 ng/mL x CL/F x 24 h):

| Group | eGFR range | eGFR mean | CrCl mean | Cmax | AUC0-inf | t½ (h) | CL/F (L/h) | Daily dose (mg) |
|---|---|---|---|---|---|---|---|---|
{groups}

Ratios to the normal group by code (ANOVA on logs, pooled MSE, 20 df), as the CSR gives them:

| Group | AUC0-inf GMR (%) | 90 % CI (%) | Cmax GMR (%) |
|---|---|---|---|
{ratio_lines}

CL/F = {s2['cl_f_vs_crcl']['intercept_l_h']} + {s2['cl_f_vs_crcl']['slope_l_h_per_ml_min']} x CrCl (r² {s2['cl_f_vs_crcl']['r2']}).
The Cockcroft-Gault CrCl puts these subjects in another class than their eGFR group: {disc}.

**Special population — an expected gap, not a guess:** {sp['room_today']}.

**Urine (101).** {_urine_words(e['dataroom']['urine'], t['fe_iv'])}

Dissolution: one profile (6 vessels, USP 1 basket 120 rpm, 500 mL **0.1 N HCl** = pH 1.2 **by convention, not
stated**); f2 does not apply (one product); a Weibull fit of the means gives t50 about
{e['dataroom']['dissolution']['weibull_fit_of_means']['t50_min']} min, shape {e['dataroom']['dissolution']['weibull_fit_of_means']['shape']}; Q 65 % at 60 min complies.

Drug substance: MW 780.94; **neutral** (no pKa); log P 1.26 (measured); fu 0.71 (29 % bound); B/P about 1.0
(literature, not measured); solubility 0.0648 mg/mL in water **with no pH**; P-gp substrate; 60–70 % unchanged in urine.
Permeability: the drug's Caco-2 value stays the drug's although digoxin is on the lab's reference-compound list (the
product names digoxin); metoprolol and atenolol are the lab's calibration set; a raw cell-assay value is never
PK-Sim's permeability.

Problems the room must raise: **PERSONAL_DATA** (dates of birth in the 102 demographics), the NCA value above, the
permeability guard, the solubility with no pH.

Population: European_ICRP_2002 suggested for both studies (the CSRs' ethnicity names Caucasian first); a sex decision
per study. PK-Sim's population list has no renal impairment database.

"Send to the model" is blocked before the decisions, and **still blocked after them**:

{blocked}

What would go once nothing holds it (FINDINGS G1, fixed 2026-11-29): {STUDY_IV} arm A as an **IV infusion of 5 min**
(0.5 mg, from "0.5 mg digoxin IV over 5 min"), arm B as an **oral tablet** with its Weibull release (0.5 mg). But
{STUDY_RI} is held (the room keeps no renal-function groups) and one held study stops the whole send (FINDINGS G3), so
both studies are entered on Inputs for now.

## 2. Start

From the room: applications **APP-08** (the person adds **APP-01**: the room maps renal impairment to APP-08 only);
agency **Health Canada**; formulation type IR tablet; scenarios IV infusion 0.5 mg over 5 min, oral fasted 0.5 mg,
oral fasted 0.25 mg.

## 3. Inputs

Missing whichever way the data arrive: {', '.join(e['inputs']['missing_after_send'])}. Enter:

{enter}

## 4. Review & sign

- No analysis template is pinned (APP-08 has none); food effect is **not** in question.
- {e['plan']['roles_note']}.
- Acknowledge at signing: APP-08 is **not supported** (S6 simulates no population other than the studies' own).

## 5. Campaign (expectations, PK-Sim)

| Stage | Expected |
|---|---|
{stages}

Sampling: {e['campaign']['sampling']}.

PK truth (typical): CL {t['cl_l_h']} L/h (renal {t['clr_l_h']}, nonrenal {t['clnr_l_h']}), Vss {t['vss_l_70kg_ibw']:g} L
per 70 kg of ideal body weight, F {t['f']}, fe after IV {t['fe_iv']}; Vss in severe impairment
{e['campaign']['pk_truth']['vss_severe_vs_normal']} x the normal group's (Jusko's relation to CrCl). Achieved in the files (geometric means): IV CL {a['iv_cl_l_h']} L/h,
Vz {a['iv_vz_l']} L, t½ {a['iv_t_half_h']} h, IV Cmax at 0.25 h {a['iv_cmax_0_25h_ng_ml']} ng/mL; oral Cmax
{a['oral_cmax_ng_ml']} ng/mL at a median {a['oral_tmax_h_median']} h; F {a['f_by_code_pct']} %.
"""


def _urine_words(u: dict, typical: float) -> str:
    by = u["fe_0_168_by_data"]
    return (f"fe0–168 by the data: IV {by['IV']}, oral {by['PO']}; renal clearance {u['clr_ml_min_by_data']} mL/min; truth "
            f"fe after IV {u['fe_iv_truth_mean']} (mean of the subjects; typical {typical}). The room reads the file but "
            "has no excretion table kind: kept as context.")


def _readme() -> str:
    return f"""# Project 5 — digoxin IV and oral: renal impairment (Health Canada)

**Applications:** APP-01 model build and verification (the campaign itself) + APP-08 renal impairment (not supported
by S6 yet: an acknowledged MAP limitation).

**The client:** {SPONSOR} (invented) makes digoxin 0.25 mg tablets, a narrow-therapeutic-index drug (serum range
0.5–0.9 ng/mL). It ran an IV/oral absolute bioavailability crossover in healthy adults ({STUDY_IV}, 12 subjects,
serum and urine to 168 h) and a renal impairment study ({STUDY_RI}, 24 subjects in four eGFR groups, serum to 240 h),
and asks for a PBPK model and its predictions in moderate and severe renal impairment for its product monograph.

**Upload:** `upload/NRV-DGX renal programme.zip` (on Start, or in the Data room).

**What it tests:** serum as the matrix, "BQL", a merged two-row header, a sheet per treatment, treatment codes spelt
two ways (A/B and IV/PO), a 5-min infusion and one 12-min deviation, a two-tablet dose, urine excretion by interval (µg
and cumulative %), a LIMS long export with planned and actual times, a group column and a "Visit" column of days, NS and
NR samples, renal function in Canadian units (creatinine µmol/L, CrCl, eGFR) with groups by eGFR, dates of birth
(personal data), two NCA methods and a manual λz, AUC extrapolation over 20 %, a neutral drug, a solubility with no pH,
a drug on the lab's permeability reference list, and a chart pasted as a PNG (a figure, not data). It also shows what
the platform cannot do yet: send an IV study from the Data room, carry a special population, read urine excretion, run
APP-08.

**Expected results:** `expected/EXPECTED_RESULTS.md` (for a person), `expected/expected.json` (for the checker),
`expected/value_key.xlsx` (for the value scorer).

Score: `uv run python -m modeler_project.value_score --root ~/modeler-data/read-root --project <project id> --key
validation/projects/05-digoxin-renal/expected/value_key.xlsx --source dataroom --tolerance 0.001`; check:
`uv run python validation/check_project.py --project <project id> --expected
validation/projects/05-digoxin-renal/expected/expected.json`.

All data are synthetic, generated by `validation/generator/p5_digoxin_renal.py` (seed {SEED}) from digoxin's published
PK. They are software test data, never a real study or a PBPK result.
"""
