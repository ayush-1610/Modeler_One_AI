"""Project 1: metformin hydrochloride 500 mg immediate-release tablets, a post-approval manufacturing site change, and a
virtual bioequivalence (VBE) question for the FDA (applications APP-11 absorption and formulation, APP-14 VBE: the
path the platform runs end to end today).

The client (an invented generic company) moved manufacture from site A to site B and ran a pilot fasted 2x2 crossover
BE study (24 subjects). It asks whether a PBBM-based VBE can support the change and a biowaiver for its other strengths.

What the delivery holds, as a sponsor's data package does: the technical request (Word), the CSR synopsis (PDF) with
the BE table, the plasma concentrations (Excel, wide, nominal times, BLQ as text) with the actual times on a second
sheet, the CRO's Phoenix NCA (CSV with a units row), the demographics listing (CSV, with the subjects' initials: personal
data), comparative dissolution in three media (Excel, 12 vessels), the Q1/Q2 composition (Word), the drug substance
summary (PDF: MW salt and base, pKa, log P, solubility as "> 300 mg/mL", a raw Caco-2 value), the bioanalytical summary
(Word), a scanned certificate of analysis (image-only PDF: OCR), and the sponsor's cover e-mail.

Planted on purpose (each is in the expected results): the dose is the salt's (500 mg hydrochloride = 389.9 mg base);
subject 014 withdrew after period 1; subject 007 vomited 1.2 h after the test tablet in period 2 and is excluded from
the BE analysis; one AUCinf in the Phoenix output is mistyped (+3 %); the protocol synopsis gives the test lot as
T-2317 where every other file says T-2311; "0.1 N HCl" names the pH 1.2 medium without stating its pH; the Caco-2 value
comes with no reference compounds; the demographics carry initials; the blood-to-plasma ratio is not given.

Truth: metformin's published population PK (F 0.55, CL 30 L/h, renal, unbound, t1/2 about 5 h), the test tablet
absorbing slightly faster (ka x 1.08) at the same extent: software test data, never a PBPK result.
"""

from __future__ import annotations

import math

import numpy as np
from lib import dissolution as diss
from lib import nca as nca_lib
from lib import pk
from lib import writers as w
from lib.project import Project

SEED = 101
STUDY = "HGL-MET-101"
SPONSOR = "Halvorsen Generics Ltd."
CRO = "Nordvik Clinical Research AB"
LAB = "Quantis Bioanalytics GmbH"
MW_SALT, MW_BASE = 165.62, 129.16
DOSE_SALT = 500.0
DOSE_BASE = round(DOSE_SALT * MW_BASE / MW_SALT, 1)            # 389.9 mg
LLOQ = 10.0                                                    # ng/mL
TIMES = [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 8, 10, 12, 16, 24]
TYPICAL = pk.Params(cl=30.0, v=92.0, q=9.0, v2=110.0, ka=0.55, tlag=0.25, f=0.55)
IIV = pk.Variability(cl=0.20, v=0.20, ka=0.35, tlag=0.30, f=0.12)
TEST_KA = 1.08                                                 # the site-B tablet absorbs a little faster
LOT_T, LOT_R, LOT_T_TYPO = "T-2311", "R-2207", "T-2317"
TEST_NAME = "Metformin Hydrochloride Tablets USP 500 mg (site B)"
REF_NAME = "Metformin Hydrochloride Tablets USP 500 mg (site A, commercial)"
DISS_TIMES = [5, 10, 15, 20, 30, 45, 60]
MEDIA = [("0.1 N HCl", 1.2), ("Acetate buffer pH 4.5", 4.5), ("Phosphate buffer pH 6.8", 6.8)]
VOMIT_SUBJECT, DROPOUT_SUBJECT, TYPO_SUBJECT = "007", "014", "011"


def _sequences(rng: np.random.Generator) -> dict[str, str]:
    seqs = ["TR"] * 12 + ["RT"] * 12
    rng.shuffle(seqs)
    out = {f"{i:03d}": s for i, s in enumerate(seqs, start=1)}
    if out[VOMIT_SUBJECT] == "TR":                             # 007 gets the test tablet in period 2: swap, still 12/12
        other = next(s for s, q in out.items() if q == "RT")
        out[VOMIT_SUBJECT], out[other] = "RT", "TR"
    return out


def build() -> Project:
    rng = np.random.default_rng(SEED)
    p = Project(slug="01-metformin-vbe", title="Metformin HCl IR tablet: site change, virtual bioequivalence (FDA)",
                delivery_name="HGL-MET-101 data package")
    seqs = _sequences(rng)
    subjects = sorted(seqs)

    # --- the study: each subject's own parameters, a period's own absorption, the assay ----------------------------
    demo = {}
    for s in subjects:
        sex = "F" if rng.random() < 0.42 else "M"
        weight = round(float(rng.normal(66 if sex == "F" else 80, 9)), 1)
        height = round(float(rng.normal(165 if sex == "F" else 178, 6)), 0)
        demo[s] = {"sex": sex, "age": int(rng.integers(19, 54)), "weight": weight, "height": height,
                   "race": rng.choice(["White", "White", "White", "Black or African American", "Asian"]),
                   "initials": "".join(chr(int(rng.integers(65, 91))) for _ in range(2))}
    profiles: dict[tuple[str, int], dict] = {}
    for s in subjects:
        base = pk.draw(TYPICAL, IIV, rng, cl=(demo[s]["weight"] / 75) ** 0.75)
        for period, trt in ((1, seqs[s][0]), (2, seqs[s][1])):
            if s == DROPOUT_SUBJECT and period == 2:
                continue
            ka = base.ka * math.exp(rng.normal(0, 0.20)) * (TEST_KA if trt == "T" else 1.0)
            f = min(1.0, base.f * math.exp(rng.normal(0, 0.09)))
            if s == VOMIT_SUBJECT and period == 2:
                f *= 0.55                                        # vomited 1.2 h after dosing
            par = pk.Params(cl=base.cl, v=base.v, q=base.q, v2=base.v2, ka=ka, tlag=base.tlag, f=f)
            actual = pk.actual_times(TIMES, rng)
            true = pk.concentrations(par, [pk.Dose(0, DOSE_BASE)], actual)
            meas = pk.observe(true, rng, prop_cv=0.08, lloq_ng_ml=LLOQ)
            profiles[(s, period)] = {"trt": trt, "actual": actual, "conc": meas}

    # --- the CRO's NCA (actual times, linear-up/log-down) and its one typing error ----------------------------------
    client_nca: dict[tuple[str, int], nca_lib.Nca] = {}
    true_nca: dict[tuple[str, int], nca_lib.Nca] = {}
    for key, prof in profiles.items():
        res = nca_lib.nca(prof["actual"], prof["conc"])
        true_nca[key] = res
        client_nca[key] = res
    typo_key = (TYPO_SUBJECT, 1)
    t = client_nca[typo_key]
    client_nca[typo_key] = nca_lib.Nca(t.cmax, t.tmax, t.auc_t, t.auc_inf * 1.03, t.t_half, t.lambda_z, t.n_lambda)

    be_set = [s for s in subjects if s not in (VOMIT_SUBJECT, DROPOUT_SUBJECT)]

    def be(source: dict, metric: str) -> nca_lib.Be:
        rows = []
        for s in be_set:
            tk = (s, 1) if profiles[(s, 1)]["trt"] == "T" else (s, 2)
            rk = (s, 2) if tk == (s, 1) else (s, 1)
            rows.append((seqs[s], getattr(source[tk], metric), getattr(source[rk], metric)))
        return nca_lib.crossover_be(rows)

    metrics = [("Cmax", "cmax"), ("AUC0-t", "auc_t"), ("AUC0-inf", "auc_inf")]
    be_csr = {name: be(client_nca, attr) for name, attr in metrics}
    be_true = {name: be(true_nca, attr) for name, attr in metrics}

    # --- files ------------------------------------------------------------------------------------------------------
    f_conc = p.add("Clinical/HGL-MET-101 plasma concentrations.xlsx", _concentrations_xlsx(subjects, seqs, profiles))
    f_nca = p.add("Clinical/HGL-MET-101 Phoenix NCA output.csv", _phoenix_csv(subjects, client_nca, profiles))
    p.add("Clinical/HGL-MET-101 demographics listing.csv", _demographics_csv(subjects, demo, seqs))
    f_csr = p.add("Clinical/HGL-MET-101 CSR synopsis.pdf", _csr_pdf(subjects, demo, be_csr, client_nca, profiles))
    p.add("Clinical/HGL-MET-101 protocol synopsis.docx", _protocol_docx())
    p.add("Bioanalytical/QB-2311 bioanalytical summary.docx", _bioanalytical_docx())
    diss_data = _dissolution(rng)
    f_diss = p.add("CMC/Comparative dissolution report site A vs site B.xlsx", _dissolution_xlsx(diss_data))
    p.add("CMC/Formulation composition Q1-Q2 comparison.docx", _composition_docx())
    p.add("CMC/Drug substance summary metformin hydrochloride.pdf", _substance_pdf())
    p.add("CMC/CoA T-2311 scanned.pdf", w.scanned_pdf([
        "Product: Metformin Hydrochloride Tablets USP 500 mg", "Batch: T-2311        Site: B (proposed)",
        "Manufactured: 2023-11-06      Expiry: 2025-11", "Assay: 99.4 % of label claim (limit 95.0-105.0 %)",
        "Dissolution (USP <711>, pH 6.8, 30 min): mean 98 % (Q = 80 %)", "Uniformity of dosage units: AV 3.1 (limit 15.0)",
        "Related substances: total 0.08 %", "Conclusion: complies with specification", "QA release: approved"],
        title="Certificate of Analysis", seed=SEED))
    p.add("Technical request - PBBM VBE for site change.docx", _proposal_docx())
    p.add("Cover e-mail.eml", w.email(
        "Ingrid Solberg <regulatory@halvorsen-generics.example>", "PBPK team <pbpk@modeler-one.example>",
        "HGL-MET-101: data package for the PBBM / VBE request",
        "Dear team,\n\nas discussed, please find the data package for our metformin site transfer (site A to site B).\n"
        "It contains the technical request, the CSR synopsis and the raw PK data of the pilot BE study HGL-MET-101,\n"
        "the CRO's Phoenix output, the comparative dissolution data in three media, the Q1/Q2 comparison, the drug\n"
        "substance summary and the CoA of the test batch.\n\nThe submission goes to the FDA (post-approval change).\n"
        "We do not have a blood-to-plasma ratio measured in house.\n\nKind regards,\nIngrid Solberg\nRegulatory Affairs",
        "Mon, 02 Nov 2026 09:12:00 +0100"))

    # --- the value key ----------------------------------------------------------------------------------------------
    for s in subjects:
        for period in (1, 2):
            prof = profiles.get((s, period))
            if prof is None:
                continue
            for t_nom, c in zip(TIMES, prof["conc"], strict=True):
                p.key(file=f_conc, where="Concentrations", study=STUDY, arm=prof["trt"], analyte="metformin",
                      matrix="plasma", subject=s, period=str(period), field="concentration", time=_num(t_nom), time_unit="h",
                      value="BLQ" if c is None else pk.fmt(c), unit="ng/mL")
            r = client_nca[(s, period)]
            for fld, v in (("pk.Cmax", pk.fmt(r.cmax)), ("pk.tmax", f"{r.tmax:.2f}"), ("pk.AUC_last", f"{r.auc_t:.1f}"),
                           ("pk.AUC_inf", f"{r.auc_inf:.1f}"), ("pk.t_half", f"{r.t_half:.2f}")):
                # the units as the export writes them (the scorer compares a PK unit's spelling: nothing converts)
                unit = {"pk.Cmax": "ng/mL", "pk.tmax": "hr", "pk.t_half": "hr"}.get(fld, "hr*ng/mL")
                # the NCA export names neither the analyte nor the matrix: the key states only what the file states
                p.key(file=f_nca, study=STUDY, arm=prof["trt"], subject=s, period=str(period), field=fld, value=v,
                      unit=unit)
    for name, res in be_csr.items():
        p.key(file=f_csr, where="1", study=STUDY,             # the BE table names no analyte or matrix
              field=f"relation.test_vs_reference.{_pk_field(name)}", value=f"{res.gmr:.2f}", unit="%")
    for medium, ph in MEDIA:
        for product, batch, key in ((TEST_NAME, LOT_T, "T"), (REF_NAME, LOT_R, "R")):
            m = diss.mean(diss_data[(medium, key)])
            for t_min, v in zip(DISS_TIMES, m, strict=True):
                p.key(file=f_diss, where=_sheet_of(medium), product=product, batch=batch, conditions=f"medium={medium}",
                      field="percent_dissolved", time=str(t_min), time_unit="min", value=f"{v:.1f}", unit="%",
                      statistic="mean", n="12")
    p.studies.append({"study": STUDY, "names": "Study HGL-MET-101;HGL MET 101;HGLMET101", "population": "healthy",
                      "route": "oral", "food_state": "fasted", "application": "VBE"})

    p.expected = _expected(subjects, be_set, be_true, be_csr, true_nca, client_nca, diss_data)
    p.expected_md = _expected_md(p.expected)
    p.readme_md = _readme()
    return p


# --- helpers ----------------------------------------------------------------------------------------------------------


def _num(t: float) -> str:
    return f"{t:g}"


def _pk_field(name: str) -> str:
    return {"Cmax": "Cmax", "AUC0-t": "AUC_last", "AUC0-inf": "AUC_inf"}[name]


def _sheet_of(medium: str) -> str:
    return {"0.1 N HCl": "pH 1.2", "Acetate buffer pH 4.5": "pH 4.5", "Phosphate buffer pH 6.8": "pH 6.8"}[medium]


def _concentrations_xlsx(subjects, seqs, profiles) -> bytes:
    head = ["Subject", "Sequence", "Period", "Treatment", *[_num(t) for t in TIMES]]
    rows = [[f"Study {STUDY}: metformin plasma concentrations (ng/mL), nominal sampling times (h)"], [],
            ["", "", "", "", "Nominal time post-dose (h)"], head]
    act = [[f"Study {STUDY}: actual sampling times (h after dosing)"], [], head]
    for s in subjects:
        for period in (1, 2):
            prof = profiles.get((s, period))
            if prof is None:
                continue
            rows.append([s, seqs[s], period, prof["trt"], *["BLQ" if c is None else c for c in prof["conc"]]])
            act.append([s, seqs[s], period, prof["trt"], *prof["actual"]])
    rows += [[], ["BLQ: below the lower limit of quantification (10.0 ng/mL). T = test (site B), R = reference (site A)."],
             [f"Subject {DROPOUT_SUBJECT} withdrew consent after period 1 (no period 2 samples)."]]
    last = chr(ord("A") + len(head) - 1)
    return (w.Book()
            .sheet("Concentrations", rows, merge=[f"A1:{last}1", f"E3:{last}3"], bold_rows=[1, 4])
            .sheet("Actual times", act, merge=[f"A1:{last}1"], bold_rows=[1, 3])
            .xlsx())


def _phoenix_csv(subjects, client_nca, profiles) -> bytes:
    rows = [["Subject", "Period", "Treatment", "Cmax", "Tmax", "AUClast", "AUCINF_obs", "Lambda_z", "HL_Lambda_z",
             "No_points_lambda_z"],
            ["", "", "", "ng/mL", "hr", "hr*ng/mL", "hr*ng/mL", "1/hr", "hr", ""]]
    for s in subjects:
        for period in (1, 2):
            if (s, period) not in client_nca:
                continue
            r = client_nca[(s, period)]
            rows.append([s, period, profiles[(s, period)]["trt"], pk.fmt(r.cmax), f"{r.tmax:.2f}", f"{r.auc_t:.1f}",
                         f"{r.auc_inf:.1f}", f"{r.lambda_z:.4f}", f"{r.t_half:.2f}", r.n_lambda])
    return w.delimited(rows)


def _demographics_csv(subjects, demo, seqs) -> bytes:
    rows = [["SUBJID", "INITIALS", "AGE", "SEX", "RACE", "WEIGHT_KG", "HEIGHT_CM", "BMI", "SEQUENCE", "COMPLETED"]]
    for s in subjects:
        d = demo[s]
        bmi = round(d["weight"] / (d["height"] / 100) ** 2, 1)
        rows.append([s, d["initials"], d["age"], d["sex"], d["race"], d["weight"], int(d["height"]), bmi, seqs[s],
                     "N" if s == DROPOUT_SUBJECT else "Y"])
    return w.delimited(rows)


def _csr_pdf(subjects, demo, be_csr, client_nca, profiles) -> bytes:
    n_f = sum(1 for s in subjects if demo[s]["sex"] == "F")
    ages = [demo[s]["age"] for s in subjects]
    weights = [demo[s]["weight"] for s in subjects]

    def gm(trt, attr):
        vals = [getattr(client_nca[k], attr) for k, prof in profiles.items()
                if prof["trt"] == trt and k[0] not in (VOMIT_SUBJECT, DROPOUT_SUBJECT)]
        return nca_lib.geomean(vals)

    d = w.Doc(f"Clinical Study Report Synopsis: {STUDY}", header=f"{SPONSOR}  |  {STUDY}  |  Confidential")
    d.kv([("Title", ("An open-label, randomised, single-dose, two-period, two-sequence crossover study of the "
                    "bioequivalence of two metformin hydrochloride 500 mg tablet formulations in healthy adults under "
                    "fasting conditions")),
          ("Sponsor", SPONSOR), ("CRO", CRO), ("Study period", "14 Sep 2026 to 02 Oct 2026"),
          ("Treatments", f"T: {TEST_NAME}, batch {LOT_T}. R: {REF_NAME}, batch {LOT_R}."),
          ("Dose", ("One tablet of 500 mg metformin hydrochloride (equivalent to 390 mg metformin) with 240 mL of water "
                   "after an overnight fast of at least 10 hours; standardised lunch 4 h and dinner 10 h after dosing.")),
          ("Washout", "7 days"),
          ("Subjects", (f"24 healthy adults randomised and dosed ({n_f} female, {24 - n_f} male); age {min(ages)}-{max(ages)} "
                       f"years (mean {np.mean(ages):.1f}); body weight mean {np.mean(weights):.1f} kg.")),
          ("Disposition", (f"23 completed both periods. Subject {DROPOUT_SUBJECT} withdrew consent after period 1. "
                          f"Subject {VOMIT_SUBJECT} vomited 1.2 h after dosing in period 2 (test) and was excluded from "
                          "the statistical analysis as pre-specified (vomiting within twice the median tmax).")),
          ("PK population", "22 subjects with evaluable profiles in both periods."),
          ("Sampling", "Pre-dose and 0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 8, 10, 12, 16 and 24 h after dosing."),
          ("Bioanalysis", f"Validated LC-MS/MS method ({LAB}); LLOQ 10.0 ng/mL in human K2EDTA plasma."),
          ("PK methods", ("Non-compartmental analysis (Phoenix WinNonlin 8.3), actual sampling times, linear-up/log-down "
                         "trapezoidal rule; concentrations below the LLOQ before the first quantifiable one set to zero, "
                         "later ones excluded."))])
    d.h("Pharmacokinetic results (geometric means, PK population, n = 22)", 2)
    d.table(["Parameter", "Test (T)", "Reference (R)"],
            [["Cmax (ng/mL)", f"{gm('T', 'cmax'):.1f}", f"{gm('R', 'cmax'):.1f}"],
             ["AUC0-t (h*ng/mL)", f"{gm('T', 'auc_t'):.0f}", f"{gm('R', 'auc_t'):.0f}"],
             ["AUC0-inf (h*ng/mL)", f"{gm('T', 'auc_inf'):.0f}", f"{gm('R', 'auc_inf'):.0f}"]])
    d.h("Statistical analysis of bioequivalence (ANOVA on ln-transformed data, n = 22)", 2)
    d.table(["Parameter", "Ratio T/R (%)", "90 % CI lower (%)", "90 % CI upper (%)", "Intra-subject CV (%)"],
            [[name, f"{r.gmr:.2f}", f"{r.ci_low:.2f}", f"{r.ci_high:.2f}", f"{r.cv_w:.1f}"] for name, r in be_csr.items()])
    d.p("Conclusion: the 90 % confidence intervals of the test/reference ratios of Cmax, AUC0-t and AUC0-inf lie within "
        "the acceptance range of 80.00-125.00 %. The two formulations are bioequivalent under fasting conditions.")
    d.p("Safety: the most frequent adverse events were mild gastrointestinal events (nausea, diarrhoea). No serious "
        "adverse event occurred.")
    return d.pdf()


def _protocol_docx() -> bytes:
    d = w.Doc(f"Protocol synopsis {STUDY} (version 2.0, 21 Jul 2026)", header=SPONSOR)
    d.kv([("Objective", ("To compare the rate and extent of absorption of metformin from the site-B tablet (test) with "
                        "the commercial site-A tablet (reference) after a single oral dose under fasting conditions.")),
          ("Design", "Open-label, randomised, single-dose, two-period, two-sequence crossover; washout 7 days."),
          ("Investigational products", f"Test: {TEST_NAME}, batch {LOT_T_TYPO}. Reference: {REF_NAME}, batch {LOT_R}."),
          ("Population", "24 healthy male and female adults, 18-55 years, BMI 18.5-30.0 kg/m2."),
          ("Administration", ("500 mg metformin hydrochloride with 240 mL water after an overnight fast (10 h); no food "
                             "until 4 h after dosing.")),
          ("Exclusion from analysis", ("Subjects who vomit within twice the median tmax of the reference product are "
                                      "excluded from the statistical analysis.")),
          ("Bioequivalence criteria", ("90 % CI of the geometric mean ratios of Cmax, AUC0-t and AUC0-inf within "
                                      "80.00-125.00 %."))])
    return d.docx()


def _bioanalytical_docx() -> bytes:
    d = w.Doc("Bioanalytical summary: determination of metformin in human plasma (study QB-2311)", header=LAB)
    d.kv([("Method", "Protein precipitation, HILIC LC-MS/MS, metformin-d6 as internal standard"),
          ("Matrix", "Human plasma (K2EDTA)"), ("Calibration range", "10.0-2500 ng/mL"),
          ("LLOQ", "10.0 ng/mL"), ("Samples analysed", "752 (study HGL-MET-101)"),
          ("Incurred sample reanalysis", "76 samples, 97.4 % within 20 %")])
    d.table(["QC level", "Nominal (ng/mL)", "Accuracy (%)", "Precision (CV %)"],
            [["LLOQ", "10.0", "103.1", "6.8"], ["Low", "30.0", "98.7", "4.2"], ["Mid", "800", "101.2", "3.1"],
             ["High", "2000", "99.5", "2.7"]], caption="Inter-run QC performance")
    return d.docx()


def _dissolution(rng) -> dict:
    out = {}
    for medium, ph in MEDIA:
        slow = {1.2: 1.0, 4.5: 1.05, 6.8: 1.1}[ph]
        out[(medium, "T")] = diss.vessels(diss.Weibull(td=5.3 * slow, beta=1.15), DISS_TIMES, 12, rng)
        out[(medium, "R")] = diss.vessels(diss.Weibull(td=6.2 * slow, beta=1.10), DISS_TIMES, 12, rng)
    return out


def _dissolution_xlsx(data) -> bytes:
    book = w.Book()
    for medium, ph in MEDIA:
        rows = [[f"Comparative dissolution: {medium}"],
                ["Apparatus: USP 2 (paddle), 50 rpm, 900 mL, 37.0 +/- 0.5 C; % of label claim dissolved"], []]
        for key, name, lot in (("T", TEST_NAME, LOT_T), ("R", REF_NAME, LOT_R)):
            rows += [[f"{name}, batch {lot}"], ["Vessel", *[f"{t} min" for t in DISS_TIMES]]]
            for i, v in enumerate(data[(medium, key)], start=1):
                rows.append([i, *v])
            rows.append(["Mean", *diss.mean(data[(medium, key)])])
            rows.append(["SD", *diss.sd(data[(medium, key)])])
            rows.append([])
        book.sheet(_sheet_of(medium), rows, merge=["A1:H1", "A2:H2"], bold_rows=[1])
    return book.xlsx()


def _composition_docx() -> bytes:
    d = w.Doc("Qualitative and quantitative composition: site A vs site B tablets", header=SPONSOR)
    d.table(["Component", "Function", "Site A (reference) mg/tablet", "Site B (test) mg/tablet"],
            [["Metformin hydrochloride", "Active substance", "500.0", "500.0"],
             ["Povidone K30", "Binder", "20.0", "-"], ["Hypromellose 2910 (5 mPa.s)", "Binder", "-", "18.0"],
             ["Microcrystalline cellulose PH 102", "Filler", "42.5", "45.0"],
             ["Magnesium stearate", "Lubricant", "2.5", "2.5"], ["Colloidal silicon dioxide", "Glidant", "-", "1.5"],
             ["Opadry II white (film coat)", "Coating", "15.0", "15.0"],
             ["Total (film-coated tablet)", "", "580.0", "582.0"]], caption="Table 1. Composition per tablet")
    d.p("The binder changes from povidone K30 (site A) to hypromellose 2910 (site B); the filler and glidant are adjusted "
        "for the new granulation line. The active substance supplier is unchanged.")
    return d.docx()


def _substance_pdf() -> bytes:
    d = w.Doc("Drug substance summary: metformin hydrochloride", header=f"{SPONSOR}  |  Module 3.2.S summary")
    d.kv([("INN", "Metformin hydrochloride (1,1-dimethylbiguanide hydrochloride)"),
          ("Molecular weight", f"{MW_SALT} g/mol (hydrochloride); {MW_BASE} g/mol (free base)"),
          ("pKa", "12.4 (strongly basic biguanide); a second pKa of 2.8"),
          ("log P (octanol/water)", "-1.43"),
          ("Plasma protein binding", "Negligible; fraction unbound 1.0"),
          ("BCS class", "III (high solubility, low permeability)"),
          ("Caco-2 permeability", "Papp (A to B) 0.6 x 10^-6 cm/s at 100 uM (reference compounds not reported)"),
          ("Elimination", ("Excreted unchanged in urine (about 90 % of the absorbed dose); renal clearance about "
                          "510 mL/min (active tubular secretion); not metabolised")),
          ("Plasma half-life", "About 6.2 h")])
    d.table(["Medium (37 C)", "Solubility (mg/mL)"],
            [["Water", "350"], ["0.1 N HCl", "> 300"], ["Acetate buffer pH 4.5", "> 300"], ["Phosphate buffer pH 6.8", "> 300"]],
            caption="Table 2. Equilibrium solubility of metformin hydrochloride")
    return d.pdf()


def _proposal_docx() -> bytes:
    d = w.Doc("Technical request: PBBM and virtual bioequivalence for the metformin site transfer", header=SPONSOR)
    d.h("1. Background", 1)
    d.p("Halvorsen Generics manufactures metformin hydrochloride 500 mg immediate-release tablets at site A. Manufacture "
        "moves to site B with a changed binder (hypromellose instead of povidone). A pilot fasted crossover BE study "
        f"({STUDY}, n = 24) compared the site-B tablet (test) with the commercial site-A tablet (reference).")
    d.h("2. Question", 1)
    d.p("Does the site-B tablet perform like the site-A reference tablet in vivo, and can a physiologically based "
        "biopharmaceutics model (PBBM) with a virtual bioequivalence (VBE) simulation support the post-approval change "
        "and a biowaiver for the 850 mg and 1000 mg strengths?")
    d.h("3. Context of use", 1)
    d.p("A virtual bioequivalence assessment of the site-B tablet against the site-A tablet, in healthy adults under "
        "fasting conditions, to support a post-approval change submitted to the FDA.")
    d.h("4. What we ask for", 1)
    d.bullets(["A PBBM of metformin verified against the HGL-MET-101 data",
               "A virtual BE trial (test vs reference) with its probability of success",
               "A model analysis plan and a report suitable for the FDA"])
    d.h("5. Data provided", 1)
    d.p("The CSR synopsis and the raw PK data of HGL-MET-101, the CRO's NCA output, comparative dissolution in three "
        "media, the Q1/Q2 comparison, the drug substance summary and the certificate of analysis of the test batch.")
    return d.docx()


# --- expected results -------------------------------------------------------------------------------------------------


def _expected(subjects, be_set, be_true, be_csr, true_nca, client_nca, diss_data) -> dict:
    f2s = {}
    for medium, _ph in MEDIA:
        val, why = diss.f2(diss.mean(diss_data[(medium, "T")]), diss.mean(diss_data[(medium, "R")]), DISS_TIMES)
        f2s[medium] = {"f2": val, "note": why}
    typo = client_nca[(TYPO_SUBJECT, 1)]
    return {
        "schema": "validation-expected/1",
        "project": "01-metformin-vbe",
        "drug": "metformin hydrochloride",
        "applications": ["APP-11 absorption and formulation", "APP-14 virtual bioequivalence"],
        "support_today": {"APP-11": "campaign", "APP-14": "runs"},
        "dataroom": {
            "files": {"count": 12, "read": 11, "unsupported": ["Cover e-mail.eml"], "needs_ocr": ["CMC/CoA T-2311 scanned.pdf"]},
            "question": {"products": [[TEST_NAME, "test"], [REF_NAME, "reference"]], "regulator": "FDA",
                         "approach": "PBBM / VBE", "application_choice": "pbbm_bridging_vbe"},
            "studies": [{
                "id": STUDY, "design": "two-period crossover", "route": "oral", "food": "fasted",
                "arms": [["T", "test"], ["R", "reference"]],
                "sets": {"dosed": 24, "completed": 23, "client_statistical": 22},
                "excluded": {DROPOUT_SUBJECT: "withdrew after period 1", VOMIT_SUBJECT: "vomited 1.2 h after dosing, period 2"},
                "lloq_ng_ml": LLOQ, "analyte": "metformin", "matrix": "plasma",
                "nca_reproduction": {"settings": {"integration": "linear-up/log-down", "time_basis": "actual"},
                                     "not_reproduced": [{"subject": TYPO_SUBJECT, "period": 1, "metric": "AUC0-inf",
                                                         "client": round(typo.auc_inf, 1),
                                                         "true": round(true_nca[(TYPO_SUBJECT, 1)].auc_inf, 1)}]},
                "be_by_code": {k: {"gmr": round(v.gmr, 2), "ci": [round(v.ci_low, 2), round(v.ci_high, 2)],
                                   "cv_w": round(v.cv_w, 1), "n": v.n} for k, v in be_true.items()},
                "be_csr": {k: {"gmr": round(v.gmr, 2), "ci": [round(v.ci_low, 2), round(v.ci_high, 2)], "cv_w": round(v.cv_w, 1)}
                           for k, v in be_csr.items()},
                "be_csr_reproduced_within_pp": 0.5,
                "dose_card": {"as_written": "500 mg metformin hydrochloride", "basis": "salt",
                              "free_base_mg": DOSE_BASE, "pksim_input_dose_mg": DOSE_BASE},
            }],
            "dissolution": {"profiles": 6, "f2": f2s, "medium_by_convention": {"0.1 N HCl": 1.2}},
            "solubility": [{"medium": "water", "mg_ml": 350.0}, {"medium": "0.1 N HCl", "mg_ml": "> 300"},
                           {"medium": "pH 4.5", "mg_ml": "> 300"}, {"medium": "pH 6.8", "mg_ml": "> 300"}],
            "substance": {"mw_salt": MW_SALT, "mw_base": MW_BASE, "pka": 12.4, "logp": -1.43, "fu": 1.0},
            "problems_expected": ["PERSONAL_DATA", "LOT_CONFLICT", "NCA value not reproduced (subject 011 P1 AUC0-inf)",
                                  "permeability: raw Caco-2 without reference compounds"],
            "requests_expected": ["blood-to-plasma ratio", "permeability with reference compounds (or labelled fitted)"],
            "send_blocked_before_decisions": True, "send_blocked_after_decisions": False,
        },
        "start": {"qoi.applications": ["APP-11 absorption and formulation", "APP-14 virtual bioequivalence"],
                  "proj.agencies": ["FDA"], "scope.formulation_types": ["ir_tablet"],
                  "scenarios": [{"route": "oral", "food_state": "fasted", "dose": "500 mg"}]},
        "inputs": {
            "missing_after_send": ["an elimination pathway"],
            "enter": [{"target": "elim.renal.gfr_fraction", "value": 4.25, "unit": "",
                       "why": "renal clearance 510 mL/min / (fu 1.0 x GFR 120 mL/min): filtration plus tubular secretion"}],
        },
        "plan": {"applications_pinned": ["vbe-crossover"], "food_effect_in_question": False,
                 "roles_note": "two arms of one oral study: one trains S2 (absorption), the other validates (S4)",
                 "limitations_contain": ["No IV-SD study", "single dose level", "Data room decision"],
                 "vbe_suggested": {"test_formulation": "site B tablet", "reference_formulation": "site A tablet",
                                   "observed_be_from_room": True}},
        "campaign": {
            "engine": "PK-Sim on the server; expectations, to be confirmed by the first run",
            "stages": {"S0": "PASS", "S1": "not achievable: no IV study (distribution and clearance from oral data)",
                       "S2": "PASS (AUC and Cmax within 1.25-fold of observed after fitting absorption)",
                       "S3": "PASS (Weibull release of each tablet from its dissolution)", "S4": "PASS",
                       "S5": "not achievable: no external study", "S6": "VBE runs",
                       "S7": "package with reproduction passed"},
            "vbe": {"cmax_gmr_range_pct": [93, 108], "auc_gmr_range_pct": [94, 106], "pos_at_least": 0.8,
                    "validation": "VALIDATED: the observed GMRs fall within the simulated trials' 5-95 %"},
        },
    }


def _expected_md(e: dict) -> str:
    s = e["dataroom"]["studies"][0]
    be_lines = "\n".join(f"| {k} | {v['gmr']} | {v['ci'][0]} – {v['ci'][1]} | {v['cv_w']} |" for k, v in s["be_by_code"].items())
    csr_lines = "\n".join(f"| {k} | {v['gmr']} | {v['ci'][0]} – {v['ci'][1]} |" for k, v in s["be_csr"].items())
    f2 = "\n".join(f"| {m} | {v['f2'] if v['f2'] is not None else '—'} | {v['note']} |" for m, v in e["dataroom"]["dissolution"]["f2"].items())
    nr = s["nca_reproduction"]["not_reproduced"][0]
    return f"""# Project 1 — expected results (metformin HCl, site change, VBE)

Every value below is true **by construction**: the generator wrote the files from it. The campaign section holds
**expectations** to confirm on the first PK-Sim run; after an approved run, its numbers become this project's
regression baseline.

Score the Data room automatically on the server:

```bash
uv run python -m modeler_project.value_score --root ~/modeler-data/read-root --project <project id> --key validation/projects/01-metformin-vbe/expected/value_key.xlsx --source dataroom --tolerance 0.001
```

and every stage with the checker:

```bash
uv run python validation/check_project.py --project <project id> --expected validation/projects/01-metformin-vbe/expected/expected.json
```

## 1. Data room

| What | Expected |
|---|---|
| Files | 12 delivered: 11 read (the scanned CoA by OCR); the cover e-mail (.eml) **unsupported**, and the room asks for its attachments instead |
| Question card | products: site-B tablet = **test**, site-A tablet = **reference**; regulator **FDA**; approach PBBM / VBE |
| Applications decision | suggested **PBBM, bridging and virtual BE** (APP-11 + APP-14) |
| Study {s['id']} | 2x2 crossover, oral, fasted; arms **T = test**, **R = reference** |
| Analysis sets | dosed **24**, completed **23**, the CSR's statistical set **22** |
| Excluded | **014** withdrew after period 1; **007** vomited 1.2 h after the test tablet (period 2) |
| LLOQ / analyte / matrix | 10.0 ng/mL / metformin / plasma |
| Client's NCA | found as linear-up/log-down on actual times; **one value not reproduced**: subject {nr['subject']} period 1 AUC0-inf (client {nr['client']}, the data give {nr['true']}: a +3 % typing error) |
| Dose card | 500 mg is the **hydrochloride**: PK-Sim's dose is the free base, **{s['dose_card']['free_base_mg']} mg** |

BE computed by code from the concentrations (n = 22):

| Metric | GMR (%) | 90 % CI (%) | CVw (%) |
|---|---|---|---|
{be_lines}

The CSR's table (from the CRO's NCA, the typing error included); the room must say **reproduced within 0.5 pp**:

| Metric | GMR (%) | 90 % CI (%) |
|---|---|---|
{csr_lines}

Dissolution: 6 profiles (2 tablets x 3 media, 12 vessels); "0.1 N HCl" is pH 1.2 **by convention, not stated**.

| Medium | f2 | Why |
|---|---|---|
{f2}

Drug substance: MW 165.62 (HCl) and 129.16 (base); pKa 12.4; log P −1.43; fu 1.0; solubility water 350 mg/mL and
"> 300 mg/mL" (a lower bound) at pH 1.2, 4.5 and 6.8.

Problems the room must raise: **PERSONAL_DATA** (initials in the demographics listing), **LOT_CONFLICT** (the protocol
synopsis writes T-2317, every other file T-2311), the NCA value above, and the permeability guard (a raw Caco-2 value
with no reference compounds is never PK-Sim's permeability).

Data requests expected: the **blood-to-plasma ratio** (the cover e-mail says it was never measured) and permeability
with reference compounds (or the value labelled fitted).

"Send to the model" is blocked until the decisions are taken, then not blocked.

## 2. Start

Drafted from the room: applications APP-11 + APP-14; agency FDA; formulation type IR tablet; scenario oral, fasted,
500 mg.

## 3. Inputs

After the send, the only compound value still missing is **an elimination pathway**. Enter
`elim.renal.gfr_fraction = 4.25` (renal clearance 510 mL/min divided by fu 1.0 x GFR 120 mL/min: filtration plus
active secretion), source: the drug substance summary.

## 4. Review & sign

- The **vbe-crossover** application is pinned; food effect is **not** in question.
- The VBE panel suggests TEST = the site-B tablet, reference = the site-A tablet, and the observed BE from the room.
- Limitations include "No IV-SD study", the single dose level, and the room's decisions.
- Give what is never defaulted: intra-subject variability (e.g. `Organism|Lumen|Stomach|Gastric emptying time`, CV
  30 %, source: the literature you cite), 24 subjects per trial, 100 trials, a seed, a PoS threshold of 0.8.

## 5. Campaign (expectations, PK-Sim)

| Stage | Expected |
|---|---|
| S0 | PASS |
| S1 | not achievable (no IV study): distribution and clearance identified from oral data |
| S2 | PASS: AUC and Cmax within 1.25-fold of observed after fitting absorption |
| S3 | PASS: each tablet's Weibull release from its dissolution |
| S4 | PASS |
| S5 | not achievable (no external study) |
| S6 | VBE: Cmax GMR 93–108 %, AUC GMR 94–106 %, PoS ≥ 0.8; **VALIDATED** (observed GMRs inside the simulated 5–95 %) |
| S7 | package released, reproduction passed |
"""


def _readme() -> str:
    return f"""# Project 1 — metformin HCl 500 mg IR tablet: site change, virtual bioequivalence (FDA)

**Application:** APP-11 absorption and formulation + APP-14 virtual bioequivalence: the path the platform runs end to
end today.

**The client:** {SPONSOR} (invented) moved manufacture of its metformin tablets from site A to site B and ran a pilot
fasted 2x2 crossover BE study ({STUDY}, 24 subjects). It asks for a PBBM and a VBE to support the change.

**Upload:** `upload/HGL-MET-101 data package.zip` (on Start, or in the Data room).

**What it tests:** a salt dose (hydrochloride vs base), a dropout and a vomiting exclusion, a mistyped NCA value, a lot
number that disagrees between files, a medium named only by convention, solubility bounds, a raw Caco-2 value, personal
data in a listing, a scanned certificate of analysis (OCR), Excel, CSV, Word, PDF and e-mail formats, the BE statistics
by code against the CSR, and the VBE design from the room.

**Expected results:** `expected/EXPECTED_RESULTS.md` (for a person), `expected/expected.json` (for the checker),
`expected/value_key.xlsx` (for the value scorer).

All data are synthetic, generated by `validation/generator/p1_metformin_vbe.py` (seed {SEED}) from metformin's published
population PK. They are software test data, never a real study or a PBPK result.
"""
