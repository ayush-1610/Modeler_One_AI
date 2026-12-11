"""T74: every client file gets one or more document types by code (spec §5.2), so the right reading checklist is
chosen. The files are the five validation projects' own deliveries."""

from __future__ import annotations

import io
from pathlib import Path

import openpyxl
import pytest

from modeler_intake.room import is_junk, read_file
from modeler_project.dataroom.doc_types import DocTypes, doc_types

pytestmark = pytest.mark.req("T74")

PROJECTS = Path(__file__).resolve().parents[3] / "validation/projects"
PACKAGE_1 = PROJECTS / "01-metformin-vbe/client-delivery/HGL-MET-101 data package"


def _typed(file_name: str, data: bytes, *, name: str | None = None) -> DocTypes:
    doc = read_file(file_name, data).document
    assert doc is not None
    return doc_types(doc, name=name or file_name)


@pytest.mark.parametrize("path,expected", [
    ("Clinical/HGL-MET-101 CSR synopsis.pdf", "csr_synopsis"),
    ("Clinical/HGL-MET-101 protocol synopsis.docx", "protocol_synopsis"),
    ("Clinical/HGL-MET-101 Phoenix NCA output.csv", "nca_output"),
    ("Clinical/HGL-MET-101 demographics listing.csv", "demographics_listing"),
    ("Clinical/HGL-MET-101 plasma concentrations.xlsx", "concentration_listing"),
    ("CMC/Drug substance summary metformin hydrochloride.pdf", "drug_substance_summary"),
    ("CMC/Formulation composition Q1-Q2 comparison.docx", "drug_product_composition"),
    ("CMC/CoA T-2311 scanned.pdf", "certificate_of_analysis"),
    ("CMC/Comparative dissolution report site A vs site B.xlsx", "dissolution_report"),
    ("Bioanalytical/QB-2311 bioanalytical summary.docx", "bioanalytical_report"),
    ("Technical request - PBBM VBE for site change.docx", "proposal"),
    ("Cover e-mail.eml", "cover_email")])
def test_project_1_types(path: str, expected: str) -> None:
    file = PACKAGE_1 / path
    got = _typed(file.name, file.read_bytes())
    assert got.types == (expected,), got.evidence
    assert got.by_code and got.evidence


# Projects 2-5: each file's type; a file code cannot type is listed with the reason instead.
TYPES_2_TO_5 = {
    # 02 dapagliflozin
    "Dissolution report DR-25-118 batch D10-0425.xlsx": "dissolution_report",
    "Drug substance and CMC summary dapagliflozin.pdf": "drug_substance_summary",
    "LMR-DAP-104 CSR synopsis.pdf": "csr_synopsis",
    "LMR-DAP-104 NCA results (CRCA-25-031).xlsx": "nca_output",
    "LMR-DAP-104 protocol synopsis v3.0.docx": "protocol_synopsis",
    "LMR-DAP-104 protocol synopsis v3.0.pdf": "protocol_synopsis",
    "LMR-DAP-104_PK_concentrations.csv": "concentration_listing",
    "LMR-DAP-104_demographics.csv": "demographics_listing",
    "Cover e-mail.eml": "cover_email",
    "Technical proposal - PBPK PBBM food effect dapagliflozin.docx": "proposal",
    # 03 midazolam
    "VTX technical proposal - midazolam PBPK and itraconazole DDI.docx": "proposal",
    "Drug substance summary midazolam.pdf": "drug_substance_summary",
    "VTX-101 CSR synopsis.pdf": "csr_synopsis",
    "VTX-102 CSR synopsis.pdf": "csr_synopsis",
    "dm.xpt": "demographics_listing",
    "pc.xpt": "concentration_listing",
    "pp.xpt": "nca_output",
    "Itraconazole prescribing information (extract).pdf": "label",
    # 04 voriconazole
    "Dissolution Voriconazole Tablets 200 mg lot VT-2408.xlsx": "dissolution_report",
    "Drug substance summary voriconazole.pdf": "drug_substance_summary",
    "SKP-VRC-201 CSR synopsis.pdf": "csr_synopsis",
    "SKP-VRC-201 Listing 16.2.5.1 plasma concentrations.pdf": "concentration_listing",
    "SKP-VRC-201 NCA individual PK parameters.xlsx": "nca_output",
    "SKP-VRC-201 demographics.csv": "demographics_listing",
    "SKP-VRC-201 protocol synopsis.pdf": "protocol_synopsis",
    "SKP-VRC-202 demographics.csv": "demographics_listing",
    "SKP-VRC-202 plasma concentrations.xlsx": "concentration_listing",
    "SKP-VRC-202 protocol synopsis.pdf": "protocol_synopsis",
    "Technical proposal - PBPK voriconazole CYP2C19 genotype dosing.docx": "proposal",
    # 05 digoxin
    "Dissolution digoxin tablets 0.25 mg lot NR24-0611.xlsx": "dissolution_report",
    "Drug substance summary digoxin.pdf": "drug_substance_summary",
    "CRO NCA results NRV-DGX-101 and NRV-DGX-102.xlsx": "nca_output",
    "Demographics and renal function NRV-DGX-101 and NRV-DGX-102.xlsx": "demographics_listing",
    "NRV-DGX-101 CSR synopsis.pdf": "csr_synopsis",
    "NRV-DGX-101 protocol synopsis.pdf": "protocol_synopsis",
    "NRV-DGX-101 serum digoxin concentrations.xlsx": "concentration_listing",
    "NRV-DGX-101 urine digoxin excretion.csv": "concentration_listing",
    "NRV-DGX-102 CSR synopsis.pdf": "csr_synopsis",
    "NRV-DGX-102 LIMS export serum digoxin.csv": "concentration_listing",
    "NRV-DGX-102 protocol synopsis.pdf": "protocol_synopsis",
    "Technical proposal - digoxin PBPK model and renal impairment.docx": "proposal",
}
WHY_OTHER = {
    "LMR-DAP-104 meal consumption record (scan).pdf": "a case report form page about one meal: no type for it",
    "LMR-DAP-104 kickoff deck.pptx": "meeting slides: neither a study document nor the technical request",
    "csdrg.pdf": "the CDISC reviewer's guide to the datasets: no type for it",
    "define.xml": "the datasets' metadata; no parser reads it",
    "ex.xpt": "SDTM dosing records: no type for them",
    "CYP2C19 genotyping results SKP-VRC-201 202.xlsx": "genotyping results: no type for them",
    "CYP2C19 genotyping summary signed (scan).pdf": "a genotyping summary: no type for it",
    "Figure 1 mean serum digoxin normal vs severe renal impairment.png": "a plot as an image",
}


def test_projects_2_to_5_have_no_other() -> None:
    files = [f for project in sorted(PROJECTS.glob("0[2-5]-*")) for f in sorted((project / "client-delivery").rglob("*"))
             if f.is_file() and not is_junk(str(f))]
    assert sorted(f.name for f in files) == sorted([*TYPES_2_TO_5, *WHY_OTHER])     # a new file needs a line here
    got = {f.name: _typed(f.name, f.read_bytes()) for f in files}
    assert {n: g.types for n, g in got.items() if n in TYPES_2_TO_5} == {n: (t,) for n, t in TYPES_2_TO_5.items()}
    for name in WHY_OTHER:
        assert got[name].types == ("other",), (name, got[name].evidence)
        assert not got[name].by_code


def test_csr_with_protocol_appendix_gets_both() -> None:
    body = "\n".join(["Clinical Study Report XYZ-101", "1. Synopsis",
                      *[f"The study was an open-label crossover (paragraph {i})." for i in range(80)],
                      "Appendix 16.1.1: Clinical Study Protocol", "The protocol as approved follows."])
    got = _typed("XYZ-101 report.txt", body.encode())
    assert got.types == ("csr", "protocol"), got.evidence


def test_a_mention_of_an_appendix_is_not_a_second_type() -> None:
    body = ("Clinical Study Report XYZ-101\n"
            "Appendix 16.1.1 holds the study protocol and its amendments, approved before the first dose.\n"
            "Appendix 16.1.1 Clinical Study Protocol ........ 45\n")            # a table of contents
    assert _typed("XYZ-101 report.txt", body.encode()).types == ("csr",)


@pytest.mark.parametrize("title,expected", [
    ("Clinical Study Report", "csr"),
    ("HGL-MET-101 Clinical Study Report", "csr"),
    ("Clinical Study Report\nSynopsis", "csr_synopsis"),                # a title broken over two lines
    ("Clinical Study Protocol", "protocol"),
    ("Summary of Product Characteristics", "label"),
    ("Bioanalytical Method Validation Report", "bioanalytical_report"),
    ("CERTIFICATEOFANALYSIS", "certificate_of_analysis"),               # OCR drops the spaces
    ("Cover letter", "cover_email"),
])
def test_a_title_names_the_type(title: str, expected: str) -> None:
    assert _typed("scan0001.txt", f"{title}\nSome text.\n".encode()).types == (expected,)


def test_a_title_types_a_file_whatever_its_name() -> None:
    file = PACKAGE_1 / "Clinical/HGL-MET-101 CSR synopsis.pdf"
    assert _typed(file.name, file.read_bytes(), name="scan0001.pdf").types == ("csr_synopsis",)


def test_a_paper_with_an_abstract_and_a_doi_is_literature() -> None:
    body = ("Pharmacokinetics of exampleamide in healthy volunteers\nA. Author, B. Author\nAbstract\n"
            "Exampleamide was given orally.\nhttps://doi.org/10.1000/xyz123\n")
    assert _typed("paper.txt", body.encode()).types == ("literature",)


def test_the_role_types_a_file_whose_title_and_name_say_nothing() -> None:
    body = b"Halvorsen laboratory final dissolution report\nBatch T-1.\n"
    doc = read_file("scan0001.txt", body).document
    assert doc is not None and doc.role == "dissolution_report"
    got = doc_types(doc, name="scan0001.txt")
    assert got.types == ("dissolution_report",) and got.evidence.startswith("role ")


def test_a_synopsis_code_cannot_tell_apart_takes_both_checklists() -> None:
    got = _typed("scan0001.txt", b"Halvorsen HGL study synopsis\nOne period.\n")
    assert got.types == ("csr_synopsis", "protocol_synopsis"), got.evidence


def test_a_role_guessed_from_content_types_nothing() -> None:
    body = b"Minutes of the meeting\nStudy design: open-label, randomised, two-period crossover.\n"
    doc = read_file("minutes.txt", body).document
    assert doc is not None and doc.role == "study_report"          # roles.py infers it from the design line
    got = doc_types(doc, name="minutes.txt")
    assert got.types == ("other",) and not got.by_code


def test_the_same_file_is_typed_the_same_twice() -> None:
    file = PACKAGE_1 / "Technical request - PBBM VBE for site change.docx"
    assert _typed(file.name, file.read_bytes()) == _typed(file.name, file.read_bytes())


@pytest.mark.parametrize("title,expected", [
    ("Clinical Study Report - Synopsis", "csr_synopsis"),
    ("Clinical Study Report (Synopsis)", "csr_synopsis"),
    ("CSR: Synopsis", "csr_synopsis"),
    ("Study Protocol – Synopsis", "protocol_synopsis"),
    ("Synopsis of Clinical Study Report", "csr_synopsis"),
])
def test_a_synopsis_title_with_punctuation(title: str, expected: str) -> None:
    assert _typed("scan0001.txt", f"{title}\nSome text.\n".encode()).types == (expected,)


def test_an_appendix_headed_just_protocol() -> None:
    body = "Clinical Study Report XYZ-101\nText.\nAppendix 1: Protocol\nAppendix 2: Protocol Deviations\n"
    assert _typed("scan0001.txt", body.encode()).types == ("csr", "protocol")
    deviations = "Clinical Study Report XYZ-101\nText.\nAppendix 2: Protocol Deviations\n"
    assert _typed("scan0001.txt", deviations.encode()).types == ("csr",)


@pytest.mark.parametrize("reference", ["Clinical Study Protocol Number: ABC-1", "Study Report No. 12"])
def test_a_reference_number_is_not_the_title(reference: str) -> None:
    body = f"{reference}\nBioanalytical Report\n"
    assert _typed("scan0001.txt", body.encode()).types == ("bioanalytical_report",)


def test_a_workbook_of_several_known_tables_takes_each_type() -> None:
    wb = openpyxl.Workbook()
    wb.active.title = "PK"
    wb.active.append(["Subject", "Time (h)", "Concentration (ng/mL)"])
    demographics = wb.create_sheet("Demo")
    demographics.append(["Subject", "Age", "Sex", "Weight (kg)", "Height (cm)"])
    for i in range(1, 6):
        wb.active.append(["001", i, 10 * i])
        demographics.append([f"00{i}", 30, "M", 70, 175])
    data = io.BytesIO()
    wb.save(data)
    got = _typed("transfer.xlsx", data.getvalue())
    assert got.types == ("concentration_listing", "demographics_listing"), got.evidence


def test_a_column_header_does_not_make_a_data_file_a_report() -> None:
    assert _typed("data.csv", b"Study report,Value\nA,1\n").types == ("other",)
