"""Project 2: dapagliflozin 10 mg film-coated tablets (as the propanediol monohydrate), a high-fat meal, and a food-effect
question for the EMA (applications APP-12 food effect, which the platform supports in part today, and APP-11 absorption
and formulation).

The client (an invented Italian company) ran an open-label, randomised, two-period, two-sequence crossover in 18 healthy
adults, fasted (treatment A) against a standard high-fat, high-calorie breakfast (treatment B). It asks whether a
PBPK/PBBM model built on the fasted data and the in vitro data predicts the food effect, to support the "with or without
food" statement and a biowaiver of a separate fed study for a new 5 mg strength.

What the delivery holds, as a European sponsor's package does: the technical proposal (Word), the kickoff deck
(PowerPoint), the protocol synopsis twice (Word and its PDF export, the same content), the plasma concentrations (a long
semicolon CSV with decimal commas and a byte-order mark, times in minutes, treatment codes A/B defined only in the
protocol, "<LLOQ" for BLQ), the CRO's NCA (Excel, a line per parameter with CDISC codes, actual times, linear
trapezoidal), the CSR synopsis (PDF) with the fed/fasted ratios, the demographics listing (semicolon CSV, no personal
data), dissolution of the one batch in five media (Excel, times down and vessels across, the lab's Mean, SD and %RSD
columns beside the vessels), the drug substance and CMC summary (PDF), a scanned meal consumption record (image-only
PDF: OCR) and the sponsor's cover e-mail.

Planted on purpose (each is in the expected results): the tablet holds 12.30 mg of a solvate, "equivalent to 10 mg
dapagliflozin" (PK-Sim's dose is the molecule's 10 mg, never 12.30 mg and never 10 mg converted as if it were a salt);
the fed breakfast starts 30 min before dosing and is "eaten within 25 minutes", and each treatment follows "an overnight
fast of at least 10 hours" (neither duration is a meal time); lunch 4 h and dinner 10 h after dosing in both periods
(the pre-dose breakfast goes on the fed arm only); subject 1011 discontinued after period 1 (adverse event); subject 1006
ate about 60 % of the breakfast, a protocol deviation excluded from the fed-vs-fasted statistics by the protocol's 90 %
rule; one sample was not collected ("NS"); pre-dose actual times are negative; the pKa is acidic (12.6, neutral in the
gut); the Caco-2 value comes with its reference compounds; FaSSIF and FeSSIF are named without their pH in the
dissolution workbook; the compendial media are 900 mL and the biorelevant media 500 mL; there is no IV study (the IV
clearance is a literature value); the 5 mg strength the waiver is for has no data in the delivery.

Truth: dapagliflozin's published PK (F 0.78, CL 207 mL/min = 12.4 L/h, Vss 118 L, t1/2 about 13 h); with the meal the
tablet empties and absorbs later and slower (ka x 0.20, lag + 0.4 h) at an unchanged extent (F x 1.00). The
typical values were tuned by simulation before the files were written. Software test data, never a PBPK result.
"""

from __future__ import annotations

import math
import statistics

import numpy as np
from lib import dissolution as diss
from lib import nca as nca_lib
from lib import pk
from lib import writers as w
from lib.project import Project

SEED = 202
SLUG = "02-dapagliflozin-food"
STUDY = "LMR-DAP-104"
CRO_CODE = "CRCA-25-031"                                       # the CRO's own project code beside the sponsor's
SPONSOR = "Lumara Pharma S.p.A."
CRO = "Centro Ricerche Cliniche Adriatico S.r.l."
LAB = "Laboratorio Bioanalitico Euganeo S.r.l."
PRODUCT = "Dapagliflozin 10 mg film-coated tablets"
BATCH, API_BATCH = "D10-0425", "DS-2502-07"
MW_MOLECULE, MW_SOLVATE = 408.87, 502.98                       # dapagliflozin; its (S)-propanediol monohydrate
DOSE_MG = 10.0
SOLVATE_MG = round(DOSE_MG * MW_SOLVATE / MW_MOLECULE, 2)      # 12.30 mg per tablet
LLOQ = 0.20                                                    # ng/mL
TIMES_H = [0, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 36, 48]
TIMES_MIN = [round(t * 60) for t in TIMES_H]
# CL 207 mL/min (IV microdose, literature), Vss = v + v2 = 118 L, F 0.78; v and q tuned: Cmax about 155 ng/mL, t1/2 13 h
TYPICAL = pk.Params(cl=12.42, v=31.0, q=8.0, v2=87.0, ka=2.5, tlag=0.15, f=0.78)
IIV = pk.Variability(cl=0.25, v=0.20, ka=0.40, tlag=0.30, f=0.08)
WITHIN = {"ka": 0.25, "tlag": 0.20, "f": 0.06}                 # a period's own absorption (within-subject CV)
FED_KA, FED_LAG, FED_F = 0.20, 0.40, 1.00                      # the high-fat breakfast: slower, later, extent unchanged
PARTIAL_KA, PARTIAL_LAG = 0.50, 0.20                           # about 60 % of the breakfast eaten: half the effect
DROPOUT, PARTIAL, MISSED = "1011", "1006", ("1014", 1, 960)   # discontinued; 60 % of the meal; a sample not collected
SUBJECTS = [str(1000 + i) for i in range(1, 19)]
MEAL_RULE = 90                                                 # % of the breakfast to eat, or out of the statistics
MEALS = [("high-fat breakfast", -0.5, ("B",)), ("standard lunch", 4.0, ("A", "B")), ("standard dinner", 10.0, ("A", "B"))]
BREAKFAST = [("Two eggs fried in butter", "100 g eggs, 5 g butter", 190, 14, 13, 1),
             ("Two strips of bacon", "20 g", 110, 9, 6, 0),
             ("Two slices of white toast with butter", "60 g bread, 10 g butter", 250, 9, 5, 30),
             ("Hash brown potatoes", "115 g", 250, 15, 3, 32),
             ("Whole milk", "240 mL", 150, 8, 8, 12)]
DISS_TIMES = [5, 10, 15, 20, 30, 45, 60]
# (the medium as the lab writes it, sheet, pH stated, volume mL, Weibull td min, shape)
MEDIA = [("0.1 N HCl (pH 1.2)", "pH 1.2", 1.2, 900, 5.0, 1.10), ("Acetate buffer pH 4.5", "pH 4.5", 4.5, 900, 5.4, 1.10),
         ("Phosphate buffer pH 6.8", "pH 6.8", 6.8, 900, 5.6, 1.10), ("FaSSIF", "FaSSIF", None, 500, 6.0, 1.05),
         ("FeSSIF", "FeSSIF", None, 500, 9.0, 1.00)]
# (medium, start pH, final pH, mg/mL at 37 °C): about 0.22 mg/mL, independent of pH (neutral); bile salts raise it
SOLUBILITY = [("0.1 N HCl", "1.2", "1.2", 0.24), ("Acetate buffer", "4.5", "4.5", 0.23), ("Phosphate buffer", "6.8", "6.8", 0.22),
              ("Purified water", "-", "7.0", 0.22), ("FaSSIF (pH 6.5)", "6.5", "6.5", 0.31), ("FeSSIF (pH 5.0)", "5.0", "5.0", 0.48)]
CACO2 = [("Dapagliflozin", "10", 8.9, "moderate to high"), ("Atenolol (low-permeability reference)", "10", 0.35, "low"),
         ("Propranolol (high-permeability reference)", "10", 26.5, "high")]
PSD = (4.1, 17.8, 46.3)                                        # d10, d50, d90 (µm), drug substance batch DS-2502-07
IV_CL_ML_MIN, IV_VSS_L, FE_URINE = 207.0, 118.0, 0.02          # literature IV microdose; under 2 % excreted unchanged
CSR_PAGE = "2"                                                 # the results start on a page of their own


def _sequences(rng: np.random.Generator) -> dict[str, str]:
    seqs = ["AB"] * 9 + ["BA"] * 9
    rng.shuffle(seqs)
    out = dict(zip(SUBJECTS, seqs, strict=True))
    if out[DROPOUT] == "BA":                                   # 1011 is dosed fasted in period 1, then leaves: still 9/9
        other = next(s for s, q in out.items() if q == "AB" and s != PARTIAL)
        out[DROPOUT], out[other] = "AB", "BA"
    return out


def _actual_minutes(rng: np.random.Generator) -> list[int]:
    """Actual sampling times (min after dosing) as a CRO's clock gives them: the pre-dose sample taken 5 to 35 min before
    the dose (a negative time), each later one a few minutes after its nominal time, whole minutes, never out of order."""
    out = [-int(rng.integers(5, 36))]
    for t in TIMES_MIN[1:]:
        out.append(max(t + round(abs(rng.normal(0.0, 2.5))), out[-1] + 1))
    return out


def build() -> Project:
    rng = np.random.default_rng(SEED)
    p = Project(slug=SLUG, title="Dapagliflozin 10 mg tablet: food effect (EMA)", delivery_name=f"{STUDY} food effect package")
    seqs = _sequences(rng)

    # --- the study: each subject's own parameters, a period's own absorption, the meal, the assay -------------------
    demo = {}
    for s in SUBJECTS:
        sex = "F" if rng.random() < 0.40 else "M"
        height = round(float(rng.normal(164 if sex == "F" else 177, 6)))
        bmi = min(29.6, max(19.0, float(rng.normal(24.0, 2.6))))      # the protocol admits BMI 18.5-30.0 kg/m2
        weight = round(bmi * (height / 100) ** 2, 1)
        demo[s] = {"sex": sex, "age": int(rng.integers(19, 53)), "weight": weight, "height": height,
                   "race": str(rng.choice(["White"] * 8 + ["Black or African American", "Asian"])),
                   "smoker": "Y" if rng.random() < 0.15 else "N"}
    profiles: dict[tuple[str, int], dict] = {}
    for s in SUBJECTS:
        base = pk.draw(TYPICAL, IIV, rng, cl=(demo[s]["weight"] / 75) ** 0.75, v=demo[s]["weight"] / 75,
                       v2=demo[s]["weight"] / 75)
        for period, trt in ((1, seqs[s][0]), (2, seqs[s][1])):
            if s == DROPOUT and period == 2:
                continue
            ka = base.ka * math.exp(rng.normal(0, WITHIN["ka"]))
            tlag = base.tlag * math.exp(rng.normal(0, WITHIN["tlag"]))
            f = base.f * math.exp(rng.normal(0, WITHIN["f"]))
            if trt == "B":
                partial = s == PARTIAL
                ka *= PARTIAL_KA if partial else FED_KA
                tlag += PARTIAL_LAG if partial else FED_LAG
                f *= FED_F
            par = pk.Params(cl=base.cl, v=base.v, q=base.q, v2=base.v2, ka=ka, tlag=tlag, f=min(1.0, f))
            actual = _actual_minutes(rng)
            true = pk.concentrations(par, [pk.Dose(0, DOSE_MG)], [max(t, 0) / 60 for t in actual])
            meas = pk.observe(true, rng, prop_cv=0.07, lloq_ng_ml=LLOQ)
            missed = [(s, period) == MISSED[:2] and t == MISSED[2] for t in TIMES_MIN]
            profiles[(s, period)] = {"trt": trt, "actual": actual, "conc": meas, "missed": missed}

    # --- the CRO's NCA: actual times (the pre-dose sample at 0), linear trapezoidal; a missed sample left out ----------
    nca: dict[tuple[str, int], nca_lib.Nca] = {}
    for key, prof in profiles.items():
        times = [max(t, 0) / 60 for t, gone in zip(prof["actual"], prof["missed"], strict=True) if not gone]
        conc = [c for c, gone in zip(prof["conc"], prof["missed"], strict=True) if not gone]
        nca[key] = nca_lib.nca(times, conc, method="linear")

    stats_set = [s for s in SUBJECTS if s not in (DROPOUT, PARTIAL)]

    def key_of(s: str, trt: str) -> tuple[str, int]:
        return (s, 1) if profiles[(s, 1)]["trt"] == trt else (s, 2)

    metrics = [("Cmax", "cmax"), ("AUC0-t", "auc_t"), ("AUC0-inf", "auc_inf")]
    ratios = {name: nca_lib.crossover_be([(seqs[s], getattr(nca[key_of(s, "B")], attr), getattr(nca[key_of(s, "A")], attr))
                                          for s in stats_set]) for name, attr in metrics}
    # the same with subject 1006 kept: what the comparison would say had the 90 % rule not been applied
    with_partial = {name: nca_lib.crossover_be([(seqs[s], getattr(nca[key_of(s, "B")], attr), getattr(nca[key_of(s, "A")], attr))
                                                for s in [*stats_set, PARTIAL]]) for name, attr in metrics}

    # --- files ------------------------------------------------------------------------------------------------------
    protocol = _protocol()
    f_conc = p.add(f"Clinical/{STUDY}_PK_concentrations.csv", _concentrations_csv(profiles))
    f_nca = p.add(f"Clinical/{STUDY} NCA results ({CRO_CODE}).xlsx", _nca_xlsx(profiles, nca))
    f_csr = p.add(f"Clinical/{STUDY} CSR synopsis.pdf", _csr_pdf(demo, seqs, profiles, nca, stats_set, ratios))
    p.add(f"Clinical/{STUDY}_demographics.csv", _demographics_csv(demo, seqs))
    p.add(f"Clinical/{STUDY} protocol synopsis v3.0.docx", protocol.docx())
    p.add(f"Clinical/{STUDY} protocol synopsis v3.0.pdf", protocol.pdf())
    p.add(f"Clinical/{STUDY} meal consumption record (scan).pdf", _meal_scan(seqs))
    diss_data = _dissolution(rng)
    f_diss = p.add(f"CMC/Dissolution report DR-25-118 batch {BATCH}.xlsx", _dissolution_xlsx(diss_data))
    p.add("CMC/Drug substance and CMC summary dapagliflozin.pdf", _substance_pdf())
    p.add("Technical proposal - PBPK PBBM food effect dapagliflozin.docx", _proposal_docx())
    p.add(f"Kickoff/{STUDY} kickoff deck.pptx", _deck())
    p.add("Cover e-mail.eml", w.email(
        "Giulia Ferrante <regulatory@lumara-pharma.example>", "PBPK team <pbpk@modeler-one.example>",
        f"{STUDY}: food-effect data package for the PBPK/PBBM work",
        "Dear colleagues,\n\nfollowing our kickoff, please find the data package for the dapagliflozin food-effect model.\n"
        f"It holds the technical proposal, the kickoff slides, the protocol synopsis of {STUDY} (Word and PDF), the\n"
        "plasma concentrations and the CRO's NCA, the CSR synopsis, the demographics listing, the meal consumption\n"
        f"record (a scan of the CRF page), the dissolution report of batch {BATCH} in five media and the drug substance\n"
        "and CMC summary.\n\nThe submission goes to the EMA. The 5 mg strength's dissolution data will follow once its\n"
        "first batch is released; we have no IV data of our own (the IV clearance in the CMC summary is from the\n"
        "literature).\n\nCordiali saluti,\nGiulia Ferrante\nRegulatory Affairs, Lumara Pharma S.p.A.",
        "Mon, 02 Nov 2026 10:05:00 +0100"))

    # --- the value key ----------------------------------------------------------------------------------------------
    for s in SUBJECTS:
        for period in (1, 2):
            prof = profiles.get((s, period))
            if prof is None:
                continue
            for t_min, c, gone in zip(TIMES_MIN, prof["conc"], prof["missed"], strict=True):
                p.key(file=f_conc, study=STUDY, arm=prof["trt"], analyte="dapagliflozin", matrix="plasma", subject=s,
                      period=str(period), field="concentration", time=str(t_min), time_unit="min",
                      value="NS" if gone else "<LLOQ" if c is None else _comma(pk.fmt(c)), unit="ng/mL",
                      note="sample not collected" if gone else "")
            r = nca[(s, period)]
            for fld, v, unit in (("pk.Cmax", pk.fmt(r.cmax), "ng/mL"), ("pk.tmax", f"{r.tmax:.2f}", "h"),
                                 ("pk.AUC_last", f"{r.auc_t:.1f}", "h*ng/mL"), ("pk.AUC_inf", f"{r.auc_inf:.1f}", "h*ng/mL"),
                                 ("pk.t_half", f"{r.t_half:.2f}", "h")):
                p.key(file=f_nca, where="PK parameters", study=STUDY, arm=prof["trt"], analyte="dapagliflozin",
                      matrix="plasma", subject=s, period=str(period), field=fld, value=v, unit=unit)
    for name, res in ratios.items():
        p.key(file=f_csr, where=CSR_PAGE, study=STUDY, analyte="dapagliflozin", matrix="plasma",
              field=f"relation.test_vs_reference.{_pk_field(name)}", value=f"{res.gmr:.2f}", unit="%",
              note="fed (B) / fasted (A), the CSR's food-effect set (n = 16)")
    for medium, sheet, _ph, _vol, _td, _beta in MEDIA:
        for t_min, v in zip(DISS_TIMES, _mean2(diss_data[medium]), strict=True):
            p.key(file=f_diss, where=sheet, product=PRODUCT, batch=BATCH, conditions=f"medium={medium}",
                  field="percent_dissolved", time=str(t_min), time_unit="min", value=f"{v:.2f}", unit="%",
                  statistic="mean", n="6")
    p.studies.append({"study": STUDY, "names": f"Study {STUDY};LMR DAP 104;LMRDAP104;{CRO_CODE};DAP-104",
                      "population": "healthy", "route": "oral", "food_state": "fasted and fed", "application": "food effect"})

    p.expected = _expected(demo, seqs, profiles, nca, stats_set, ratios, with_partial, diss_data)
    p.expected_md = _expected_md(p.expected)
    p.readme_md = _readme()
    return p


# --- helpers ----------------------------------------------------------------------------------------------------------


def _comma(text: str) -> str:
    """A number as the Italian CRO's export writes it: a decimal comma."""
    return text.replace(".", ",")


def _pk_field(name: str) -> str:
    return {"Cmax": "Cmax", "AUC0-t": "AUC_last", "AUC0-inf": "AUC_inf"}[name]


def _ranges(subjects: list[str]) -> str:
    """Subject numbers as a CSR lists them: runs written as ranges ("1001-1005, 1007-1010 and 1012-1018")."""
    runs: list[list[int]] = []
    for n in sorted(int(s) for s in subjects):
        if runs and n == runs[-1][-1] + 1:
            runs[-1].append(n)
        else:
            runs.append([n])
    parts = [f"{r[0]}-{r[-1]}" if len(r) > 2 else ", ".join(map(str, r)) for r in runs]
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]


def _mean2(profile: list[list[float]]) -> list[float]:
    """The lab's mean of the vessels, two decimals (its spreadsheet's)."""
    return [round(sum(v[i] for v in profile) / len(profile), 2) for i in range(len(profile[0]))]


def _gm(values: list[float]) -> float:
    return nca_lib.geomean(values)


def _concentrations_csv(profiles) -> bytes:
    rows: list[list] = [["STUDY", "SUBJECT", "PERIOD", "TREATMENT", "NOM_TIME_MIN", "ACT_TIME_MIN", "CONC_NG_ML", "COMMENT"]]
    for s in SUBJECTS:
        for period in (1, 2):
            prof = profiles.get((s, period))
            if prof is None:
                continue
            for i, (t_nom, t_act, c, gone) in enumerate(zip(TIMES_MIN, prof["actual"], prof["conc"], prof["missed"],
                                                            strict=True)):
                comment = "pre-dose" if i == 0 else ""
                if gone:
                    rows.append([STUDY, s, period, prof["trt"], t_nom, "", "NS", "sample not collected (venous access lost)"])
                    continue
                if i == 0 and s == PARTIAL and prof["trt"] == "B":
                    comment = "pre-dose - PD-02: about 60 % of the breakfast eaten"
                rows.append([STUDY, s, period, prof["trt"], t_nom, t_act, "<LLOQ" if c is None else _comma(pk.fmt(c)), comment])
    # an Excel "CSV UTF-8 (delimitato da virgole)" export: semicolons, decimal commas, a byte-order mark
    return b"\xef\xbb\xbf" + w.delimited(rows, sep=";")


def _nca_xlsx(profiles, nca) -> bytes:
    rows: list[list] = [
        [f"{CRO}: study {STUDY} ({CRO_CODE}), dapagliflozin in plasma: non-compartmental PK parameters"],
        ["Actual sampling times (pre-dose set to 0 h); linear trapezoidal rule; validated in-house SAS 9.4 NCA macro v3.2"],
        [],
        ["STUDYID", "SUBJID", "PERIOD", "TRTCD", "PPTESTCD", "PPTEST", "PPSTRESN", "PPSTRESU", "PPCOMMENT"]]
    for s in SUBJECTS:
        for period in (1, 2):
            if (s, period) not in nca:
                continue
            r, trt = nca[(s, period)], profiles[(s, period)]["trt"]
            comment = ""
            if s == PARTIAL and trt == "B":
                comment = f"PD-02: breakfast < {MEAL_RULE} % eaten; excluded from the food-effect statistics"
            elif s == DROPOUT:
                comment = "discontinued after period 1 (adverse event)"
            elif (s, period) == MISSED[:2]:
                comment = "16 h sample not collected"
            clf = DOSE_MG * 1000 / r.auc_inf                    # L/h: mg / (ng·h/mL)
            values = [("CMAX", "Max Conc", float(pk.fmt(r.cmax)), "ng/mL"), ("TMAX", "Time of CMAX", round(r.tmax, 2), "h"),
                      ("AUCLST", "AUC to Last Nonzero Conc", round(r.auc_t, 1), "h*ng/mL"),
                      ("AUCIFO", "AUC Infinity Obs", round(r.auc_inf, 1), "h*ng/mL"),
                      ("AUCPEO", "AUC %Extrapolation Obs", round(100 * (r.auc_inf - r.auc_t) / r.auc_inf, 2), "%"),
                      ("LAMZ", "Lambda z", round(r.lambda_z, 4), "1/h"), ("LAMZHL", "Half-Life Lambda z", round(r.t_half, 2), "h"),
                      ("LAMZNPT", "Number of Points for Lambda z", r.n_lambda, ""),
                      ("CLFO", "Total CL Obs by F", round(clf, 2), "L/h"), ("VZFO", "Vz Obs by F", round(clf / r.lambda_z, 1), "L")]
            for i, (code, name, value, unit) in enumerate(values):
                rows.append([STUDY, s, period, trt, code, name, value, unit, comment if i == 0 else ""])
    notes = [["Method notes"], [],
             [("Concentrations below the LLOQ (0.20 ng/mL) before the first quantifiable concentration are set to zero; "
               "later ones are excluded.")],
             ["Lambda z: log-linear regression on at least three points after Cmax, the fit with the best adjusted R²."],
             ["AUC0-inf = AUC0-t + Clast / lambda z. Missing samples are left out (no imputation)."],
             ["Treatment codes as randomised (see the protocol)."]]
    return (w.Book()
            .sheet("PK parameters", rows, merge=["A1:I1", "A2:I2"], bold_rows=[1, 4], widths={"F": 30, "I": 60})
            .sheet("Notes", notes, bold_rows=[1], widths={"A": 110})
            .xlsx())


def _demographics_csv(demo, seqs) -> bytes:
    rows: list[list] = [["SUBJECT", "SEX", "AGE_YEARS", "WEIGHT_KG", "HEIGHT_CM", "BMI_KG_M2", "RACE", "SMOKER", "SEQUENCE",
                         "STATUS"]]
    for s in SUBJECTS:
        d = demo[s]
        bmi = round(d["weight"] / (d["height"] / 100) ** 2, 1)
        status = "Discontinued after period 1 (AE)" if s == DROPOUT else "Completed"
        rows.append([s, d["sex"], d["age"], float(d["weight"]), d["height"], bmi, d["race"], d["smoker"], seqs[s], status])
    return w.delimited(rows, sep=";", decimal_comma=True)


def _fed_period(seqs, s: str) -> int:
    return 1 if seqs[s][0] == "B" else 2


def _csr_pdf(demo, seqs, profiles, nca, stats_set, ratios) -> bytes:
    n_f = sum(1 for s in SUBJECTS if demo[s]["sex"] == "F")
    ages = [demo[s]["age"] for s in SUBJECTS]
    weights = [demo[s]["weight"] for s in SUBJECTS]

    def gm(trt: str, attr: str) -> float:
        return _gm([getattr(nca[(s, 1) if profiles[(s, 1)]["trt"] == trt else (s, 2)], attr) for s in stats_set])

    def tmax(trt: str) -> list[float]:
        return [nca[(s, 1) if profiles[(s, 1)]["trt"] == trt else (s, 2)].tmax for s in stats_set]

    ta, tb = tmax("A"), tmax("B")
    shift = statistics.median([b - a for a, b in zip(ta, tb, strict=True)])
    d = w.Doc(f"Clinical Study Report Synopsis: {STUDY}", header=f"{SPONSOR}  |  {STUDY} ({CRO_CODE})  |  Confidential")
    d.kv([("Title", ("An open-label, randomised, single-dose, two-period, two-sequence crossover study of the effect of a "
                    "high-fat, high-calorie breakfast on the pharmacokinetics of dapagliflozin 10 mg film-coated tablets in "
                    "healthy adults")),
          ("Sponsor / CRO", f"{SPONSOR} / {CRO}"), ("Study period", "09 Mar 2026 to 18 Mar 2026"),
          ("Investigational product", (f"{PRODUCT}, batch {BATCH}: each tablet contains dapagliflozin propanediol "
                                      "monohydrate equivalent to 10 mg dapagliflozin.")),
          ("Treatments", ("A (fasted): one tablet with 240 mL of water after an overnight fast of at least 10 hours. "
                          "B (fed): one tablet with 240 mL of water 30 minutes after the start of a standard high-fat, "
                          "high-calorie breakfast (about 950 kcal).")),
          ("Meals", "In both periods a standardised lunch 4 hours and dinner 10 hours after dosing."),
          ("Washout", "7 days"),
          ("Subjects", (f"18 healthy adults randomised and dosed ({n_f} female, {18 - n_f} male); age {min(ages)}-{max(ages)} "
                       f"years (mean {np.mean(ages):.1f}); body weight mean {np.mean(weights):.1f} kg.")),
          ("Disposition", (f"17 subjects completed both periods. Subject {DROPOUT} discontinued after period 1 (adverse "
                          f"event: gastroenteritis, not related). Subject {PARTIAL} ate about 60 % of the breakfast in "
                          f"period {_fed_period(seqs, PARTIAL)} (protocol deviation PD-02).")),
          ("Analysis sets", ("Safety and PK concentration set: 18 subjects. Food-effect statistical set (n = 16): subjects "
                            f"{_ranges(stats_set)}. Excluded: {DROPOUT} (no fed period) and {PARTIAL} (less than "
                            f"{MEAL_RULE} % of the breakfast eaten, excluded as pre-specified).")),
          ("Sampling", ("Pre-dose and 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 36 and 48 h after dosing in each "
                       "period.")),
          ("Bioanalysis", (f"Validated LC-MS/MS method ({LAB}), dapagliflozin-d5 as internal standard; LLOQ 0.20 ng/mL "
                          "in human K2EDTA plasma."))])
    d.page_break()
    d.h("Methods", 2)
    d.p("PK methods: non-compartmental analysis on actual sampling times (pre-dose set to 0 h), linear trapezoidal rule; "
        "concentrations below the LLOQ before the first quantifiable one set to zero, later ones excluded; missing samples "
        "not imputed.")
    d.p("Statistics: ANOVA on ln-transformed Cmax, AUC0-t and AUC0-inf with sequence, subject within sequence, period and "
        "treatment; the fed/fasted (B/A) ratio of geometric means with its 90 % CI. tmax: median difference (Wilcoxon "
        "signed-rank).")
    d.h("Pharmacokinetic results (geometric means, food-effect statistical set, n = 16)", 2)
    d.table(["Parameter", "Fed (B)", "Fasted (A)"],
            [["Cmax (ng/mL)", f"{gm('B', 'cmax'):.1f}", f"{gm('A', 'cmax'):.1f}"],
             ["AUC0-t (h*ng/mL)", f"{gm('B', 'auc_t'):.0f}", f"{gm('A', 'auc_t'):.0f}"],
             ["AUC0-inf (h*ng/mL)", f"{gm('B', 'auc_inf'):.0f}", f"{gm('A', 'auc_inf'):.0f}"],
             ["tmax (h), median (range)", f"{statistics.median(tb):.2f} ({min(tb):.2f}-{max(tb):.2f})",
              f"{statistics.median(ta):.2f} ({min(ta):.2f}-{max(ta):.2f})"]])
    d.h("Food effect: ratio fed/fasted (B/A), ANOVA on ln-transformed data, n = 16", 2)
    d.table(["Parameter", "Ratio B/A (%)", "90 % CI lower (%)", "90 % CI upper (%)", "Intra-subject CV (%)"],
            [[name, f"{r.gmr:.2f}", f"{r.ci_low:.2f}", f"{r.ci_high:.2f}", f"{r.cv_w:.1f}"] for name, r in ratios.items()])
    d.p(f"Median tmax difference (B - A): {shift:+.2f} h.")
    cmax = ratios["Cmax"]
    d.p(f"Conclusion: the high-fat, high-calorie breakfast decreased dapagliflozin Cmax by {100 - cmax.gmr:.0f} % and delayed "
        f"tmax by about {shift:.1f} h, while the extent of absorption was not changed: the 90 % CIs of the AUC0-t and "
        "AUC0-inf ratios lie within 80.00-125.00 %. The fall in Cmax is not considered clinically relevant; dapagliflozin "
        "10 mg film-coated tablets can be taken with or without food.")
    d.p("Safety: single doses were well tolerated. One subject discontinued after period 1 (gastroenteritis, not related). "
        "No serious adverse event occurred.")
    return d.pdf()


def _protocol() -> w.Doc:
    d = w.Doc(f"Protocol synopsis {STUDY} (version 3.0, 12 Jan 2026)", header=f"{SPONSOR}  |  {STUDY}")
    d.kv([("Objective", ("To assess the effect of a high-fat, high-calorie breakfast on the rate and extent of absorption "
                        f"of dapagliflozin from the {PRODUCT} after a single oral dose in healthy adults.")),
          ("Design", "Open-label, randomised, single-dose, two-period, two-sequence (AB, BA) crossover; washout 7 days."),
          ("Investigational product", (f"{PRODUCT}, batch {BATCH}. Each tablet contains dapagliflozin propanediol "
                                      "monohydrate equivalent to 10 mg dapagliflozin.")),
          ("Treatment A (fasted)", (f"{PRODUCT} (batch {BATCH}), one tablet with 240 mL of water after an overnight "
                                   "fast of at least 10 hours.")),
          ("Treatment B (fed)", (f"{PRODUCT} (batch {BATCH}), one tablet with 240 mL of water 30 minutes after the start "
                                "of a standard high-fat, high-calorie breakfast (Table 1), eaten within 25 minutes, after "
                                "an overnight fast of at least 10 hours.")),
          ("Meals after dosing", ("Both periods: a standardised lunch 4 hours and dinner 10 hours after dosing (about 750 "
                                 "and 800 kcal, about 30 % of the energy from fat); no other food until 4 hours after dosing.")),
          ("Water", ("240 mL with the tablet; otherwise water as desired, except in the hour before and the hour after "
                     "dosing.")),
          ("Meal compliance", (f"At least {MEAL_RULE} % of the breakfast must be eaten. A subject who eats less is excluded "
                              "from the fed-versus-fasted statistical comparison (kept in the safety and descriptive "
                              "analyses); the amount eaten is recorded on the meal consumption CRF page.")),
          ("Population", "18 healthy male and female adults, 18-55 years, BMI 18.5-30.0 kg/m2, non-smokers or light smokers."),
          ("Sampling", "Pre-dose and 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 36 and 48 h after dosing."),
          ("Bioanalysis", "Dapagliflozin in plasma by a validated LC-MS/MS method; LLOQ 0.20 ng/mL."),
          ("Endpoints", ("Cmax, AUC0-t and AUC0-inf (the fed/fasted ratio of geometric means with its 90 % CI), tmax and "
                        "t1/2.")),
          ("Sample size", ("18 subjects (16 evaluable expected) give a 90 % CI half-width of about 10 % for an "
                          "intra-subject CV of 20 %."))])
    d.table(["Item", "Amount", "Energy (kcal)", "Fat (g)", "Protein (g)", "Carbohydrate (g)"],
            [*[[item, amount, str(kcal), str(fat), str(prot), str(carb)] for item, amount, kcal, fat, prot, carb in BREAKFAST],
             ["Total", "", str(sum(b[2] for b in BREAKFAST)), str(sum(b[3] for b in BREAKFAST)),
              str(sum(b[4] for b in BREAKFAST)), str(sum(b[5] for b in BREAKFAST))]],
            caption="Table 1. Standard high-fat, high-calorie breakfast (about 950 kcal; 52 % of the energy from fat, 15 % "
                    "from protein, 32 % from carbohydrate)")
    d.p("Treatment codes: A = fasted, B = fed (high-fat breakfast). Randomisation 1:1 to the sequences AB and BA.")
    return d


def _meal_scan(seqs) -> bytes:
    lines = [f"Study {STUDY} - CRF page 14: breakfast before dosing (treatment B)",
             "Standard high-fat, high-calorie breakfast (approx. 950 kcal): start 30 min before",
             f"dosing, finish within 25 min. At least {MEAL_RULE} % must be eaten (protocol v3.0).", "",
             "Subject  Period  Start   End     Eaten   Dosed"]
    for i, s in enumerate(SUBJECTS):
        if s == DROPOUT:
            lines.append(f"{s}     -       -       -       -       discontinued after period 1")
            continue
        dose_min = 8 * 60 + 3 * i
        start, end = dose_min - 30, dose_min - 30 + (25 if s == PARTIAL else 17 + (i * 7) % 8)
        eaten = "60 %" if s == PARTIAL else "100 %"
        line = f"{s}     {_fed_period(seqs, s)}       {start // 60:02d}:{start % 60:02d}   {end // 60:02d}:{end % 60:02d}   " \
               f"{eaten:7s} {dose_min // 60:02d}:{dose_min % 60:02d}"
        lines.append(line + ("   PD-02" if s == PARTIAL else ""))
    lines += ["", f"PD-02: subject {PARTIAL} ate about 60 % of the breakfast (nausea at the",
              "sight of the eggs). Investigator informed; dosing as scheduled.", "",
              "Checked: study nurse / investigator (signatures on file)"]
    return w.scanned_pdf(lines, title="Meal consumption record", seed=SEED, skew_deg=0.8)


def _dissolution(rng) -> dict:
    return {medium: diss.vessels(diss.Weibull(td=td, beta=beta), DISS_TIMES, 6, rng)
            for medium, _sheet, _ph, _vol, td, beta in MEDIA}


def _dissolution_xlsx(data) -> bytes:
    """One sheet per medium, laid out as this lab does: the times down the rows, the six vessels across, then the lab's
    own Mean, SD and %RSD columns (summaries, not vessels)."""
    book = w.Book()
    for medium, sheet, _ph, volume, _td, _beta in MEDIA:
        vessels = data[medium]
        rows: list[list] = [
            [f"{SPONSOR} - Quality Control: dissolution report DR-25-118"],
            [f"Product: {PRODUCT}", "", "", f"Batch: {BATCH}"],
            ["Medium:", medium],
            [f"Apparatus: USP 2 (paddle), 50 rpm, {volume} mL, 37.0 +/- 0.5 C; HPLC-UV; % of label claim dissolved"],
            [],
            ["Time (min)", *[f"Vessel {i}" for i in range(1, 7)], "Mean", "SD", "%RSD"]]
        means = _mean2(vessels)
        for i, t in enumerate(DISS_TIMES):
            values = [v[i] for v in vessels]
            sd = statistics.stdev(values)
            rows.append([t, *values, means[i], round(sd, 1), round(100 * sd / means[i], 1)])
        rows += [[], [("Six tablets per medium. Biorelevant media (FaSSIF, FeSSIF) are run in 500 mL, the compendial "
                       "media in 900 mL.")], ["Analyst: QC-07   Reviewed: QC-02   Date: 14 Apr 2026"]]
        book.sheet(sheet, rows, merge=["A1:J1", "A4:J4"], bold_rows=[1, 6], widths={"A": 14})
    return book.xlsx()


def _substance_pdf() -> bytes:
    d = w.Doc("Drug substance and CMC summary: dapagliflozin", header=f"{SPONSOR}  |  Module 3.2.S / 3.2.P summary")
    d.kv([("INN", ("Dapagliflozin, (2S,3R,4R,5S,6R)-2-[4-chloro-3-(4-ethoxybenzyl)phenyl]-6-(hydroxymethyl)"
                   "tetrahydro-2H-pyran-3,4,5-triol")),
          ("Solid form", ("Dapagliflozin (S)-propanediol monohydrate, a crystalline solvate (not a salt); one form in "
                          "every batch")),
          ("Molecular weight (dapagliflozin)", f"{MW_MOLECULE} g/mol (C21H25ClO6)"),
          ("Molecular weight (dapagliflozin propanediol monohydrate)", f"{MW_SOLVATE} g/mol (C21H25ClO6 . C3H8O2 . H2O)"),
          ("Strength", (f"Each film-coated tablet contains {SOLVATE_MG:.2f} mg dapagliflozin propanediol monohydrate, "
                        "equivalent to 10 mg dapagliflozin")),
          ("pKa", "12.6 (weakly acidic hydroxyl groups); not ionised over the gastrointestinal pH range"),
          ("log P (octanol/water)", "2.67"),
          ("Plasma protein binding", "About 91 % bound (fraction unbound 0.09), equilibrium dialysis, concentration-independent"),
          ("Blood-to-plasma ratio", "0.9"),
          ("Disintegration (Ph. Eur. 2.9.1, water, 37 C)", f"Batch {BATCH}: 4 min (the slowest of six tablets)"),
          ("Metabolism", ("Mainly glucuronidation by UGT1A9 (liver and kidney) to the inactive dapagliflozin "
                         "3-O-glucuronide; minor UGT2B7 (2-O-glucuronide) and oxidative pathways")),
          ("Excretion", "Less than 2 % of the dose is excreted unchanged in urine"),
          ("Disposition (literature)", (f"IV 14C-microdose study in healthy subjects (Boulton et al. 2013): total plasma "
                                       f"clearance {IV_CL_ML_MIN:.0f} mL/min, volume of distribution at steady state "
                                       f"{IV_VSS_L:.0f} L, absolute oral bioavailability of the 10 mg tablet 78 %; terminal "
                                       "half-life about 13 h")),
          ("Food (label of the 10 mg tablet, proposed)", "With or without food: to be supported by LMR-DAP-104 and the model")])
    d.table(["Medium (37 C, 24 h)", "Start pH", "Final pH", "Solubility (mg/mL)"],
            [[m, start, final, f"{s:.2f}"] for m, start, final, s in SOLUBILITY],
            caption="Table 1. Equilibrium solubility of dapagliflozin (from the propanediol monohydrate)")
    d.table(["Compound", "Concentration (uM)", "Papp A to B (10^-6 cm/s)", "Classification"],
            [[c, conc, f"{v:g}", cls] for c, conc, v, cls in CACO2],
            caption="Table 2. Caco-2 permeability (21-day monolayers, pH 7.4 / 7.4, n = 3), with the laboratory's reference "
                    "compounds")
    d.table(["Drug substance batch", "d10 (um)", "d50 (um)", "d90 (um)", "Used in"],
            [[API_BATCH, f"{PSD[0]:g}", f"{PSD[1]:g}", f"{PSD[2]:g}", f"tablet batch {BATCH}"]],
            caption="Table 3. Particle size distribution by laser diffraction (Ph. Eur. 2.9.31; wet dispersion in liquid "
                    "paraffin, Mie theory)")
    return d.pdf()


def _proposal_docx() -> bytes:
    d = w.Doc("Technical proposal: PBPK/PBBM food-effect assessment of dapagliflozin film-coated tablets", header=SPONSOR)
    d.h("1. Background", 1)
    d.p(f"{SPONSOR} develops dapagliflozin film-coated tablets (10 mg, and a new 5 mg strength of proportional composition), "
        f"each tablet containing dapagliflozin propanediol monohydrate. A food-effect study ({STUDY}, n = 18) compared the "
        "10 mg tablet after a standard high-fat, high-calorie breakfast with the fasted state. The commercial 10 mg tablet "
        "is the reference product of this work.")
    d.h("2. Question", 1)
    d.p("Can a physiologically based pharmacokinetic and biopharmaceutics (PBPK/PBBM) model of dapagliflozin, built on the "
        f"fasted data of {STUDY} and the in vitro data, predict the food effect of a high-fat meal on dapagliflozin "
        "exposure (Cmax, AUC, tmax) for the 10 mg tablet, so as to support the \"with or without food\" statement and a "
        "biowaiver of a separate fed study for the 5 mg strength?")
    d.h("3. Context of use", 1)
    d.p("A model-informed prediction of the food effect on dapagliflozin exposure in healthy adults after a single oral "
        "dose: the fed 10 mg data verify the prediction, and the verified model predicts the fed exposure of the 5 mg "
        "strength. The model supports, and does not replace, the observed 10 mg food-effect study.")
    d.h("4. Regulator", 1)
    d.p("European Medicines Agency (EMA), as part of the marketing authorisation application.")
    d.h("5. Deliverables", 1)
    d.bullets(["A model analysis plan (ICH M15) for sign-off before any simulation",
               f"A PBPK model of dapagliflozin verified against the fasted arm of {STUDY}",
               "The fed prediction against the observed fed arm: Cmax, AUC and tmax ratios",
               "A prediction of the fed exposure of the 5 mg strength",
               "A modelling report and the model files, suitable for the EMA"])
    d.h("6. Data provided", 1)
    d.p(f"The protocol and CSR synopses and the raw PK data of {STUDY}, the CRO's NCA, the demographics, the meal record, the "
        f"dissolution of batch {BATCH} in five media and the drug substance and CMC summary.")
    return d.docx()


def _deck() -> bytes:
    return w.deck(f"{STUDY}: dapagliflozin food-effect modelling, kickoff (03 Nov 2026)", [
        ("Goals", ["Predict the high-fat meal effect on dapagliflozin Cmax, AUC and tmax with a PBPK/PBBM model",
                   "Support the \"with or without food\" statement (EMA)",
                   "Support a biowaiver of a separate fed study for the new 5 mg strength"]),
        ("What we send", [f"{STUDY}: protocol and CSR synopses, concentrations, the CRO's NCA, demographics, the meal record",
                          f"Dissolution of batch {BATCH} in five media; drug substance and CMC summary",
                          "No IV data of our own: the IV clearance is from the literature"]),
        ("Timeline", ["02 Nov 2026: data package", "20 Nov 2026: draft model analysis plan",
                      "04 Dec 2026: MAP signed", "Dec 2026: fasted model verified, fed prediction",
                      "Jan 2027: report; Q1 2027: EMA submission"]),
        ("Open questions to the modellers", [
            "Which meal does the model use: PK-Sim's high-fat breakfast, or the 950 kcal breakfast as served?",
            "Is the literature IV clearance (207 mL/min) enough for disposition without IV data?",
            "Caco-2 with atenolol and propranolol: enough for permeability, or fit it to the fasted data?",
            f"Subject {PARTIAL} ate about 60 % of the breakfast: keep it out of the fed comparison, as the protocol says?",
            "The 5 mg dissolution data follow later: can the 10 mg data start the work?"]),
        ("Risks", ["The meal model may not reproduce a Cmax fall of about half",
                   "One fasted dose level only: absorption cannot be checked across doses"])])


# --- expected results -------------------------------------------------------------------------------------------------


def _expected(demo, seqs, profiles, nca, stats_set, ratios, with_partial, diss_data) -> dict:
    # the room's individual: the demographics of its modeling set (completed and evaluable: every subject but 1011)
    modeling = [s for s in SUBJECTS if s != DROPOUT]
    w_mean = round(float(np.mean([demo[s]["weight"] for s in modeling])), 1)
    w_all = round(float(np.mean([demo[s]["weight"] for s in SUBJECTS])), 1)
    cl_hep = IV_CL_ML_MIN * (1 - FE_URINE)
    cl_per_kg = round(cl_hep / w_mean, 2)
    n_m = sum(1 for s in modeling if demo[s]["sex"] == "M")
    fed_tmax = [nca[(s, _fed_period(seqs, s))].tmax for s in stats_set]
    fasted_tmax = [nca[(s, 3 - _fed_period(seqs, s))].tmax for s in stats_set]
    shift = statistics.median([b - a for a, b in zip(fasted_tmax, fed_tmax, strict=True)])
    fasted = [nca[(s, p)] for (s, p), prof in profiles.items() if prof["trt"] == "A"]
    very_rapid = {medium: _mean2(diss_data[medium])[DISS_TIMES.index(15)] >= 85 for medium, *_rest in MEDIA}
    window, span = _flags(profiles)
    blq_after_dose = sum(1 for prof in profiles.values() for c in prof["conc"][1:] if c is None)
    be = {k: {"gmr": round(v.gmr, 2), "ci": [round(v.ci_low, 2), round(v.ci_high, 2)], "cv_w": round(v.cv_w, 1), "n": v.n}
          for k, v in ratios.items()}
    return {
        "schema": "validation-expected/1",
        "project": SLUG,
        "drug": "dapagliflozin (as the propanediol monohydrate)",
        "applications": ["APP-11 absorption and formulation", "APP-12 food effect"],
        "support_today": {"APP-11": "campaign", "APP-12": "partial"},
        "dataroom": {
            "files": {"count": 12, "read": 11, "unsupported": ["Cover e-mail.eml"],
                      "needs_ocr": [f"Clinical/{STUDY} meal consumption record (scan).pdf"],
                      "same_content": [[f"Clinical/{STUDY} protocol synopsis v3.0.docx", f"Clinical/{STUDY} protocol synopsis v3.0.pdf"]],
                      "same_content_note": ("the PDF is the Word file exported: the same content. The read stage's exact "
                                            "text check (same_content_as) is expected NOT to pair them today, because the "
                                            "PDF's text carries the page header and footer; the facts read from both must "
                                            "agree (no conflict)")},
            "question": {"products": [[PRODUCT, "reference"]], "regulator": "EMA", "approach": "PBPK / PBBM (food effect)",
                         "application_choice": "pbbm_bridging_vbe+food_effect",
                         "application_note": ("read from 'PBBM' and 'biowaiver' (PBBM, bridging and virtual BE) and 'food "
                                              "effect' / 'fed' / 'high-fat' (food effect); by room_basis.ROOM_TO_BRIEF this "
                                              "is APP-11 + APP-14 + APP-12. APP-14 (virtual BE) is not this question: one "
                                              "product, no test and reference; it is removed on Start"),
                         "products_note": ("one product: the 10 mg tablet (the commercial tablet, the reference of the "
                                           "work). The 5 mg strength is the prediction's target and has no data: it is not "
                                           "a product of the card")},
            "studies": [{
                "id": STUDY, "design": "two-period crossover", "route": "oral", "food": "fasted (A) and fed (B)",
                "arms": [["A", "reference"], ["B", "reference"]],
                "arm_food": {"A": "fasted", "B": "fed"},
                "arms_note": ("the codes are defined only in the protocol (and repeated in the CSR); both arms are the one "
                              "product, so both carry its role on the card"),
                "sets": {"dosed": 18, "completed": 17, "client_statistical": 16},
                "statistical_set": stats_set,
                "excluded": {DROPOUT: "discontinued after period 1 (adverse event): no fed period"},
                "out_of_statistics": {PARTIAL: (f"ate about 60 % of the breakfast (period {_fed_period(seqs, PARTIAL)}, "
                                                f"PD-02): out of the client's statistical set by the protocol's {MEAL_RULE} % "
                                                "rule; it completed both periods and stays in the room's modeling set")},
                "sets_note": ("if the room reads 1006's exclusion as a withdrawal (study.excluded_subjects), its own "
                              "completed set shows 16 and COMPLETERS_DIFFER against the CSR's 17: 1006 completed both "
                              "periods; only the statistics leave it out"),
                "analysis_set_choice": {"suggested": "modeling", "choose": "client_statistical", "n_per_arm": 16,
                                        "why": ("the fed mean must not hold 1006's partial meal: the CSR's food-effect set "
                                                "(16), the protocol's 90 % rule; the picked reason 'Better suited to the "
                                                "question'")},
                "lloq_ng_ml": LLOQ, "analyte": "dapagliflozin", "matrix": "plasma", "time_unit": "min",
                "missing_samples": [{"subject": MISSED[0], "period": MISSED[1], "time_min": MISSED[2], "as_written": "NS"}],
                "blq_after_dose": blq_after_dose,
                "predose_actual_times": "negative (minutes before the dose): the NCA puts the pre-dose sample at 0 h",
                "nca_reproduction": {"settings": {"integration": "linear trapezoidal", "time_basis": "actual"},
                                     "not_reproduced": []},
                "be_by_code": {},
                "be_by_code_room": ("not computed, a known gap: BE_NOT_COMPUTED (info). The arms are two food states of "
                                    "one product, so the room's test and reference are not one each"),
                "fed_fasted_by_construction": be,
                "be_csr": {k: {"gmr": v["gmr"], "ci": v["ci"], "cv_w": v["cv_w"]} for k, v in be.items()},
                "be_csr_reproduced_within_pp": None,
                "be_with_1006_kept": {k: {"gmr": round(v.gmr, 2), "ci": [round(v.ci_low, 2), round(v.ci_high, 2)], "n": v.n}
                                      for k, v in with_partial.items()},
                "tmax_shift_median_h": round(shift, 2),
                "dose_card": {"as_written": ("one tablet of dapagliflozin 10 mg: dapagliflozin propanediol monohydrate "
                                             f"equivalent to 10 mg dapagliflozin ({SOLVATE_MG:.2f} mg of the solvate)"),
                              "basis": "base", "free_base_mg": DOSE_MG, "as_solvate_mg": SOLVATE_MG,
                              "pksim_input_dose_mg": DOSE_MG,
                              "note": ("the room's 'base' is the molecule (dapagliflozin is no base; the solvate is its "
                                       "'salt' form on the card, by MW 502.98 against 408.87). A dose of 12.30 mg, or "
                                       "8.13 mg (10 mg taken as the solvate's), is a defect")},
                "meals": {"stated": [{"meal": m, "time_h": t, "arms": list(arms)} for m, t, arms in MEALS],
                          "send_places": {"A": [4.0, 10.0], "B": [-0.5, 4.0, 10.0]},
                          "template": ("one per study, the meal decision's (proposed on Inputs: 'Meal: High-fat "
                                       "breakfast (Human)'); lunch and dinner share it, publish.py's known gap"),
                          "not_meal_times": ["'eaten within 25 minutes' (the breakfast's duration, not a meal at +0.42 h)",
                                             ("'an overnight fast of at least 10 hours' (the fast before dosing, not a "
                                              "meal at 10 h tied to one arm)")],
                          "composition": {"kcal": sum(b[2] for b in BREAKFAST), "fat_g": sum(b[3] for b in BREAKFAST),
                                          "protein_g": sum(b[4] for b in BREAKFAST),
                                          "carbohydrate_g": sum(b[5] for b in BREAKFAST)},
                          "water_ml": 240, "water_ml_per_kg": round(240 / w_mean, 3),
                          "water_note": f"240 mL / the modeling set's mean weight {w_mean} kg (17 subjects)"},
            }],
            "dissolution": {"profiles": 5, "f2": {"note": "one product: no comparison, f2 not applicable"},
                            "very_rapid_at_15_min": very_rapid,
                            "medium_by_convention": {"FaSSIF": 6.5, "FeSSIF": 5.0},
                            "volumes_ml": {m: vol for m, _s, _ph, vol, _td, _b in MEDIA},
                            "layout": "times down, six vessels across, then the lab's Mean, SD and %RSD columns (not vessels)",
                            "release_input": "a Weibull fit of the chosen profile (no plateau: no release-model proposal)"},
            "solubility": [{"medium": m, "final_ph": float(final), "mg_ml": s} for m, _start, final, s in SOLUBILITY],
            "substance": {"mw_salt": MW_SOLVATE, "mw_base": MW_MOLECULE, "pka": 12.6, "logp": 2.67, "fu": 0.09},
            "substance_more": {"solid_form": "propanediol monohydrate (a solvate, not a salt)", "pka_type": "acid",
                               "bp_ratio": 0.9,
                               "fu_note": ("written 'About 91 % bound (fraction unbound 0.09)': fu is 0.09. 0.0009 (the "
                                           "fraction read as a percent because its quote also says '91 %') is a defect "
                                           "(FINDINGS F1, fixed 2026-11-29: the words beside each value decide)"),
                               "particle_size_um": {"d10": PSD[0], "d50": PSD[1], "d90": PSD[2], "method": "laser diffraction"},
                               "caco2": {c.split(" (")[0].lower(): v for c, _conc, v, _cls in CACO2},
                               "iv_literature": {"cl_ml_min": IV_CL_ML_MIN, "vss_l": IV_VSS_L, "f": 0.78}},
            "watch": [
                "fu 0.09, never 0.0009 (a fraction beside '91 % bound')",
                "PK-Sim dose 10 mg, never 12.30 mg (the solvate's) nor 8.13 mg (10 mg converted as if the solvate's)",
                ("no meal at +0.42 h ('eaten within 25 minutes') and the 10 h dinner on both arms ('an overnight fast "
                 "of at least 10 hours' is no meal; FINDINGS F2, fixed 2026-11-29)"),
                "1006 in the completed set (17): only the statistics leave it out",
                (f"the individual's mean weight {w_mean} kg (the listing's 17 modeling subjects, decimal commas); "
                 f"{w_all} kg is the CSR's all-subject mean, a fallback that would show the listing's decimal-comma "
                 "weights were not read (FINDINGS F3, fixed 2026-11-29)"),
                "APP-14 removed on Start: no vbe-crossover template for a one-product question"],
            "problems_expected": [
                "BE_NOT_COMPUTED (info): one product, the arms are food states",
                "CLIENT_NCA_METHOD (info): linear trapezoidal, actual times",
                f"FLAG_SAMPLE_WINDOW (warning, kept): {'; '.join(window)}",
                f"FLAG_TERMINAL_SPAN (warning, kept): {'; '.join(span)}",
                "permeability: a Caco-2 value with its reference compounds (atenolol, propranolol): kept as evidence, not sent",
                "media by convention: FaSSIF pH 6.5, FeSSIF pH 5.0 (the dissolution workbook writes no pH), to confirm"],
            "problems_not_expected": ["PERSONAL_DATA", "LOOKS_SIMULATED", "LOT_CONFLICT", "LOT_TWO_PRODUCTS",
                                      "DOSE_BASIS_UNKNOWN", "DOSE_BASIS_NEEDS_MW", "SALT_MW_NOT_HEAVIER",
                                      "FILE_NAMES_NOT_THE_DRUG", "NCA value not reproduced"],
            "requests_expected": ["surface solubility (or that the neutral drug's surface pH is the medium's)",
                                  "permeability converted through the laboratory's calibration (or labelled fitted)"],
            "requests_person": [("the 5 mg strength's composition and dissolution: the waiver is for it, and only the 10 "
                                 "mg batch is delivered (the drafts cannot know it; a person asks)")],
            "send_blocked_before_decisions": True, "send_blocked_after_decisions": False,
        },
        "start": {"qoi.applications": ["APP-11 absorption and formulation", "APP-12 food effect"],
                  "qoi.applications_drafted": ["APP-11 absorption and formulation", "APP-12 food effect",
                                               "APP-14 virtual bioequivalence"],
                  "qoi.applications_note": "the person removes APP-14 (no test and reference; vbe-crossover would be pinned)",
                  "proj.agencies": ["EMA"], "scope.formulation_types": ["ir_tablet"],
                  "scenarios": [{"route": "oral", "food_state": "fasted", "dose": "10 mg"},
                                {"route": "oral", "food_state": "fed", "dose": "10 mg"}]},
        "inputs": {
            "sent": {"phys.mw": MW_MOLECULE, "phys.pka.acid.0": 12.6, "phys.logp": 2.67,
                     "phys.solubility.ref": "0.22 mg/ml at pH 7.0 (purified water), the person's choice of row",
                     "bind.fu": 0.09, "dist.bp_ratio": 0.9, "perm.intestinal": "missing (Caco-2 not sent)"},
            "missing_after_send": ["an elimination pathway"],
            "enter": [{"target": "elim.hepatic.total.plasma_clearance", "value": cl_per_kg, "unit": "ml/min/kg",
                       "why": (f"IV plasma clearance {IV_CL_ML_MIN:.0f} mL/min (literature, the CMC summary) x (1 - fe "
                               f"{FE_URINE:.2f}; under 2 % excreted unchanged) = {cl_hep:.1f} mL/min hepatic, divided by "
                               f"the simulated individual's weight, the {STUDY} modeling set's mean {w_mean} kg (17 "
                               f"subjects); with another weight on Inputs, {cl_hep:.1f} / that weight")}],
            "optional": [{"target": "food.fed_solubility_factor", "value": round(0.48 / 0.31, 2), "unit": "",
                          "why": ("FeSSIF 0.48 / FaSSIF 0.31 mg/mL; the requirement list asks for it under APP-12, but it "
                                  "has no PK-Sim path (TO_HARVEST): evidence, it changes no split (food effect already "
                                  "keeps the fed arm external)")}],
            "individual": {"age_years": round(float(np.mean([demo[s]["age"] for s in modeling])), 2), "weight_kg": w_mean,
                           "height_cm": round(float(np.mean([demo[s]["height"] for s in modeling])), 2),
                           "over": "the room's modeling set (17: every subject but 1011), from the demographics listing"},
            "proposals_to_confirm": {"population": "European_ICRP_2002", "sex": "MALE" if n_m > 9 else "FEMALE",
                                     "sex_why": f"{n_m} men and {len(modeling) - n_m} women in the modeling set",
                                     "meal_template": "Meal: High-fat breakfast (Human)"},
        },
        "plan": {"applications_pinned": [], "food_effect_in_question": True,
                 "roles_note": ("arm A (fasted) trains absorption at S2; arm B (fed) is external, judged at S5 as its own "
                                "group: food effect in question, no fed parameter fitted (MS-01 rule 5)"),
                 "limitations_contain": ["No IV-SD study", "single dose level",
                                         "APP-12 food effect: partly supported", "Data room proposal"],
                 "vbe_suggested": None},
        "campaign": {
            "engine": "PK-Sim on the server; expectations, to be confirmed by the first run",
            "stages": {"S0": "PASS (once the hepatic plasma clearance is entered)",
                       "S1": "not achievable: no IV study (the literature clearance is an input, not a dataset)",
                       "S2": "PASS (arm A: AUC and Cmax within 1.25-fold of observed after fitting absorption)",
                       "S3": "PASS (the tablet's Weibull release; very rapid in the compendial media); no fed fit (no engine path)",
                       "S4": "PASS",
                       "S5": ("PASS expected on AUC for arm B (fed), predicted by PK-Sim's meal model; Cmax uncertain: a "
                              "Cmax miss is a limitation to report"),
                       "S6": ("PASS (sensitivity and prediction intervals of the internal studies); no template runs "
                              "for APP-12: the 5 mg fed prediction is a scenario a person adds"),
                       "S7": "package with reproduction passed"},
            "food_effect": {
                "observed": {"cmax_ratio_pct": be["Cmax"]["gmr"], "auc_inf_ratio_pct": be["AUC0-inf"]["gmr"],
                             "tmax_shift_h": round(shift, 2)},
                "predicted_cmax_ratio_range_pct": [40, 85], "predicted_auc_ratio_range_pct": [90, 110],
                "predicted_tmax_shift_h": [0.5, 3.0],
                "note": ("PK-Sim's high-fat breakfast template delays gastric emptying and changes the fluids and bile "
                         "salts; for this neutral, soluble, rapidly dissolving drug the delay should lower Cmax and leave "
                         "AUC close to fasted. Whether it reproduces a Cmax fall of about half is not known before the run; "
                         "a smaller predicted fall is a model limitation to report at S5, not a data problem. The OSP "
                         "reference model (golden/fixtures/Dapagliflozin-Model.json) holds a fed simulation with the same "
                         "template ('PO SD 250 mg fed (perm)')"),
                "fasted_reference": {"cmax_gm_ng_ml": round(_gm([r.cmax for r in fasted]), 1),
                                     "auc_inf_gm": round(_gm([r.auc_inf for r in fasted]), 0), "n": len(fasted)}},
        },
    }


def _flags(profiles) -> tuple[list[str], list[str]]:
    """The room's own flags on these data (dataroom_rules.yaml `flags`, its placeholders): a sample taken outside
    max(10 % of its nominal time, 5 min); a λz whose points span under 1.5 half-lives (the room's own NCA, nominal
    times). Kept, never excluded."""
    window, span = [], []
    for (s, period), prof in sorted(profiles.items()):
        for t_nom, t_act, gone in zip(TIMES_MIN[1:], prof["actual"][1:], prof["missed"][1:], strict=True):
            if not gone and abs(t_act - t_nom) > max(0.10 * t_nom, 5):
                window.append(f"{s} P{period} {t_nom / 60:g} h (+{t_act - t_nom} min)")
        times = [t for t, gone in zip(TIMES_H, prof["missed"], strict=True) if not gone]
        conc = [c for c, gone in zip(prof["conc"], prof["missed"], strict=True) if not gone]
        r = nca_lib.nca(times, conc)
        after = [t for t, c in zip(times, conc, strict=True) if t > r.tmax and c]
        if r.t_half and (after[-1] - after[-r.n_lambda]) / r.t_half < 1.5:
            span.append(f"{s} P{period} (t1/2 {r.t_half:.1f} h)")
    return window, span


def _expected_md(e: dict) -> str:
    s = e["dataroom"]["studies"][0]
    be_lines = "\n".join(f"| {k} | {v['gmr']} | {v['ci'][0]} – {v['ci'][1]} | {v['cv_w']} |"
                         for k, v in s["fed_fasted_by_construction"].items())
    kept = "\n".join(f"| {k} | {v['gmr']} | {v['ci'][0]} – {v['ci'][1]} |" for k, v in s["be_with_1006_kept"].items())
    sol = "; ".join(f"{r['medium']} {r['mg_ml']:.2f}" for r in e["dataroom"]["solubility"])
    vr = ", ".join(f"{m} {'yes' if v else 'no'}" for m, v in e["dataroom"]["dissolution"]["very_rapid_at_15_min"].items())
    enter = e["inputs"]["enter"][0]
    opt = e["inputs"]["optional"][0]
    prop = e["inputs"]["proposals_to_confirm"]
    fe = e["campaign"]["food_effect"]
    meals = s["meals"]
    return f"""# Project 2 — expected results (dapagliflozin 10 mg tablet, food effect, EMA)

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

## 1. Data room

| What | Expected |
|---|---|
| Files | 12 delivered: 11 read (the scanned meal record by OCR); the cover e-mail (.eml) **unsupported**, and the room asks for its attachments instead |
| Same content | the protocol synopsis as Word and as PDF: one content. The exact-text check is expected **not** to pair them today (the PDF's text carries the page header and footer); the facts of both must agree |
| Question card | one product, **{PRODUCT}** (the reference of the work); regulator **EMA**; approach PBPK / PBBM, food effect. The 5 mg strength is the prediction's target, not a product of the card |
| Applications decision | suggested **PBBM, bridging and virtual BE + Food effect** (`pbbm_bridging_vbe+food_effect`): APP-11 + APP-14 + APP-12 on Start, where APP-14 is removed |
| Study {s['id']} | 2x2 crossover, oral; arms **A = fasted**, **B = fed** (defined only in the protocol and the CSR), both the one product (role reference) |
| Analysis sets | dosed **18**, completed **17**, the CSR's food-effect statistical set **16** |
| Excluded | **{DROPOUT}** discontinued after period 1 (AE: no fed period), out of the modeling set; **{PARTIAL}** ate about 60 % of the breakfast (PD-02): out of the client's statistical set by the protocol's 90 % rule, but it completed both periods and stays in the modeling set |
| Analysis set decision | suggested the modeling set (17); **choose the client's statistical set (16)**, "Better suited to the question": the fed mean must not hold {PARTIAL}'s partial meal. Each arm then has n = 16 |
| Flags (kept) | {"; ".join(p for p in e["dataroom"]["problems_expected"] if p.startswith("FLAG"))} |
| Concentrations | long CSV, `;` and decimal commas, a byte-order mark, times in **minutes**, pre-dose actual times negative, "<LLOQ" ({s['blq_after_dose']} after the dose, mostly the fed lag), one sample **NS** ({MISSED[0]} period {MISSED[1]}, {MISSED[2]} min) |
| LLOQ / analyte / matrix | 0.20 ng/mL / dapagliflozin / plasma |
| Client's NCA | a line per parameter (CDISC codes); found as **linear trapezoidal on actual times**; every value reproduced |
| BE by code | **not computed**, a known gap (BE_NOT_COMPUTED, info): two food states of one product, no test and reference |
| Dose card | 10 mg as written, "equivalent to 10 mg dapagliflozin" (12.30 mg of the propanediol monohydrate): PK-Sim's dose is **10 mg**. 12.30 mg, or 8.13 mg (10 mg taken as the solvate's), is a defect |

The fed/fasted ratios by construction, on the client's statistical set (n = 16: subjects {_ranges(s['statistical_set'])}),
equal to the CSR's table (the CRO's NCA holds no error):

| Metric | B/A (%) | 90 % CI (%) | CVw (%) |
|---|---|---|---|
{be_lines}

Median tmax shift (B − A): **{s['tmax_shift_median_h']:+.2f} h**. Had {PARTIAL} been kept (n = 17), against the protocol:

| Metric | B/A (%) | 90 % CI (%) |
|---|---|---|
{kept}

Meals the send should place: the high-fat breakfast at **−0.5 h on arm B only**; the standard lunch at **4 h** and the
dinner at **10 h on both arms** (A: {meals['send_places']['A']}; B: {meals['send_places']['B']}). Not meal times: "eaten
within 25 minutes" (the breakfast's duration) and "an overnight fast of at least 10 hours" (the fast before dosing). One
template per study (the meal decision's, proposed on Inputs): lunch and dinner share it (publish.py's known gap).
Breakfast {meals['composition']['kcal']} kcal: {meals['composition']['fat_g']} g fat, {meals['composition']['protein_g']} g
protein, {meals['composition']['carbohydrate_g']} g carbohydrate. Water 240 mL: {meals['water_ml_per_kg']} mL/kg
({meals['water_note']}).

Dissolution: 5 profiles of batch {BATCH} (6 vessels; times down, vessels across, then the lab's Mean, SD and %RSD, which
are not vessels). 900 mL for the compendial media, 500 mL for FaSSIF and FeSSIF. FaSSIF and FeSSIF are written without
their pH: **6.5 and 5.0 by convention**, to confirm. Very rapid (≥ 85 % at 15 min): {vr}. One product: no f2.

Drug substance: MW 408.87 (dapagliflozin) and 502.98 (the propanediol monohydrate, a solvate, not a salt); pKa 12.6
**acidic** (neutral in the gut, not a weak base); log P 2.67; fu **0.09** (written beside "91 % bound"); blood-to-plasma 0.9; solubility (mg/mL) {sol};
particle size d10/d50/d90 {PSD[0]}/{PSD[1]}/{PSD[2]} µm (laser diffraction); Caco-2 8.9 × 10⁻⁶ cm/s with atenolol 0.35 and
propranolol 26.5 (the reference compounds); UGT1A9 to the 3-O-glucuronide, under 2 % unchanged in urine; IV clearance
207 mL/min and Vss 118 L from the literature (no IV data in the delivery).

Watch (each a defect if it happens): {"; ".join(e["dataroom"]["watch"])}.

Problems the room must raise: BE_NOT_COMPUTED (info); the permeability guard (a Caco-2 value is never PK-Sim's
permeability; its reference compounds are evidence for a calibration); the media by convention. It must **not** raise
PERSONAL_DATA (the listing holds no initials or dates of birth), LOOKS_SIMULATED, a lot conflict (D10-0425 everywhere), a
dose-basis problem, or an NCA difference.

Data requests expected: surface solubility; permeability through the laboratory's calibration (or labelled fitted). A
person adds one the drafts cannot know: the 5 mg strength's composition and dissolution (the waiver is for it; only the
10 mg batch is delivered).

"Send to the model" is blocked until the decisions are taken (and Start is finished), then not blocked.

## 2. Start

Drafted from the room: applications APP-11 + APP-12 + APP-14; **remove APP-14** (no test and reference: the vbe-crossover
template would be pinned with nothing to compare), leaving APP-11 + APP-12. Agency EMA; formulation type IR tablet;
scenarios oral fasted 10 mg and oral fed 10 mg.

## 3. Inputs

Sent: MW 408.87 g/mol, pKa 12.6 (acidic), log P 2.67, solubility 0.22 mg/ml at pH 7.0 (the row a person chooses), fu 0.09,
blood-to-plasma 0.9; no permeability (the Caco-2 value is kept as evidence).

After the send, the only compound value still missing is **an elimination pathway**. Enter
`{enter['target']} = {enter['value']} {enter['unit']}`: {enter['why']}. Source: the drug substance and CMC summary
(literature), entered by hand.

If the requirement list asks for it (APP-12): `{opt['target']} = {opt['value']}` ({opt['why']}).

Confirm the room's proposals on Individuals: population {prop['population']}, sex {prop['sex']} ({prop['sex_why']}), meal
template "{prop['meal_template']}".

## 4. Review & sign

- Food effect **is** in question; no application template is pinned (once APP-14 is removed).
- Arm A (fasted) trains S2; arm B (fed) is external, judged at S5 as its own group (MS-01 rule 5: no fed parameter
  fitted).
- Limitations include "No IV-SD study", the single fasted dose level, "APP-12 food effect: partly supported — fed studies
  are judged at S5 as their own group; the S3 fed fit has no engine path yet", and the room's proposals chosen on Inputs.

## 5. Campaign (expectations, PK-Sim)

| Stage | Expected |
|---|---|
| S0 | PASS once the hepatic plasma clearance is entered |
| S1 | not achievable (no IV study): the literature clearance is an input, not a dataset |
| S2 | PASS: arm A's AUC and Cmax within 1.25-fold of observed after fitting absorption |
| S3 | PASS: the tablet's Weibull release (very rapid in the compendial media); no fed fit (no engine path) |
| S4 | PASS |
| S5 | arm B predicted with PK-Sim's high-fat meal: AUC ratio expected {fe['predicted_auc_ratio_range_pct'][0]}–{fe['predicted_auc_ratio_range_pct'][1]} %, Cmax ratio {fe['predicted_cmax_ratio_range_pct'][0]}–{fe['predicted_cmax_ratio_range_pct'][1]} % (observed {fe['observed']['cmax_ratio_pct']} % and {fe['observed']['auc_inf_ratio_pct']} %), tmax later by {fe['predicted_tmax_shift_h'][0]}–{fe['predicted_tmax_shift_h'][1]} h (observed {fe['observed']['tmax_shift_h']:+.2f} h) |
| S6 | PASS: sensitivity and prediction intervals of the internal studies; no template runs for APP-12 (the 5 mg fed prediction is a scenario a person adds) |
| S7 | package released, reproduction passed |

{fe['note']}.
"""


def _readme() -> str:
    return f"""# Project 2 — dapagliflozin 10 mg film-coated tablet: food effect (EMA)

**Application:** APP-12 food effect (partly supported today: fed studies are judged at S5 as their own group; the S3 fed
fit has no engine path yet) + APP-11 absorption and formulation.

**The client:** {SPONSOR} (invented) ran a fasted-versus-fed crossover ({STUDY}, 18 healthy adults, a standard high-fat,
high-calorie breakfast) with its dapagliflozin 10 mg tablet. It asks whether a PBPK/PBBM model predicts the food effect,
to support "with or without food" and a biowaiver of a fed study for a new 5 mg strength. CRO: {CRO} (invented).

**Upload:** `upload/{STUDY} food effect package.zip` (on Start, or in the Data room).

**What it tests:** a solvate's dose ("equivalent to 10 mg dapagliflozin"), meal timing (a pre-dose breakfast on the fed
arm only, lunch and dinner on both, durations that are not meal times), a discontinuation and a partial-meal exclusion by
the protocol's 90 % rule, a missed sample, a long semicolon CSV with decimal commas and times in minutes, codes defined only
in the protocol, a long NCA table with CDISC codes on actual times and the linear rule, a fed/fasted ratio the room's BE
code does not compute, an acidic pKa, Caco-2 with reference compounds, biorelevant solubility and media by convention,
particle size, a transposed dissolution layout, one content in Word and PDF, a scanned record (OCR), a PowerPoint deck, an
e-mail, and a literature clearance entered on Inputs.

**Expected results:** `expected/EXPECTED_RESULTS.md` (for a person), `expected/expected.json` (for the checker),
`expected/value_key.xlsx` (for the value scorer).

All data are synthetic, generated by `validation/generator/p2_dapagliflozin_food.py` (seed {SEED}) from dapagliflozin's
published PK. They are software test data, never a real study or a PBPK result.
"""
