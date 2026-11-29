"""Project 4: voriconazole IV and oral in genotyped Japanese men, CYP2C19 pharmacogenomics and the dosing regimen, for the
PMDA (applications APP-01 model build, APP-05 pharmacogenomics, APP-18 dose and regimen: the last two end as
acknowledged MAP limitations, since S6 simulates neither a genotype nor a prediction regimen today).

The client (an invented Japanese sponsor) ran two studies in healthy Japanese men genotyped for CYP2C19: SKP-VRC-201, a
single-dose crossover of a 2-h IV infusion and an oral tablet (6 extensive, 6 intermediate and 4 poor metabolisers),
and SKP-VRC-202, a multiple-dose oral study (400 mg q12h on day 1, then 200 mg q12h to day 7; 4 + 4 + 4). It asks for
a PBPK model and the exposure of poor metabolisers at the approved regimens, to support a genotype-guided dose.

What the delivery holds, as a Japanese sponsor's TLF-style transfer does: the technical proposal (Word), both protocol
synopses (PDF), the SD study's concentrations as a PDF listing over four pages ("ND" for BLQ, nominal times across),
the MD study's troughs (days down) and day-7 profile (times across) in Excel, the genotyping results (Excel, with the
lab's sample barcodes and DNA concentrations the modeller does not need), the demographics of each study (CSV), the
CRO's NCA by subject (Excel, a sheet per route) and the CSR synopsis's summary by genotype group (PDF), the drug
substance summary (PDF), the tablet batch's dissolution (Excel, one product) and the genotyping lab's signed summary
page as a scan (image-only PDF: OCR).

Planted on purpose (each is in the expected results): a multiple-dose study the room must not send; an IV arm the
room cannot send (oral only); a genotype the room has no dimension for (each arm's mean pools EM, IM and PM); "ND"
written for below the LLOQ (a default missing-sample marker); trough samples at their day's nominal 0 h; AUC0-inf
cells with a footnote mark ("*": AUC%extrap > 20 %, the PMs); one subject whose phenotype the genotyping workbook
mistypes (*1/*3 called PM; every other file says IM); CYP2C19 named in the question (the room's phrase table reads
it as a DDI); the CYP kinetics given only qualitatively; the blood-to-plasma ratio not measured; "0.1 N HCl" with no
pH; the N-oxide not measured; a regimen asked about (300 mg loading) that is not the one studied (400 mg loading).

Truth: voriconazole's published nonlinear PK, two compartments (about 2.1 L/kg), one Michaelis-Menten pathway for
CYP2C19 (Km 1.22 mg/L = 3.5 µmol/l; Vmax EM 22 mg/h, IM half, PM none) and a linear CYP3A4/2C9 clearance (4.7 L/h);
oral F 0.96 (EM) to 0.99 (PM): software test data, never a PBPK result.
"""

from __future__ import annotations

import io
import math
import re
import statistics
from dataclasses import replace

import numpy as np
from lib import dissolution as diss
from lib import nca as nca_lib
from lib import pk
from lib import writers as w
from lib.project import Project

SEED = 404
SLUG = "04-voriconazole-pgx"
SD_STUDY, MD_STUDY = "SKP-VRC-201", "SKP-VRC-202"
SPONSOR = "Sakurajima Pharmaceutical Co., Ltd."
CRO = "Kirigaoka Clinical Research K.K."
LAB = "Nagisa Bioanalytical Laboratories K.K."
GENO_LAB = "Hoshizora Genomics Laboratory K.K."
IV_NAME = "Voriconazole for Intravenous Infusion 200 mg 'SKP'"
TAB_NAME = "Voriconazole Tablets 200 mg 'SKP'"
LOT_IV, LOT_TAB = "VI-2405", "VT-2408"
MW, PKA, LOGP, FU, BP = 349.31, 1.76, 1.8, 0.42, 1.0
SOLUBILITY = [("Water (pH not stated)", None, 0.71), ("0.1 N HCl", 1.2, 2.9), ("Acetate buffer pH 4.5", 4.5, 0.72),
              ("Phosphate buffer pH 6.8", 6.8, 0.70)]
LLOQ = 0.010                                                   # µg/mL (LC-MS/MS)
SD_TIMES = [0, 0.5, 1, 1.5, 2, 2.5, 3, 4, 6, 8, 12, 24, 36, 48]
MD_TIMES = [0, 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 24, 36]           # after the last dose (day 7, 08:00)
TROUGH_DAYS = (2, 3, 4, 5, 6, 7)
DOSE = 200.0                                                   # mg, the SD study's dose by either route
INFUSION_H = 2.0
WASHOUT_H = 168.0
# SKP-VRC-202: 400 mg q12h on day 1, then 200 mg q12h on days 2-7, the last dose on day 7 at 08:00 (13 doses)
REGIMEN = (pk.Dose(0, 400.0), pk.Dose(12, 400.0), *(pk.Dose(24 + 12 * i, 200.0) for i in range(11)))
LAST_DOSE_H = 144.0
REF_WEIGHT = 63.0                                              # kg, the typical Japanese man the values are for
TYPICAL = pk.Params(cl=4.7, v=70.0, q=22.0, v2=65.0, ka=1.1, tlag=0.25, f=0.96, vmax=22.0, km=1.22)
PHENOTYPES = {"EM": (1.0, 0.96), "IM": (0.5, 0.98), "PM": (0.0, 0.99)}   # CYP2C19 Vmax fraction, oral F
PHENOTYPE_WORDS = {"EM": "extensive metaboliser", "IM": "intermediate metaboliser", "PM": "poor metaboliser"}
IIV = pk.Variability(cl=0.30, v=0.20, ka=0.45, tlag=0.30, f=0.03, vmax=0.35)
DIPLOTYPES = {SD_STUDY: {"EM": ["*1/*1"] * 6, "IM": ["*1/*2"] * 4 + ["*1/*3"] * 2, "PM": ["*2/*2", "*2/*2", "*2/*3", "*3/*3"]},
              MD_STUDY: {"EM": ["*1/*1"] * 4, "IM": ["*1/*2", "*1/*2", "*1/*3", "*1/*3"],
                         "PM": ["*2/*2", "*2/*2", "*2/*3", "*3/*3"]}}
SUBJECTS_PER_PAGE = 4                                          # the listing: 4 subjects (8 rows) a page, 4 pages
DISS_TIMES = [5, 10, 15, 20, 30, 45, 60]
EXTRAP_MAX = 20.0                                              # % the CRO's footnote (and the room's flag) uses
# the OSP library's published voriconazole model (services/engine-worker/golden/fixtures/Voriconazole-Model.json):
# process rCYP450_MM, "In vitro Vmax/recombinant enzyme" (pmol/min/pmol rec. enzyme) and "Km" (µmol/l)
OSP_KINETICS = {"CYP2C19": (1.19, 3.5, "Bhara et al 2011"), "CYP3A4": (2.12, 15.0, "VM 2.12 KM 15")}

# since 2026-11-29 (FINDINGS G1, R8): the IV arm is sent as an IV infusion; but each study's mean pools EM, IM and PM, so
# the room holds both studies back (code GENOTYPE_GROUPS), the multiple-dose rule behind it for the second
SEND_HELD_GENOTYPE = ("{study}: the files describe genotype groups (…): the room does not keep such groups, and one mean "
                      "over them would be sent as a healthy study and fitted. Not sent from here yet: enter each group's "
                      "data on Inputs (it is classed apart there, never fitted)")


def build() -> Project:
    rng = np.random.default_rng(SEED)
    p = Project(slug=SLUG, title="Voriconazole IV and oral: CYP2C19 genotypes and dosing regimen (PMDA)",
                delivery_name="SKP-VRC-201 202 data transfer")

    # --- who was studied: genotype, phenotype, sequence, demographics ------------------------------------------------
    info: dict[str, dict] = {}
    for study, first in ((SD_STUDY, 1001), (MD_STUDY, 2001)):
        pairs = [(ph, dip) for ph, dips in DIPLOTYPES[study].items() for dip in dips]
        order = rng.permutation(len(pairs))
        for k, i in enumerate(order):
            ph, dip = pairs[int(i)]
            info[str(first + k)] = {"study": study, "phenotype": ph, "diplotype": dip}
    sd_subjects = sorted(s for s, v in info.items() if v["study"] == SD_STUDY)
    md_subjects = sorted(s for s, v in info.items() if v["study"] == MD_STUDY)
    for ph in PHENOTYPES:                                      # the crossover's sequences, balanced within each group
        group = [s for s in sd_subjects if info[s]["phenotype"] == ph]
        seqs = ["IV-PO"] * (len(group) // 2) + ["PO-IV"] * (len(group) - len(group) // 2)
        rng.shuffle(seqs)
        for s, q in zip(group, seqs, strict=True):
            info[s]["sequence"] = q
    for s in sorted(info):
        weight = round(float(np.clip(rng.normal(63.0, 7.0), 52.0, 82.0)), 1)
        height = round(float(rng.normal(171.0, 5.5)))
        info[s].update(age=int(rng.integers(20, 45)), weight=weight, height=height,
                       bmi=round(weight / (height / 100) ** 2, 1), barcode=f"HG26-{rng.integers(1000, 9999)}-{s}",
                       dna=round(float(rng.uniform(22.0, 85.0)), 1))
    typo_subject = next(s for s in sd_subjects if info[s]["diplotype"] == "*1/*3")   # the workbook calls it PM

    # --- each subject's own parameters (body size, then the log-normal draw) --------------------------------------------
    base: dict[str, pk.Params] = {}
    for s in sorted(info):
        frac, f = PHENOTYPES[info[s]["phenotype"]]
        typical = replace(TYPICAL, vmax=TYPICAL.vmax * frac, f=f)
        size = info[s]["weight"] / REF_WEIGHT
        base[s] = pk.draw(typical, IIV, rng, cl=size ** 0.75, v=size, q=size ** 0.75, v2=size, vmax=size ** 0.75)

    # --- SKP-VRC-201: two periods a week apart, the assay ------------------------------------------------------------
    profiles: dict[tuple[str, int], dict] = {}
    for s in sd_subjects:
        routes = info[s]["sequence"].split("-")
        own = {}
        for period in (1, 2):
            own[period] = replace(base[s], ka=base[s].ka * math.exp(rng.normal(0, 0.20)),
                                  f=min(1.0, base[s].f * math.exp(rng.normal(0, 0.02))))
        for period, trt in ((1, routes[0]), (2, routes[1])):
            actual = pk.actual_times(SD_TIMES, rng)
            if trt == "IV":                                    # the 2 h sample is drawn just before the infusion stops
                i2 = SD_TIMES.index(INFUSION_H)
                actual[i2] = round(INFUSION_H - float(rng.uniform(1.0, 3.0)) / 60.0, 3)
            start = 0.0 if period == 1 else WASHOUT_H
            history = [_dose(routes[0], 0.0)] + ([_dose(trt, WASHOUT_H)] if period == 2 else [])
            true = pk.concentrations(own[period], history, [start + t for t in actual])
            meas = pk.observe(true, rng, prop_cv=0.07, lloq_ng_ml=LLOQ, scale=1.0)
            profiles[(s, period)] = {"trt": trt, "actual": actual, "conc": meas}

    # --- the CRO's NCA (nominal times, linear-up/log-down) ------------------------------------------------------------
    client_nca: dict[tuple[str, int], dict] = {}
    for key, prof in profiles.items():
        r = nca_lib.nca(SD_TIMES, prof["conc"])
        extrap = 100 * (r.auc_inf - r.auc_t) / r.auc_inf
        cl = DOSE / r.auc_inf
        client_nca[key] = {"res": r, "trt": prof["trt"], "cmax": pk.sig(r.cmax, 3), "tmax": r.tmax,
                           "auc_t": round(r.auc_t, 2), "auc_inf": round(r.auc_inf, 2), "extrap": round(extrap, 1),
                           "lambda_z": round(r.lambda_z, 4), "t_half": round(r.t_half, 2), "cl": round(cl, 2),
                           "vz": round(cl / r.lambda_z, 1), "flag": extrap > EXTRAP_MAX, "span": _span(r, prof["conc"]),
                           "predose": prof["conc"][0]}

    # --- SKP-VRC-202: troughs on days 2-7 and the profile after the last dose ---------------------------------------
    md: dict[str, dict] = {}
    for s in md_subjects:
        trough_t = [24.0 * (d - 1) - float(rng.uniform(5.0, 20.0)) / 60.0 for d in TROUGH_DAYS]
        prof_t = [LAST_DOSE_H + t for t in pk.actual_times(MD_TIMES, rng)[1:]]
        true = pk.concentrations(base[s], list(REGIMEN), trough_t + prof_t)
        meas = pk.observe(true, rng, prop_cv=0.07, lloq_ng_ml=LLOQ, scale=1.0)
        troughs = dict(zip(TROUGH_DAYS, meas[:len(TROUGH_DAYS)], strict=True))
        md[s] = {"troughs": troughs, "profile": [troughs[7], *meas[len(TROUGH_DAYS):]]}   # 0 h: day 7's trough

    # --- files ------------------------------------------------------------------------------------------------------
    p.add("Technical proposal - PBPK voriconazole CYP2C19 genotype dosing.docx", _proposal_docx())
    p.add(f"Clinical/{SD_STUDY} protocol synopsis.pdf", _protocol_sd_pdf())
    listing, page_of = _listing_pdf(sd_subjects, info, profiles)
    f_listing = p.add(f"Clinical/{SD_STUDY} Listing 16.2.5.1 plasma concentrations.pdf", listing)
    f_nca = p.add(f"Clinical/{SD_STUDY} NCA individual PK parameters.xlsx", _nca_xlsx(sd_subjects, info, client_nca))
    summary = _summary(sd_subjects, info, client_nca)
    p.add(f"Clinical/{SD_STUDY} CSR synopsis.pdf", _csr_pdf(sd_subjects, info, summary))
    p.add(f"Clinical/{SD_STUDY} demographics.csv", _demographics_csv(SD_STUDY, sd_subjects, info))
    p.add(f"Clinical/{MD_STUDY} protocol synopsis.pdf", _protocol_md_pdf())
    f_md = p.add(f"Clinical/{MD_STUDY} plasma concentrations.xlsx", _md_xlsx(md_subjects, info, md))
    p.add(f"Clinical/{MD_STUDY} demographics.csv", _demographics_csv(MD_STUDY, md_subjects, info))
    p.add("Pharmacogenomics/CYP2C19 genotyping results SKP-VRC-201 202.xlsx", _genotyping_xlsx(info, typo_subject))
    f_scan = p.add("Pharmacogenomics/CYP2C19 genotyping summary signed (scan).pdf", _scan_pdf(info))
    p.add("CMC/Drug substance summary voriconazole.pdf", _substance_pdf())
    diss_data = diss.vessels(diss.Weibull(td=5.6, beta=1.15), DISS_TIMES, 6, rng)
    f_diss = p.add(f"CMC/Dissolution Voriconazole Tablets 200 mg lot {LOT_TAB}.xlsx", _dissolution_xlsx(diss_data))

    # --- the value key ----------------------------------------------------------------------------------------------
    for s in sd_subjects:
        for period in (1, 2):
            prof = profiles[(s, period)]
            for t_nom, c in zip(SD_TIMES, prof["conc"], strict=True):
                p.key(file=f_listing, where=str(page_of[s]), table="Listing 16.2.5.1", study=SD_STUDY, arm=prof["trt"],
                      analyte="voriconazole", matrix="plasma", subject=s, period=str(period), field="concentration",
                      time=_num(t_nom), time_unit="h", value=_conc_text(c), unit="µg/mL",
                      note="ND: not detected, below the LLOQ (0.010 µg/mL)" if c is None else "")
            r = client_nca[(s, period)]
            sheet = r["trt"]
            for fld, v, unit in (("pk.Cmax", _cell_text(r["cmax"]), "µg/mL"), ("pk.tmax", f"{r['tmax']:g}", "h"),
                                 ("pk.AUC_last", f"{r['auc_t']:g}", "µg·h/mL"),
                                 ("pk.AUC_inf", f"{r['auc_inf']:g}" + ("*" if r["flag"] else ""), "µg·h/mL"),
                                 ("pk.t_half", f"{r['t_half']:g}", "h")):
                note = ("written with '*' (AUC%extrap > 20 %): the cell is text" if fld == "pk.AUC_inf" and r["flag"] else "")
                p.key(file=f_nca, where=sheet, study=SD_STUDY, arm=r["trt"], analyte="voriconazole", matrix="plasma",
                      subject=s, period=str(period), field=fld, value=v, unit=unit, note=note)
    for s in md_subjects:
        for d in TROUGH_DAYS:
            c = md[s]["troughs"][d]
            p.key(file=f_md, where="Trough", study=MD_STUDY, analyte="voriconazole", matrix="plasma", subject=s,
                  period=str(d), field="concentration", time="0", time_unit="h", value=_conc_text(c), unit="µg/mL",
                  note=f"day {d} morning trough (pre-dose, nominal 0 h of that day's dose); the room reads the Day "
                       "column as the period")
        for t_nom, c in zip(MD_TIMES, md[s]["profile"], strict=True):
            p.key(file=f_md, where="Day 7 profile", study=MD_STUDY, analyte="voriconazole", matrix="plasma", subject=s,
                  period="7", field="concentration", time=_num(t_nom), time_unit="h", value=_conc_text(c), unit="µg/mL",
                  note="h after the last dose (day 7, 08:00)" + ("; 0 h is day 7's trough, also on the Trough sheet"
                                                                 if t_nom == 0 else ""))
    means = diss.mean(diss_data)
    for t_min, v in zip(DISS_TIMES, means, strict=True):
        p.key(file=f_diss, where="0.1 N HCl", product=TAB_NAME, batch=LOT_TAB, conditions="medium=0.1 N HCl",
              field="percent_dissolved", time=str(t_min), time_unit="min", value=f"{v:.1f}", unit="%", statistic="mean",
              n="6")
    p.studies += [
        {"study": SD_STUDY, "names": "Study SKP-VRC-201;SKP VRC 201;SKPVRC201;VRC-201", "population": "healthy",
         "special_population": "", "route": "iv_infusion; oral", "food_state": "fasted",
         "application": "model building; PGx", "design": "SD", "genotype": "EM; IM; PM"},
        {"study": MD_STUDY, "names": "Study SKP-VRC-202;SKP VRC 202;SKPVRC202;VRC-202", "population": "healthy",
         "special_population": "", "route": "oral", "food_state": "fasted", "application": "PGx; regimen", "design": "MD",
         "genotype": "EM; IM; PM"}]
    p.not_data.append({"file": f_scan, "where": "", "table": "Genotyping summary (signed)",
                       "reason": "a signed summary page: its counts restate the genotyping workbook; no value for the model"})

    truth = _truth(md_subjects, info, md, summary)
    p.expected = _expected(sd_subjects, md_subjects, info, client_nca, summary, truth, diss_data, typo_subject,
                           len(p.key_rows))
    p.expected_md = _expected_md(p.expected)
    p.readme_md = _readme()
    return p


# --- helpers ----------------------------------------------------------------------------------------------------------


def _num(t: float) -> str:
    return f"{t:g}"


def _dose(route: str, at: float) -> pk.Dose:
    if route == "IV":
        return pk.Dose(at, DOSE, "iv_infusion", INFUSION_H)
    return pk.Dose(at, DOSE)


def _conc_text(c: float | None) -> str:
    return "ND" if c is None else pk.fmt(c)


def _cell_text(x: float) -> str:
    """A number as an Excel cell shows it (openpyxl stores the float; the reader writes its shortest form)."""
    return f"{x:g}"


def _geo(values: list[float]) -> tuple[float, float]:
    """Geometric mean and geometric CV (%)."""
    logs = [math.log(v) for v in values]
    sd = statistics.stdev(logs) if len(logs) > 1 else 0.0
    return math.exp(statistics.fmean(logs)), 100 * math.sqrt(math.exp(sd * sd) - 1)


def _landscape(d: w.Doc) -> None:
    from docx.enum.section import WD_ORIENT
    from docx.shared import Cm

    section = d.d.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = section.page_height, section.page_width
    section.left_margin = section.right_margin = Cm(1.5)
    section.top_margin = section.bottom_margin = Cm(1.5)


def _small(table, size: float, widths_cm: list[float]) -> None:
    """A listing's table in small type, each column its own width (LibreOffice otherwise gives every column the same
    width and breaks the labels: "CYP2C | 19")."""
    from docx.shared import Cm, Pt

    table.autofit = False
    for column, width in zip(table.columns, widths_cm, strict=True):
        column.width = Cm(width)                               # the grid LibreOffice lays the table out by
    for row in table.rows:
        for cell, width in zip(row.cells, widths_cm, strict=True):
            cell.width = Cm(width)
            for para in cell.paragraphs:
                for run in para.runs:
                    run.font.size = Pt(size)


def _listing_pdf(subjects, info, profiles) -> tuple[bytes, dict[str, int]]:
    """Listing 16.2.5.1 as a CRO's TLF prints it: four subjects (eight rows) a page, its title and footnotes on every
    page. Returns the PDF and each subject's page, checked against the PDF's own text."""
    title = "Listing 16.2.5.1 Individual plasma concentrations of voriconazole (µg/mL)"
    d = w.Doc(title, header=f"{SPONSOR}  |  Protocol {SD_STUDY}  |  16.2.5 Pharmacokinetic listings")
    _landscape(d)
    chunks = [subjects[i:i + SUBJECTS_PER_PAGE] for i in range(0, len(subjects), SUBJECTS_PER_PAGE)]
    page_of: dict[str, int] = {}
    for n, chunk in enumerate(chunks, start=1):
        if n > 1:
            d.page_break()
            d.p(f"{title} (continued)", bold=True)
        d.p(f"Study {SD_STUDY}, PK analysis set (N = {len(subjects)})                Page {n} of {len(chunks)}")
        rows = []
        for s in chunk:
            page_of[s] = n
            for period in (1, 2):
                prof = profiles[(s, period)]
                rows.append([s, info[s]["phenotype"], period, prof["trt"], *[_conc_text(c) for c in prof["conc"]]])
        d.table(["Subject", "CYP2C19", "Period", "Treatment", *[_num(t) for t in SD_TIMES]], rows,
                caption="Nominal sampling time after the start of dosing (h)")
        _small(d.d.tables[-1], 7.5, [1.6, 1.6, 1.3, 1.9] + [1.27] * len(SD_TIMES))
        d.p("ND = not detected (below the lower limit of quantification, 0.010 µg/mL).")
        d.p(f"IV = voriconazole 200 mg as a 2-hour intravenous infusion ({IV_NAME}, lot {LOT_IV}); the 2 h sample was "
            "drawn at the end of the infusion.")
        d.p(f"PO = voriconazole 200 mg, one film-coated tablet taken orally with 150 mL of water ({TAB_NAME}, lot {LOT_TAB}).")
        d.p("CYP2C19: EM extensive, IM intermediate, PM poor metaboliser (genotyping: Listing 16.2.4.3). Washout 7 days.")
        d.p("Program: l_pc_ind.sas    Output: l16020501.rtf    Data extraction: 2026-07-30")
    pdf = d.pdf()
    _check_pages(pdf, page_of)
    return pdf, page_of


def _check_pages(pdf: bytes, page_of: dict[str, int]) -> None:
    """Each subject's rows are on the page the key says (the PDF's own text layer): a layout that overflowed a page would
    make the key's `where` wrong, so the build stops."""
    from pypdf import PdfReader

    texts = [page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf)).pages]
    assert len(texts) == max(page_of.values()), f"the listing has {len(texts)} pages"
    for s, n in page_of.items():
        found = [i + 1 for i, t in enumerate(texts) if re.search(rf"(?<![\d.]){s}(?![\d.])", t)]
        assert found == [n], f"subject {s}: expected on page {n}, found on {found}"


def _nca_xlsx(subjects, info, client_nca) -> bytes:
    method = ("Non-compartmental analysis (Phoenix WinNonlin 8.3): nominal sampling times; linear-up/log-down trapezoidal "
              "rule; ND before the first quantifiable concentration set to 0, later ND excluded; lambda_z by log-linear "
              "regression on at least 3 points after Cmax (best adjusted R2).")
    book = w.Book()
    for trt, words, cl, vz in (("IV", "200 mg as a 2-hour intravenous infusion", "CL", "Vz"),
                               ("PO", "200 mg film-coated tablet, oral", "CL/F", "Vz/F")):
        head = ["Subject", "CYP2C19 phenotype", "Period", "Treatment", "Cmax", "Tmax", "AUC0-t", "AUC0-inf", "AUC%extrap",
                "Lambda_z", "t1/2", cl, vz]
        rows = [[f"Study {SD_STUDY}: individual pharmacokinetic parameters of voriconazole, treatment {trt} ({words})"],
                [method], [], head,
                ["", "", "", "", "µg/mL", "h", "µg·h/mL", "µg·h/mL", "%", "1/h", "h", "L/h", "L"]]
        for s in subjects:
            for period in (1, 2):
                r = client_nca[(s, period)]
                if r["trt"] != trt:
                    continue
                star = "*" if r["flag"] else ""
                rows.append([s, info[s]["phenotype"], period, trt, r["cmax"], r["tmax"], r["auc_t"],
                             f"{r['auc_inf']:g}*" if star else r["auc_inf"], r["extrap"], r["lambda_z"], r["t_half"],
                             f"{r['cl']:g}*" if star else r["cl"], f"{r['vz']:g}*" if star else r["vz"]])
        rows += [[], [("* AUC%extrap > 20 %: AUC0-inf, and the clearance and volume derived from it, are not used in the "
                       "descriptive statistics.")]]
        book.sheet(trt, rows, merge=["A1:M1", "A2:M2"], bold_rows=[1, 4])
    return book.xlsx()


def _summary(subjects, info, client_nca) -> dict:
    """The CSR's summary by phenotype and route: geometric means (CV %) of the reported values, AUC0-inf (and CL, F)
    without the flagged profiles; tmax as median (range)."""
    out: dict = {}
    for ph in PHENOTYPES:
        group = [s for s in subjects if info[s]["phenotype"] == ph]
        for trt in ("IV", "PO"):
            rs = [r for (s, _p), r in client_nca.items() if s in group and r["trt"] == trt]
            kept = [r for r in rs if not r["flag"]]
            tm = sorted(r["tmax"] for r in rs)
            out[(ph, trt)] = {"n": len(rs), "n_inf": len(kept), "cmax": _geo([r["cmax"] for r in rs]),
                              "auc_t": _geo([r["auc_t"] for r in rs]),
                              "auc_inf": _geo([r["auc_inf"] for r in kept]) if kept else None,
                              "t_half": _geo([r["t_half"] for r in rs]),
                              "cl": _geo([r["cl"] for r in kept]) if kept else None,
                              "tmax": (statistics.median(tm), tm[0], tm[-1])}
        fs = []
        for s in group:
            by = {r["trt"]: r for (x, _p), r in client_nca.items() if x == s}
            if not by["IV"]["flag"] and not by["PO"]["flag"]:
                fs.append(by["PO"]["auc_inf"] / by["IV"]["auc_inf"])
        out[(ph, "F")] = {"n": len(fs), "f": _geo(fs) if fs else None}
    return out


def _csr_pdf(subjects, info, summary) -> bytes:
    n = {ph: sum(1 for s in subjects if info[s]["phenotype"] == ph) for ph in PHENOTYPES}
    ages = [info[s]["age"] for s in subjects]
    weights = [info[s]["weight"] for s in subjects]
    d = w.Doc(f"Clinical Study Report Synopsis: {SD_STUDY}", header=f"{SPONSOR}  |  {SD_STUDY}  |  Confidential")
    d.kv([("Title", ("An open-label, randomised, single-dose, two-period crossover study of the pharmacokinetics and "
                     "absolute bioavailability of voriconazole after intravenous and oral administration in healthy "
                     "Japanese male subjects genotyped for CYP2C19")),
          ("Sponsor", SPONSOR), ("CRO / clinical site", CRO), ("Study period", "13 Apr 2026 to 26 May 2026"),
          ("Treatments", (f"IV: voriconazole 200 mg infused over 2 hours ({IV_NAME}, lot {LOT_IV}). PO: one 200 mg "
                          f"film-coated tablet ({TAB_NAME}, lot {LOT_TAB}) with 150 mL of water after an overnight fast "
                          "of at least 10 hours.")),
          ("Washout", "7 days"),
          ("Subjects", (f"16 healthy Japanese men: {n['EM']} CYP2C19 extensive (EM, *1/*1), {n['IM']} intermediate (IM, "
                        f"*1/*2 or *1/*3) and {n['PM']} poor metabolisers (PM, *2/*2, *2/*3 or *3/*3); age "
                        f"{min(ages)}-{max(ages)} years (mean {np.mean(ages):.1f}); body weight mean "
                        f"{np.mean(weights):.1f} kg.")),
          ("Disposition", "All 16 subjects completed both periods. PK analysis set: all 16 subjects."),
          ("Sampling", ("Pre-dose and 0.5, 1, 1.5, 2 (end of infusion), 2.5, 3, 4, 6, 8, 12, 24, 36 and 48 h after the "
                        "start of dosing.")),
          ("Bioanalysis", (f"Validated LC-MS/MS ({LAB}); LLOQ 0.010 µg/mL in human plasma (K2EDTA). Voriconazole N-oxide "
                           "was not measured.")),
          ("PK methods", ("Non-compartmental analysis (Phoenix WinNonlin 8.3) on nominal sampling times, linear-up/log-"
                          "down trapezoidal rule; AUC0-inf with more than 20 % extrapolated is not used in the "
                          "descriptive statistics. Absolute bioavailability F = AUC0-inf (PO) / AUC0-inf (IV), same dose."))])

    def gm(x: tuple[float, float] | None, digits: int = 2) -> str:
        return "NC" if x is None else f"{x[0]:.{digits}f} ({x[1]:.1f})"

    head = ["Parameter", f"EM (n = {n['EM']})", f"IM (n = {n['IM']})", f"PM (n = {n['PM']})"]
    rows = []
    for trt in ("IV", "PO"):
        s = {ph: summary[(ph, trt)] for ph in PHENOTYPES}
        rows += [[f"{trt}: Cmax (µg/mL)", *[gm(s[ph]["cmax"], 3) for ph in PHENOTYPES]],
                 [f"{trt}: tmax (h), median (range)", *[f"{s[ph]['tmax'][0]:g} ({s[ph]['tmax'][1]:g}-{s[ph]['tmax'][2]:g})"
                                                       for ph in PHENOTYPES]],
                 [f"{trt}: AUC0-inf (µg·h/mL)", *[gm(s[ph]["auc_inf"]) + ("" if s[ph]["n_inf"] == s[ph]["n"] else
                                                                           f" [n = {s[ph]['n_inf']}]") for ph in PHENOTYPES]],
                 [f"{trt}: t1/2 (h)", *[gm(s[ph]["t_half"]) for ph in PHENOTYPES]],
                 [f"{trt}: {'CL' if trt == 'IV' else 'CL/F'} (L/h)", *[gm(s[ph]["cl"]) for ph in PHENOTYPES]]]
    rows.append(["F (%), PO vs IV", *[("NC" if summary[(ph, "F")]["f"] is None else
                                       f"{100 * summary[(ph, 'F')]['f'][0]:.1f} ({summary[(ph, 'F')]['f'][1]:.1f})")
                                      + (f" [n = {summary[(ph, 'F')]['n']}]" if summary[(ph, "F")]["n"] != n[ph] else "")
                                      for ph in PHENOTYPES]])
    d.h("Pharmacokinetic results by CYP2C19 phenotype: geometric mean (geometric CV %)", 2)
    d.table(head, rows)
    d.p("NC: not calculated. [n = ...]: profiles with more than 20 % of AUC0-inf extrapolated left out.")
    pm_em = {trt: summary[("PM", trt)]["auc_t"][0] / summary[("EM", trt)]["auc_t"][0] for trt in ("IV", "PO")}
    d.p(f"Conclusion: exposure rose with the loss of CYP2C19 function. The geometric mean AUC0-t of PMs was "
        f"{pm_em['IV']:.1f}-fold (IV) and {pm_em['PO']:.1f}-fold (PO) that of EMs, with a longer half-life; IMs lay between. "
        "Oral bioavailability was high in every group.")
    d.p("Safety: transient visual disturbances (n = 3) and mild headache (n = 2); no serious adverse event.")
    return d.pdf()


def _demographics_csv(study, subjects, info) -> bytes:
    rows = [["STUDYID", "SUBJID", "AGE", "SEX", "RACE", "WEIGHT_KG", "HEIGHT_CM", "BMI_KG_M2"]]
    for s in subjects:
        v = info[s]
        rows.append([study, s, v["age"], "M", "Japanese", v["weight"], int(v["height"]), v["bmi"]])
    return w.delimited(rows)


def _md_xlsx(subjects, info, md) -> bytes:
    trough = [[f"Study {MD_STUDY}: voriconazole trough plasma concentrations (µg/mL), days 2 to 7"],
              ["Trough: the pre-dose sample before each day's morning dose (08:00); nominal time 0 h of that dose."],
              [], ["Day", "Subject", "CYP2C19 phenotype", "Sample", "Nominal time (h)", "Voriconazole (µg/mL)"]]
    for d in TROUGH_DAYS:
        for s in subjects:
            c = md[s]["troughs"][d]
            trough.append([d, s, info[s]["phenotype"], "Pre-dose (trough)", 0, "ND" if c is None else c])
    trough += [[], ["ND = not detected (below the lower limit of quantification, 0.010 µg/mL)."],
               ["Dosing: 400 mg every 12 hours (q12h) on day 1, then 200 mg q12h on days 2 to 7; last dose day 7 at 08:00."]]
    head = ["Day", "Subject", "CYP2C19 phenotype", *[_num(t) for t in MD_TIMES]]
    last = chr(ord("A") + len(head) - 1)
    profile = [[f"Study {MD_STUDY}: voriconazole plasma concentrations (µg/mL) on day 7, after the last 200 mg dose"],
               [], ["", "", "", "Nominal time after the last dose (h)"], head]
    for s in subjects:
        profile.append([7, s, info[s]["phenotype"], *["ND" if c is None else c for c in md[s]["profile"]]])
    profile += [[], ["ND = not detected (below the lower limit of quantification, 0.010 µg/mL)."],
                ["0 h is day 7's trough (also on the Trough sheet). The 24 h and 36 h samples are on day 8: no further dose."]]
    return (w.Book()
            .sheet("Trough", trough, merge=["A1:F1", "A2:F2"], bold_rows=[1, 4])
            .sheet("Day 7 profile", profile, merge=[f"A1:{last}1", f"D3:{last}3"], bold_rows=[1, 4])
            .xlsx())


def _alleles(diplotype: str, allele: str) -> str:
    copies = diplotype.split("/").count(allele)
    return {0: "G/G", 1: "G/A", 2: "A/A"}[copies]


def _genotyping_xlsx(info, typo_subject) -> bytes:
    head = ["Study", "Subject", "Sample barcode", "DNA (ng/µL)", "CYP2C19*2 c.681G>A", "CYP2C19*3 c.636G>A", "Diplotype",
            "Predicted phenotype", "Method", "Assay date"]
    rows = [["CYP2C19 genotyping results: studies SKP-VRC-201 and SKP-VRC-202"],
            [f"Laboratory: {GENO_LAB}. Whole blood (K2EDTA), DNA extracted on receipt."], [], head]
    for s in sorted(info):
        v = info[s]
        phenotype = "PM" if s == typo_subject else v["phenotype"]
        rows.append([v["study"], s, v["barcode"], v["dna"], _alleles(v["diplotype"], "*2"), _alleles(v["diplotype"], "*3"),
                     v["diplotype"], phenotype, "TaqMan real-time PCR (*2, *3)",
                     "2026-03-18" if v["study"] == SD_STUDY else "2026-05-27"])
    rows += [[], [("Phenotype assignment: *1/*1 EM (extensive); *1/*2 and *1/*3 IM (intermediate); *2/*2, *2/*3 and *3/*3 "
                   "PM (poor).")],
             ["Only *2 and *3 were tested: a subject carrying neither is called *1 (other alleles, e.g. *17, not tested)."]]
    qc = [["Run", "Date", "Samples", "Controls (*1/*1, *1/*2, *2/*3)", "Call rate (%)", "Duplicate concordance (%)"],
          ["GT-2603-01", "2026-03-18", 16, "pass", 100, 100], ["GT-2605-02", "2026-05-27", 12, "pass", 100, 100]]
    return w.Book().sheet("Results", rows, merge=["A1:J1", "A2:J2"], bold_rows=[1, 4]).sheet("QC", qc, bold_rows=[1]).xlsx()


def _scan_pdf(info) -> bytes:
    """The genotyping lab's signed summary page, scanned: large type (32 px at 150 dpi, about 15 pt), so OCR reads it;
    no text layer. Drawn here (as `writers.scanned_pdf` does) for the larger type."""
    from pathlib import Path

    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    def font(size: int):
        for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                     "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"):
            if Path(path).exists():
                return ImageFont.truetype(path, size)
        return ImageFont.load_default(size=size)

    count = {(st, ph): sum(1 for v in info.values() if v["study"] == st and v["phenotype"] == ph)
             for st in (SD_STUDY, MD_STUDY) for ph in PHENOTYPES}
    lines = [GENO_LAB, "Sponsor: Sakurajima Pharmaceutical Co., Ltd.", "Studies: SKP-VRC-201 and SKP-VRC-202",
             "Samples: 28 whole blood (K2EDTA)", "Method: TaqMan real-time PCR",
             "Alleles tested: CYP2C19*2 and CYP2C19*3", "Call rate: 100 %", "Duplicate concordance: 100 %", "",
             "Results by predicted phenotype:",
             *[f"{st}: EM {count[(st, 'EM')]}, IM {count[(st, 'IM')]}, PM {count[(st, 'PM')]}" for st in (SD_STUDY, MD_STUDY)],
             "", "EM = *1/*1. IM = *1/*2 or *1/*3.", "PM = *2/*2, *2/*3 or *3/*3.", "",
             "Approved: Laboratory Director", "Signature: (signed)  Date: 2026-06-12", "QA review: (signed)  2026-06-15"]
    wpx, hpx = 1240, 1754
    img = Image.new("L", (wpx, hpx), 255)
    draw = ImageDraw.Draw(img)
    y = 110
    draw.text((110, y), "CYP2C19 GENOTYPING SUMMARY", fill=0, font=font(44))
    y += 90
    for line in lines:
        draw.text((110, y), line, fill=0, font=font(32))
        y += 52
    draw.text((110, hpx - 90), w.MARK, fill=90, font=font(20))
    img = img.rotate(0.5, resample=Image.Resampling.BICUBIC, fillcolor=255)
    noise = np.random.default_rng(SEED).normal(0, 6, (hpx, wpx))
    arr = np.clip(np.array(img, dtype=np.int16) + noise, 0, 255).astype("uint8")
    img = Image.fromarray(arr).filter(ImageFilter.GaussianBlur(0.4))
    buffer = io.BytesIO()
    img.convert("RGB").save(buffer, format="PDF", resolution=150.0)
    return w.stable_pdf(buffer.getvalue())


def _protocol_sd_pdf() -> bytes:
    d = w.Doc(f"Protocol synopsis {SD_STUDY} (version 1.1, 10 Feb 2026)", header=SPONSOR)
    d.kv([("Title", ("An open-label, randomised, single-dose, two-period crossover study of voriconazole given "
                     "intravenously and orally to healthy Japanese male subjects genotyped for CYP2C19")),
          ("Objectives", ("Primary: the pharmacokinetics of voriconazole after a single 200 mg intravenous infusion and a "
                          "single 200 mg oral tablet in CYP2C19 extensive, intermediate and poor metabolisers. Secondary: "
                          "the absolute oral bioavailability; safety.")),
          ("Design", "Open-label, randomised, single-dose, two-period, two-sequence crossover; washout 7 days."),
          ("Population", ("16 healthy Japanese men, 20-45 years, BMI 18.5-25.0 kg/m2, genotyped for CYP2C19 before "
                          "enrolment: 6 extensive (*1/*1), 6 intermediate (*1/*2 or *1/*3) and 4 poor metabolisers "
                          "(*2/*2, *2/*3 or *3/*3).")),
          ("Treatments", (f"Treatment IV: voriconazole 200 mg as a 2-hour intravenous infusion ({IV_NAME}, powder for "
                          "solution for infusion, reconstituted and diluted in 100 mL of 0.9 % sodium chloride). "
                          f"Treatment PO: one voriconazole 200 mg film-coated tablet ({TAB_NAME}) with 150 mL of water.")),
          ("Food", ("Overnight fast of at least 10 hours before dosing in both periods; standardised lunch 4 h and dinner "
                    "10 h after the start of dosing; water allowed from 1 h after dosing.")),
          ("Sampling", ("Blood for voriconazole at pre-dose and 0.5, 1, 1.5, 2 (end of infusion), 2.5, 3, 4, 6, 8, 12, 24, "
                        "36 and 48 h after the start of dosing in each period.")),
          ("Bioanalysis", f"LC-MS/MS ({LAB}); LLOQ 0.010 µg/mL; plasma (K2EDTA)."),
          ("Pharmacokinetics", "Non-compartmental: Cmax, tmax, AUC0-t, AUC0-inf, t1/2, CL (IV), CL/F (PO), F."),
          ("Genotyping", f"CYP2C19*2 and *3 by real-time PCR ({GENO_LAB})")])
    return d.pdf()


def _protocol_md_pdf() -> bytes:
    d = w.Doc(f"Protocol synopsis {MD_STUDY} (version 1.0, 2 Apr 2026)", header=SPONSOR)
    d.kv([("Title", ("An open-label, multiple-dose study of the steady-state pharmacokinetics of oral voriconazole in "
                     "healthy Japanese male subjects by CYP2C19 phenotype")),
          ("Objectives", ("Primary: trough concentrations and the pharmacokinetics at steady state of oral voriconazole "
                          "in CYP2C19 extensive, intermediate and poor metabolisers. Secondary: accumulation; safety.")),
          ("Design", "Open-label, multiple-dose, non-randomised, parallel groups by CYP2C19 phenotype."),
          ("Population", ("12 healthy Japanese men, 20-45 years, BMI 18.5-25.0 kg/m2: 4 extensive, 4 intermediate and 4 "
                          "poor metabolisers (CYP2C19*2 and *3 genotyped before enrolment).")),
          ("Regimen", ("Voriconazole 400 mg (two 200 mg tablets) q12h on day 1 (loading), then 200 mg q12h on days 2 to "
                       "7; the last dose on the morning of day 7 (13 doses in all). Each dose with 150 mL of water at "
                       "least 1 hour before a meal; morning doses after an overnight fast.")),
          ("Product", f"{TAB_NAME}, lot {LOT_TAB}"),
          ("Sampling", ("Trough (pre-dose) samples before the morning dose on days 2 to 7; on day 7, 0.5, 1, 1.5, 2, 3, 4, "
                        "6, 8 and 12 h after the morning dose, and 24 and 36 h after it.")),
          ("Bioanalysis", f"LC-MS/MS ({LAB}); LLOQ 0.010 µg/mL; plasma (K2EDTA)."),
          ("Pharmacokinetics", "Ctrough by day; on day 7, Cmax,ss, tmax,ss, AUCtau (0-12 h) and the accumulation.")])
    return d.pdf()


def _substance_pdf() -> bytes:
    d = w.Doc("Drug substance summary: voriconazole", header=f"{SPONSOR}  |  Module 2.3.S summary")
    d.kv([("INN", "Voriconazole"),
          ("Chemical name", "(2R,3S)-2-(2,4-difluorophenyl)-3-(5-fluoropyrimidin-4-yl)-1-(1H-1,2,4-triazol-1-yl)butan-2-ol"),
          ("Molecular formula and weight", f"C16H14F3N5O; {MW} g/mol (free base; no salt)"),
          ("pKa", f"{PKA} (weak base)"),
          ("log P (octanol/water)", f"{LOGP}"),
          ("Plasma protein binding", f"58 % (fraction unbound {FU}), independent of concentration"),
          ("Blood-to-plasma ratio", "About 1 (published literature); not measured by the sponsor"),
          ("Permeability", "High (absolute oral bioavailability above 90 %); no in vitro permeability value available"),
          ("Metabolism", ("Extensively metabolised in the liver by CYP2C19 (major), CYP2C9 and CYP3A4; less than 2 % of the "
                          "dose excreted unchanged in urine. The main circulating metabolite, voriconazole N-oxide, is "
                          f"inactive; it was not measured in {SD_STUDY} or {MD_STUDY}.")),
          ("Enzyme kinetics", ("Km and Vmax of the CYP2C19, CYP2C9 and CYP3A4 pathways not determined by the sponsor; the "
                               "pharmacokinetics are non-linear (saturable metabolism): exposure rises more than in "
                               "proportion to the dose.")),
          ("CYP2C19 genotype", ("Poor metabolisers have about 4-fold higher exposure than extensive metabolisers "
                                "(literature); about 19 % of Japanese are CYP2C19 poor metabolisers."))])
    d.table(["Medium (25 °C)", "Solubility (mg/mL)"], [[m, f"{v:.2f}"] for m, _ph, v in SOLUBILITY],
            caption="Table 2. Equilibrium solubility of voriconazole (shake flask, 24 h)")
    return d.pdf()


def _dissolution_xlsx(data) -> bytes:
    rows = [[f"Dissolution test report: {TAB_NAME}, lot {LOT_TAB} (release testing)"],
            ["Apparatus: USP 2 (paddle), 50 rpm; medium: 900 mL 0.1 N HCl, 37.0 +/- 0.5 C; n = 6; % of label claim dissolved"],
            [], ["Vessel", *[f"{t} min" for t in DISS_TIMES]]]
    for i, v in enumerate(data, start=1):
        rows.append([i, *v])
    rows.append(["Mean", *diss.mean(data)])
    rows.append(["SD", *diss.sd(data)])
    rows.append(["Min", *[min(v[i] for v in data) for i in range(len(DISS_TIMES))]])
    rows.append(["Max", *[max(v[i] for v in data) for i in range(len(DISS_TIMES))]])
    rows += [[], ["Specification: not less than 80 % (Q) dissolved in 30 minutes. Result: complies."]]
    return w.Book().sheet("0.1 N HCl", rows, merge=["A1:H1", "A2:H2"], bold_rows=[1, 4]).xlsx()


def _proposal_docx() -> bytes:
    d = w.Doc("Technical proposal: PBPK modelling of voriconazole for a CYP2C19 genotype-guided dose recommendation",
              header=SPONSOR)
    d.h("1. Background", 1)
    d.p(f"{SPONSOR} markets voriconazole for intravenous infusion and as 200 mg film-coated tablets in Japan. Voriconazole "
        "is cleared mainly by CYP2C19; about one in five Japanese patients is a CYP2C19 poor metaboliser, with higher "
        f"exposure. Two clinical studies in genotyped healthy Japanese men are available: {SD_STUDY} (a single 200 mg dose, "
        f"IV and oral, crossover) and {MD_STUDY} (oral, 400 mg then 200 mg every 12 hours for 7 days).")
    d.h("2. Question of interest", 1)
    d.p("What is the steady-state exposure (AUC over the dosing interval, Cmax and trough) of voriconazole in Japanese "
        "CYP2C19 poor metabolisers, compared with extensive metabolisers, at the approved intravenous and oral regimens, "
        "and which dose adjustment for poor metabolisers gives an exposure like that of extensive metabolisers?")
    d.h("3. Context of use", 1)
    d.p("A PBPK model of voriconazole, verified against the two studies, predicts the steady-state exposure of each "
        "CYP2C19 phenotype at the approved regimens, to support a genotype-guided dosing recommendation in the Japanese "
        "package insert. The analysis will be submitted to the PMDA (consultation, then the partial change application).")
    d.h("4. The approved regimen (adults)", 1)
    d.table(["Route", "Loading (day 1)", "Maintenance"],
            [["Intravenous infusion", "6 mg/kg every 12 hours, 2 doses", "4 mg/kg every 12 hours"],
             ["Oral (40 kg or more)", "300 mg every 12 hours, 2 doses", "200 mg every 12 hours"]])
    d.p(f"Note: {MD_STUDY} used a 400 mg loading dose (the regimen of other regions), not the 300 mg of the Japanese label.")
    d.h("5. What we ask for", 1)
    d.bullets(["A PBPK model of voriconazole verified against the IV and oral data of both studies",
               "Simulated steady-state AUC, Cmax and trough by CYP2C19 phenotype at the approved regimens",
               "A proposed dosing regimen for poor metabolisers, with its uncertainty",
               "A model analysis plan and a report suitable for the PMDA"])
    d.h("6. Data provided", 1)
    d.p(f"Protocol synopses of both studies; the concentration listing of {SD_STUDY} and the CRO's individual PK "
        f"parameters and CSR synopsis; the troughs and day-7 profiles of {MD_STUDY}; the CYP2C19 genotyping results and "
        "the laboratory's signed summary; the demographics; the drug substance summary; the dissolution of the tablet "
        "batch used in both studies.")
    d.h("7. Timelines", 1)
    d.p("Model analysis plan by the end of January 2027; the report before the PMDA consultation in spring 2027.")
    return d.docx()


# --- the truth, and the expected results ------------------------------------------------------------------------------


def _typical(ph: str) -> pk.Params:
    frac, f = PHENOTYPES[ph]
    return replace(TYPICAL, vmax=TYPICAL.vmax * frac, f=f)


def _truth(md_subjects, info, md, summary) -> dict:
    """The typical subject of each phenotype (63 kg, no variability), as the studies sample it, and what the generated
    subjects achieved (the CRO's geometric means; the observed troughs)."""
    out: dict = {"parameters": {"cl_linear_l_h": TYPICAL.cl, "v_central_l": TYPICAL.v, "v_peripheral_l": TYPICAL.v2,
                                "q_l_h": TYPICAL.q, "ka_per_h": TYPICAL.ka, "tlag_h": TYPICAL.tlag,
                                "km_mg_l": TYPICAL.km, "km_umol_l": round(TYPICAL.km / MW * 1000, 2),
                                "vmax_mg_h": {ph: round(TYPICAL.vmax * frac, 2) for ph, (frac, _f) in PHENOTYPES.items()},
                                "f_oral": {ph: f for ph, (_frac, f) in PHENOTYPES.items()},
                                "reference_weight_kg": REF_WEIGHT, "iiv_cv": {"cl": IIV.cl, "v": IIV.v, "ka": IIV.ka,
                                                                              "f": IIV.f, "vmax": IIV.vmax}},
                      "by_phenotype": {}}
    md_times = [24.0 * (d - 1) for d in TROUGH_DAYS] + [LAST_DOSE_H + t for t in MD_TIMES[1:]]
    for ph in PHENOTYPES:
        par = _typical(ph)
        row: dict = {}
        for trt in ("IV", "PO"):
            c = pk.concentrations(par, [_dose(trt, 0.0)], SD_TIMES)
            r = nca_lib.nca(SD_TIMES, list(c))
            s = summary[(ph, trt)]
            row[trt] = {"typical": {"cmax": pk.sig(r.cmax, 3), "tmax": r.tmax, "auc_inf": round(r.auc_inf, 1),
                                    "t_half": round(r.t_half, 1),
                                    ("cl_l_h" if trt == "IV" else "cl_f_l_h"): round(DOSE / r.auc_inf, 1)},
                        "achieved_geomean": {"cmax": pk.sig(s["cmax"][0], 3), "tmax_median": s["tmax"][0],
                                             "auc_t": round(s["auc_t"][0], 1),
                                             "auc_inf": round(s["auc_inf"][0], 1) if s["auc_inf"] else None,
                                             "n_auc_inf": s["n_inf"], "t_half": round(s["t_half"][0], 1),
                                             ("cl_l_h" if trt == "IV" else "cl_f_l_h"):
                                                 round(s["cl"][0], 1) if s["cl"] else None}}
        # SKP-VRC-202: the typical subject's troughs and day-7 profile, and what a linear model would give (the clearance
        # the 200 mg oral dose shows, superposed): the nonlinearity is the ratio
        nonlin = pk.concentrations(par, list(REGIMEN), md_times)
        sd_auc = nca_lib.nca(SD_TIMES, list(pk.concentrations(par, [_dose("PO", 0.0)], SD_TIMES))).auc_inf
        linear = pk.concentrations(replace(par, cl=par.f * DOSE / sd_auc, vmax=0.0), list(REGIMEN), md_times)
        day7 = [nonlin[len(TROUGH_DAYS) - 1], *nonlin[len(TROUGH_DAYS):]]
        r7 = nca_lib.nca(MD_TIMES[:10], day7[:10])
        observed = [md[s] for s in md_subjects if info[s]["phenotype"] == ph]
        obs_trough = [m["troughs"][7] for m in observed]
        obs_r7 = [nca_lib.nca(MD_TIMES[:10], m["profile"][:10]) for m in observed]
        row["MD"] = {"typical": {"troughs_by_day": {str(d): pk.sig(x, 3) for d, x in zip(TROUGH_DAYS, nonlin, strict=False)},
                                 "cmax_ss": pk.sig(r7.cmax, 3), "auc_tau": round(r7.auc_t, 1),
                                 "linear_trough_day7": pk.sig(linear[len(TROUGH_DAYS) - 1], 3),
                                 "trough_vs_linear": round(nonlin[len(TROUGH_DAYS) - 1] / linear[len(TROUGH_DAYS) - 1], 2)},
                     "achieved_geomean": {"trough_day7": pk.sig(_geo(obs_trough)[0], 3),
                                          "cmax_ss": pk.sig(_geo([r.cmax for r in obs_r7])[0], 3),
                                          "auc_tau": round(_geo([r.auc_t for r in obs_r7])[0], 1), "n": len(observed)}}
        out["by_phenotype"][ph] = row
    em, pm = out["by_phenotype"]["EM"], out["by_phenotype"]["PM"]
    out["pm_to_em_auc"] = {trt: round(pm[trt]["typical"]["auc_inf"] / em[trt]["typical"]["auc_inf"], 2) for trt in ("IV", "PO")}
    out["f_by_phenotype"] = {ph: round(100 * summary[(ph, "F")]["f"][0], 1) if summary[(ph, "F")]["f"] else None
                             for ph in PHENOTYPES}
    return out


def _expected(sd_subjects, md_subjects, info, client_nca, summary, truth, diss_data, typo_subject, key_rows) -> dict:
    flagged = sorted([{"subject": s, "period": per, "treatment": r["trt"], "auc_extrap_percent": r["extrap"]}
                      for (s, per), r in client_nca.items() if r["flag"]], key=lambda x: (x["subject"], x["period"]))
    short_span = sorted(f"{s} period {per} ({r['trt']}, {r['span']:.2f} half-lives)" for (s, per), r in client_nca.items()
                        if r["span"] < 1.5)
    carry_over = [{"subject": s, "period": per, "treatment": r["trt"], "predose": r["predose"],
                   "percent_of_cmax": round(100 * r["predose"] / r["cmax"], 2)}
                  for (s, per), r in sorted(client_nca.items()) if r["predose"] is not None]
    groups = {st: {ph: sorted(s for s in subs if info[s]["phenotype"] == ph) for ph in PHENOTYPES}
              for st, subs in ((SD_STUDY, sd_subjects), (MD_STUDY, md_subjects))}
    excluded_md = {s: "every sample below the LLOQ in period 2, 3, 4, 5, 6: a possible non-absorber or dosing error"
                   for s in md_subjects}
    means = diss.mean(diss_data)

    def demo(subs: list[str]) -> dict:
        return {"n": len(subs), "age_mean": round(statistics.fmean(info[s]["age"] for s in subs), 1),
                "age_min": min(info[s]["age"] for s in subs), "age_max": max(info[s]["age"] for s in subs),
                "weight_mean_kg": round(statistics.fmean(info[s]["weight"] for s in subs), 1),
                "height_mean_cm": round(statistics.fmean(info[s]["height"] for s in subs), 1)}

    population = {"suggested": "Japanese_Population", "label": "Japanese", "on_inputs": True,
                  "why": "the study's subjects are Japanese (the files' race and population words)",
                  "sex": "MALE (all men: no sex decision is asked)"}
    kinetics = [{"target": f"elim.hepatic.{enzyme}.vmax_recombinant", "value": vmax, "unit": "pmol/min/pmol rec. enzyme",
                 "process": "rCYP450_MM", "why": f"not in the delivery (qualitative only): the OSP library's voriconazole "
                 f"model, data source {source!r}; source: the literature"}
                for enzyme, (vmax, _km, source) in OSP_KINETICS.items()]
    kinetics += [{"target": f"elim.hepatic.{enzyme}.km", "value": km, "unit": "µmol/l", "process": "rCYP450_MM",
                  "why": f"as above (the OSP model, {source!r}); 3.5 µmol/l is the truth's Km 1.22 mg/L for CYP2C19"
                  if enzyme == "CYP2C19" else f"as above (the OSP model, {source!r})"}
                 for enzyme, (_vmax, km, source) in OSP_KINETICS.items()]
    return {
        "schema": "validation-expected/1",
        "project": SLUG,
        "drug": "voriconazole",
        "applications": ["APP-01 model build and verification", "APP-05 pharmacogenomics", "APP-18 dose and regimen"],
        "support_today": {"APP-01": "campaign", "APP-05": "not_supported", "APP-18": "not_supported"},
        "dataroom": {
            "files": {"count": 13, "read": 13, "unsupported": [],
                      "needs_ocr": ["Pharmacogenomics/CYP2C19 genotyping summary signed (scan).pdf"]},
            "value_score": {"key_rows": key_rows, "found": key_rows - len(flagged), "wrong_value": len(flagged),
                            "note": ("with the tables described as the files lay them out: every value found but the "
                                     "starred AUC0-inf cells, which the room reads as no value (a finding)")},
            "question": {"products": [[IV_NAME, "other"], [TAB_NAME, "other"]], "regulator": "PMDA", "approach": "PBPK",
                         "application_choice": "ddi_victim+ddi_perpetrator",
                         "application_to_choose": "none",
                         "application_why": ("the card names CYP2C19 and the phrase table reads CYP\\w* as a DDI (both "
                                             "sides): a misread. The room has no pharmacogenomics or dosing-regimen "
                                             "application; choose 'None of these (core items only)' (APP-01 on Start) "
                                             "with 'Better suited to the question', then add APP-05 and APP-18 on Start")},
            "studies": [{
                "id": SD_STUDY, "design": "two-period crossover, single dose, IV infusion and oral tablet",
                "route": "iv_infusion; oral", "food": "fasted",
                "arms": [["IV", "other"], ["PO", "other"]],
                "sets": {"dosed": 16, "completed": 16, "modeling": 16, "auc": 16, "client_statistical": 16},
                "excluded": {},
                "treatment_codes": ("IV and PO, defined by the synopsis and each listing page's footnote; if no definition "
                                    "is read, decisions treatment-product:SKP-VRC-201:IV and :PO propose the card's products "
                                    "in order (IV the infusion, PO the tablet): right, confirm them"),
                "room_plan": "both arms 'verification' (role other: no reference product to calibrate on)",
                "lloq_ng_ml": 10.0, "lloq_as_written": "0.010 µg/mL", "blq_written": "ND",
                "analyte": "voriconazole", "matrix": "plasma",
                "nca_reproduction": {"settings": {"integration": "linear-up/log-down", "time_basis": "nominal"},
                                     "not_reproduced": [],
                                     "compared": 32 * 6 - len(flagged),
                                     "compared_note": ("32 profiles x Cmax, tmax, AUC0-t, AUC0-inf, lambda_z, t1/2, less the "
                                                       "starred AUC0-inf cells: every one reproduced"),
                                     "not_compared": [{"subject": x["subject"], "period": x["period"], "metric": "AUC0-inf",
                                                       "why": "written with a footnote mark ('*'): not read as a number"}
                                                      for x in flagged]},
                "flags": {"FLAG_AUC_EXTRAPOLATED": flagged, "FLAG_TERMINAL_SPAN": short_span, "FLAG_PREDOSE": []},
                "carry_over": carry_over,
                "carry_over_note": ("quantifiable period-2 pre-dose values: carry-over after the 7-day washout in a slow "
                                    "PM, under the room's 5 %-of-Cmax flag, so not flagged"),
                "be_by_code": None, "be_csr": None, "be_csr_reproduced_within_pp": None,
                "dose_card": {"as_written": "200 mg voriconazole", "basis": "base (no salt)", "free_base_mg": None,
                              "pksim_input_dose_mg": DOSE},
                "genotype_groups": groups[SD_STUDY],
                "genotype_in_room": ("no genotype dimension: the listing's CYP2C19 column is at most a table's 'group' "
                                     "and is not used; each arm's mean pools EM, IM and PM (16 subjects); the groups are "
                                     "said only as facts and on the study's text (ddi_victim draft: 'The room has no "
                                     "genotype field; a genotype group can only be carried as a table's group')"),
                "population_decision": {"id": f"population:{SD_STUDY}", **population},
                "demographics": demo(sd_subjects), "demographics_em": demo(groups[SD_STUDY]["EM"]),
                "route_rows": {"IV": "Intravenous infusion (120 min: 'a 2-h infusion')", "PO": "Oral (tablet)"},
                "route_rows_note": "FINDINGS R4, fixed 2026-11-29: each arm's route from its own words",
                "send_blocked": [SEND_HELD_GENOTYPE.format(study=SD_STUDY)],
                "send_blocked_note": "the part in brackets quotes the genotype words the files give (the group column)",
                "phenotype_typo": {"subject": typo_subject, "workbook": "PM", "diplotype": "*1/*3", "true": "IM",
                                   "room": "not caught (no genotype dimension): a person's check"},
            }, {
                "id": MD_STUDY, "design": "multiple dose, parallel groups by phenotype", "route": "oral", "food": "fasted",
                "arms": [[str(d), "other"] for d in TROUGH_DAYS],
                "arms_note": ("the days become the study's treatment codes (MULTIPLE_DOSE: each day its own profile), and "
                              "with two products on the card the room asks what each stands for "
                              "(treatment-product:SKP-VRC-202:2 … :7) and proposes the card's products in turn: days 2, 4 "
                              "and 6 the IV product, 3, 5 and 7 the tablet. A finding: choose the tablet for every day"),
                "sets": {"dosed": 12, "completed": 12, "modeling": 0, "auc": 0},
                "excluded": excluded_md,
                "excluded_note": ("a finding: each trough day is its own profile with one sample at its day's nominal 0 h, "
                                  "which is not 'after the dose', so the room calls every subject's troughs 'below the "
                                  "LLOQ' (they are quantified: several µg/mL in PMs); choose the completed set (12)"),
                "lloq_ng_ml": 10.0, "lloq_as_written": "0.010 µg/mL", "blq_written": "ND",
                "analyte": "voriconazole", "matrix": "plasma",
                "occasions": "days 2, 3, 4, 5, 6 and 7 (the Day column as the period; MULTIPLE_DOSE: 'each day is its own "
                             "profile'); the room's plan names them by day ('SKP-VRC-202 day 7 (N = …)')",
                "nca_reproduction": None, "be_by_code": None, "be_csr": None, "be_csr_reproduced_within_pp": None,
                "flags": {"FLAG_PREDOSE": [{"subject": s, "period": "2"} for s in md_subjects]},
                "flags_note": ("a finding: day 2 is the data's first day, so its trough is not exempt as a later day's is: "
                               "'pre-dose … is 100.0 % of its Cmax … carry-over or an earlier dose' for every subject"),
                "dose_card": {"as_written": "400 mg q12h on day 1, then 200 mg q12h", "basis": "base (no salt)",
                              "free_base_mg": None, "pksim_input_dose_mg": None},
                "genotype_groups": groups[MD_STUDY],
                "population_decision": {"id": f"population:{MD_STUDY}", **population},
                "demographics": demo(md_subjects),
                "send_blocked": [SEND_HELD_GENOTYPE.format(study=MD_STUDY)],
                "send_blocked_note": ("held first for its genotype groups; behind it, the multiple-dose rule: "
                                      f"'{MD_STUDY}: multiple-dose studies are not sent yet: the model is built from "
                                      "single-dose data'"),
            }],
            "dissolution": {"profiles": 1,
                            "f2": {"0.1 N HCl": {"f2": None, "note": "one product: f2 does not apply"}},
                            "medium_by_convention": {"0.1 N HCl": 1.2},
                            "means": dict(zip([str(t) for t in DISS_TIMES], means, strict=True)),
                            "release": "very rapid (85 % or more within 15 min): the Weibull fit says so in its note"},
            "solubility": [{"medium": "water", "mg_ml": 0.71, "ph": None}, {"medium": "0.1 N HCl", "mg_ml": 2.9, "ph": 1.2},
                           {"medium": "pH 4.5", "mg_ml": 0.72, "ph": 4.5}, {"medium": "pH 6.8", "mg_ml": 0.70, "ph": 6.8}],
            "substance": {"mw_base": MW, "pka": PKA, "logp": LOGP, "fu": FU},
            "problems_expected": ["MULTIPLE_DOSE", *(["FLAG_AUC_EXTRAPOLATED"] if flagged else []),
                                  *(["FLAG_TERMINAL_SPAN"] if short_span else []), "FLAG_PREDOSE",
                                  ("days 2-7 of SKP-VRC-202 read as treatment codes; days 2, 4 and 6 proposed as the IV "
                                   "product"),
                                  ("the listing's 'ND' read as below the LLOQ (else MARKER_IS_BELOW_LLOQ: 'ND' is a default "
                                   "missing-sample marker)"),
                                  "no genotype dimension: each arm's mean pools EM, IM and PM",
                                  "the IV arm cannot be sent (oral only)",
                                  "blood-to-plasma ratio a literature value, not measured",
                                  "the genotyping workbook calls subject " + typo_subject + " (*1/*3) PM: a person's check"],
            "requests_expected": [],
            "requests_note": ("none certain: the checklist counts a field's presence, so the qualitative metabolism "
                              "statement covers 'In vitro intrinsic clearance … with Km and Vmax where saturable' and the "
                              "listing covers 'Actual sampling … times'; the room should ask for the CYP2C19 kinetics and "
                              "the actual times, and does not (a finding)"),
            "send_blocked_before_decisions": True, "send_blocked_after_decisions": True,
            "send_blocked": [SEND_HELD_GENOTYPE.format(study=SD_STUDY), SEND_HELD_GENOTYPE.format(study=MD_STUDY)],
        },
        "start": {"qoi.applications": ["APP-01 model build and verification", "APP-05 pharmacogenomics",
                                       "APP-18 dose and regimen"],
                  "applications_note": "APP-01 drafted from the room's 'none'; APP-05 and APP-18 added by a person",
                  "proj.agencies": ["PMDA"], "scope.formulation_types": ["ir_tablet", "solution"],
                  "scenarios": [{"route": "iv_infusion", "food_state": "fasted", "dose": "200 mg", "infusion_time_min": 120},
                                {"route": "oral", "food_state": "fasted", "dose": "200 mg"},
                                {"route": "oral", "food_state": "fasted", "dose": "400 mg q12h x2, then 200 mg q12h",
                                 "regimen": "MD", "study": MD_STUDY},
                                {"route": "iv_infusion", "regimen": "MD", "dose": "6 mg/kg q12h x2, then 4 mg/kg q12h",
                                 "note": "the approved IV regimen (APP-18: not simulated)"},
                                {"route": "oral", "regimen": "MD", "dose": "300 mg q12h x2, then 200 mg q12h",
                                 "note": "the approved oral regimen (APP-18: not simulated)"}],
                  "scenarios_note": ("drafted from the room's arms: one route per study (its first route fact), so check "
                                     "that the SKP-VRC-201 PO arm is oral and the IV arm iv_infusion"),
                  "populations": [{"kind": "healthy", "ethnicity": "Japanese_Population", "sex": "male"},
                                  {"kind": "genotype", "genotype": "CYP2C19 EM, IM, PM"}]},
        "inputs": {
            "missing_after_send": ["nothing reaches Inputs from the Data room (the send is blocked)",
                                   "molecular weight (phys.mw)", "lipophilicity (logP/logD) (phys.logp)",
                                   "fraction unbound in plasma (bind.fu)", "reference aqueous solubility (phys.solubility.ref)",
                                   ("pKa values, or a documented statement that the compound is neutral (phys.pka.* or "
                                    "phys.pka.neutral)"),
                                   "at least one elimination pathway (elim.* or elim.hepatic.total.plasma_clearance)"],
            "enter": [{"target": "phys.mw", "value": MW, "unit": "g/mol", "why": "drug substance summary"},
                      {"target": "phys.logp", "value": LOGP, "unit": "", "why": "drug substance summary (octanol/water)"},
                      {"target": "phys.pka.base.0", "value": PKA, "unit": "", "why": "drug substance summary: weak base"},
                      {"target": "bind.fu", "value": FU, "unit": "fraction", "why": "drug substance summary (58 % bound)"},
                      {"target": "phys.solubility.ref", "value": 0.70, "unit": "mg/ml",
                       "why": "drug substance summary, phosphate buffer pH 6.8 (the water value states no pH)"},
                      {"target": "phys.solubility.ref_ph", "value": 6.8, "unit": "", "why": "its pH"},
                      {"target": "dist.bp_ratio", "value": BP, "unit": "",
                       "why": "about 1, published literature (not measured by the sponsor): a reference value"},
                      *kinetics],
            "enter_note": ("Inputs' pathway list offers elim.hepatic.<enzyme>.km and .vmax (MetabolizationSpecific_MM, "
                           "µmol/l/min); the published model's recombinant-enzyme form (rCYP450_MM, vmax_recombinant) is "
                           "a binding candidate of the same ids: if Inputs does not offer it, that is a finding"),
            "studies_another_way": {
                "how": ("Inputs '+ Add data' with the client data template (client_template.SHEETS: Studies, PK_Individual), "
                        "from the listing: one Studies row per arm"),
                "SKP-VRC-201-IV": {"route": "iv_infusion", "infusion_time_min": 120, "dose": 200, "dose_unit": "mg",
                                   "design": "SD", "formulation": "solution", "food_state": "fasted",
                                   "subjects": groups[SD_STUDY]["EM"], "genotype": "",
                                   "why": "the EM subjects, genotype left empty, so MS-01 classes the arm IV-SD (any "
                                          "genotype makes it PGX, never fitted: split.classify)"},
                "SKP-VRC-201-PO": {"route": "oral", "dose": 200, "dose_unit": "mg", "design": "SD",
                                   "formulation": "ir_tablet", "product": TAB_NAME, "batch": LOT_TAB, "food_state": "fasted",
                                   "subjects": groups[SD_STUDY]["EM"], "genotype": ""},
                "SKP-VRC-201 IM and PM": {"genotype": "IM / PM", "class": "PGX",
                                          "why": "external for the planned APP-05, which no stage runs: unused"},
                "SKP-VRC-202": ("not as dosed through the template (one dose per arm, no loading phase); only the studies "
                                "upload (POST /projects/{id}/studies, StudyUpload.dose_phases: 400 mg x2 q12h from 0 h, "
                                "then 200 mg x11 q12h from 24 h; times after the first dose: day d's trough at 24*(d-1) h, "
                                "the day-7 profile at 144 + t h), outside the UI; a PM study also needs "
                                "inactive_processes for its CYP2C19 process"),
                "individual": {"population": "Japanese_Population", "sex": "MALE", **demo(groups[SD_STUDY]["EM"])}},
        },
        "plan": {"applications_pinned": [], "food_effect_in_question": False,
                 "roles_note": ("with the studies entered as above: SKP-VRC-201 IV (EM) trains S1, PO (EM) trains S2; the "
                                "IM and PM arms are PGX (MS-01 rule 4: never fitted; external for APP-05, which S6 does not "
                                "run); SKP-VRC-202 is in the plan only through the studies upload"),
                 "roles": {"SKP-VRC-201-IV": "S1 (IV-SD, internal)", "SKP-VRC-201-PO": "S2 (PO-IR-FASTED, internal)",
                           "SKP-VRC-201 IM, PM": "PGX, external (S6 application)", MD_STUDY: "not in the plan"},
                 "warnings_to_acknowledge": [
                     "APP-05 pharmacogenomics: not supported yet — S6 simulates no genotype other than the studies' own",
                     "APP-18 dose and regimen: not supported yet — S6 does not simulate the brief's prediction regimens yet"],
                 "limitations_contain": ["APP-05 pharmacogenomics: not supported yet",
                                         "APP-18 dose and regimen: not supported yet",
                                         "Only one IV-SD study", "single dose level"],
                 "vbe_suggested": None},
        "nonlinearity": {
            "truth": "one saturable CYP2C19 pathway (Km 1.22 mg/L = 3.5 µmol/l) in EM and IM, none in PM; linear CYP3A4/2C9",
            "single_dose_levels_mg": [DOSE],
            "limitation": "Fasted oral data cover a single dose level: dose-dependent absorption cannot be checked internally.",
            "consequence": ("Km and Vmax of CYP2C19 cannot both be identified from one dose level (their correlation "
                            "> 0.95 is an escalation trigger): the multiple-dose troughs, which show the saturation, are "
                            "not in the plan"),
            "md_trough_vs_linear": {ph: truth["by_phenotype"][ph]["MD"]["typical"]["trough_vs_linear"] for ph in PHENOTYPES}},
        "truth": truth,
        "campaign": {
            "engine": "PK-Sim on the server; expectations, to be confirmed by the first run",
            "stages": {"S0": "PASS once the compound values and the CYP2C19 and CYP3A4 kinetics are entered (none is in "
                             "the delivery as a number)",
                       "S1": ("PASS or ESCALATED: AUC and t1/2 of the EM IV arm in band expected; IV Cmax at the end of a "
                              "2-h infusion is the SME's open question (docs/SME_SIGNOFF.md §1: S1 escalated on IV Cmax "
                              "for itraconazole, verapamil and dapagliflozin); Km and Vmax from one dose level may "
                              "correlate (> 0.95)"),
                       "S2": "PASS (the EM oral arm; absorption fitted; AUC and Cmax within 1.25-fold)",
                       "S3": "not achievable: no fed or formulation study (the tablet's release from its dissolution)",
                       "S4": "PASS",
                       "S5": "not achievable: no external study (SKP-VRC-202 not in the plan; PGX arms validate S6)",
                       "S6": "runs sensitivity and uncertainty only: no template for APP-05 or APP-18",
                       "S7": "package with the acknowledged limitations; reproduction passed"},
            "vbe": None,
            "not_answered": ("the question itself (PM exposure at the approved regimens, a PM dose): APP-05 and APP-18 "
                             "are limitations; a PM simulation needs the CYP2C19 process left out (inactive_processes), "
                             "which only the studies upload sets"),
        },
    }


def _span(r: nca_lib.Nca, conc: list[float | None]) -> float:
    """The λz points' span in half-lives, as the room's FLAG_TERMINAL_SPAN measures it: from the first to the last of
    the quantifiable points after Cmax that λz was fitted on (the generator's NCA, on the nominal times)."""
    after = [t for t, c in zip(SD_TIMES, conc, strict=True) if c is not None and t > r.tmax]
    points = after[-r.n_lambda:] if r.n_lambda else []
    return (points[-1] - points[0]) / r.t_half if points and r.t_half else 0.0


def _expected_md(e: dict) -> str:
    sd, mdx = e["dataroom"]["studies"]
    t = e["truth"]
    par = t["parameters"]
    rows = []
    for ph in PHENOTYPES:
        for trt in ("IV", "PO"):
            ty, ac = t["by_phenotype"][ph][trt]["typical"], t["by_phenotype"][ph][trt]["achieved_geomean"]
            cl = "cl_l_h" if trt == "IV" else "cl_f_l_h"
            auc = "NC" if ac["auc_inf"] is None else str(ac["auc_inf"])
            if ac["n_auc_inf"] != len(sd["genotype_groups"][ph]):
                auc += f" (n = {ac['n_auc_inf']})"
            rows.append(f"| {ph} | {trt} | {ty['cmax']} / {ac['cmax']} | {ty['tmax']:g} / {ac['tmax_median']:g} | "
                        f"{ty['auc_inf']} / {auc} | {ty['t_half']} / {ac['t_half']} | "
                        f"{ty[cl]} / {'NC' if ac[cl] is None else ac[cl]} |")
    pk_table = "\n".join(rows)
    md_lines = []
    for ph in PHENOTYPES:
        ty, ac = t["by_phenotype"][ph]["MD"]["typical"], t["by_phenotype"][ph]["MD"]["achieved_geomean"]
        troughs = " · ".join(str(v) for v in ty["troughs_by_day"].values())
        md_lines.append(f"| {ph} | {troughs} | {ty['cmax_ss']} / {ac['cmax_ss']} | {ty['auc_tau']} / {ac['auc_tau']} | "
                        f"{ac['trough_day7']} | {ty['linear_trough_day7']} | {ty['trough_vs_linear']} |")
    md_rows = "\n".join(md_lines)
    flagged = sd["flags"]["FLAG_AUC_EXTRAPOLATED"]
    flag_text = ", ".join(f"{x['subject']} period {x['period']} ({x['treatment']}, {x['auc_extrap_percent']} %)"
                          for x in flagged) or "none"
    span_text = ", ".join(sd["flags"]["FLAG_TERMINAL_SPAN"]) or "none"
    carry = ", ".join(f"subject {x['subject']} period {x['period']} ({x['treatment']}): {x['predose']} µg/mL, "
                      f"{x['percent_of_cmax']} % of its Cmax" for x in sd["carry_over"]) or "none"
    groups = "; ".join(f"{ph} {', '.join(v)}" for ph, v in sd["genotype_groups"].items())
    groups_md = "; ".join(f"{ph} {', '.join(v)}" for ph, v in mdx["genotype_groups"].items())
    enter = "\n".join(f"| `{x['target']}` | {x['value']} | {x['unit'] or '—'} | {x['why']} |" for x in e["inputs"]["enter"])
    typo = sd["phenotype_typo"]
    em = e["inputs"]["studies_another_way"]["individual"]
    stages = "\n".join(f"| {k} | {v} |" for k, v in e["campaign"]["stages"].items())
    nonlin = e["nonlinearity"]["md_trough_vs_linear"]
    return f"""# Project 4 — expected results (voriconazole IV and oral, CYP2C19 genotypes, dosing regimen, PMDA)

Every value below is true **by construction**: the generator wrote the files from it. The campaign section holds
**expectations** to confirm on the first PK-Sim run. This project tests what the platform does **not** support yet as
much as what it does: the known gaps below are expected results, not failures.

Score the Data room automatically on the server:

```bash
uv run python -m modeler_project.value_score --root ~/modeler-data/read-root --project <project id> --key validation/projects/04-voriconazole-pgx/expected/value_key.xlsx --source dataroom --tolerance 0.001
```

Expected: {e['dataroom']['value_score']['found']} of {e['dataroom']['value_score']['key_rows']} key rows **found**; the
{e['dataroom']['value_score']['wrong_value']} AUC0-inf cells written with a footnote mark ("51.98*") read as no value
(**wrong value**: the room's number reader takes no trailing mark, a finding).

and every stage with the checker:

```bash
uv run python validation/check_project.py --project <project id> --expected validation/projects/04-voriconazole-pgx/expected/expected.json
```

## 0. The truth (what the files were generated from)

- Two compartments: V1 {par['v_central_l']:g} L, V2 {par['v_peripheral_l']:g} L, Q {par['q_l_h']:g} L/h (about 2.1 L/kg).
- Elimination: a linear CYP3A4/2C9 clearance of {par['cl_linear_l_h']:g} L/h, and one Michaelis-Menten CYP2C19 pathway,
  Km {par['km_mg_l']:g} mg/L ({par['km_umol_l']:g} µmol/l), Vmax EM {par['vmax_mg_h']['EM']:g}, IM {par['vmax_mg_h']['IM']:g},
  PM 0 mg/h.
- Absorption: ka {par['ka_per_h']:g} /h after a {par['tlag_h']:g} h lag; oral F 0.96 (EM), 0.98 (IM), 0.99 (PM).
- Size: the values are for a {REF_WEIGHT:g} kg man; clearances scale by (weight/63)^0.75, volumes by weight/63.
- Between-subject CV: linear CL 30 %, Vmax 35 %, V 20 %, ka 45 %, F 3 %.
- Assay: LC-MS/MS, 7 % proportional error, LLOQ 0.010 µg/mL; concentrations to three significant figures.

SKP-VRC-201, 200 mg: **typical / achieved** (the typical {REF_WEIGHT:g} kg subject as sampled; the CRO's geometric means
of the generated subjects; AUC0-inf without the profiles more than 20 % extrapolated):

| Phenotype | Route | Cmax (µg/mL) | tmax (h) | AUC0-inf (µg·h/mL) | t1/2 (h) | CL or CL/F (L/h) |
|---|---|---|---|---|---|---|
{pk_table}

PM / EM AUC0-inf (typical): IV {t['pm_to_em_auc']['IV']}, PO {t['pm_to_em_auc']['PO']}. Absolute F (achieved, geometric
mean %): EM {t['f_by_phenotype']['EM']}, IM {t['f_by_phenotype']['IM']}, PM {t['f_by_phenotype']['PM']}.

SKP-VRC-202 (400 mg q12h on day 1, 200 mg q12h to day 7): typical troughs days 2–7, then **typical / achieved** day 7:

| Phenotype | Typical troughs d2 · d3 · d4 · d5 · d6 · d7 (µg/mL) | Cmax,ss | AUCτ 0–12 h (µg·h/mL) | Achieved trough d7 | Linear prediction, trough d7 | Typical / linear |
|---|---|---|---|---|---|---|
{md_rows}

The "linear prediction" superposes the clearance the 200 mg oral dose shows: EM and IM accumulate **more than linear**
(trough {nonlin['EM']}× and {nonlin['IM']}× the linear prediction: CYP2C19 saturates); PMs accumulate most (troughs about
3 µg/mL) but, in this truth, linearly ({nonlin['PM']}×): their only pathway is the linear one.

## 1. Data room

| What | Expected |
|---|---|
| Files | 13 delivered, **13 read**; the genotyping lab's signed summary is a scan: **read by OCR** |
| Question card | products {IV_NAME} and {TAB_NAME}, both role **other** (no test/reference comparison); regulator **PMDA** |
| Applications decision | suggested **`ddi_victim+ddi_perpetrator`**: the card names CYP2C19, and the phrase table reads `CYP\\w*` as a DDI. **A misread**: the room has no pharmacogenomics or regimen application. Choose **`none`** ("None of these (core items only)", reason "Better suited to the question"): APP-01 on Start |
| Study {SD_STUDY} | two-period crossover, single dose; arms **IV** and **PO** (role other; the synopsis and each listing page define the codes, else the room proposes IV = the infusion, PO = the tablet: right); sets dosed **16**, completed **16**, modeling **16**, AUC **16**, client's PK set **16**; nobody excluded; the room's plan marks both arms **verification** (no reference product); BE not computed (no test/reference) |
| Study {MD_STUDY} | multiple dose: **MULTIPLE_DOSE** ("each day … is its own profile"); occasions days 2–7, the room's plan names them by **day** ("SKP-VRC-202 day 7 (N = …)") |
| {MD_STUDY} days as treatments (a finding) | the days become the study's treatment codes, and with two products on the card the room asks what each stands for (`treatment-product:SKP-VRC-202:2` … `:7`), proposing the card's products in turn: **days 2, 4, 6 the IV product**, 3, 5, 7 the tablet. Choose the tablet for every day |
| {MD_STUDY} day-2 flag (a finding) | **FLAG_PREDOSE** on day 2 for all 12 subjects ("pre-dose … is 100.0 % of its Cmax … carry-over or an earlier dose"): day 2 is the data's first day, so its trough is not exempt as a later day's is |
| {MD_STUDY} sets (a finding) | dosed **12**, completed **12**, modeling **0**: each trough day is a profile with one sample at its day's nominal 0 h, not counted as after the dose, so every subject reads "every sample below the LLOQ in period 2, 3, 4, 5, 6: a possible non-absorber or dosing error". The troughs are quantified. Choose the **completed** set (12) |
| BLQ | the listing and the workbook write **"ND"**, defined in each footnote as not detected, below 0.010 µg/mL: read as **below the LLOQ**, never as a missing sample. "ND" is a default missing-sample marker: if the agent leaves it there, the room raises **MARKER_IS_BELOW_LLOQ** |
| Client's NCA | reproduced with **linear-up/log-down on nominal times**: {sd['nca_reproduction']['compared']} values compared (Cmax, tmax, AUC0-t, AUC0-inf, λz, t½ of 32 profiles, less the starred cells), **all reproduced**. The AUC0-inf (and CL, Vz) of the profiles more than 20 % extrapolated are written with a footnote mark (**"51.98*"**): the room's number reader takes no footnote mark, so they are **not compared** (a finding); the value scorer reads them as the file writes them |
| NCA flags | FLAG_AUC_EXTRAPOLATED for {flag_text}; FLAG_TERMINAL_SPAN for {span_text} (by the generator's λz; the room's own choice may differ near the limits) |
| Carry-over | a quantifiable period-2 pre-dose value after the 7-day washout: {carry}; under the 5 %-of-Cmax rule, so **no FLAG_PREDOSE** |
| Genotype | **no genotype dimension** (an expected gap): the listing's CYP2C19 column is at most a table's group and is not used; each arm's mean pools EM, IM and PM. Groups by construction: {SD_STUDY}: {groups}. {MD_STUDY}: {groups_md} |
| Phenotype typo | the genotyping workbook calls subject **{typo['subject']}** (*1/*3) **PM**; the listing, the NCA and the scanned summary's counts say IM (the truth). The room cannot catch it (no genotype dimension): **a person's check** |
| Population | decision **population:<study>** (on Inputs) suggests **Japanese_Population** ("Japanese"): the subjects are Japanese. All men: no sex decision |
| Route rows | each arm's own: IV **Intravenous infusion, 120 min** ("a 2-h infusion"), PO **Oral (tablet)** (FINDINGS R4, fixed 2026-11-29) |
| Dissolution | one profile (6 vessels, 0.1 N HCl, USP 2, 50 rpm, 900 mL): **f2 does not apply** (one product); "0.1 N HCl" is pH 1.2 **by convention, not stated**; very rapid release (≥ 85 % in 15 min) |
| Drug substance | MW **{MW}** (free base, no salt); pKa **{PKA}** (base); log P **{LOGP}**; fu **{FU}**; blood-to-plasma about 1 (**literature, not measured**); solubility 0.71 (water, no pH), 2.9 (0.1 N HCl), 0.72 (pH 4.5), 0.70 mg/mL (pH 6.8); CYP2C19 (major), CYP2C9, CYP3A4 named, **no Km or Vmax**; the N-oxide not measured |
| Data requests | none certain (a finding): the checklist counts a field's presence, so the qualitative metabolism statement covers "In vitro intrinsic clearance … with Km and Vmax where saturable", and the listing covers the actual sampling times. The room should ask for the CYP2C19 kinetics and the actual times |

**"Send to the model" stays blocked**, before and after every decision: both studies are **held back for their
genotype groups** (`GENOTYPE_GROUPS`, since 2026-11-29):

- `{SEND_HELD_GENOTYPE.format(study=SD_STUDY)}`
- `{SEND_HELD_GENOTYPE.format(study=MD_STUDY)}` (behind it, the multiple-dose rule)

The room keeps no genotype groups, so one mean over EM, IM and PM would be sent as a healthy study and fitted, where
MS-01 classes genotype studies apart (PGX). The IV arm itself would now go (an IV infusion of 120 min, FINDINGS G1).
Any block stops the whole send, so **nothing reaches Inputs from the Data room** for this delivery: expected (FINDINGS
R8: genotype groups; G2: multiple dose; G3: one held study holds the send).

## 2. Start

The room's draft is **APP-01** (from "none"); add **APP-05 pharmacogenomics** and **APP-18 dose and regimen** (the room
has neither). Agency **PMDA**. Formulation types **immediate-release tablet** and **solution** (the infusion). Scenarios
from the room's arms: check that the SKP-VRC-201 PO arm is oral and the IV arm an IV infusion of 120 min (the room
takes one route per study). Add the regimens asked about: IV 6 mg/kg q12h ×2 then 4 mg/kg q12h; oral 300 mg q12h ×2 then
200 mg q12h (APP-18: not simulated). Populations: healthy Japanese men (Japanese_Population, male), and genotype
CYP2C19 EM / IM / PM.

## 3. Inputs

Missing (the S0 gate), since the send is blocked: every compound value and an elimination pathway. Enter (source: the
file named, or the literature):

| Target | Value | Unit | Why |
|---|---|---|---|
{enter}

The delivery names the CYP pathways **only qualitatively**: the kinetics are the OSP library's published voriconazole
model (`services/engine-worker/golden/fixtures/Voriconazole-Model.json`, process `rCYP450_MM`). Inputs' pathway list
offers `elim.hepatic.<enzyme>.km` and `.vmax` (MetabolizationSpecific_MM, µmol/l/min); if it does not offer the
recombinant-enzyme form (`vmax_recombinant`), say so: a finding.

**The studies, another way.** Inputs' "+ Add data" with the client data template (Studies and PK_Individual sheets),
from the listing, one Studies row per arm:

- `SKP-VRC-201-IV`: route iv_infusion, infusion_time_min 120, 200 mg, SD, solution, fasted; the **EM subjects only**
  ({', '.join(sd['genotype_groups']['EM'])}), **genotype left empty** so MS-01 classes it IV-SD (any genotype makes a
  study PGX, never fitted);
- `SKP-VRC-201-PO`: route oral, 200 mg, SD, ir_tablet ({TAB_NAME}, lot {LOT_TAB}), fasted; the same EM subjects;
- the IM and PM arms with their genotype: PGX, external for APP-05, which no stage runs (unused);
- the study card's individual (D-29): **Japanese_Population, MALE**, age {em['age_mean']} years
  ({em['age_min']}–{em['age_max']}), weight {em['weight_mean_kg']} kg, height {em['height_mean_cm']} cm (the EM subjects);
- **SKP-VRC-202 cannot be entered as dosed through the template** (one dose per arm, no loading phase). Only the studies
  upload (`POST /projects/{{id}}/studies`, `dose_phases`: 400 mg ×2 q12h from 0 h, then 200 mg ×11 q12h from 24 h; times
  after the first dose: day d's trough at 24·(d−1) h, the day-7 profile at 144 + t h) carries it, outside the UI; a PM
  group would also need `inactive_processes` for the CYP2C19 process.

## 4. Review & sign

- No application is pinned (no template runs for APP-01, APP-05 or APP-18); food effect is **not** in question.
- Roles (studies entered as above): SKP-VRC-201 IV (EM) **S1**, PO (EM) **S2**; IM and PM arms **PGX**; SKP-VRC-202
  not in the plan.
- Acknowledge the warnings "APP-05 pharmacogenomics: not supported yet — S6 simulates no genotype other than the
  studies' own" and "APP-18 dose and regimen: not supported yet — S6 does not simulate the brief's prediction regimens
  yet": both become MAP limitations.
- Limitations include "Only one IV-SD study" and "Fasted oral data cover a single dose level": **one dose level** (200 mg),
  so the CYP2C19 nonlinearity (Km and Vmax) is not identifiable from the SD data; the troughs that show it are not in
  the plan.

## 5. Campaign (expectations, PK-Sim)

| Stage | Expected |
|---|---|
{stages}

Not answered by the campaign: {e['campaign']['not_answered']}.
"""


def _readme() -> str:
    return f"""# Project 4 — voriconazole IV and oral: CYP2C19 genotypes and dosing regimen (PMDA)

**Applications:** APP-01 model build (the campaign), APP-05 pharmacogenomics and APP-18 dose and regimen: both
**not supported** today, so both end as acknowledged MAP limitations.

**The client:** {SPONSOR} (invented) asks for a voriconazole PBPK model built on its two studies in genotyped healthy
Japanese men ({SD_STUDY}: single 200 mg IV infusion and oral tablet, crossover, 6 EM, 6 IM, 4 PM; {MD_STUDY}: oral,
400 mg q12h on day 1 then 200 mg q12h to day 7, 4 + 4 + 4), and the exposure of CYP2C19 poor metabolisers at the
approved regimens, to support a genotype-guided dose for the PMDA.

**Upload:** `upload/SKP-VRC-201 202 data transfer.zip` (on Start, or in the Data room).

**What it tests:** a multiple-dose study that must not be sent (blocked: an expected result), an IV study the room
cannot send, a genotype the room has no dimension for, "ND" for below the LLOQ, trough samples at their day's 0 h, a
four-page PDF listing, footnote-marked NCA values, a mistyped phenotype, CYP2C19 in the question read as a DDI, CYP
kinetics given only qualitatively (entered on Inputs from the OSP library's model), the PK-Sim Japanese population, a
single dose level for a nonlinear drug, a scanned signed page (OCR), Word, PDF, Excel and CSV formats.

**Expected results:** `expected/EXPECTED_RESULTS.md` (for a person), `expected/expected.json` (for the checker),
`expected/value_key.xlsx` (for the value scorer):

```bash
uv run python validation/check_project.py --project <project id> --expected validation/projects/04-voriconazole-pgx/expected/expected.json
uv run python -m modeler_project.value_score --root ~/modeler-data/read-root --project <project id> --key validation/projects/04-voriconazole-pgx/expected/value_key.xlsx --source dataroom --tolerance 0.001
```

All data are synthetic, generated by `validation/generator/p4_voriconazole_pgx.py` (seed {SEED}) from voriconazole's
published nonlinear PK. They are software test data, never a real study or a PBPK result.
"""
