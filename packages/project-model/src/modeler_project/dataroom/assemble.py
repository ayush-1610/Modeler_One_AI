"""The Data room put together (plan 2026-11-21 v2 §5-§8): from the agents' descriptions and quoted facts, code reads
and checks every value, joins them across files, applies the rules, and proposes the decisions, the data requests, the
simulation plan and the PK-Sim inputs. Nothing is invented: what no file gives is Missing, with a data request.
"""

from __future__ import annotations

import hashlib
import math
import re
import statistics
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Any

from modeler_intake.room import document_parts, document_text, unmarked
from modeler_intake.room_specs import Extraction, QuestionCard
from modeler_intake.source_model import SourceDocument
from modeler_project.dataroom import checklist, elimination
from modeler_project.dataroom.administration import (
    DOSE_UNIT_NOT_STATED,
    FORM_LABEL,
    INFUSION_LABEL,
    NO_ROUTE,
    ROUTE_LABEL,
    arm_administration,
    arm_dose,
    comedication,
    dose_in_mg,
    dose_unit,
    drug_part,
    infusion_key,
    oral_form,
    route_of,
)
from modeler_project.dataroom.bestats import be_results, csr_values
from modeler_project.dataroom.clinical import (
    _code_key,
    analyte_of,
    analytes_in,
    assignments,
    dose_arms,
    dose_durations,
    for_analyte,
    listed_subjects,
    place_of,
    samples_from,
    study_view,
    subject_id,
    unnamed_lines,
)
from modeler_project.dataroom.detectors import detect
from modeler_project.dataroom.dosecard import DECISION as DOSE_BASIS
from modeler_project.dataroom.dosecard import SlotMw, base_ratio, basis_decision, dose_card, held_back
from modeler_project.dataroom.extract import (
    COUNT_FIELDS,
    check_fact,
    count_in,
    number_of,
    parse_number,
    read_table,
)
from modeler_project.dataroom.invitro import (
    batch_products,
    composition_rows,
    dissolution_views,
    dose_number,
    excipient_checks,
    f2_pairs,
    limiting_steps,
    method_checks,
    named_in,
    sink_index,
    solubility_from_facts,
    solubility_rows,
)
from modeler_project.dataroom.layout import build_layout, needs_you, required_from_drafts
from modeler_project.dataroom.model import (
    EXCLUDED_BY_HAND,
    NO_ONE_EXCLUDED,
    SETS_STAND,
    Arm,
    CheckedFact,
    Chip,
    ClientMean,
    DataRequest,
    DataRoomView,
    DissolutionView,
    FileView,
    InputChoice,
    InputRow,
    Option,
    PlanRow,
    Problem,
    ReadTable,
    RoomDecision,
    RoomStudy,
    Section,
    SolubilityRow,
    Value,
)
from modeler_project.dataroom.observed import statistic_words
from modeler_project.dataroom.rules import Rules, load_rules
from pbpk_domain.cpf.formulations import WEIBULL_PARAMETERS

# The PK-Sim human population databases (harvested: services/engine-worker/golden/catalog.json "populations") a study's
# stated ethnicity is matched to; Pregnant and Preterm are special populations, not offered here.
POPULATIONS = ("European_ICRP_2002", "Asian_Tanaka_1996", "Japanese_Population", "WhiteAmerican_NHANES_1997",
               "BlackAmerican_NHANES_1997", "MexicanAmericanWhite_NHANES_1997")
_ETHNICITY = (("japanese", "Japanese_Population"), ("mexican", "MexicanAmericanWhite_NHANES_1997"),
              ("african", "BlackAmerican_NHANES_1997"), ("black", "BlackAmerican_NHANES_1997"),
              ("white american", "WhiteAmerican_NHANES_1997"), ("asian", "Asian_Tanaka_1996"),
              ("indian", "Asian_Tanaka_1996"), ("chinese", "Asian_Tanaka_1996"), ("korean", "Asian_Tanaka_1996"),
              ("caucasian", "European_ICRP_2002"), ("european", "European_ICRP_2002"), ("white", "European_ICRP_2002"))
# How a decision names each database to a person (the option's id is the harvested name, which the PK-Sim inputs show)
POPULATION_LABELS = {"European_ICRP_2002": "European (ICRP 2002)", "Asian_Tanaka_1996": "Asian (Tanaka 1996)",
                     "Japanese_Population": "Japanese", "WhiteAmerican_NHANES_1997": "White American (NHANES 1997)",
                     "BlackAmerican_NHANES_1997": "Black American (NHANES 1997)",
                     "MexicanAmericanWhite_NHANES_1997": "Mexican American (NHANES 1997)"}
# The PK-Sim meal templates (harvested: catalog.json "event_templates")
MEAL_STANDARD, MEAL_HIGH_FAT = "Meal: Standard (Human)", "Meal: High-fat breakfast (Human)"
# Compound parameters: CPF id, PK-Sim name (pbpk_domain/parameters/registry.yaml), the fact field, the unit stored
# (the label is the registry's PK-Sim name where it has one, else a plain label)
COMPOUND = (("phys.mw", "Molecular weight", "substance.mw", "g/mol"),
            ("phys.pka.base.0", "pKa (basic)", "substance.pka", ""),
            ("phys.logp", "Lipophilicity", "substance.logp", "Log Units"),
            ("phys.solubility.ref", "Solubility at reference pH", "substance.solubility", "mg/ml"),
            ("bind.fu", "Fraction unbound (plasma, reference value)", "adme.fu", "fraction"),
            ("dist.bp_ratio", "Blood-to-plasma ratio", "adme.bp_ratio", ""),
            ("perm.intestinal", "Specific intestinal permeability (transcellular)", "substance.permeability", "cm/min"))
# a permeability measured in a cell or membrane assay, as files write it
_CELL_ASSAY = re.compile(r"(?i)caco|mdck|pampa|\bpapp\b|apparent\s+permeab|lls?-?pk1|\bcm\s*/\s*s(?:ec)?\b|\bnm\s*/\s*s\b|10\s*[-−]\s*6")
# Which checklist topics a fact field or a table kind covers (the requirement checklist reads the same map)
_TOPIC_FIELDS = checklist.TOPIC_FIELDS
_TOPIC_TABLES = checklist.TOPIC_TABLES
_LITERATURE_TOPICS = {"literature", "label"}
_PAPER_NOTE = "a published source reports"      # the start of a Value's note about a disagreeing paper


def _paper_notes(papers: Iterable[CheckedFact]) -> list[str]:
    """Each paper's note: "a published source reports 421.5 g/mol (D/paper.txt, body)"."""
    return [f"{_PAPER_NOTE} {g.fact.value}{' ' + g.fact.unit if g.fact.unit else ''} ({g.chip.file}, {g.chip.part})"
            for g in papers if g.chip]


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9.]+", " ", text.lower()).strip()


def _same_study(a: str, b: str) -> bool:
    return bool(a) and bool(b) and (_norm(a) == _norm(b) or _norm(a).replace(" ", "") in _norm(b).replace(" ", "")
                                    or _norm(b).replace(" ", "") in _norm(a).replace(" ", ""))


class Inputs:
    """What the Data room is assembled from (the store's state): the files and their read documents, the question card,
    the agents' answers per file, the modeler's decisions, values entered by a person, request edits, and the free
    base's molecular weight accepted in the slot review (`slot_mw`, the CPF's: the dose card works with it, T69)."""

    def __init__(self, *, files: Sequence[FileView], docs: Mapping[str, SourceDocument], question: QuestionCard | None = None,
                 question_confirmed: bool = False, extractions: Sequence[Extraction] = (),
                 decisions: Mapping[str, Mapping[str, str]] | None = None, entered: Sequence[Value] = (),
                 request_edits: Mapping[str, Mapping[str, str]] | None = None,
                 reviews: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
                 writing: Mapping[str, Mapping[str, str]] | None = None,
                 scans: Mapping[str, SourceDocument] | None = None, slot_mw: SlotMw | None = None) -> None:
        self.files, self.docs, self.question, self.question_confirmed = files, docs, question, question_confirmed
        # the read documents of the files with a page read by OCR or not read (by sha256), for their grades (R2): a
        # file no agent could read has no extraction pointing into it, so it is not among `docs`
        self.scans = dict(scans or {})
        self.extractions, self.decisions, self.entered = extractions, dict(decisions or {}), entered
        self.request_edits = dict(request_edits or {})
        self.reviews = dict(reviews or {})
        self.writing = dict(writing or {})
        self.slot_mw = slot_mw


def _agree(facts: Sequence[CheckedFact], tolerance: float) -> bool:
    numbers = [f.number for f in facts if f.number is not None]
    if len(numbers) == len(facts) and numbers:
        return max(numbers) - min(numbers) <= tolerance / 100 * max(abs(x) for x in numbers)
    return len({_norm(f.fact.value) for f in facts}) == 1


def _value_status(facts: Sequence[CheckedFact], literature_files: set[str], tolerance: float) -> tuple[str, list[CheckedFact]]:
    """sponsor (one source), verified (sources in two files agree), conflict (they differ), literature (only papers,
    labels, databases)."""
    files = {f.chip.file for f in facts if f.chip}
    if not _agree(facts, tolerance):
        return "conflict", list(facts)
    if all(f.chip and f.chip.file in literature_files for f in facts):
        return "literature", list(facts)
    return ("verified" if len(files) > 1 else "sponsor"), list(facts)


def _split_papers(got: Sequence[CheckedFact], paper_files: set[str], tolerance: float
                  ) -> tuple[list[CheckedFact], list[CheckedFact]]:
    """The facts a value is judged on, and the papers that disagree with the client (owner, 2026-12-04: client data stays
    the value; a disagreeing paper is a note, not a conflict). Papers alone, or the client alone, are judged as they are.
    A paper is a file whose triage topics are all literature or label (`paper_files`)."""
    client = [f for f in got if not (f.chip and f.chip.file in paper_files)]
    papers = [f for f in got if f.chip and f.chip.file in paper_files]
    if not client or not papers:
        return list(got), []
    kept, noted = list(client), []
    for paper in papers:
        (kept if _agree([*client, paper], tolerance) else noted).append(paper)
    return kept, noted



def _pka_clusters(facts: Sequence[CheckedFact], tolerance: float) -> list[list[CheckedFact]]:
    """The pKa of one type that the facts give, each as the facts that state it (T27, walkthrough T3-M3). One file that
    states several pKa of a type states several values of the drug ("pKa 12.4 (strongly basic biguanide); a second pKa of
    2.8"), never two sources that disagree: two facts of one file share a pKa only when they agree. A fact of another file
    joins the nearest pKa that agrees with it or that its file does not state yet, so a file stating a subset of another's
    pKa agrees with it, and a file stating another value of one of them disagrees on that one only. In the facts' order."""
    def file_of(f: CheckedFact) -> object:
        return f.chip.file if f.chip else id(f)

    def distance(f: CheckedFact, cluster: list[CheckedFact]) -> float:
        a, b = f.number, cluster[0].number
        return abs(a - b) if a is not None and b is not None else 0.0

    clusters: list[list[CheckedFact]] = []
    for f in facts:
        fits = [c for c in clusters if _agree([c[0], f], tolerance) or all(file_of(g) != file_of(f) for g in c)]
        if fits:
            min(fits, key=lambda c: distance(f, c)).append(f)
        else:
            clusters.append([f])
    return clusters


# the fields whose subject is the condition of the measurement (the medium, the pH: `solubility_from_facts` reads the
# medium from it), not the compound: a paper's value under another subject there is another measurement
_CONDITION_FIELDS = frozenset({"substance.solubility", "substance.logd"})


def _join_papers(groups: dict[tuple[str, str], list[CheckedFact]], paper_files: set[str], rules: Rules) -> None:
    """A paper that names the drug differently ("Drugx" in the client's file, no name in the paper's) is about the same
    drug: per field (and per pKa type), where exactly one group has a client fact about the drug (its subject not a
    metabolite or a labelled form, `_NOT_THE_DRUG`), every papers-only group whose subject is not one either joins it, so
    the paper is a note or a verification on the client's value, not a value of its own (code review, 2026-12-04). A
    subject that is a lab's reference compound is not the drug, and a field whose subject is its medium or pH is left as
    it is: a paper's FaSSIF solubility, or its metoprolol permeability, is not a note on the client's value. A paper that
    names no subject joins only if none of its quotes names a reference compound or a metabolite or labelled form
    ("metoprolol Caco-2 Papp 25", "Metabolite M1 MW 428.5": re-review I-D)."""
    def papers_only(key: tuple[str, str]) -> bool:
        return all(f.chip and f.chip.file in paper_files for f in groups[key])

    def quotes_another(key: tuple[str, str]) -> bool:
        return not key[1].partition("|")[0] and any(
            rules.reference_compound(f.fact.quote) or _NOT_THE_DRUG.search(f.fact.quote) for f in groups[key])

    kinds: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    for key in groups:
        if key[0] not in _CONDITION_FIELDS:
            kinds[(key[0], key[1].partition("|")[2])].append(key)
    for keys in kinds.values():
        drug = [k for k in keys if not _NOT_THE_DRUG.search(k[1].partition("|")[0])
                and not rules.reference_compound(k[1].partition("|")[0])]
        client = [k for k in drug if not papers_only(k)]
        if len(client) == 1:
            for k in drug:
                if k != client[0] and papers_only(k) and not quotes_another(k):
                    groups[client[0]] += groups.pop(k)


def _values(facts: Sequence[CheckedFact], prefix: str, labels: Mapping[str, str], literature_files: set[str],
            rules: Rules, paper_files: set[str]) -> list[Value]:
    groups: dict[tuple[str, str], list[CheckedFact]] = defaultdict(list)
    for f in facts:
        if f.ok and f.fact.field.startswith(prefix):
            subject = _norm(f.fact.subject or f.fact.product)
            if f.fact.field == "substance.pka":
                # an ampholyte states an acidic and a basic pKa: two values, not a conflict (a new delivery, 2026-11-24)
                subject += f"|{pka_type(f'{f.fact.value} {f.fact.quote}') or f.number}"
            groups[(f.fact.field, subject)].append(f)
    if prefix in ("substance.", "adme."):
        _join_papers(groups, paper_files, rules)    # the drug's own values (a product, batch or study is named apart)
    tolerance = rules.conflicts.relative_tolerance_percent
    for key in [k for k in groups if k[0] == "substance.pka"]:
        # the pKa one file states are each a value, not sources that disagree (T27)
        for i, cluster in enumerate(_pka_clusters(groups.pop(key), tolerance)):
            groups[(key[0], f"{key[1]}|{i}")] = cluster
    out = []
    for (field, _subject), all_got in sorted(groups.items()):
        got, disagreeing = _split_papers(all_got, paper_files, tolerance)
        # the status comes from the client's facts alone (papers on opposite sides of it, each within the tolerance, are no
        # conflict); an agreeing paper only makes a "sponsor" value "verified"
        client = [f for f in got if not (f.chip and f.chip.file in paper_files)] or got
        status, _ = _value_status(client, literature_files, tolerance)
        if status == "sponsor" and len(client) < len(got):
            status = "verified"
        first = client[0]
        others = tuple(Value(key=field, label=labels.get(field, field), value=g.number if g.number is not None else g.fact.value,
                             unit=g.fact.unit, as_written=g.fact.value, status="sponsor", sources=(g.chip,) if g.chip else ())
                       for g in client[1:]) if status == "conflict" else ()
        notes = [first.fact.note] if first.fact.note else []
        notes += _paper_notes(disagreeing)
        out.append(Value(key=field + (f"[{first.fact.subject}]" if first.fact.subject else ""), label=labels.get(field, field),
                         value=first.number if first.number is not None else first.fact.value, unit=first.fact.unit,
                         as_written=first.fact.value, status=status,  # type: ignore[arg-type]
                         sources=tuple(g.chip for g in got if g.chip), note="; ".join(notes), others=others))
    return out


# a demographics column's unit -> the factor to PK-Sim's (age in years, weight in kg, height in cm)
_UNIT_TO_PKSIM = {("height", "m"): 100.0, ("height", "in"): 2.54, ("height", "inch"): 2.54, ("weight", "lb"): 0.45359237,
                  ("weight", "lbs"): 0.45359237, ("age", "months"): 1 / 12}


def _demographics(tables: Sequence[ReadTable], members: Sequence[str]) -> dict[str, float | str | int]:
    """Mean, SD and range of age, weight and height over the subjects of a set; the sexes counted."""
    rows: dict[str, tuple[dict[str, str], bool]] = {}    # subject -> its cells, and whether its table writes 71,9
    factors: dict[str, float] = {}
    for table in tables:
        for row in table.rows:
            if row.summary:
                continue
            one = {c.role: c.text for c in row.cells}
            for c in row.cells:
                factor = _UNIT_TO_PKSIM.get((c.role, c.unit.strip().lower()))
                if factor:
                    factors[c.role] = factor
            if one.get("subject", "").strip():
                rows[subject_id(one["subject"])] = (one, table.decimal_comma)
    chosen = [rows[s] for s in members if s in rows] or list(rows.values())
    out: dict[str, float | str | int] = {"n": len(chosen)}
    for role in ("age", "weight", "height", "bmi"):
        xs = [x * factors.get(role, 1.0) for r, comma in chosen
              if (x := parse_number(r.get(role, ""), decimal_comma=comma)) is not None]
        if xs:
            out[f"{role}_mean"] = round(statistics.fmean(xs), 2)
            out[f"{role}_sd"] = round(statistics.stdev(xs), 2) if len(xs) > 1 else 0.0
            out[f"{role}_min"], out[f"{role}_max"] = min(xs), max(xs)
    sexes = [r.get("sex", "").strip().upper()[:1] for r, _comma in chosen if r.get("sex", "").strip()]
    if sexes:
        out["male"], out["female"] = sexes.count("M"), sexes.count("F")
    return out


_CODE = re.compile(r"^\s*(?:treatment\s+)?([A-Z][A-Z0-9]{0,2}|\d{1,2})\s*[=:]\s*(.+?)\s*$", re.IGNORECASE)


def _unwrap(text: str) -> str:
    """A table cell's lines as one line where a line runs on: a line that ends no sentence and is followed by one that
    starts no code ("USP 500\nmg (site B)"); a line ending in ".", ";", "!" or "?" and a line starting a code stay apart."""
    out: list[str] = []
    for line in text.split("\n"):
        starts = _CODE.match(line)
        code = bool(starts) and starts.group(1).upper() == starts.group(1)
        if out and line.strip() and not code and not re.search(r"[.;!?]\s*$", out[-1]):
            out[-1] = f"{out[-1].rstrip()} {line.strip()}"
        else:
            out.append(line)
    return "\n".join(out)


def _code_pairs(text: str) -> list[tuple[str, str]]:
    """The codes a sentence defines: "B = test product; A = reference product", "A: Refamide 100 mg (Lot R-12).
    Treatment B: Exampleamide 100 mg"; each meaning stops at ";", at a sentence's end or at the next code. A line break
    that starts no code is a wrap of the line (a PDF table cell's: "USP 500\nmg (site B)", T3-M4 of 2026-12-07)."""
    text = _unwrap(text)
    pieces = re.split(r";|\n|\.\s+(?=\S)|,\s*(?=(?:treatment\s+)?[A-Z][A-Z0-9]{0,2}\s*[=:])", text, flags=re.IGNORECASE)
    out = []
    for piece in pieces:
        m = _CODE.match(piece)
        if m and m.group(1).upper() == m.group(1):
            out.append((m.group(1), m.group(2).rstrip(".")))
    return out


def _word(word: str, text: str) -> bool:
    return re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text.lower()) is not None


def population_of(text: str) -> str | None:
    """The harvested PK-Sim population a stated ethnicity matches, by whole words, the longest phrase first ("white
    American" before "white"; "Caucasian" is not "Asian")."""
    for word, db in sorted(_ETHNICITY, key=lambda wd: -len(wd[0])):
        if _word(word, text):
            return db
    return None


def sex_of(text: str) -> str | None:
    """MALE, FEMALE, MIXED or None from words ("male", "men", "women", "female", "both sexes")."""
    female = any(_word(w, text) for w in ("female", "females", "women", "woman"))
    male = any(_word(w, text) for w in ("male", "males", "men", "man"))
    if _word("both sexes", text) or (male and female):
        return "MIXED"
    return "FEMALE" if female else ("MALE" if male else None)


def pka_type(text: str) -> str | None:
    t = text.lower()
    acid = any(w in t for w in ("acid", "acidic", "carboxyl", "phenol", "sulfonamide"))
    base = any(w in t for w in ("base", "basic", "amine", "amino", "piperidine", "pyridine"))
    return None if acid == base else ("acid" if acid else "base")


_UNBOUND_WORDS = re.compile(r"(?i)\bunbound\b|\bfree\s+fraction\b|\bfraction\s+free\b|\bfu\b|\bf\s*u\b")
_BOUND_WORDS = re.compile(r"(?i)(?<!un)\bbound\b|\bbinding\b")
_NUMBER_IN_TEXT = re.compile(r"(?<![\d.,])\d+(?:[.,]\d+)?(?![\d])")


def _value_spans(value: float, text: str) -> list[tuple[int, int]]:
    """Where the value is written in the quote ("91", "91.0", "0,09"), as (start, end)."""
    out = []
    for m in _NUMBER_IN_TEXT.finditer(text):
        try:
            written = float(m.group().replace(",", "."))
        except ValueError:
            continue
        if math.isclose(written, value, rel_tol=1e-9, abs_tol=1e-12):
            out.append(m.span())
    return out


def fraction_unbound(value: float, unit: str, text: str) -> tuple[float | None, str]:
    """The fraction unbound from a binding value as written: a fraction (0-1) as is; a percentage bound or unbound by
    the words beside it ("95 % bound", "fu 5 %"); None with the reason when the words do not say which.

    The value's own place in the quote decides, never the quote as a whole: "About 91 % bound (fraction unbound
    0.09)" holds a percent and a fraction, so 0.09 is the fraction unbound and 91 is a percent bound (2026-11-28,
    validation project 2: the quote's "%" made 0.09 a percent, fu 0.0009; its "unbound" made 91 % unbound, fu 0.91).
    A value the quote does not show is judged by the whole quote, as before."""
    spans = _value_spans(value, text)
    if spans:
        after_percent = [re.match(r"\s*%", text[end:]) is not None for _start, end in spans]
        percent = "%" in unit or value > 1 or any(after_percent)
    else:
        percent = "%" in unit or "%" in text or value > 1
    if not percent:
        return (value, "") if 0 <= value <= 1 else (None, f"{value:g} is not a fraction")
    if spans:
        start, end = spans[0]
        end += len(m.group()) if (m := re.match(r"\s*%", text[end:])) else 0

        def distance(m: re.Match) -> int:
            return start - m.end() if m.end() <= start else m.start() - end

        near = [(distance(m), "unbound") for m in _UNBOUND_WORDS.finditer(text)]
        near += [(distance(m), "bound") for m in _BOUND_WORDS.finditer(text)]
        near = [n for n in near if n[0] >= 0]
        word = min(near)[1] if near else None
    else:
        t = text.lower()
        unbound_any = _UNBOUND_WORDS.search(t) is not None
        word = "unbound" if unbound_any else ("bound" if _BOUND_WORDS.search(t) else None)
    if word == "unbound":
        return round(value / 100, 6), f"{value:g} % unbound"
    if word == "bound":
        return round(1 - value / 100, 6), f"from {value:g} % bound"
    return None, f"{value:g} %: the file does not say bound or unbound"


_TIME_WORDS = r"(h|hr|hrs|hour|hours|min|mins|minute|minutes)"


def food_of(text: str) -> str | None:
    """An arm's food state as its definition words it: "fed" (fed, a meal, a breakfast, with food), "fasted" (fasted,
    fasting, an empty stomach); None when it says neither. "Fed" wins when both are written ("a high-fat breakfast
    after an overnight fast")."""
    low = text.lower()
    if re.search(r"\bfed\b|\bmeal\b|breakfast|with food|high[- ]fat|\bfed state", low):
        return "fed"
    if re.search(r"\bfast(?:ed|ing)?\b|empty stomach", low):
        return "fasted"
    return None


# a time that measures a fast ("a fast of at least 10 hours", "fasted for 10 h", "a 10 h fast"): never a meal time
_FAST_BEFORE = re.compile(r"(?i)\bfast(?:ing|ed)?(?:\s+(?:period|overnight))?\s+(?:of|for|lasting)?\s*"
                          r"(?:at\s+least|a\s+minimum\s+of|minimum|approximately|about|~)?\s*$")
_FAST_AFTER = re.compile(r"(?i)\s*(?:of\s+)?(?:fast|fasting|overnight\s+fast)\b")
# a time that measures how long ("eaten within 25 minutes", "for 10 hours", "over 30 min"): a meal time only when its
# direction follows it at once ("within 30 minutes after the start of the meal"), not after a comma
_DURATION_BEFORE = re.compile(r"(?i)(?:\bwithin|\bfor|\bover|\blasting|\bduration\s+of|\bno\s+(?:more|less)\s+than|"
                              r"\bup\s+to|\bat\s+least|\ba\s+minimum\s+of|\bat\s+most|"
                              r"\b(?:eaten|consumed|finished|completed|ingested|taken)\s+in)"
                              r"\s*(?:about|approximately|~)?\s*$")
_DIRECTION_NEXT = re.compile(r"(?i)\s+(?:after|before|prior\s+to|post)\b")


def _is_duration(before: str, after: str) -> bool:
    """Whether a time written between `before` and `after` measures a fast or a duration rather than placing a meal."""
    if _FAST_BEFORE.search(before) or _FAST_AFTER.match(after):
        return True
    return _DURATION_BEFORE.search(before) is not None and _DIRECTION_NEXT.match(after) is None


def meal_times(text: str) -> list[float] | None:
    """Meal times in hours after the dose (negative: before it) from words: "lunch 4 h and dinner 10 h after dosing",
    "30 minutes before dosing", "at 4, 8 and 12 hours post-dose"; None when no time is written with its unit (a clock
    time such as "07:30" is not a time after the dose). The first direction word after a time decides it ("dinner 10 h
    after dosing, breakfast 30 min before" is 10 and −0.5), and a dose given after the meal puts the meal before the dose
    ("the dose 30 minutes after the start of breakfast" is −0.5): a meal's sign is what places it on the fed arms only.
    A duration is no meal time (`_is_duration`): "eaten within 25 minutes", "an overnight fast of at least 10 hours"."""
    out: list[float] = []
    for m in re.finditer(r"((?:\d+(?:\.\d+)?\s*(?:,|and|&|or)\s*)*\d+(?:\.\d+)?)\s*" + _TIME_WORDS + r"\b(?=(.{0,60}))",
                         text, re.IGNORECASE):
        if _is_duration(text[max(0, m.start() - 60):m.start()], text[m.end():]):
            continue
        numbers = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", m.group(1))]
        factor = 1 / 60 if m.group(2).lower().startswith("min") else 1.0
        way = re.search(r"\b(before|prior|pre|after|post)", m.group(3), re.IGNORECASE)
        before = way is not None and (way.group(1).lower() in ("before", "prior", "pre") or re.match(
            r"\s*(?:the\s+)?(?:start|beginning|onset|initiation)\s+of\b|\s*(?:a\s+|the\s+)?(?:[\w-]+\s+){0,2}?"
            r"(?:meal|breakfast)\b", m.group(3)[way.end():], re.IGNORECASE) is not None)
        out.extend(round((-x if before else x) * factor, 4) for x in numbers)
    return sorted(set(out)) or None


#: what every simulation plan row says: the room proposes, the frozen MS-01 split in the MAP decides (plan §7, B9)
PLAN_PROPOSED = "proposed; the MS-01 split decides"
#: what an oral study record without its water means (StudyRecord.water_ml_per_kg None), said wherever it is not given
WATER_DEFAULT = "PK-Sim's default (3.5 ml/kg) applies unless it is given"
# T84: the study a concentration table that names no study stands for until a person names it, and the room input they
# name it on (an entered value; the entered-value API's key pattern)
UNNAMED_STUDY = "unnamed study"
STUDY_ID_INPUT = "study.id"
_PER_KG = re.compile(r"(?i)(?:mg|µg|μg|mcg|ug|g)\s*/\s*kg\b")


def _study_not_named(tables: Sequence[ReadTable], named: Sequence[str]) -> Problem:
    """A concentration table that names no study (T84): blocking until a person names it, never the study "study"."""
    files = ", ".join(dict.fromkeys(t.description.file for t in tables))
    one = len(tables) == 1
    return Problem(code="STUDY_NOT_NAMED", severity="error", message=(
        f"the concentration table{'' if one else 's'} of {files} name{'s' if one else ''} no study (neither "
        f"{'its' if one else 'their'} description nor file name): the study's id is required; enter it on the Study id "
        "row, as the protocol or the report writes it" + (f" (the delivery names {', '.join(named)})" if named else "")))

_NUMBER_TEXT = r"\d+(?:\.\d+)?"
_RANGE = re.compile(rf"between\s+({_NUMBER_TEXT})\s+and\s+({_NUMBER_TEXT})|({_NUMBER_TEXT})\s*(?:-|–|—|to)\s*({_NUMBER_TEXT})",
                    re.IGNORECASE)
_CENTRAL = re.compile(r"\b(mean|average|median)\b", re.IGNORECASE)
# an inclusion limit, not a summary ("18 years or older", "≥ 18", "up to 55"): no central value is read from it
_LIMIT = re.compile(r"[≥≤<>]|\b(?:older|over|above|at least|or more|younger|under|up to|minimum|maximum)\b", re.IGNORECASE)
# a demographic's units in PK-Sim's own (years, kg, cm; none written: those), and the unit words looked for in its text,
# in this order; another unit is converted by `_UNIT_TO_PKSIM` or, unknown, not used
_PKSIM_UNIT = {"age": ("", "years", "year", "yrs", "yr", "y"), "weight": ("", "kg"), "height": ("", "cm")}
_UNIT_WORDS = {"age": ("years", "year", "yrs", "yr", "months"), "weight": ("kg", "lbs", "lb"),
               "height": ("cm", "inches", "inch", "m")}


def mean_and_range(text: str) -> tuple[float | None, tuple[float, float] | None, str]:
    """A demographic as a synopsis writes it: the stated central value, the range, and the word naming the central value
    ("mean", "median"; "" for a bare number such as "32 ± 8" or "32 (19–45)"). "mean age 32 years (range 19–45)" is
    (32, (19, 45), "mean"); "19 to 45 years" and "between 19 and 45" are (None, (19, 45), ""): no central value is made
    from a range, nor read from an inclusion limit ("18 years or older")."""
    found = _RANGE.search(text)
    low, high = (found.group(1) or found.group(3), found.group(2) or found.group(4)) if found else (None, None)
    span = (float(low), float(high)) if low and high and float(low) < float(high) else None
    rest = text[:found.start()] + " " + text[found.end():] if found and span else text
    word = _CENTRAL.search(rest)
    if word is None and _LIMIT.search(rest):
        return None, span, ""
    after = rest[word.end():] if word else rest
    central = re.search(rf"(?<![\d.]){_NUMBER_TEXT}", after)
    return (float(central.group(0)) if central else None), span, (word.group(1).lower() if word and central else "")


class StatedDemographic:
    """A study's age, weight or height as its files state it (no demographics table): the central value in PK-Sim's unit,
    the range, the status and sources of the fact, and a note with the words as written."""

    def __init__(self, mean: float | None = None, span: tuple[float, float] | None = None, status: str = "missing",
                 sources: tuple[Chip, ...] = (), note: str = ""):
        self.mean, self.span, self.status, self.sources, self.note = mean, span, status, sources, note


def stated_demographic(view: RoomStudy, role: str) -> StatedDemographic:
    """`study.age` / `study.weight` / `study.height` of the study, read with `mean_and_range` in PK-Sim's unit (years,
    kg, cm); a unit the words give that is not one of these is converted (lb, m, months) or, unknown, left Missing."""
    fact = next((v for v in view.facts if v.key.split("[")[0] == f"study.{role}"), None)
    if fact is None:
        return StatedDemographic()
    written = f"{fact.as_written} {fact.unit if fact.unit not in fact.as_written else ''}".strip()
    central, span, word = mean_and_range(fact.as_written)
    unit = fact.unit.strip().lower() or next((u for u in _UNIT_WORDS[role]
                                              if re.search(rf"(?<![a-z]){u}(?![a-z])", fact.as_written.lower())), "")
    unit = "inch" if unit == "inches" else unit
    factor = 1.0 if unit in _PKSIM_UNIT[role] else _UNIT_TO_PKSIM.get((role, unit))
    if factor is None:
        return StatedDemographic(sources=fact.sources, note=f"as written: {written}; its unit {unit!r} is not converted")
    scaled = (round(central * factor, 2) if central is not None else None,
              (round(span[0] * factor, 2), round(span[1] * factor, 2)) if span else None)
    said = f"as written: {written}" + (f" ({word})" if word and word != "mean" else "")
    if scaled[0] is None:
        return StatedDemographic(span=scaled[1], sources=fact.sources, note=(
            f"{said}: no mean is stated" + (f", only the range {scaled[1][0]:g}–{scaled[1][1]:g}" if scaled[1] else "")))
    return StatedDemographic(mean=scaled[0], span=scaled[1], status=fact.status, sources=fact.sources, note=said)


def convention_words(medium: str, ph: float, decision: RoomDecision | None) -> str:
    """How a pH by convention (D4) is labelled wherever it is used: never as the sponsor's."""
    who = decision.by if decision is not None and decision.by else "a person"
    return f"pH {ph:g} by convention for {medium}, not stated (confirmed by {who})"


def _highest(view: DissolutionView) -> float:
    return max((m for m in view.mean if not math.isnan(m)), default=0.0)     # NaN: a time with no unit's value


def release_remark(view: DissolutionView, rules: Rules) -> str:
    """What a Weibull release leaves out of a profile, said beside the release decision and in the evidence sent (the
    behaviour is the SME's to change: the Dissolution register refuses a plateau and sends a very rapid release as
    dissolved); "" when nothing."""
    where = f"{view.medium or 'medium not stated'} · batch {view.batch}"
    if view.plateau:
        return (f"{where} levels off at {_highest(view):.0f} %: a Weibull curve rises to 100 %; the SME decides "
                "(dissolution_similarity / MS-01)")
    if view.very_rapid:
        return (f"{where} releases ≥ {rules.dissolution.very_rapid_percent:g} % within "
                f"{rules.dissolution.very_rapid_within_min:g} min: it is sent as its Weibull fit, where the Dissolution "
                "register would send it as dissolved; the SME decides (dissolution_similarity / MS-01)")
    return ""


def _set_apart(text: str, names: Sequence[str]) -> str | None:
    """The one of `names` whose own words (those no other name has) are all in `text`, and no other name's own words
    are: "clinical formulation, batch QF-C-0921" is "Quorafen 50 mg tablet (clinical formulation)" when the other product
    is "(commercial formulation)". None when no name or two."""
    words = {n: set(_norm(n).split()) for n in names}
    said = set(_norm(text).split())
    own = {n: w - set().union(*(v for m, v in words.items() if m != n)) for n, w in words.items()}
    hits = [n for n in names if own[n] and own[n] <= said]
    return hits[0] if len(hits) == 1 and not any(own[m] & said for m in names if m != hits[0]) else None


#: a site as a label names it: "site A", "Site: B", "plant 2" (the site's mark upper-case or a number, not "site of")
_SITE = re.compile(r"\b(?i:site|plant|facility)\b\s*[:#]?\s*([A-Z]{1,2}|\d{1,2})\b(?![-\w])")


def _sites(text: str) -> set[str]:
    return {m.lower() for m in _SITE.findall(text)}


def _site_in(text: str, names: Sequence[str]) -> str | None:
    """The one of `names` whose own site the text names ("(site A, commercial)" is "…, site A (commercial)"; a person
    names products by their site, T3-M4 of 2026-12-07); None when the text names no site, two, or one no name has."""
    said = _sites(text)
    hits = [n for n in names if _sites(n) & said]
    return hits[0] if len(said) == 1 and len(hits) == 1 else None


def _product_of(code: str, meaning: str, product: str, question: QuestionCard | None,
                batches: Mapping[str, str]) -> tuple[str, str]:
    """An arm's product on the question card, and how it was tied when no document names it (said on the page, the
    owner's choice of 2026-11-24): the product its fact names; the card's only product of the role its meaning names;
    the card's product its words or its batch name; the card's only product."""
    names = [p.name for p in (question.products if question else ())]
    if product:
        return named_in(product, names) or product, ""
    text = f"{code} {meaning}"
    for role in ("reference", "reformulated", "test"):
        if role in meaning.lower():
            of_role = [p.name for p in (question.products if question else ()) if p.role == role]
            if len(of_role) == 1:
                return of_role[0], f"the question card's only {role} product"
    if names and (card := named_in(meaning, names) or _set_apart(text, names)):
        return card, f"the arm's own words name it ({meaning or code})"
    of_batch = {named_in(of, names) for batch, of in batches.items() if batch and f" {batch} " in f" {_norm(text)} "}
    if names and (card := _site_in(meaning, names)) and of_batch <= {card, None}:     # its batch not another's
        return card, f"the arm's own words name its site, site {min(_sites(meaning)).upper()} ({meaning})"
    for batch, of in batches.items():
        if batch and f" {batch} " in f" {_norm(text)} ":
            card = named_in(of, names) or of
            return card, f"its batch {batch.upper()} is a batch of {card}"
    if len(names) == 1:
        return names[0], "the question card's only product"
    return "", ""


def _arms(facts: Sequence[CheckedFact], question: QuestionCard | None,
          batches: Mapping[str, str] | None = None) -> list[Arm]:
    """The study's treatment codes and what each stands for: one fact per code (its subject the code), or one sentence
    defining several ("B = test product; A = reference product"). A code's product is the fact's product, else the one
    code ties it to (`_product_of`), which the arm says."""
    out: dict[str, Arm] = {}
    roles = {p.name: p.role for p in (question.products if question else ())}
    for f in facts:
        # a sentence defining several codes ("A = reference; B = test") stands for each, whatever its subject (an agent
        # gave the study's number as the subject of such a sentence, 2026-11-22, and the study became a code)
        defined = _code_pairs(f.fact.value)
        single = bool(f.fact.subject.strip()) and len(defined) < 2
        pairs = [(f.fact.subject.strip(), f.fact.value.strip())] if single else defined
        # a meaning the agent cut at a line of the quote is read whole from the quote (T3-M4 of 2026-12-07)
        whole = dict(_code_pairs(f.fact.quote))
        pairs = [(code, whole[code] if code in whole and len(whole[code]) > len(meaning)
                  and _norm(meaning) in _norm(whole[code]) else meaning) for code, meaning in pairs]
        for code, meaning in pairs:
            product, tied = _product_of(code, meaning, f.fact.product if single else "", question, batches or {})
            out.setdefault(code, Arm(treatment=code, meaning=meaning, product=product, role=roles.get(product, ""),
                                     source=f.chip, tied=tied))
    return sorted(out.values(), key=lambda a: a.treatment)


def _single_arm(view: RoomStudy, question: QuestionCard | None) -> tuple[tuple[Arm, ...], list[Problem]]:
    """The arms of a study whose data name treatments its documents do not define: a single-arm study (one arm, one
    product: a multiple-dose study's days, or a code such as "QD") stands for each of the data's treatments with its one
    product, and says so; a study with no arm defined, on a card with one product, is that product's. A study with one
    arm and no product found asks which of the card's products it used (the new deliveries, 2026-11-24: a single-arm
    study had no product, the wrong role, and N = 0 in the plan)."""
    treatments = sorted({p.treatment for p in view.profiles} | {n.treatment for n in view.nca})
    roles = {p.name: p.role for p in (question.products if question else ())}
    names = list(roles)
    arms = list(view.arms)
    if not treatments or any(a.treatment in treatments for a in arms):
        return tuple(arms), []
    problems: list[Problem] = []
    if len(arms) == 1:
        (arm,) = arms
        how = f"the study's only arm ({arm.meaning or arm.treatment})" + (f"; {arm.tied}" if arm.tied else "")
        if not arm.product and len(names) > 1:
            problems.append(Problem(code="ARM_PRODUCT_UNKNOWN", message=(
                f"study {view.study_id} has one arm ({arm.meaning or arm.treatment}); no document says which of the "
                f"question card's products it used ({', '.join(names)}): name it")))
        return tuple(arm.model_copy(update={"treatment": t, "tied": how}) for t in treatments), problems
    if not arms and len(names) == 1:
        return tuple(Arm(treatment=t, product=names[0], role=roles[names[0]], tied="the question card's only product")
                     for t in treatments), problems
    return tuple(arms), problems


def _product_decision(sid: str, question: QuestionCard, facts: Sequence[CheckedFact],
                      batches: Mapping[str, str]) -> RoomDecision:
    """Which of the question card's products a single-arm study used, when no file of it names one: proposed first,
    confirmed by the person (the owner's rule 1, 2026-11-27; plan 2026-11-27-one-way-in step 3). Proposed: the product
    the study's own facts name most (its words, or a batch of it), the fact quoted; with none, the card's reference
    product, said to be a proposal to check."""
    products = list(question.products)
    names = [p.name for p in products]
    hits: dict[str, list[CheckedFact]] = {n: [] for n in names}
    for f in facts:
        if not f.ok:
            continue
        text = f"{f.fact.product} {f.fact.value}"
        card = named_in(text, names) or _set_apart(text, names)
        if not card:
            card = next((named_in(of, names) for batch, of in batches.items()
                         if batch and f" {batch} " in f" {_norm(text)} "), None)
        if card in hits:
            hits[card].append(f)
    ranked = sorted(names, key=lambda n: len(hits[n]), reverse=True)
    best = ranked[0]
    if hits[best] and (len(ranked) == 1 or len(hits[best]) > len(hits[ranked[1]])):
        why = f"the study's files name it: “{hits[best][0].fact.value[:120]}”"
        chips = tuple(h.chip for h in hits[best][:3] if h.chip)
    else:
        best = next((p.name for p in products if p.role == "reference"), names[0])
        why = (f"no file of {sid} names its product: proposed, the question card's "
               f"{'reference product' if any(p.role == 'reference' for p in products) else 'first product'}; check it in "
               "the protocol")
        chips = ()
    return RoomDecision(id=f"arm-product:{sid}", title=f"Product of {sid}",
                        question=f"Study {sid} has one arm, and no file says which product it used. Which was it?",
                        options=tuple(Option(id=p.name, label=p.name, detail=p.role) for p in products),
                        suggested=best, why=why, evidence=chips)


def _tie_product(view: RoomStudy, choice: RoomDecision, question: QuestionCard) -> RoomStudy:
    """The single arm's product as the person chose it, or as proposed until then (the send waits for the choice)."""
    roles = {p.name: p.role for p in question.products}
    product = _pick(choice)
    how = f"chosen by {choice.by}" if choice.chosen else "proposed, waiting for your choice"
    arms = tuple(a.model_copy(update={"product": product, "role": roles.get(product, ""),
                                      "tied": f"{a.tied}; {how}" if a.tied else how}) if not a.product else a
                 for a in view.arms)
    return view.model_copy(update={"arms": arms,
                                   "problems": tuple(p for p in view.problems if p.code != "ARM_PRODUCT_UNKNOWN")})


def _arm_decisions(sid: str, arms: Sequence[Arm], question: QuestionCard,
                   in_data: Collection[str] | None = None) -> list[RoomDecision]:
    """The tie-to-product control of each arm nothing ties to a card's product, that the send needs one for (T3-M4 of
    2026-12-07: the send blocked with no control): an arm of the data's treatments (`in_data`; None: every arm) whose
    words give no route other than oral. No suggestion: the choice is the person's."""
    return [RoomDecision(
        id=f"arm-product:{sid}:{a.treatment}", title=f"Arm {a.treatment} of {sid}",
        question=(f"No file ties arm {a.treatment} of {sid} ({a.meaning or 'no meaning given'}) to a product of the "
                  "question card. Which product is it?"),
        options=tuple(Option(id=p.name, label=p.name, detail=p.role) for p in question.products), suggested="",
        why="the arm's words name none of the card's products, their site or their role: no suggestion; the choice is yours",
        evidence=(a.source,) if a.source else ()) for a in arms
        if not a.product and (in_data is None or a.treatment in in_data) and route_of(a.meaning) not in ("iv", "other")]


def _tie_arms(sid: str, arms: Sequence[Arm], made: Sequence[RoomDecision], question: QuestionCard) -> tuple[Arm, ...]:
    """Each arm the person tied to a product, as they chose; an arm not chosen stays untied (the send waits)."""
    roles = {p.name: p.role for p in question.products}
    chosen = {d.id: d for d in made if d.chosen}
    return tuple(a.model_copy(update={"product": d.chosen, "role": roles.get(d.chosen, ""), "tied": f"chosen by {d.by}"})
                 if not a.product and (d := chosen.get(f"arm-product:{sid}:{a.treatment}")) else a for a in arms)


_TEST_ROLES = ("test", "reformulated")
_REFERENCE_ROLES = ("reference", "original")
#: the words a product's or batch's own label uses for its role (the card's role words, and the trade's)
_TEST_WORDS = ("test", "new formulation", "reformulat", "proposed", "generic")
_REFERENCE_WORDS = ("reference", "rld", "innovator", "marketed", "original", "listed drug", "old formulation")


def _by_role(products: Sequence[Any], roles: tuple[str, ...]) -> str | None:
    """The card's one product of these roles, else None."""
    named = [p.name for p in products if p.role in roles]
    return named[0] if len(named) == 1 else None


def _role_in(text: str, products: Sequence[Any]) -> tuple[str | None, str]:
    """The card's product a label's own role words point to (test or reference), with the word, else (None, "")."""
    low = f" {text.lower()} "
    for words, roles in ((_REFERENCE_WORDS, _REFERENCE_ROLES), (_TEST_WORDS, _TEST_ROLES)):
        hit = next((w for w in words if w in low), None)
        if hit and (card := _by_role(products, roles)):
            return card, hit
    return None, ""


_SPECIAL_WORDS = re.compile(r"(?i)\brenal\s+(?:impairment|insufficiency|failure|disease)\b|\bimpaired\s+(?:renal|hepatic|kidney|"
                            r"liver)\b|\bhepatic\s+(?:impairment|insufficiency|cirrhosis)\b|\bchild[- ]pugh\b|"
                            r"\bend[- ]stage\s+renal\b|\b(?:haemo|hemo)?dialysis\b|\bpatients?\b|\bpa?ediatric\b|"
                            r"\bchildren\b|\binfants?\b|\belderly\b|\bpregnan\w*|\b(?:mild|moderate|severe)\s+(?:renal|hepatic)\b")
_PHENOTYPE = re.compile(r"(?i)(?:PM|IM|EM|NM|RM|UM|UPM|poor|intermediate|extensive|normal|rapid|ultra-?rapid)s?")
_ENZYME = re.compile(r"(?i)\bCYP\s?\d[A-Z]\d+\b|\bUGT\d[A-Z]\d+\b|\bNAT2\b|\bSLCO1B1\b|\bTPMT\b")
_GENOTYPE_WORDS = re.compile(r"(?i)\bgenotyp\w*|\b(?:poor|intermediate|extensive|normal|rapid|ultra-?rapid)\s+metaboli[sz]ers?\b|"
                             r"\*\d+[A-Z]?\s*/\s*\*\d+")


def population_groups(facts: Sequence[CheckedFact], concentrations: Sequence[ReadTable]) -> Problem | None:
    """Why a study cannot be sent as one healthy mean (None when it can): its quoted facts or its concentrations' group
    column name a special population (renal or hepatic impairment, patients, children, the elderly, pregnancy) or
    genotype groups (CYP2C19 *2/*2, poor metabolisers). The room keeps neither, so its mean over the groups would be sent
    as healthy and fitted, where MS-01 classes such studies apart (SPECIAL, PGX) and judges each group (FINDINGS R8)."""
    texts = [t for f in facts if f.ok for t in (f.fact.value, f.fact.quote) if t]
    groups = sorted({c.text.strip() for t in concentrations for row in t.rows for c in row.cells
                     if c.role == "group" and c.text.strip()})
    headers = sorted({c.label.strip() for t in concentrations for row in t.rows for c in row.cells
                      if c.role == "group" and c.label.strip()})
    texts += groups + headers
    # a group column of metaboliser phenotypes only ("PM", "IM", "EM"), or headed by an enzyme ("CYP2C19")
    if (groups and all(_PHENOTYPE.fullmatch(g) for g in groups)) or any(_ENZYME.search(h) for h in headers):
        texts.insert(0, f"groups {', '.join(groups)}" + (f" under {', '.join(headers)}" if headers else "") + " (genotyped)")
    for pattern, code, what in ((_SPECIAL_WORDS, "SPECIAL_POPULATION", "a special population"),
                                (_GENOTYPE_WORDS, "GENOTYPE_GROUPS", "genotype groups")):
        if hit := next((t for t in texts if pattern.search(t)), None):
            return Problem(code=code, severity="error", message=(
                f"the files describe {what} ({hit[:140]!r}): the room does not keep such groups, and one mean over them "
                "would be sent as a healthy study and fitted. Not sent from here yet: enter each group's data on Inputs "
                "(it is classed apart there, never fitted)"))
    return None


def _matching_product(code: str, products: Sequence[Any]) -> str | None:
    """The card's one product whose name gives the route (and, for an oral one, the dosage form) that a treatment's own
    words give, in the part naming the drug; None when none or several do."""
    drugs = {p.name.split()[0] for p in products if p.name.split()}
    part = drug_part(code, drugs)
    route, form = route_of(part), oral_form([part])
    if route not in ("iv", "oral"):
        return None

    def fits(name: str) -> bool:
        theirs = oral_form([name])
        return route_of(name) == route and (route != "oral" or not form or not theirs or theirs == form)

    hits = [p.name for p in products if fits(p.name)]
    return hits[0] if len(hits) == 1 else None


def _code_decision(sid: str, code: str, codes: Sequence[str], question: QuestionCard,
                   facts: Sequence[CheckedFact]) -> RoomDecision:
    """Which of the card's products a treatment code stands for, when no file defines it: proposed first, confirmed by
    the person (the owner's rule 1; plan 2026-11-27-one-way-in, the remaining open choices). The study's own words that
    name the code beside a product or its role, quoted; else the code's letter (T the test product, R the reference);
    else the card's product in the same order as the codes, said to be a proposal to check."""
    products = list(question.products)
    names = [p.name for p in products]
    mine = re.compile(rf"(?<![A-Za-z0-9]){re.escape(code)}(?![A-Za-z0-9])")
    best, why, chips = "", "", ()
    for f in facts:
        if not (f.ok and mine.search(f.fact.value)):
            continue
        card = named_in(f.fact.value, names) or _set_apart(f.fact.value, names) or _role_in(f.fact.value, products)[0]
        if card:
            best, why, chips = card, f"the study's files say: “{f.fact.value[:120]}”", ((f.chip,) if f.chip else ())
            break
    if not best and code.strip().upper() in ("T", "TEST", "R", "REF", "REFERENCE"):
        test = code.strip().upper().startswith("T")
        if card := _by_role(products, _TEST_ROLES if test else _REFERENCE_ROLES):
            best, why = card, (f"no file defines treatment {code}; its letter is the usual mark of the "
                               f"{'test' if test else 'reference'} product: check it in the protocol's treatment table")
    if not best and (card := _matching_product(code, products)):
        # the treatment as the data write it ("MIDAZOLAM 3 mg ORAL SYRUP") and one product's name give the same route and
        # form (FINDINGS R5, 2026-11-29: the combination arm was proposed as the injection, in the codes' order)
        best, why = card, (f"no file defines treatment {code}; its own words give the route and form of {card} alone: "
                           "check it in the protocol's treatment table")
    if not best:
        best = names[list(codes).index(code) % len(names)]
        why = (f"no file says what treatment {code} stands for: proposed, the card's product in the same order as the "
               "codes; check it in the protocol's treatment table")
    return RoomDecision(id=f"treatment-product:{sid}:{code}", title=f"Treatment {code} of {sid}",
                        question=f"The data of {sid} name treatment {code}, and no file says which product it is. Which is it?",
                        options=tuple(Option(id=p.name, label=p.name, detail=p.role) for p in products),
                        suggested=best, why=why, evidence=chips)


def _tie_codes(view: RoomStudy, made: Sequence[RoomDecision], question: QuestionCard) -> RoomStudy:
    """Each undefined treatment code as an arm of the product chosen, or proposed until then (the send waits)."""
    roles = {p.name: p.role for p in question.products}
    have = {a.treatment for a in view.arms}
    arms = list(view.arms)
    for d in made:
        code = d.id.rsplit(":", 1)[-1]
        if code in have:
            continue
        product = _pick(d)
        arms.append(Arm(treatment=code, product=product, role=roles.get(product, ""),
                        tied=f"chosen by {d.by}" if d.chosen else "proposed, waiting for your choice"))
    return view.model_copy(update={"arms": tuple(sorted(arms, key=lambda a: a.treatment))})


def _batch_decision(key: str, label: str, question: QuestionCard, chips: tuple[Chip, ...]) -> RoomDecision:
    """Which of the card's products a dissolution batch is, when its label names none: proposed first (the owner's rule
    1): the product of the site the label names ("site A"), quoted; the label's own role words (reference, RLD, marketed;
    new, reformulated, test), quoted; the code's last letter (T, R); else no suggestion (T3-M5 of 2026-12-07: the card's
    first product, proposed, was the other site's)."""
    products = list(question.products)
    card, word = _role_in(label, products)
    letter = re.search(r"[-_ ]([RT])$", key.strip(), re.IGNORECASE)
    site = _site_in(label, [p.name for p in products])
    if site and card and card != site:
        card = ""
        why = (f"the batch's label (“{label[:80]}”) names site {min(_sites(label))} of {site} and says “{word}”, the "
               "role of another product: no suggestion; the choice is yours")
    elif site:
        card = site
        why = f"the batch's own label names site {min(_sites(label)).upper()}, the site of {site}: “{label[:100]}”"
    elif card:
        why = f"the batch's own label says “{word}”: “{label[:100]}”"
    elif letter and (card := _by_role(products, _TEST_ROLES if letter.group(1).upper() == "T" else _REFERENCE_ROLES)):
        why = (f"the batch's code ends in {letter.group(1).upper()}, the usual mark of the "
               f"{'test' if letter.group(1).upper() == 'T' else 'reference'} product: check it")
    else:
        card = ""
        why = (f"the batch's label (“{label[:80]}”) names no product of the card, nor its site or role: no suggestion; "
               "the choice is yours")
    return RoomDecision(id=f"batch-product:{key}", title=f"Product of batch {key}",
                        question=f"Dissolution batch {key} names none of the question card's products. Which product is it?",
                        options=tuple(Option(id=p.name, label=p.name, detail=p.role) for p in products),
                        suggested=card, why=why, evidence=chips)


def _fed_meal_decision(sid: str, fed: Sequence[str], times: Sequence[float]) -> RoomDecision:
    """When a fed arm's meals are all timed after the dose (its fed meal not given): proposed, the meal 30 minutes before
    dosing, as FDA's food-effect and fed bioequivalence guidance has it served (the owner's rule 1); to check."""
    arms = ", ".join(fed)
    return RoomDecision(
        id=f"fed-meal:{sid}", title=f"The fed meal of {sid}",
        question=(f"{sid}'s fed {'arm' if len(fed) == 1 else 'arms'} ({arms}) {'is' if len(fed) == 1 else 'are'} given no "
                  f"meal at or before the dose: the files time its meals at {', '.join(f'{t:g}' for t in times)} h after it. "
                  "When was the fed meal served?"),
        options=(Option(id="-0.5", label="30 minutes before the dose", detail="the meal starts at -0.5 h"),
                 Option(id="0", label="At the dose", detail="the meal at 0 h")),
        suggested="-0.5",
        why=("no file times the fed condition's meal; FDA's food-effect and fed bioequivalence guidance has the meal start "
             "30 minutes before dosing: check it in the protocol"))


def _fed_arm_decision(sid: str, arms: Sequence[Arm], times: Sequence[float]) -> RoomDecision:
    """When a meal is timed at or before the dose and no arm is fed: proposed, no arm fed and that meal left out, since
    the files say the arms were dosed fasted (the owner's rule 1); or the arm the person names was fed."""
    before = ", ".join(f"{t:g}" for t in times if t <= 0)
    return RoomDecision(
        id=f"fed-arm:{sid}", title=f"A meal at dosing in {sid}",
        question=(f"A meal of {sid} is timed at {before} h (at or before the dose), yet no arm was dosed fed. "
                  "Which arm was fed, if any?"),
        options=(Option(id="none", label="No arm: the meal is not given at dosing", detail=f"the meal at {before} h left out"),
                 *(Option(id=a.treatment, label=f"Treatment {a.treatment} was dosed fed", detail=a.meaning or a.product)
                   for a in arms)),
        suggested="none",
        why=(f"no arm is dosed fed, and a meal at {before} h would make one fed: proposed, no arm fed and that meal left "
             "out; check the meal times in the protocol"))


#: the words that put a meal at dosing (a fed condition), as a study's meal fact may write them
_AT_DOSING = ("high-fat", "high fat", "before dosing", "before the dose", "pre-dose", "predose", "fed")


def _food_decision(sid: str, facts: Sequence[CheckedFact]) -> RoomDecision:
    """Fed or fasted, when no file of the study says (the owner's rule 1: proposed first, confirmed by the person; plan
    2026-11-27-one-way-in step 3): fed when the study's meal is named at dosing, else fasted; either way to check."""
    meal = _first(facts, "study.meal_composition") or _first(facts, "study.meal_times")
    words = meal.fact.value.lower() if meal else ""
    fed = any(w in words for w in _AT_DOSING)
    if fed:
        why = f"the study names a meal at dosing: “{meal.fact.value[:120]}”"  # type: ignore[union-attr]
    elif meal:
        why = f"the meal the files name (“{meal.fact.value[:80]}”) is not at dosing: proposed fasted; check it in the protocol"
    else:
        why = "no meal at dosing is named: proposed fasted; check it in the protocol"
    return RoomDecision(id=f"food:{sid}", title=f"Fed or fasted: {sid}",
                        question=f"No file of {sid} says whether its subjects were dosed fasted or fed. Which was it?",
                        options=(Option(id="fasted", label="Fasted"), Option(id="fed", label="Fed")),
                        suggested="fed" if fed else "fasted", why=why,
                        evidence=(meal.chip,) if meal and meal.chip else ())


#: a table's constants that are numbers of science (a method's conditions): kept only when the delivery says them
SAID_CONSTANTS = ("medium", "apparatus", "rpm", "speed", "volume", "temperature", "ph")
_CONSTANT_UNITS = {"rpm": ("rpm", "r/min"), "speed": ("rpm", "r/min"), "volume": ("ml", "l"), "temperature": ("°c", "c")}


def _said_constants(tables: Sequence[ReadTable], docs: Iterable[SourceDocument], quotes: Sequence[str]
                    ) -> tuple[list[ReadTable], list[Problem]]:
    """Each table's method conditions as the delivery says them: a constant is kept when its words are written in a
    file, in the table's file name or in a checked quote, and a bare number with its unit ("50 rpm", "pH 6.8"); one
    no file says is left out and said. The agent names the conditions; it may not type them (2026-11-22: "50 rpm" and
    "900 mL" reached f2 from a table's constants that no file stated)."""
    wanted = [t for t in tables if any(k.lower() in SAID_CONSTANTS for k in t.description.constants)]
    if not wanted:
        return list(tables), []
    said = [unmarked(" ".join(ln for _part, lines in document_text(d) for ln in lines)) for d in docs]
    said += [unmarked(q) for q in quotes]
    out, problems = [], []
    for table in tables:
        desc = table.description
        kept, dropped = {}, []
        for key, value in desc.constants.items():
            k, v = key.lower(), unmarked(value)
            if k not in SAID_CONSTANTS or not v:
                kept[key] = value
                continue
            if re.search(r"[a-z]", v):
                phrases = [v]
            elif k == "ph":
                phrases = [f"ph {v}", f"ph{v}"]
            else:
                phrases = [f"{v} {u}" for u in _CONSTANT_UNITS.get(k, ())] + [f"{v}{u}" for u in _CONSTANT_UNITS.get(k, ())]
            pattern = "|".join(rf"(?<![\w.]){re.escape(ph)}(?![\w])" for ph in phrases)
            if pattern and any(re.search(pattern, text) for text in [*said, unmarked(desc.file)]):
                kept[key] = value
            else:
                dropped.append(f"{key} {value!r}")
        if dropped:
            problems.append(Problem(code="CONSTANT_NOT_IN_FILES", message=(
                f"the table on {desc.part} of {desc.file}: {', '.join(dropped)} is written in no file of the delivery, so "
                "it is left out (the agent names a condition; a file must state it)")))
            table = table.model_copy(update={"description": desc.model_copy(update={"constants": kept})})
        out.append(table)
    return out, problems


MEDIA_CONVENTION = "media-ph-convention"


def _media_by_convention(diss: list[DissolutionView], solubility: list[SolubilityRow],
                         made: Mapping[str, Mapping[str, str]]
                         ) -> tuple[list[DissolutionView], list[SolubilityRow], RoomDecision | None]:
    """The decision on media named without a pH (D4), and the profiles and solubility rows with the conventional pH
    applied when, and only when, a person chose to use it: the suggestion alone applies nothing."""
    pending = sorted({(x.medium, x.ph_convention) for x in [*diss, *solubility]
                      if x.ph is None and x.ph_convention is not None})
    if not pending:
        return diss, solubility, None
    named = "; ".join(f"{medium} → pH {ph:g}" for medium, ph in pending)
    decision = _decision(made, RoomDecision(
        id=MEDIA_CONVENTION, title="pH of media named without one",
        question=f"The files name these media without a pH: {named}. Use the pH each has by convention?",
        options=(Option(id="use", label="Use it, labelled \"by convention, not stated\"",
                        detail="f2 pairs, data requests and the reference solubility then use it"),
                 Option(id="leave", label="Leave them without a pH", detail="as the files write them")),
        suggested="use", why="the conventional pH of standard media (dataroom_rules.yaml, UNVERIFIED); the files do "
                             "not state it, so it is confirmed once for the project"))
    if decision.chosen != "use":
        return diss, solubility, decision
    return ([d.model_copy(update={"ph": d.ph_convention, "ph_by_convention": True})
             if d.ph is None and d.ph_convention is not None else d for d in diss],
            [r.model_copy(update={"ph": r.ph_convention, "ph_by_convention": True})
             if r.ph is None and r.ph_convention is not None else r for r in solubility],
            decision)


SOLUBILITY_BOUND = "solubility-bound"
REF_PH = "phys.solubility.ref_ph"


def bound_decision_id(row: SolubilityRow) -> str:
    """The bound decision's id, tied to the row it is about (its medium and words): a choice made for one bound is never
    applied to another row chosen later, or to a row whose index moved when a file arrived."""
    return f"{SOLUBILITY_BOUND}:{hashlib.sha256(f'{row.medium}|{row.as_written}'.encode()).hexdigest()[:10]}"


def _reference_row(solubility: Sequence[SolubilityRow], chosen: str) -> SolubilityRow | None:
    """The solubility row a "solubility-ref" option ("sol-<i>") names, or None."""
    try:
        return solubility[int(chosen.split("-")[1])] if chosen else None
    except (IndexError, ValueError):
        return None


def _bound_decision(made: Mapping[str, Mapping[str, str]], row: SolubilityRow, *, dose_mg: float | None,
                    glass_ml: float) -> RoomDecision:
    """The chosen reference solubility is written as a lower bound ("> 300 mg/mL"): use the bound as the value, labelled,
    or not (T26). Suggested only where the bound cannot change absorption: Amidon's dose number at the bound, for the
    largest dose (`dose_mg`), is at most 1, so the dose dissolves in the 250 mL glass even at the bound, and a solubility
    above it changes nothing; with a higher dose number, or no dose, the bound could limit dissolution where the drug's
    real solubility does not."""
    do = dose_number(dose_mg, row.lower_bound_mg_ml, glass_ml)
    if do is None:
        why = "the dose is not known, so whether the bound could limit dissolution in the model cannot be said"
    elif do <= 1:
        why = (f"the dose dissolves in {glass_ml:g} mL even at the bound (dose number {do:.3g} ≤ 1): a solubility above "
               "it does not change absorption")
    else:
        why = (f"at the bound the dose does not dissolve in {glass_ml:g} mL (dose number {do:.3g} > 1): the bound could "
               "limit dissolution in the model where the drug's real solubility does not")
    return _decision(made, RoomDecision(
        id=bound_decision_id(row), title="Reference solubility written as a bound",
        question=f"The chosen reference solubility is a lower bound ({row.as_written} in {row.medium or 'its medium'}): "
                 "the solubility is at least this. Use the bound as the value?",
        options=(Option(id="use", label=f"Use {row.lower_bound_mg_ml:g} mg/mL, labelled \"a lower bound\"",
                        detail="sent as the value, with its words; the model dissolves no faster than the drug"),
                 Option(id="leave", label="Do not use it", detail="choose another solubility or enter one; the send waits")),
        suggested="use" if do is not None and do <= 1 else "leave", why=why, evidence=row.sources[:1]))


def _suggested_solubility(rows: Sequence[SolubilityRow], convention: RoomDecision | None, *, dose_mg: float | None,
                          glass_ml: float) -> tuple[int | None, str, bool]:
    """The reference solubility the room suggests (T71, T91; T66 R-21, N-04), with why, and whether it has a pH. PK-Sim
    scales the reference solubility from the pH it was measured at, so the room suggests only a solubility whose own line
    gives that pH (stated, or by a convention not left aside, D4) and a number: a value, or a lower bound. Among those: one
    the send can use as it stands first (a value, or a bound the dose dissolves at, dose number ≤ 1, T26), then a value
    before a bound, water first, a stated pH before one by convention, then the files' order. A bound whose dose number
    is above 1 or not known (no dose yet) is still suggested: its own card (T26) decides whether it is used. With no line
    that states a pH, no suggestion (None): the choice stays the person's, and the card asks for the pH with it."""

    def has_ph(r: SolubilityRow) -> bool:
        return r.ph is not None or (r.ph_convention is not None and (convention is None or convention.chosen != "leave"))

    def usable(r: SolubilityRow) -> bool:
        if r.solubility_mg_ml is not None:
            return True
        do = dose_number(dose_mg, r.lower_bound_mg_ml, glass_ml)
        return do is not None and do <= 1

    def water(r: SolubilityRow) -> bool:
        return "water" in r.medium.lower()

    paired = [i for i, r in enumerate(rows)
              if has_ph(r) and (r.solubility_mg_ml is not None or (r.lower_bound_mg_ml or 0) > 0)]
    if not paired:
        return None, ("no suggestion: every solubility in the files is written with no pH (or no number), and PK-Sim "
                      "needs the pH it was measured at; choose one and enter its pH, or enter both"), False
    i = min(paired, key=lambda n: (not usable(rows[n]), rows[n].solubility_mg_ml is None, not water(rows[n]),
                                   rows[n].ph is None or rows[n].ph_by_convention, n))
    r = rows[i]
    if r.solubility_mg_ml is not None:
        why = "the solubility in water" if water(r) else "the first measured solubility with the pH it was measured at"
    else:
        do = dose_number(dose_mg, r.lower_bound_mg_ml, glass_ml)
        why = "a solubility with the pH it was measured at, written as a lower bound"
        why += (f" the dose dissolves at (dose number {do:.3g} ≤ 1)" if do is not None and do <= 1 else
                f": the dose may not dissolve at it (dose number {do:.3g} > 1), so its own card decides whether it is used"
                if do is not None else
                ": the dose is not known yet, so its own card decides whether the bound is used")
    if r.ph is None:
        # its pH by convention, suggested on its own card and applied only once a person confirms it (D4)
        why += (f"; its pH, {r.ph_convention:g} by convention for {r.medium}, is used once confirmed (Decisions: pH of "
                "media named without one)")
    passed = [x.medium for x in rows if water(x) and not has_ph(x)]
    if passed and not water(r):
        why += f"; {passed[0]} is written with no pH, and PK-Sim needs the pH the solubility was measured at"
    return i, why, True


def _reference_solubility(row: SolubilityRow | None, entered: Mapping[str, Value], bound: RoomDecision | None,
                          convention: RoomDecision | None, *, offered: bool = False) -> list[InputRow]:
    """The reference solubility and its pH (T26): an entered value is read for each, and the pH row is always there
    once a solubility is, saying how to give it when it has no value; a lower bound goes only by a person's choice, labelled.
    `offered`: the files give solubilities, none chosen yet (none states its pH, so none is suggested, T91)."""
    key, name, unit = "phys.solubility.ref", label_of("phys.solubility.ref"), "mg/ml"
    out: list[InputRow] = []
    if key in entered:
        v = entered[key]
        out.append(InputRow(block="compound", name=key, label=name, value=v.value, unit=v.unit, status="entered", note=v.note))
    elif row is None and offered:
        out.append(InputRow(block="compound", name=key, label=name, unit=unit, status="missing", decision="solubility-ref",
                            note="no solubility in the files states both a number and the pH it was measured at: choose "
                                 "one (Decisions: Reference solubility) and enter its pH, or enter both"))
    elif row is None:
        out.append(InputRow(block="compound", name=key, label=name, unit=unit, status="missing",
                            note="not in the delivery: literature or a data request"))
    elif row.solubility_mg_ml is None and row.lower_bound_mg_ml is not None and bound is not None and bound.chosen == "use":
        out.append(InputRow(block="compound", name=key, label=f"{name}, a lower bound", value=row.lower_bound_mg_ml,
                            unit=unit, status="sponsor", sources=row.sources, decision=bound.id, origin="lower bound",
                            note=f"{row.as_written}: a lower bound (the solubility is at least this), used as the value "
                                 f"(chosen by {bound.by or 'a person'})"))
    else:
        note = row.as_written
        if row.solubility_mg_ml is None:
            note = (f"{row.as_written}: a lower bound, not the value; use it as the value (Decisions), choose another "
                    "solubility, or enter one" if row.lower_bound_mg_ml is not None else
                    f"{row.as_written}: not one number; choose another solubility, or enter one")
        out.append(InputRow(block="compound", name=key, label=name, value=row.solubility_mg_ml, unit=unit,
                            status="sponsor" if row.solubility_mg_ml is not None else "missing",
                            sources=row.sources, decision="solubility-ref", note=note))
    ph_label = "Reference pH"
    if REF_PH in entered:
        v = entered[REF_PH]
        stated = row.ph if row is not None and key not in entered else None
        if stated is not None and v.value != stated:
            # the person's pH beside a solubility whose own pH is another: never sent together (PK-Sim would scale the
            # solubility from the wrong pH); the row says how to settle it
            out.append(InputRow(block="compound", name=REF_PH, label=ph_label, value=v.value, unit=v.unit, status="conflict",
                                sources=row.sources if row is not None else (),
                                note=f"the entered pH {v.value} differs from the chosen solubility's pH {stated:g} "
                                     f"({'by convention' if row is not None and row.ph_by_convention else 'stated'}): "
                                     "withdraw the entered pH, or enter the solubility it belongs to"))
        else:
            out.append(InputRow(block="compound", name=REF_PH, label=ph_label, value=v.value, unit=v.unit, status="entered",
                                note=v.note))
    elif key in entered:
        # a person's solubility: its pH is theirs to give, never taken from a row they may not have meant
        said = f" (the chosen solubility, {row.medium}, is at pH {row.ph:g})" if row is not None and row.ph is not None else ""
        out.append(InputRow(block="compound", name=REF_PH, label=ph_label, status="missing",
                            note=f"the solubility was entered: enter the pH it was measured at{said}"))
    elif row is None and offered:
        out.append(InputRow(block="compound", name=REF_PH, label=ph_label, status="missing", decision="solubility-ref",
                            note="the pH the chosen solubility was measured at: enter it once one is chosen"))
    elif row is not None:
        if row.ph is None:
            ways = ["enter the pH it was measured at"]
            if row.ph_convention is not None:
                ways.append(f"use pH {row.ph_convention:g} by convention for {row.medium} (Decisions: pH of media named "
                            "without one)")
            ways.append("choose a solubility that states its pH (Decisions: Reference solubility)")
            note = f"{row.medium or 'the chosen medium'} is written with no pH: " + "; or ".join(ways)
            out.append(InputRow(block="compound", name=REF_PH, label=ph_label, status="missing", sources=row.sources,
                                decision="solubility-ref", note=note))
        else:
            # a pH by convention (D4) is not the sponsor's: the files do not state it, a person confirmed the convention
            out.append(InputRow(block="compound", name=REF_PH, label=ph_label, value=row.ph,
                                status="calculated" if row.ph_by_convention else "sponsor", sources=row.sources,
                                decision=MEDIA_CONVENTION if row.ph_by_convention else "solubility-ref",
                                note=convention_words(row.medium, row.ph, convention) if row.ph_by_convention else ""))
    return out


def _decision(decisions: Mapping[str, Mapping[str, str]], d: RoomDecision) -> RoomDecision:
    made = decisions.get(d.id)
    if made and made.get("chosen") in {o.id for o in d.options}:
        return d.model_copy(update={"chosen": made["chosen"], "reason": made.get("reason", ""), "by": made.get("by", ""),
                                    "at": made.get("at", "")})
    return d


def _counted(males: int, females: int) -> str:
    return (f"{males} {'man' if males == 1 else 'men'} and {females} {'woman' if females == 1 else 'women'} in the "
            "modeling set")


def _sex_why(males: int, females: int, stated: str) -> str:
    """Why the room suggests the individual's sex, or why it suggests none: the study's majority, counted."""
    if not (males or females):
        return f"{stated}: the files give no count of men and women, so a person chooses"
    if males == females:
        return f"{_counted(males, females)}: no majority, so a person chooses"
    return f"{'female' if females > males else 'male'}, the majority: {_counted(males, females)}"


def _sex_reason(gender: str, d: RoomDecision | None, males: int, females: int) -> str:
    """The reason the individual is `gender`, stored on the study record (`Demographics.sex_reason`) and shown."""
    if d is not None and d.chosen:
        return f"chosen by {d.by or 'a person'}" + (f": {d.reason}" if d.reason else "") + f" ({d.why})"
    if d is not None:
        return d.why
    if males or females:
        return f"all {'women' if gender == 'FEMALE' else 'men'}: {_counted(males, females)}"
    return ""


def _pick(d: RoomDecision) -> str:
    return d.chosen or d.suggested


def _first(facts: Sequence[CheckedFact], field: str, subject: str = "") -> CheckedFact | None:
    got = [f for f in facts if f.ok and f.fact.field == field and (not subject or not f.fact.subject
                                                                    or _same_study(f.fact.subject, subject))]
    return got[0] if got else None


# an analyte that is not the drug itself, as files name it: a metabolite, an isotope-labelled tracer ("13C-labeled
# EX-M2", "EX-M1 Exampleamide-Metabolite", "M1")
_NOT_THE_DRUG = re.compile(r"(?i)metabolite|labell?ed|\b13c\b|\b14c\b|deuter|glucuronide|\bm\d{1,2}\b")


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def modeled_analyte(named: Sequence[str], facts: Sequence[CheckedFact], question: QuestionCard | None) -> tuple[str, str]:
    """The analyte suggested as the one the model simulates, and why: the one the delivery names as its drug (a
    `study.analyte` fact, the drug substance's or ADME facts' subject, a product of the question card), written in full
    ("Exampleamide") or as its code ("EXAM" begins "exampleamide"); else the first the data lists that is not marked a
    metabolite or a labelled compound. Only a suggestion: the modeler chooses (decision analyte:<study>)."""
    names = [f.fact.value for f in facts if f.ok and f.fact.field == "study.analyte"]
    names += [f.fact.subject for f in facts if f.ok and f.fact.subject and f.fact.field.startswith(("substance.", "adme."))]
    names += [p.name for p in (question.products if question else ())]

    def match(analyte: str) -> tuple[int, str]:
        if _NOT_THE_DRUG.search(analyte):
            return -1, ""
        words, best = _words(analyte), (0, "")
        for name in names:
            theirs = _words(name)
            if words and all(w in theirs for w in words):
                return 2, name
            if any(len(a) >= 4 and len(b) >= 4 and (a.startswith(b) or b.startswith(a)) for a in words for b in theirs):
                best = max(best, (1, name))
        return best

    (score, name), _i, analyte = max(((match(a), -i, a) for i, a in enumerate(named)), key=lambda x: (x[0][0], x[1]))
    if score > 0:
        return analyte, f"{analyte} is the drug the delivery names ({name})"
    plain = [a for a in named if not _NOT_THE_DRUG.search(a)]
    if plain:
        return plain[0], ("no analyte matches a drug the delivery names: the first the data lists that is not marked a "
                          "metabolite or a labelled compound")
    return named[0], "no analyte matches a drug the delivery names: the first the data lists"


def _analyte_decision(sid: str, named: Sequence[str], tables: Sequence[ReadTable], facts: Sequence[CheckedFact],
                      question: QuestionCard | None) -> RoomDecision:
    counts = {a: sum(len(samples_from(for_analyte(t, a))[0]) for t in tables) for a in named}
    suggested, why = modeled_analyte(named, facts, question)
    first = next((t for t in tables if t.rows), None)
    return RoomDecision(
        id=f"analyte:{sid}", title=f"Modeled analyte for {sid}",
        question=("The study measured more than one analyte. Which one does the model simulate (its profiles are the "
                  "observed data; the others are kept as Supporting Evidence)?"),
        options=tuple(Option(id=a, label=f"{a}: {counts[a]} samples") for a in named), suggested=suggested, why=why,
        evidence=(Chip(file=first.description.file, sha256=first.sha256, part=first.description.part,
                       line=first.description.first_line),) if first else ())


def _of_analyte(tables: Sequence[ReadTable], analyte: str, named: Sequence[str], *, unnamed_too: bool) -> list[ReadTable]:
    """The tables' lines of one analyte of a study that measured several (`named`; with one or none, every table as
    it is); a table that names no analyte at all only when `unnamed_too`."""
    if len(named) < 2:
        return list(tables)
    out = []
    for t in tables:
        if not any(analyte_of(r, t.description) for r in t.rows):
            if unnamed_too:
                out.append(t)
            continue
        if (got := for_analyte(t, analyte)).rows:
            out.append(got)
    return out


# a clinical study report, by its file's name or a title line among its first (T68): found by code, never by what an
# agent quoted from it; a protocol's synopsis is not one
_REPORT = re.compile(r"(?i)\bCSR\b|clinical[\s_-]*study[\s_-]*report")
_REPORT_TITLE = re.compile(r"(?i)^\W*(?:clinical[\s_-]*study[\s_-]*report|CSR)\b")
_PROTOCOL = re.compile(r"(?i)\bprotocol\b")
# where a report says who is in its analysis: its disposition, its PK or statistical population, its exclusions
_WHO_IS_IN = re.compile(r"(?i)\bdisposition\b|\b(?:pk|pharmacokinetic|statistical|analysis)\s+(?:population|set)\b|"
                        r"\bexclu(?:ded|sions?)\b")


def clinical_reports(files: Sequence[FileView], docs: Mapping[str, SourceDocument], sid: str, *, alone: bool) -> list[Chip]:
    """The study's clinical study reports in the room (a CSR, its synopsis), each as the line where it says who is in its
    analysis (its disposition, its PK population), else its first line (T68). A report is one by its file's name or a
    title line among its first five, never by what an agent quoted from it; a protocol's synopsis is not one. With one
    study in the room every report is its; with several, the study its name, its triage or its title lines name."""
    out: list[Chip] = []
    for f in files:
        if f.duplicate_of or f.same_content_as:
            continue
        doc = docs.get(f.sha256)
        lines = [(part.name, ln.number, ln.text) for part in document_parts(doc) for ln in part.lines] if doc else []
        head = [text for _p, _n, text in lines[:5]]
        named = bool(_REPORT.search(f.name)) and not _PROTOCOL.search(f.name)
        titled = any(_REPORT_TITLE.search(t) for t in head) and not any(_PROTOCOL.search(t) for t in head)
        if not (named or titled):
            continue
        # the study's id in the name, the triage's study or a title line (one way: a short line, "1", is in most ids)
        key = _norm(sid).replace(" ", "")
        if not alone and not (key and any(key in _norm(x).replace(" ", "")
                                          for x in (f.name, f.triage.study if f.triage else "", *head))):
            continue
        where = next(((p, n, t) for p, n, t in lines if _WHO_IS_IN.search(t)), None) or next(
            ((p, n, t) for p, n, t in lines if t.strip()), ("", 0, ""))
        out.append(Chip(file=f.path, sha256=f.sha256, part=where[0], line=where[1], text=where[2][:200]))
    return out


class SetsSaid:
    """A study's reports and what a person said of the subjects they leave out (T68), for `study_view`."""

    def __init__(self, reports: Sequence[Chip] = (), by_hand: Mapping[str, str] | None = None,
                 none_excluded: bool = False, sets_stand: str = "") -> None:
        self.reports, self.by_hand, self.none_excluded = tuple(reports), dict(by_hand or {}), none_excluded
        self.sets_stand = sets_stand      # T84: who said the study's sets stand beside a client's count none of them has


def _subject_order(subject: str) -> tuple:
    return tuple((0, int(p)) if p.isdigit() else (1, p) for p in re.split(r"(\d+)", subject) if p)


def _hand_decisions(sid: str, made: Mapping[str, Mapping[str, str]]) -> list[tuple[RoomDecision, str]]:
    """The subjects of the study a person left out by hand (`DataRoomStore.exclude`), each as its decision (chosen "out",
    or "in" once put back) and the words the study's view gives its exclusion (T68)."""
    prefix = f"{EXCLUDED_BY_HAND}:{sid}:"
    out = []
    for key in sorted((k for k in made if k.startswith(prefix)), key=lambda k: _subject_order(k[len(prefix):])):
        row, subject = made[key], key[len(prefix):]
        period, source = row.get("period", ""), row.get("source", "")
        where = (f"period {period}" if period else "the whole study") + (f"; written in {source}" if source else "")
        d = _decision(made, RoomDecision(
            id=key, title=f"Subject {subject} of {sid}: left out by hand",
            question=f"Is subject {subject} left out of {sid}'s analysis (the modeling, AUC and bioequivalence sets)?",
            options=(Option(id="out", label="Left out", detail="out of every set the observed profiles and the BE use"),
                     Option(id="in", label="Put back", detail="in the sets as the data and the client's words give them")),
            suggested="out", why=where))
        out.append((d, f"excluded by hand: {row.get('reason', '')} ({where})"))
    return out


def _no_one_decision(sid: str, reports: Sequence[Chip]) -> RoomDecision:
    """A person's word that the study's report leaves no subject out of its analysis (T68): offered while neither its
    statistical set nor its excluded subjects were read and no subject is left out by hand; no suggestion."""
    return RoomDecision(
        id=f"{NO_ONE_EXCLUDED}:{sid}", title=f"Who {sid}'s report leaves out of its analysis",
        question=("Neither the report's statistical set nor its excluded subjects were read. Read its disposition and PK "
                  "population, then exclude each subject it leaves out by hand (Subject flow), or say here that it leaves "
                  "no one out."),
        options=(Option(id="none", label="No one: the report leaves no subject out of its analysis"),),
        suggested="", why=f"where to read: {reports[0].file}, {place_of(reports[0])}", evidence=tuple(reports[:1]))


def _sets_stand_decision(sid: str, check: Problem) -> RoomDecision:
    """A person's word that a study's sets stand (T84): offered while the client states its statistical set as a count no
    set here has (STATISTICAL_SET_DIFFERS); no suggestion. Excluding by hand the subjects the client leaves out is the
    other way, and needs no word here once a set has the client's count."""
    return RoomDecision(
        id=f"{SETS_STAND}:{sid}", title=f"The client's statistical set of {sid}",
        question=("The client states its statistical set as a count, names none of its subjects, and no set here has that "
                  "count. Exclude by hand each subject the client leaves out (Subject flow), or say here that the room's "
                  "sets stand: then no set is offered as the client's."),
        options=(Option(id="ours", label="The room's sets stand: no set is offered as the client's"),),
        suggested="", why=check.message, evidence=(check.where,) if check.where else ())


def _analyte_view(sid: str, analyte: str, *, named: Sequence[str], concentrations: Sequence[ReadTable],
                  pk_tables: Sequence[ReadTable], facts: Sequence[CheckedFact], arms: Sequence[Arm], release: str,
                  rules: Rules, question: QuestionCard | None, study_values: Sequence[Value] = (),
                  unnamed_pk: bool = False, treatments: Mapping[tuple[str, str], str] | None = None,
                  said: SetsSaid | None = None, warn_hand: bool = True) -> RoomStudy:
    """One analyte of a study, viewed as a study (`study_view`). `unnamed_pk`: a PK table that names no analyte is
    this analyte's (the modeled one's, as before analytes were told apart). `said`: the study's reports and what a
    person said of the subjects they leave out (T68); `warn_hand`: say a subject left out by hand that this analyte's
    data do not hold (the modeled analyte's view only: another analyte may be measured in fewer subjects)."""
    said = said or SetsSaid()
    tables = _of_analyte(concentrations, analyte, named, unnamed_too=False)
    view = study_view(sid, concentrations=tables, pk_tables=_of_analyte(pk_tables, analyte, named, unnamed_too=unnamed_pk),
                      facts=facts, arms=arms, study_values=study_values, release=release, rules=rules,
                      treatments=treatments, reports=said.reports, by_hand=said.by_hand, none_excluded=said.none_excluded,
                      sets_stand=said.sets_stand)
    if not warn_hand:
        view = view.model_copy(update={"problems": tuple(p for p in view.problems if p.code != "EXCLUDED_BY_HAND_NOT_IN_DATA")})
    # the tables the profiles are read from: each arm's dataset names them as its source (ICH M15)
    view = view.model_copy(update={"analyte": analyte, "sources": tuple(
        Chip(file=t.description.file, sha256=t.sha256, part=t.description.part, line=t.description.first_line)
        for t in tables)})
    tied, asked = _single_arm(view, question)
    if tied != view.arms:
        # a single arm tied to every treatment of the data no longer asks which treatment it is
        kept = tuple(x for x in view.problems if x.code != "ARM_MATCHES_NO_TREATMENT" or len(view.arms) != 1)
        view = view.model_copy(update={"arms": tied, "problems": kept + tuple(asked)})
    return view


def read_extractions(inputs: Inputs) -> tuple[list[ReadTable], list[CheckedFact], list[Problem]]:
    """Every described table read and every quoted fact checked against the read documents, each table's method
    conditions kept as the delivery says them: the room's first step (`assemble`), and what the value scorer reads
    (`modeler_project.value_score.from_dataroom`), so both see the same values."""
    by_path = {f.path: f for f in inputs.files}
    problems: list[Problem] = []
    tables: list[ReadTable] = []
    for ext in inputs.extractions:
        for table in ext.tables:
            path = table.file or ext.file
            file = by_path.get(path)
            doc = inputs.docs.get(file.sha256) if file else None
            if doc is None:
                problems.append(Problem(code="FILE_NOT_READ", severity="error", message=f"{path}: no read document"))
                continue
            got = read_table(table.model_copy(update={"file": path}), doc, file=path, sha256=file.sha256)
            tables.append(got)
            problems += got.problems
    facts = read_facts(inputs)
    tables, found = _said_constants(tables, inputs.docs.values(), [f.fact.quote for f in facts if f.ok])
    return tables, facts, problems + found


def read_facts(inputs: Inputs) -> list[CheckedFact]:
    """Every quoted fact of the extractions checked against its read document, in the extractions' order: the facts the
    room reads (`read_extractions`), and the ones the slot agents read (T85, `modeler_agents.slots.stage.slot_facts`)."""
    by_path = {f.path: f for f in inputs.files}
    facts: list[CheckedFact] = []
    for ext in inputs.extractions:
        for fact in ext.facts:
            path = fact.file or ext.file
            file = by_path.get(path)
            doc = inputs.docs.get(file.sha256) if file else None
            if doc is None:
                facts.append(CheckedFact(fact=fact, ok=False, problem=f"{path}: no read document"))
                continue
            facts.append(check_fact(fact.model_copy(update={"file": path}), doc, file=path, sha256=file.sha256))
    return facts


def _reading_grades(inputs: Inputs, facts: Sequence[CheckedFact]) -> list[Problem]:
    """Each part read less than well (plan 2026-11-28 R2, `modeler_intake.room.part_quality`): an unreadable one is for
    a person (it is never sent to an agent, and no value is taken from it); a partial one says how many of the values
    taken from it to check against the page."""
    from modeler_intake.room import part_quality

    problems = []
    values: dict[tuple[str, str], int] = defaultdict(int)
    for f in facts:
        if f.ok and f.chip is not None:
            values[(f.chip.file, f.chip.part)] += 1
    for file in inputs.files:
        if file.duplicate_of:
            continue
        doc = inputs.docs.get(file.sha256) or inputs.scans.get(file.sha256)
        if doc is None:
            continue
        for part, q in part_quality(doc).items():
            where = Chip(file=file.path, sha256=file.sha256, part=part, line=1, text="")
            if q.grade == "unreadable":
                problems.append(Problem(code="PART_UNREADABLE", severity="warning", where=where, message=(
                    f"{part} of {file.path} could not be read reliably ({q.why}): it is not sent to the agents and no "
                    "value is taken from it; read it on the page and enter what the modelling needs")))
            elif n := values.get((file.path, part), 0):
                problems.append(Problem(code="PART_PARTIAL", severity="warning", where=where, message=(
                    f"{part} of {file.path} was read with doubts ({q.why}): check its {n} value{'s' if n > 1 else ''} "
                    "against the page")))
    return problems


#: the table kinds a study number labels (a table's `about`)
_STUDY_KINDS = ("concentrations", "pk_parameters", "demographics", "disposition", "dosing", "be_statistics")
_FILE_PH = re.compile(r"(?i)(?<![a-z0-9.])ph ?\d+(?:[.,]\d+)?(?![\d.,]*\d)")


def _named_studies(facts: Sequence[CheckedFact], triage: Mapping[str, Any]) -> list[str]:
    """The studies the delivery names: a checked study fact's subject, or the study the triage gave a file; a study
    number (three characters or more, a digit among them), not a treatment code."""
    studies = list(dict.fromkeys(
        [f.fact.subject.strip() for f in facts if f.ok and f.fact.field.startswith("study.")
         and f.fact.field != "study.treatment_code"]
        + [str(getattr(t, "study", "") or "").strip() for t in triage.values() if t]))
    return [s for s in studies if len(s) >= 3 and re.search(r"\d", s)]


def _named_by_file_name(tables: Sequence[ReadTable], facts: Sequence[CheckedFact], triage: Mapping[str, Any]
                        ) -> tuple[list[ReadTable], list[Problem]]:
    """What a table's file name alone writes, when its description leaves it out: the study a clinical table is about
    and the medium a dissolution table was run in ("EX-01 concentrations.tsv", "Dissolution pH 6.8.tsv"). The study is
    one the delivery names elsewhere (a checked study fact's subject, or the study the triage gave a file), and the
    file's name must write it; the medium is the name's "pH" and number, as `_said_constants` keeps a condition its
    file name writes. Each is said (info). The calibration of 2026-11-29: Claude Opus left both out, as the extractor's
    instructions say ("only as a file writes them"), so the study was "study" and every lot had no pH: 8 of 60 for a
    room that held every value."""
    studies = _named_studies(facts, triage)
    out, problems = [], []
    for table in tables:
        desc = table.description
        name = desc.file.rsplit("/", 1)[-1]
        update: dict[str, Any] = {}
        said = []
        if desc.kind in _STUDY_KINDS and not desc.about.strip() and not desc.constants.get("study", "").strip():
            named = [s for s in studies if re.search(rf"(?<![a-z0-9]){re.escape(_norm(s))}(?![a-z0-9])", _norm(name))]
            if len(named) == 1:
                update["about"] = named[0]
                said.append(f"the study {named[0]}")
        if desc.kind == "dissolution" and not {k.lower() for k in desc.constants} & {"medium", "ph"} \
                and (m := _FILE_PH.search(name)):
            update["constants"] = {**desc.constants, "medium": m.group(0)}
            said.append(f"the medium {m.group(0)}")
        if update:
            table = table.model_copy(update={"description": desc.model_copy(update=update)})
            problems.append(Problem(code="NAMED_BY_FILE_NAME", severity="info", message=(
                f"the table on {desc.part} of {desc.file}: {' and '.join(said)} taken from the file's name (the file "
                "itself does not write it)")))
        out.append(table)
    return out, problems


def assemble(inputs: Inputs, *, rules: Rules | None = None) -> DataRoomView:
    rules = rules or load_rules()
    triage = {f.path: f.triage for f in inputs.files if f.triage}
    literature_files = {p for p, t in triage.items() if t and set(t.topics) & _LITERATURE_TOPICS}
    # a paper: every topic of the file is literature or label (a client file that also covers the label stays the
    # client's: it was taken as a paper, and its disagreement with another client file became a note, 2026-12-04 review)
    paper_files = {p for p, t in triage.items() if t and t.topics and set(t.topics) <= _LITERATURE_TOPICS}
    tables, facts, problems = read_extractions(inputs)
    tables, found = _named_by_file_name(tables, facts, triage)
    problems += found
    problems += _reading_grades(inputs, facts)
    for f in facts:
        if not f.ok:
            problems.append(Problem(code="FACT_REFUSED", message=f"{_field_label(f.fact.field)} “{f.fact.value}” ({f.fact.file}): "
                                    f"{f.problem}"))
    for f in facts:
        if f.chip and f.chip.file in paper_files:
            continue                    # no one is asked about a paper (the owner, 2026-12-04)
        if f.ok and f.fact.field in COUNT_FIELDS and count_in(f.fact.value)[0] is None:
            problems.append(Problem(code="COUNT_NOT_ONE_NUMBER", where=f.chip, message=(
                f"{_field_label(f.fact.field)} “{f.fact.value}” ({f.fact.file}): no single whole number in it: check it, or "
                "ask the client")))
        elif f.ok and f.fact.field == "study.excluded_subjects" and not listed_subjects(f.fact.value, f.fact.quote):
            # "4 subjects withdrawn", or "2 (vomiting)" quoted from "Two (2) subjects withdrew": a count, not who
            # ("2 subjects (03, 07)" names them)
            problems.append(Problem(code="COUNT_NOT_SUBJECTS", where=f.chip, message=(
                f"{_field_label(f.fact.field)} “{f.fact.value}” ({f.fact.file}): a count where the subjects are named: ask "
                "the client to name them")))
    for path, issues in inputs.reviews.items():
        for issue in issues:
            problems.append(Problem(code="CHECKER_ISSUE", message=f"{path}, table {issue.get('table', '?')}: {issue.get('issue', '')}"))
    by_kind: dict[str, list[ReadTable]] = defaultdict(list)
    for t in tables:
        by_kind[t.description.kind].append(t)
    question = inputs.question
    roles = {p.name: p.role for p in (question.products if question else ())}

    # --- values: drug substance, ADME, products -------------------------------------------------------------------
    from modeler_intake.room_specs import FIELDS
    substance = _values(facts, "substance.", FIELDS, literature_files, rules, paper_files)
    # permeability: the lab's reference compounds apart from the drug's own value, a fitted value labelled so (plan
    # 2026-11-24 §8 feature 6)
    substance, own_permeability, reference_compounds = _permeability(
        substance, rules, [p.name for p in (inputs.question.products if inputs.question else ())])
    adme = _values(facts, "adme.", FIELDS, literature_files, rules, paper_files)
    products = (_values(facts, "product.", FIELDS, literature_files, rules, paper_files)
                + _values(facts, "batch.", FIELDS, literature_files, rules, paper_files))
    entered = {v.key: v for v in inputs.entered}

    # the dose in both bases (R14): PK-Sim's compound is the free base, so a salt dose is given as the base's
    # (T25) a person's choice of the basis, decision `dose-basis`, over the files' words; (T69) the free base's MW the CPF
    # will hold (the slot review's) over the files' reading
    dose_info, found = dose_card(facts, chosen=inputs.decisions.get(DOSE_BASIS), slot_mw=inputs.slot_mw)
    # (T69) a salt's dose no free-base amount can be worked out for is never sent as written: the arms' dose is missing
    salt_ratio, dose_held = base_ratio(dose_info), held_back(dose_info)
    problems += found
    # checks across the delivery (R03 simulated data, R07 lots, a file about another drug, personal data)
    drug_names = [f.fact.subject for f in facts if f.ok and f.fact.subject and f.fact.field.startswith(("substance.", "adme."))]
    drug_names += [f.fact.value for f in facts if f.ok and f.fact.field == "study.analyte"]
    drug_names += [p.name for p in (question.products if question else ())]
    problems += detect(files=inputs.files, docs=inputs.docs, tables=tables, facts=facts, drug_names=drug_names)
    # and each file's own checks, made when it was read (a file no extraction points into is not loaded here), once
    said = {(p.code, p.where.file if p.where else "") for p in problems}
    problems += [c for f in inputs.files for c in f.checks if (c.code, c.where.file if c.where else "") not in said]

    # --- clinical ---------------------------------------------------------------------------------------------------
    # T84: a concentration table that names no study (not its description, its constants nor its file name) is never
    # the study "study": a person names it, an entered value (`STUDY_ID_INPUT`), and until then it is the unnamed
    # study, whose send waits (STUDY_NOT_NAMED)
    named_by = entered.get(STUDY_ID_INPUT)
    entered_id = str(named_by.value).strip() if named_by and named_by.value is not None else ""
    unnamed = [t for t in by_kind["concentrations"]
               if not (t.description.about or t.description.constants.get("study", "")).strip()]
    study_ids: list[str] = []
    for t in by_kind["concentrations"]:
        sid = (t.description.about or t.description.constants.get("study", "")).strip() or entered_id or UNNAMED_STUDY
        if not any(_same_study(sid, s) for s in study_ids):
            study_ids.append(sid)
    studies: list[RoomStudy] = []
    other_analytes: list[RoomStudy] = []
    decisions: list[RoomDecision] = []
    if (basis := basis_decision(dose_info)) is not None:
        decisions.append(_decision(inputs.decisions, basis))     # T25: what PK-Sim is given rests on it
    # the products' release as the files write it (the vomiting rule is for immediate release)
    release = "; ".join(dict.fromkeys(f.fact.value for f in facts if f.ok and f.fact.field == "product.release"))
    infusions: dict[str, dict[str, tuple[float, str, Chip | None]]] = {}   # study -> treatment -> EX duration
    for sid in study_ids:
        def mine(kind: str, sid: str = sid) -> list[ReadTable]:
            return [t for t in by_kind[kind] if not t.description.about or _same_study(t.description.about, sid)
                    or len(study_ids) == 1]

        sfacts = [f for f in facts if f.fact.field.startswith("study.") and (not f.fact.subject or len(study_ids) == 1
                                                                              or _same_study(f.fact.subject, sid))]
        arms = _arms([f for f in sfacts if f.ok and f.fact.field == "study.treatment_code"], question, batch_products(facts))
        study_values = _values([f for f in sfacts if f.fact.field != "study.treatment_code"], "study.", FIELDS,
                               literature_files, rules, paper_files)
        # a study that measured several analytes (the drug and its metabolites, line by line in a CRO's PC dataset) is
        # viewed once per analyte: the modeler chooses the one the model simulates; the others are Supporting Evidence
        conc, pk = mine("concentrations"), mine("pk_parameters")
        named = analytes_in(conc)
        modeled = named[0] if named else ""
        if len(named) > 1:
            choice = _decision(inputs.decisions, _analyte_decision(sid, named, conc, facts, question))
            decisions.append(choice)
            modeled = _pick(choice)
            if unnamed := sum(unnamed_lines(t) for t in conc):
                problems.append(Problem(code="ANALYTE_NOT_NAMED", severity="error", message=(
                    f"{sid}: {unnamed} concentration line{'s' if unnamed > 1 else ''} name no analyte, while the study "
                    f"measured {len(named)} ({', '.join(named)}): left out of every analyte's profiles; say which "
                    "analyte they are (an analyte column, or the table's analyte)")))

        known = {a.lower() for a in named}
        if named and (strays := [a for a in analytes_in(pk) if a.lower() not in known]):
            problems.append(Problem(code="PK_ANALYTE_NOT_IN_DATA", message=(
                f"{sid}: the client's PK values of {', '.join(strays)} name no analyte of the concentration data "
                f"({', '.join(named)}): they are not compared with ours")))
        # what each subject was given on each occasion (an EX dataset): the profiles' treatments when the concentration
        # data name none; whether two doses of one product make two arms is the modeler's choice
        dosing = mine("dosing")
        treatments: dict[tuple[str, str], str] = {}
        if dosing:
            several, suggested, why = dose_arms(dosing)
            per_dose = True
            if several:
                choice = _decision(inputs.decisions, RoomDecision(
                    id=f"dose-arms:{sid}", title=f"Dose groups of {sid}",
                    question=("A product was given at more than one dose. Is each dose its own arm (the design's dose "
                              "levels), or one arm per product with each subject's own dose (individualised dosing)?"),
                    options=(Option(id="per_dose", label="One arm per dose"),
                             Option(id="one_arm", label="One arm per product, each subject's own dose")),
                    suggested=suggested, why=why, evidence=tuple(
                        Chip(file=t.description.file, sha256=t.sha256, part=t.description.part,
                             line=t.description.first_line) for t in dosing[:1])))
                decisions.append(choice)
                per_dose = _pick(choice) == "per_dose"
            treatments = assignments(dosing, per_dose=per_dose)
            infusions[sid] = dose_durations(dosing, treatments)
        # T68 (T66's R-09, R-18): the study's reports in the room, and what a person said of the subjects they leave out:
        # each subject left out by hand (a decision of its own, put back by choosing so), or that a report leaves no one
        # out, asked only while neither its statistical set nor its excluded subjects were read and none is left out
        reports = clinical_reports(inputs.files, inputs.docs, sid, alone=len(study_ids) == 1)
        hand = _hand_decisions(sid, inputs.decisions)
        decisions.extend(d for d, _words in hand)
        by_hand = {d.id.rsplit(":", 1)[1]: words for d, words in hand if d.chosen == "out"}
        sets_read = any(f.ok and f.fact.field in ("study.statistical_set", "study.excluded_subjects") for f in sfacts)
        no_one = None
        if reports and not sets_read and not by_hand:
            no_one = _decision(inputs.decisions, _no_one_decision(sid, reports))
            decisions.append(no_one)
        # T84: a person's word that the study's sets stand beside a client's count none of them has (asked below)
        stands = inputs.decisions.get(f"{SETS_STAND}:{sid}") or {}
        said = SetsSaid(reports, by_hand, none_excluded=no_one is not None and no_one.chosen == "none",
                        sets_stand=(stands.get("by") or "a person") if stands.get("chosen") == "ours" else "")
        view = _analyte_view(sid, modeled, named=named, concentrations=conc, pk_tables=pk, facts=sfacts, arms=arms,
                             study_values=study_values, release=release, rules=rules, question=question,
                             unnamed_pk=True, treatments=treatments, said=said)
        # an arm of the data nothing ties to a card's product: the person ties it (no proposal, T28); the view is made
        # again with the arms they tied, so each is its product's everywhere; the send waits for the choice
        if question and question.products:
            in_data = {p.treatment for p in view.profiles} | {n.treatment for n in view.nca}
            tie_arms = [_decision(inputs.decisions, d) for d in _arm_decisions(sid, arms, question, in_data)]
            decisions.extend(tie_arms)
            if any(d.chosen for d in tie_arms):
                arms = list(_tie_arms(sid, arms, tie_arms, question))
                view = _analyte_view(sid, modeled, named=named, concentrations=conc, pk_tables=pk, facts=sfacts,
                                     arms=arms, study_values=study_values, release=release, rules=rules,
                                     question=question, unnamed_pk=True, treatments=treatments, said=said)
        # a study of a special population or of genotype groups: the room keeps no such groups, and one mean over them
        # sent as healthy would be fitted (MS-01 classes these studies apart: SPECIAL, PGX); held until it can say them
        if (held := population_groups(sfacts, conc)) is not None:
            view = view.model_copy(update={"problems": (*view.problems, held)})
        mark = len(other_analytes)
        other_analytes += [_analyte_view(sid, a, named=named, concentrations=conc, pk_tables=pk, facts=sfacts, arms=arms,
                                         release=release, rules=rules, question=question, treatments=treatments,
                                         said=said, warn_hand=False)
                           for a in named if a != modeled]
        # a single arm whose product no file names: proposed, then confirmed (the owner's rule 1; step 3 of plan
        # 2026-11-27-one-way-in), applied as proposed until chosen, and the send waits for the choice
        if question and question.products and any(p.code == "ARM_PRODUCT_UNKNOWN" for p in view.problems):
            tie = _decision(inputs.decisions, _product_decision(sid, question, sfacts, batch_products(facts)))
            decisions.append(tie)
            view = _tie_product(view, tie, question)
            other_analytes[mark:] = [_tie_product(v, tie, question) for v in other_analytes[mark:]]
        # a treatment code the data use that no file defines: proposed, then confirmed (the owner's rule 1); applied as
        # proposed until chosen, and the send waits for the choice
        if question and len(question.products) > 1:
            defined = {a.treatment for a in view.arms}
            codes = sorted({p.treatment for p in view.profiles} | {n.treatment for n in view.nca})
            if undefined := [c for c in codes if c and c not in defined]:
                made = [_decision(inputs.decisions, _code_decision(sid, c, undefined, question, sfacts)) for c in undefined]
                decisions.extend(made)
                view = _tie_codes(view, made, question)
                other_analytes[mark:] = [_tie_codes(v, made, question) for v in other_analytes[mark:]]
        if sid == UNNAMED_STUDY:
            view = view.model_copy(update={"problems": (_study_not_named(unnamed, _named_studies(facts, triage)),
                                                        *view.problems)})
        # T84: a client's statistical set stated as a count no set here has: the person's decision, settled or waiting
        if check := next((p for p in view.problems if p.code in ("STATISTICAL_SET_DIFFERS", "STATISTICAL_SET_STANDS")), None):
            decisions.append(_decision(inputs.decisions, _sets_stand_decision(sid, check)))
        sets = {s.name: s for s in view.sets}
        options = [Option(id=name, label=f"{sets[name].label}: {len(sets[name].subjects)} subjects", detail=sets[name].rule)
                   for name in ("modeling", "client_statistical", "completed", "dosed") if name in sets]
        if options:
            decisions.append(_decision(inputs.decisions, RoomDecision(
                id=f"analysis-set:{sid}", title=f"Analysis set for {sid}'s observed profiles",
                question="Which subjects make the observed mean profiles the model is compared with?", options=tuple(options),
                suggested="modeling", why="; ".join(f"subject {s}: {r}" for s, r in sorted(
                    view.excluded.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0) if "LLOQ" in r) or
                "the completers with evaluable profiles in every period")))
        # the study's bioequivalence computed by code on the chosen set, beside the CSR's (plan 2026-11-26 phase 3)
        chosen_set = _pick(decisions[-1]) if options else "modeling"
        be, found = be_results(view, set_name=chosen_set, csr=csr_values(mine("be_statistics")), rules=rules)
        view = view.model_copy(update={"be": be, "problems": view.problems + tuple(found)})
        dem = _demographics(mine("demographics"), sets["modeling"].subjects if "modeling" in sets else ())
        ethnicity = _first(sfacts, "study.ethnicity")
        guess = (population_of(ethnicity.fact.value) if ethnicity else None) or "European_ICRP_2002"
        decisions.append(_decision(inputs.decisions, RoomDecision(
            id=f"population:{sid}", title=f"Population for {sid}", on_inputs=True,
            question="Which PK-Sim population database stands for the study's subjects?",
            options=tuple(Option(id=p, label=POPULATION_LABELS[p]) for p in POPULATIONS), suggested=guess,
            why=(f"the study's subjects are {ethnicity.fact.value}" if ethnicity else "no ethnicity found: the reference European")
            + ("; no Indian population exists in PK-Sim yet (backlog): the Asian database is the closest" if ethnicity and
               "indian" in ethnicity.fact.value.lower() else ""), evidence=(ethnicity.chip,) if ethnicity and ethnicity.chip else ())))
        sex_fact = _first(sfacts, "study.sex")
        males, females = int(dem.get("male", 0) or 0), int(dem.get("female", 0) or 0)
        stated = sex_of(sex_fact.fact.value) if sex_fact else None
        if (males and females) or stated == "MIXED":
            # the majority sex, said with its reason; no majority (50 %, or no counts) is a person's choice (owner
            # decision (ii), 2026-12-09; UNVERIFIED): nothing is suggested, and the send waits for it
            majority = "FEMALE" if females > males else "MALE" if males > females else ""
            decisions.append(_decision(inputs.decisions, RoomDecision(
                id=f"sex:{sid}", title=f"Sex of {sid}'s individual", on_inputs=bool(majority),   # none: chosen here
                question="The study has men and women; a PK-Sim individual is one sex. Which stands for the study?",
                options=(Option(id="MALE", label="Male"), Option(id="FEMALE", label="Female")),
                suggested=majority,
                why=_sex_why(males, females, sex_fact.fact.value if sex_fact else ""),
                evidence=(sex_fact.chip,) if sex_fact and sex_fact.chip else ())))
        # fed or fasted, when no file of the study says (the owner's rule 1): proposed, then confirmed; the inputs read it
        if not any(v.key.startswith(("study.fed", "study.fasting")) for v in view.facts) \
                and not any(food_of(a.meaning) for a in view.arms):
            decisions.append(_decision(inputs.decisions, _food_decision(sid, sfacts)))
        meal = _first(sfacts, "study.meal_composition") or _first(sfacts, "study.fed") or _first(sfacts, "study.meal_times")
        if meal:
            high_fat = "high" in meal.fact.value.lower() and "fat" in meal.fact.value.lower()
            decisions.append(_decision(inputs.decisions, RoomDecision(
                id=f"meal:{sid}", title=f"Meal template for {sid}", on_inputs=True,
                question="Which PK-Sim meal stands for the study's meals?",
                options=(Option(id="standard", label="Standard meal"), Option(id="high_fat", label="High-fat breakfast")),
                suggested="high_fat" if high_fat else "standard",
                why=("the composition says high-fat" if high_fat else
                     "the meal's composition is not given: the standard meal, until the client confirms it"),
                evidence=(meal.chip,) if meal.chip else ())))
        studies.append(view.model_copy(update={"facts": view.facts + tuple(
            Value(key=f"study.{sid}.demographics.{k}", label=k.replace("_", " "), value=v, status="calculated",
                  rule="over the proposed modeling set" if "modeling" in sets else "over every subject")
            for k, v in dem.items() if k != "n")}))

    # --- in vitro ---------------------------------------------------------------------------------------------------
    batches = batch_products(facts)
    diss: list[DissolutionView] = []
    for t in by_kind["dissolution"]:
        views, found = dissolution_views(t, products=batches, rules=rules)
        diss += views
        problems += found
    # each profile's product as the question card names it ("Tablet, Lot NP-R-2201" and "…, batch ZT-R-118" were no
    # product of the card: no role, no f2, and nothing said); one still unnamed is said
    if roles:
        named = []
        for d in diss:
            card = named_in(d.product, roles) if d.product else None
            if card and card != d.product:
                d = d.model_copy(update={"product": card})
            elif not card and question and question.products:
                # a batch whose label names no product of the card: proposed, then confirmed (the owner's rule 1); its
                # values (f2, the release fit) follow the person's choice only, never the proposal; the send waits
                key = d.batch or d.product or "a batch"
                ask = next((x for x in decisions if x.id == f"batch-product:{key}"), None)
                if ask is None:
                    ask = _decision(inputs.decisions, _batch_decision(key, f"{d.product} {d.batch}".strip(), question,
                                                                      tuple(getattr(d, "sources", ())[:1])))
                    decisions.append(ask)
                if ask.chosen:
                    d = d.model_copy(update={"product": ask.chosen})
            elif not card:
                problems.append(Problem(code="PROFILE_PRODUCT_UNKNOWN", message=(
                    f"dissolution of {d.batch or d.product or 'a batch'} in {d.medium or 'its medium'}: its product "
                    f"{'(' + d.product + ') ' if d.product else ''}is none of the question card's "
                    f"({', '.join(roles)}): no role, so no f2 with it; name the batch's product")))
            named.append(d)
        diss = named
    composition = composition_rows(by_kind["composition"], rules)
    # T84: the dose the solubility is compared with (the dose number, the volume the dose needs, the sink index) is the
    # free base's, as PK-Sim is given it: the dose card's, and each product's strength times the card's salt ratio;
    # held back, and said, when a salt's free-base amount cannot be worked out (`held_back`) or the dose states no
    # unit, never the salt's mass as written
    strength = _first(facts, "product.strength") or _first(facts, "study.dose")
    dose = dose_info.dose_as_base_mg if dose_info else None
    held = dose_held or (f"the dose {dose_info.dose_written} states no one unit" if dose_info and dose is None and any(
        p.code == "DOSE_UNIT_NOT_STATED" for p in problems) else "")
    if not held and dose_info and dose is not None and _PER_KG.search(dose_info.dose_written):
        # a dose per kg body weight is no amount: its mg depend on the subject's weight (never the number taken as mg)
        held = f"the dose {dose_info.dose_written} is per kg body weight, not an amount in mg"
    doses = [] if held else _doses(facts, question, strength, ratio=salt_ratio)
    if held:
        dose = None
        problems.append(Problem(code="DOSE_NUMBER_HELD_BACK", message=(
            "the dose numbers (the dose against each solubility), the volume the dose needs and the sink indexes are held "
            f"back: {held}")))
    medium_volume = next((d.volume_ml for d in diss if d.volume_ml), None)
    solubility, found = solubility_rows(by_kind["solubility"], dose_mg=dose, medium_volume_ml=medium_volume, rules=rules)
    problems += found
    solubility += solubility_from_facts([f for f in facts if f.ok and f.fact.field == "substance.solubility"], dose_mg=dose,
                                        medium_volume_ml=medium_volume, rules=rules)
    # a medium named without its pH ("0.1 N HCl"): its pH by convention, labelled so, used only once a person confirms
    # it for the project (the owner, 2026-11-24, D4); until then the medium stays without a pH, as written
    diss, solubility, convention = _media_by_convention(diss, solubility, inputs.decisions)
    if convention is not None:
        decisions.append(convention)
    # the science checks across a section (plan 2026-11-24 §8 features 7-9): the batches of a product tested by
    # different methods; a functional excipient that differs between test and reference; which step may limit
    # absorption (the dose number per medium, the sink index of each dissolution medium)
    checks: dict[str, tuple[Problem, ...]] = {}
    if found_methods := method_checks(diss):
        checks["dissolution"] = tuple(found_methods)
    if found_excipients := excipient_checks(composition, roles):
        checks["formulation"] = tuple(found_excipients)
    absorption = limiting_steps(solubility, [(", ".join(products), mg, written, chips)
                                             for (mg, written, chips), products in _by_dose(doses).items()], rules)
    dose_of = {product: mg for product, mg, _w, _c in doses}
    sinks = []
    for d in diss:
        value, basis, low = sink_index(d, solubility, dose_of.get(d.product, dose), rules)
        sinks.append(d.model_copy(update={"sink_index": value, "sink_basis": basis,
                                          "problems": d.problems + ((low,) if low else ())}))
    diss = sinks
    f2s = f2_pairs(diss, roles)
    for product in sorted({d.product or d.batch for d in diss}):
        views = [d for d in diss if (d.product or d.batch) == product]
        qc = next((d for d in views if "qc" in d.medium.lower()), None)
        # a profile a Weibull curve does not describe (it levels off below 100 %, or is very rapid) is still offered and
        # sent as its Weibull fit (SME-gated: the Dissolution register refuses the one and sends the other as dissolved);
        # the decision says so beside it
        remarks = [r for d in views if (r := release_remark(d, rules))]
        decisions.append(_decision(inputs.decisions, RoomDecision(
            id=f"release:{product}", title=f"Release of {product}",
            question="Which dissolution profile gives the product's release in the model (a Weibull fit to it)?",
            options=tuple(Option(id=d.id, label=f"{d.medium or 'medium not stated'} · batch {d.batch}",
                                 detail=f"t50 {d.weibull.get('t50_min')} min, shape {d.weibull.get('shape')}"
                                 + (f" · levels off at {_highest(d):.0f} %" if d.plateau else "")
                                 + (" · very rapid" if d.very_rapid else "")) for d in views),
            suggested=(qc or views[0]).id,
            why=("the medium the client uses for quality control" if qc else "the first profile; compare the media")
            + "".join(f". {r}" for r in remarks),
            evidence=tuple(c for d in views for c in d.sources[:1]))))

    if solubility:
        largest = max([mg for _p, mg, _w, _c in doses] + ([dose] if dose else []), default=None)
        suggested, why, with_ph = _suggested_solubility(solubility, convention, dose_mg=largest,
                                                        glass_ml=rules.solubility.glass_volume_ml)
        asked = "Which measured solubility is the compound's reference solubility (PK-Sim scales it with pH from the pKa)?"
        if not with_ph:
            # no line states a pH, so nothing is suggested (T71, T91): the card asks for the choice and its pH, and
            # where the pH is given (the Reference pH row)
            asked += (" A solubility written with no pH needs the pH it was measured at: once chosen, enter that pH "
                      "on the Reference pH row (PK-Sim inputs; in the room: Send to PK-Sim, Values to enter or settle "
                      "before the send); the send waits for it")
        decisions.append(_decision(inputs.decisions, RoomDecision(
            id="solubility-ref", title="Reference solubility", question=asked,
            options=tuple(Option(id=f"sol-{i}", label=f"{r.as_written} in {r.medium}" + (f" (pH {r.ph:g})" if r.ph is not None else ""))
                          for i, r in enumerate(solubility)),
            suggested=f"sol-{suggested}" if suggested is not None else "", why=why,
            evidence=tuple(r.sources[0] for r in solubility if r.sources)[:3])))
        ref = _reference_row(solubility, _pick(decisions[-1]))
        if (ref is not None and ref.solubility_mg_ml is None and ref.lower_bound_mg_ml is not None
                and "phys.solubility.ref" not in entered):
            decisions.append(_bound_decision(inputs.decisions, ref, dose_mg=largest,
                                             glass_ml=rules.solubility.glass_volume_ml))
    chosen = {d.id: _pick(d) for d in decisions}
    for product in sorted({d.product or d.batch for d in diss}):
        view = next((d for d in diss if d.id == chosen.get(f"release:{product}")), None)
        if view is not None and view.plateau:
            decisions.append(_decision(inputs.decisions, RoomDecision(
                id=f"release-model:{product}", title=f"Release model for {product}", on_inputs=True,
                question="The chosen profile levels off below 100 %. How should the model release the drug?",
                options=(Option(id="weibull", label="Weibull fitted to the profile as measured",
                                detail=f"t50 {view.weibull.get('t50_min')} min, shape {view.weibull.get('shape')}: it creeps "
                                "towards 100 % after the last time"),
                         Option(id="particles", label="Particle dissolution from the particle size and the solubility",
                                detail="the plateau is then the solubility limit in the medium; needs d50 and solubility vs pH")),
                suggested="weibull", why=f"the highest mean is {_highest(view):.0f} % at {view.times_min[-1]:g} min. "
                f"{release_remark(view, rules)}", evidence=view.sources[:1])))
    chosen = {d.id: _pick(d) for d in decisions}

    # --- what the question needs (plan 2026-11-24 §6): the requirement drafts per context of use, UNVERIFIED -----------
    # the applications read from the question card (a decision, first), then each item of their lists with its coverage
    applications = checklist.applications_decision(question, inputs.decisions)
    if applications is not None:
        decisions.insert(0, applications)
    cell_assay = [v for v in own_permeability
                  if _CELL_ASSAY.search(" ".join([v.as_written, v.unit] + [c.text for c in v.sources]))]
    # a paper's pKa of a type and class the client states is not read (the highest basic pKa was a disagreeing paper's,
    # 2026-12-04; the class is the drug's, or a metabolite's or labelled form's: the client's "M1 pKa 6.1" hid the drug's
    # paper, re-review M-1)
    pkas = [(k, n, c, bool(_NOT_THE_DRUG.search(f.fact.subject or f.fact.product)))
            for f in facts for k, n, c in checklist.pka_values([f], pka_type)]
    client_types = {(k, other) for k, _n, c, other in pkas if k and not (c and c.file in paper_files)}
    evidence = checklist.Evidence(
        facts=facts, tables=tables, files=inputs.files, solubility=solubility,
        pkas=[(k, n, c) for k, n, c, other in pkas if not (c and c.file in paper_files and (k, other) in client_types)],
        cell_permeability=cell_assay, entered={field: entered[key] for key, _l, field, _u in COMPOUND if key in entered},
        arm_food=[(food, a.source) for s in studies for a in s.arms if (food := food_of(a.meaning))])
    needs = checklist.requirements(question, applications, evidence)
    # the question card's checklist items that ask only for context-only material (the manufacturing process): kept as
    # context, their request marked not needed (a person may open it again)
    context_items = checklist.context_checklist(question)

    # --- data requests -------------------------------------------------------------------------------------------------
    requests: list[DataRequest] = []

    def request(area: str, title: str, why: str, checklist: str = "", input: str = "", status: str = "open") -> None:
        n = sum(1 for r in requests if r.area == area) + 1
        rid = f"{area}-{n:02d}"
        edit = inputs.request_edits.get(rid, {})
        wording = edit.get("wording") or inputs.writing.get("requests", {}).get(title, "")
        requests.append(DataRequest(id=rid, area=area, title=title, why=why, wording=wording,  # type: ignore[arg-type]
                                    status=edit.get("status", status), checklist=checklist, input=input))  # type: ignore[arg-type]

    covered_topics: set[str] = set()
    for topic, prefixes in _TOPIC_FIELDS.items():
        if any(f.ok and f.fact.field.startswith(prefixes) for f in facts):
            covered_topics.add(topic)
    for topic, kinds in _TOPIC_TABLES.items():
        if any(by_kind[k] for k in kinds):
            covered_topics.add(topic)
    if question and inputs.question_confirmed:
        for item in question.checklist:
            if item.required and item.topics and not set(item.topics) & covered_topics:
                if (ctx := context_items.get(item.id)) is not None:
                    request(item.area, item.label, f"Kept as context, not asked for: {ctx.why.rstrip('.')}. "
                            f"{checklist.DRAFT_WORDS}", item.id, status="not_needed")
                    continue
                request(item.area, item.label, item.why or "needed for the question and not found in the delivery", item.id)
    for view in studies:
        for s, why in view.excluded.items():
            if "LLOQ" in why:
                request("D", f"Subject {s} of {view.study_id}: every concentration below the LLOQ",
                        "confirm the dose was taken and the samples assayed; until then the subject is out of the modeling set")
        for p in view.problems:
            if p.code in ("DOSED_DIFFERS", "COMPLETERS_DIFFER"):
                request("D", f"{view.study_id}: subject counts", p.message)
        # the client's values no NCA setting reproduces (plan 2026-11-24 §8 feature 3): the data differ, or one setting
        # of the client's analysis plan is not among those tried
        rep = view.nca_reproduction
        if rep is not None and rep.differ:
            request("D", f"{view.study_id}: the client's values the data do not reproduce", (
                f"{rep.differ} of the client's NCA values {'differs' if rep.differ == 1 else 'differ'} by more than "
                f"{rules.nca.reproduce.investigate_percent:g} % "
                "under every NCA setting tried: were samples re-assayed, excluded or re-timed, or the values transcribed?"))
        if rep is not None and rep.investigate:
            request("D", f"{view.study_id}: the client's NCA settings", (
                f"{rep.investigate} of the client's NCA values {'differs' if rep.investigate == 1 else 'differ'} by "
                f"{rules.nca.reproduce.pass_percent:g}–{rules.nca.reproduce.investigate_percent:g} % (or only another "
                "setting reproduces it for one profile): "
                "the analysis plan's integration rule, time basis, BLQ rule and λz window would say which setting differs"))
    for d in diss:
        for p in d.problems:
            if p.code in ("MEAN_ROW_DIFFERS", "RSD_ROW_DIFFERS"):
                request("B", f"Dissolution {d.batch} in {d.medium}: the summary row", p.message)
    written = {(d.ph, _norm(d.medium)): d.medium for d in diss}
    tested = {(d.ph, _norm(d.medium)) for d in diss if roles.get(d.product) not in ("reference", None, "")}
    with_ref = {(d.ph, _norm(d.medium)) for d in diss if roles.get(d.product) == "reference"}
    for ph, medium in sorted(tested - with_ref, key=lambda x: (x[0] or 0, x[1])):
        if roles and any(r == "reference" for r in roles.values()):
            where = written.get((ph, medium)) or (f"pH {ph:g}" if ph is not None else "the medium the test product was run in")
            request("B", f"Reference product dissolution in {where}",
                    "the test product was tested in this medium and the reference was not: no comparison is possible")
    if cell_assay and not reference_compounds:
        request("C", "The lab's reference compounds for the permeability assay", (
            f"the delivery gives {len(cell_assay)} cell-assay permeabilit{'y' if len(cell_assay) == 1 else 'ies'} "
            f"({cell_assay[0].as_written} {cell_assay[0].unit}".rstrip() + ") but not the lab's reference compounds "
            "measured in the same assay (for example metoprolol, atenolol): an apparent permeability is on another "
            "scale than PK-Sim's intestinal permeability (about 100 ×), and each lab needs its own calibration, so "
            "without them the value stays evidence"), "substance.permeability")
    # what is missing from the delivery is asked once there is one: before a file arrives nothing is missing from it
    # (plan 2026-11-26 §9, slice 5c: an empty room says what it will hold, not 7 requests for what no file gave yet)
    delivered = bool(inputs.files)
    for key, label, field, _unit in COMPOUND if delivered else ():
        word = label.split(" (")[0].lower()
        asked = any(word in r.title.lower() or field in r.checklist for r in requests)
        found = (bool(own_permeability) if key == "perm.intestinal" else any(v.key.startswith(field) for v in substance + adme)
                 or (key == "phys.solubility.ref" and bool(solubility)))
        if not found and key not in entered and not asked:
            request("C", label, "a compound input of the model, not in the delivery: from the client, or from literature (marked so)",
                    field, input=key)
    # the checklist's missing items, after the room's own requests (their codes stay as they were): what, why, the
    # accepted alternatives, "(draft requirement, UNVERIFIED)"; one the room already makes is not made twice. Nothing
    # not needed, inapplicable, not known, optional or context-only is asked for.
    if needs is not None:
        asked_in: dict[str, str] = {}
        if question and inputs.question_confirmed and delivered:
            for ask in checklist.asks(needs.items):
                same = checklist.already_asked(ask, requests)
                if same is None:
                    request(ask.area, ask.title, ask.why, ask.item)
                    same = requests[-1]
                asked_in[ask.item] = same.id
        for cid, ctx in context_items.items():
            if got := next((r for r in requests if r.checklist == cid), None):
                asked_in.setdefault(ctx.id, got.id)
        needs = needs.model_copy(update={"items": tuple(
            i.model_copy(update={"request": asked_in[i.id]}) if i.id in asked_in else i for i in needs.items)})

    # --- PK-Sim inputs ---------------------------------------------------------------------------------------------------
    inputs_rows: list[InputRow] = []
    pka_rows = _pka_rows([f for f in facts if f.ok and f.fact.field == "substance.pka"], paper_files,
                         rules.conflicts.relative_tolerance_percent, entered)
    for key, name, field, unit in COMPOUND:
        if key == "phys.solubility.ref":
            inputs_rows += _reference_solubility(
                _reference_row(solubility, chosen.get("solubility-ref", "")), entered,
                next((d for d in decisions if d.id.startswith(f"{SOLUBILITY_BOUND}:")), None), convention,
                offered=bool(solubility))
            continue
        if key == "phys.pka.base.0":
            # an entered pKa settles its own row (or a conflict's rows) there, not every pKa row (T27)
            inputs_rows += pka_rows or [InputRow(block="compound", name=key, label=name, status="missing",
                                                 note="not in the delivery: literature or a data request")]
            continue
        if key in entered:
            v = entered[key]
            inputs_rows.append(InputRow(block="compound", name=key, label=name, value=v.value, unit=v.unit, status="entered",
                                        note=v.note))
            continue
        # the drug's Values before a metabolite's or a labelled form's (`_NOT_THE_DRUG`: a client's "M1" was taken over the
        # drug's paper); within each, a Value with a client source before one whose sources are all literature or label
        # files (`literature_files`, not only papers: a file triaged [drug_substance, literature] became the row over the
        # client's value; papers that disagree among themselves are a "conflict", not "literature"), and of those, one with a
        # source that is no paper (`paper_files`: the client's file triaged [drug_substance, literature]) before one of
        # papers alone (a paper kept apart had become the row over it, re-review I-E)
        stated = sorted((v for v in substance + adme if v.key.split("[")[0] == field),
                        key=lambda v: (bool(_NOT_THE_DRUG.search(v.key.partition("[")[2].rstrip("]"))),
                                       bool(v.sources) and all(c.file in literature_files for c in v.sources),
                                       bool(v.sources) and all(c.file in paper_files for c in v.sources)))
        got = (own_permeability[0] if own_permeability else None) if key == "perm.intestinal" else next(iter(stated), None)
        if got is None:
            inputs_rows.append(InputRow(block="compound", name=key, label=name, unit=unit, status="missing",
                                        note="not in the delivery: literature or a data request"))
            continue
        value, row_unit, note, status = got.value, got.unit, "", got.status
        if not isinstance(value, float):
            value, status, note = None, "missing", f"not one number as written ({got.as_written!r}): enter the value"
        elif key == "bind.fu":
            # bound or unbound by the file's own words only: the agent's note once said "fraction unbound = 3%" beside
            # "Plasma protein binding: 97 %", and fu came out 0.97 instead of 0.03 (Nemotron, 2026-11-22)
            quote = " ".join([got.as_written] + [c.text for c in got.sources])
            value, note = fraction_unbound(value, got.unit, quote)
            row_unit = ""
            if value is None:
                status = "missing"
        origin, label = "", name
        if key == "perm.intestinal" and isinstance(got.value, float):
            # a cell assay's apparent permeability (Caco-2, MDCK, PAMPA; cm/s) is not PK-Sim's specific intestinal
            # permeability (cm/min): it went straight in, status sponsor, with no conversion (a new delivery, 2026-11-24)
            quote = " ".join([got.as_written, got.unit] + [c.text for c in got.sources])
            if _FITTED.search(quote):
                # a value the files state was fitted to clinical PK: labelled fitted, never measured (feature 6)
                origin, label = "fitted", f"{name}, fitted"
                note = "the files state it was fitted to clinical PK: a fitted value, not a measurement"
            if _CELL_ASSAY.search(quote) or got.unit.replace(" ", "").lower() != "cm/min":
                value, status = None, "missing"
                calibration = "; ".join(f"{v.key.split('[', 1)[-1].rstrip(']')} {v.as_written} {v.unit}".strip()
                                        for v in reference_compounds)
                note = (f"{got.as_written} {got.unit}".strip() + ": a cell assay's apparent permeability, not PK-Sim's "
                        "specific intestinal permeability (cm/min). It needs a calibration against reference drugs, or "
                        "PK-Sim's own estimate from lipophilicity; kept as evidence, not sent" +
                        (f". The lab's reference compounds are in the delivery ({calibration}): evidence for that "
                         "calibration, not applied" if calibration else
                         ". The lab's reference compounds are not in the delivery: a data request asks for them"))
        # the paper that disagrees stays visible on the row (not the agent's own note, which the row never carries): each
        # sentence whole, from the note's start or a "; " to the next one ("a published source reports 2.1; 2.4 (…)" was
        # cut at its "; "; the words inside an agent's note are not one)
        papers = re.findall(rf"(?:^|(?<=; )){re.escape(_PAPER_NOTE)} .*?(?=; {re.escape(_PAPER_NOTE)} |\Z)", got.note,
                            re.DOTALL)
        sides = _value_sides(got, rules.conflicts.relative_tolerance_percent) \
            if status == "conflict" and key not in ("bind.fu", "perm.intestinal") else ()
        if not row_unit:   # the row's own side lent its line's unit shows it too (T54)
            row_unit = next((c.unit for c in sides if c.value == value), row_unit)
        inputs_rows.append(InputRow(block="compound", name=key, label=label, value=value, unit=row_unit, status=status,
                                    sources=got.sources, note="; ".join(([note] if note else []) + papers), origin=origin,
                                    choices=sides))
    # the elimination pathways the files' clearances support (T1b, the owner's rules 2026-12-07): one decision a person
    # confirms before the send; its rows go only when they choose to send them. None stated: Inputs asks, as before
    fu_row = next((r for r in inputs_rows if r.name == "bind.fu" and isinstance(r.value, float)), None)
    weight = _demographics(by_kind["demographics"], ()).get("weight_mean")
    derived = elimination.derive(facts, fu=fu_row.value if fu_row else None,  # type: ignore[arg-type]
                                 weight_kg=float(weight) if isinstance(weight, int | float) else None,
                                 tolerance_percent=rules.conflicts.relative_tolerance_percent)
    if derived is not None and derived.rows:
        decisions.append(_decision(inputs.decisions, elimination.decision(derived)))
        if _pick(decisions[-1]) == "derive":
            inputs_rows += derived.rows
    elif derived is not None and derived.gaps:
        # the files state a clearance the room could not use: say why, so the person knows what to send or enter
        request("C", "Elimination pathway from the files' clearances",
                "the files state a clearance, but no elimination pathway could be derived: " + "; ".join(derived.gaps))
    for product in sorted({d.product or d.batch for d in diss}):
        did = chosen.get(f"release:{product}")
        view = next((d for d in diss if d.id == did), None)
        if view is None:
            continue
        inputs_rows.append(InputRow(block="formulation", owner=product, name="Formulation_Tablet_Weibull",
                                    label="Formulation type", value="Formulation_Tablet_Weibull", status="calculated",
                                    decision=f"release:{product}"))
        for k, v, unit in (("t50", view.weibull.get("t50_min"), "min"), ("shape", view.weibull.get("shape"), ""),
                           ("lag", view.weibull.get("lag_min"), "min")):
            inputs_rows.append(InputRow(block="formulation", owner=product, name=WEIBULL_PARAMETERS[k], label=WEIBULL_PARAMETERS[k],
                                        value=v, unit=unit, status="calculated", sources=view.sources[:1],
                                        decision=f"release:{product}",
                                        note=f"Weibull fit to {view.medium} · batch {view.batch}, RMSE "
                                        f"{view.weibull.get('rmse_percent')} %" + (" (the profile levels off below 100 %)"
                                                                                  if view.plateau else "")))
    plan: list[PlanRow] = []
    for view in studies:
        sid = view.study_id
        if unnamed and (sid == UNNAMED_STUDY or (entered_id and _same_study(sid, entered_id))):
            # T84: the study's id, which no concentration table states: a person's entry, or the row that asks for it
            files = ", ".join(dict.fromkeys(t.description.file for t in unnamed))
            inputs_rows.append(InputRow(
                block="observed", owner=sid, name=STUDY_ID_INPUT, label="Study id",
                value=entered_id if sid != UNNAMED_STUDY else None, status="entered" if sid != UNNAMED_STUDY else "missing",
                note=(f"entered by a person: {named_by.note}" if sid != UNNAMED_STUDY and named_by and named_by.note else
                      "entered by a person" if sid != UNNAMED_STUDY else
                      f"{files}: no study named; enter its id, as the protocol or the report writes it")))
            if sid == UNNAMED_STUDY:
                request("D", "The study's id", (
                    f"the concentrations of {files} name no study, and the room never makes one up: enter the study's id "
                    "(as the protocol or the report writes it) with its source, or ask the client"), input=STUDY_ID_INPUT)
        sets = {s.name: s for s in view.sets}
        set_name = chosen.get(f"analysis-set:{sid}", "modeling")
        population = chosen.get(f"population:{sid}", "European_ICRP_2002")
        inputs_rows.append(InputRow(block="individual", owner=sid, name="Population", label="Population database",
                                    value=population, status="calculated", decision=f"population:{sid}"))
        dem = {v.key.rsplit(".", 1)[-1]: v for v in view.facts if ".demographics." in v.key}
        stated: dict[str, float] = {}
        for k, label, unit in (("age_mean", "Age", "year(s)"), ("weight_mean", "Weight", "kg"), ("height_mean", "Height", "cm")):
            if k in dem:
                inputs_rows.append(InputRow(block="individual", owner=sid, name=label, label=f"{label} (mean)",
                                            value=dem[k].value, unit=unit, status="calculated", note=dem[k].rule))
                continue
            # no demographics table (or no such column): the synopsis's own words ("mean age 32 years (range 19–45)"),
            # their mean as written; a range alone gives no mean (none is made up)
            got = stated_demographic(view, k.split("_")[0])
            if got.mean is not None:
                stated[k] = got.mean
                inputs_rows.append(InputRow(block="individual", owner=sid, name=label, label=f"{label} (mean)",
                                            value=got.mean, unit=unit, status=got.status,  # type: ignore[arg-type]
                                            sources=got.sources, note=got.note))
            else:
                inputs_rows.append(InputRow(block="individual", owner=sid, name=label, label=f"{label} (mean)", unit=unit,
                                            status="missing", sources=got.sources,
                                            note=got.note or "no demographics table read, and no file states it"))
        sex = next((v for v in view.facts if v.key.startswith("study.sex")), None)
        # T84: the men and women the demographics table counts; no count is "not stated", never 0 men and 0 women
        counted = {k: v.value for v in view.facts if isinstance(v.value, int | float)
                   for k in ("male", "female") if v.key.endswith(f".demographics.{k}")}
        males, females = int(counted.get("male", 0)), int(counted.get("female", 0))
        gender = chosen.get(f"sex:{sid}") or ("FEMALE" if females and not males else "MALE" if males and not females else
                                              (sex_of(sex.as_written) if sex else None))
        sex_decision = next((d for d in decisions if d.id == f"sex:{sid}"), None)
        # no majority and no person's choice yet: no sex, never the files' words in its place (owner decision (ii))
        gender = None if gender == "MIXED" or (sex_decision is not None and not _pick(sex_decision)) else gender
        inputs_rows.append(InputRow(block="individual", owner=sid, name="Gender", label="Sex", value=gender,
                                    status=("calculated" if (males or females) else sex.status if sex else "missing")
                                    if gender else "missing", sources=sex.sources if sex else (),
                                    decision=f"sex:{sid}" if f"sex:{sid}" in chosen else "",
                                    note=(_sex_reason(gender, sex_decision, males, females)
                                          or (f"the files say {sex.as_written!r}" if sex else "")) if gender else
                                    "no majority sex: a person chooses the individual's sex" if sex_decision
                                    else "the study's sex is not stated"))
        # the study's share of women for its population runs (VPC, virtual BE), counted from its demographics table, or
        # all of one sex where the files say so ("healthy male volunteers"); never derived from the individual's sex
        # (owner decision (ii), 2026-12-09; UNVERIFIED)
        one_sex = sex_of(sex.as_written) if sex and not (males or females) else None
        if males or females:
            inputs_rows.append(InputRow(block="individual", owner=sid, name="ProportionOfFemales",
                                        label="Share of females (%)", value=round(100.0 * females / (males + females), 1),
                                        unit="%", status="calculated", note=_counted(males, females)))
        elif sex is not None and one_sex in ("MALE", "FEMALE"):
            inputs_rows.append(InputRow(block="individual", owner=sid, name="ProportionOfFemales",
                                        label="Share of females (%)", value=100.0 if one_sex == "FEMALE" else 0.0, unit="%",
                                        status=sex.status, sources=sex.sources, note=f"the files say {sex.as_written!r}"))
        else:
            # T84: no file counts the study's men and women, nor says all are of one sex: the share is not stated, said
            # (the population runs keep their default and the MAP lists it), never a share made from no count
            inputs_rows.append(InputRow(
                block="individual", owner=sid, name="ProportionOfFemales", label="Share of females (%)", unit="%",
                status="missing", sources=sex.sources if sex else (),
                note=(f"not stated: the files say {sex.as_written!r} but no file counts the study's men and women"
                      if sex else "not stated: no file counts the study's men and women")))
        fed = next((v for v in view.facts if v.key.startswith("study.fed")), None)
        fasting = next((v for v in view.facts if v.key.startswith("study.fasting")), None)
        food = "fed" if fed else ("fasted" if fasting else None)
        # each arm's own words first ("tablet, fed"; "after a high-fat breakfast"): a food-effect study's fasted arms
        # showed "fed" from the study's one statement (a new delivery, 2026-11-24). An arm that says neither takes the
        # study's statement: one arm "after a high-fat breakfast" beside an arm that says nothing, in a study "after an
        # overnight fast", is a fed arm and a fasted one (both were sent fasted before)
        arm_food = {a.treatment: f for a in view.arms if (f := food_of(a.meaning))}
        food_of_arm = {a.treatment: arm_food.get(a.treatment) or food for a in view.arms}
        if len(set(food_of_arm.values())) > 1:
            for a in view.arms:
                own = arm_food.get(a.treatment)
                inputs_rows.append(InputRow(block="protocol", owner=f"{sid} · {a.treatment}", name="Food state",
                                            label="Fed or fasted", value=own or food,
                                            status=("sponsor" if own else (fed or fasting).status  # type: ignore[union-attr]
                                                    if food else "missing"),
                                            sources=((a.source,) if a.source else ()) if own else
                                            (fed or fasting).sources if food else (),  # type: ignore[union-attr]
                                            note="" if own else "the study's own statement: the arm does not say" if food
                                            else "the arm does not say fed or fasted"))
        elif arm_food and len(arm_food) == len(view.arms):
            # every arm says the same: the arms' own words (they name the condition each was dosed in)
            said = next(a for a in view.arms if a.treatment in arm_food)
            inputs_rows.append(InputRow(block="protocol", owner=sid, name="Food state", label="Fed or fasted",
                                        value=arm_food[said.treatment], status="sponsor",
                                        sources=tuple(a.source for a in view.arms if a.source), note="as each arm says"))
        elif food is None and (asked := next((d for d in decisions if d.id == f"food:{sid}"), None)) is not None:
            # no file says it: the person's choice (entered, with the decision's reason), or the proposal until then
            inputs_rows.append(InputRow(block="protocol", owner=sid, name="Food state", label="Fed or fasted",
                                        value=_pick(asked), status="entered" if asked.chosen else "missing",
                                        decision=asked.id, sources=asked.evidence,
                                        note=(f"chosen by {asked.by}: no file says it" if asked.chosen
                                              else f"proposed {asked.suggested}: waiting for your choice")))
        else:
            inputs_rows.append(InputRow(block="protocol", owner=sid, name="Food state", label="Fed or fasted", value=food,
                                        status=(fed or fasting).status if food else "missing",  # type: ignore[union-attr]
                                        sources=(fed or fasting).sources if food else (),  # type: ignore[union-attr]
                                        note="" if food else "the study does not say fed or fasted"))
        dose_v = next((v for v in view.facts if v.key.startswith("study.dose")), None)
        # T84: the study dose's unit as stated (its unit, else its own words: "0.1 g"), never "mg" by default, and its
        # amount in mg when it is a mass (not per kg): what an arm's own dose and the dose card's are compared with
        dose_u = dose_unit(dose_v.unit, dose_v.as_written) if dose_v else ""
        dose_mass = dose_in_mg(dose_v.value, dose_u) if dose_v and isinstance(dose_v.value, float) else None
        dose_v_mg = dose_mass[0] if dose_mass and not dose_mass[1] else None
        water = next((v for v in view.facts if v.key.startswith("study.water")), None)
        # the mean weight the water is divided by: the demographics table's, else the one the files state
        weight: tuple[float, str] | None = None
        if "weight_mean" in dem and isinstance(dem["weight_mean"].value, float):
            weight = (dem["weight_mean"].value, "the mean weight")
        elif "weight_mean" in stated:
            weight = (stated["weight_mean"], "the stated mean weight")
        # a multiple-dose study's occasions are its days, not arms
        occasion = "day" if any(x.code == "MULTIPLE_DOSE" for x in view.problems) else "arm"
        # in a food-effect question the fed arms are what the model predicts: never fitted (MS-01 §3.3 rule 5)
        food_effect = any(a.id == "food_effect" for a in checklist.chosen_applications(applications))
        route_fact = next((v for v in view.facts if v.key.startswith("study.route")), None)
        for arm in view.arms or tuple(Arm(treatment=t) for t in sorted({n.treatment for n in view.nca})):
            owner = f"{sid} · {arm.treatment}"
            # each arm's route as its own words give it (an IV and an oral arm in one crossover), else the study's
            adm = arm_administration(arm, facts=view.facts, products=products, analyte=view.analyte)
            own_words = bool(adm.words) and (route_fact is None or adm.words != route_fact.as_written)
            form = f" ({FORM_LABEL[adm.form]})" if adm.route == "oral" and adm.form in FORM_LABEL else ""
            route_at = len(inputs_rows)
            inputs_rows.append(InputRow(
                block="protocol", owner=owner, name="ApplicationType", label="Route",
                value=(ROUTE_LABEL[adm.route] + form) if adm.route else ("Oral" if adm.why == NO_ROUTE else None),
                status="sponsor" if adm.words else "missing",
                sources=((arm.source,) if arm.source else ()) if own_words else (route_fact.sources if route_fact else ()),
                note=adm.why if adm.why else (f"as written: {adm.words}" if adm.words else "")))
            if adm.route in ("iv", "iv_infusion", "iv_bolus"):
                key = infusion_key(sid, arm.treatment)
                given = entered.get(key)
                if adm.route == "iv_infusion":
                    inputs_rows.append(InputRow(block="protocol", owner=owner, name=key, label=INFUSION_LABEL,
                                                value=adm.infusion_min, unit="min", status="sponsor",
                                                note=f"as written: {adm.words}"))
                elif adm.route == "iv_bolus":
                    inputs_rows.append(InputRow(block="protocol", owner=owner, name=key, label=INFUSION_LABEL, value="bolus",
                                                status="sponsor", note=f"a bolus, as written: {adm.words}"))
                elif given is not None:
                    inputs_rows.append(InputRow(block="protocol", owner=owner, name=key, label=INFUSION_LABEL,
                                                value=given.value, unit="min" if not isinstance(given.value, str) else "",
                                                status="entered", note=given.note))
                elif (ex := infusions.get(sid, {}).get(arm.treatment)) is not None:
                    # no word states it, the dosing data's start and end times do (SDTM EXSTDTC, EXENDTC)
                    inputs_rows.append(InputRow(block="protocol", owner=owner, name=key, label=INFUSION_LABEL, value=ex[0],
                                                unit="min", status="calculated", sources=(ex[2],) if ex[2] else (),
                                                note=ex[1]))
                else:
                    inputs_rows.append(InputRow(block="protocol", owner=owner, name=key, label=INFUSION_LABEL, unit="min",
                                                status="missing", note=adm.why))
                    request("D", f"{owner}: the infusion time", (
                        f"an IV dose ({adm.words}) whose duration no file states: PK-Sim needs the infusion's minutes, or "
                        "that it was a bolus. Enter it (minutes, or \"bolus\") with its source, or ask the client"),
                        input=key)
                if adm.route == "iv" and inputs_rows[-1].status != "missing":
                    # its duration found or entered: the route row says what the arm is sent as
                    bolus = isinstance(inputs_rows[-1].value, str) and inputs_rows[-1].value.strip().lower() == "bolus"
                    inputs_rows[route_at] = inputs_rows[route_at].model_copy(update={
                        "value": ROUTE_LABEL["iv_bolus" if bolus else "iv_infusion"], "note": ""})
            with_drug, unclear = comedication(arm, facts=view.facts, analyte=view.analyte, arms=view.arms)
            if with_drug or unclear:
                inputs_rows.append(InputRow(block="protocol", owner=owner, name="Co-medication", label="Given with",
                                            value=with_drug or None, status="sponsor" if with_drug else "missing",
                                            note=("a DDI arm: never fitted (MS-01), its own place in the plan"
                                                  if with_drug else unclear)))
            own_dose = arm_dose(" ; ".join(t for t in (arm.treatment, arm.meaning) if t),
                                [view.analyte] if view.analyte else [])
            own_mass = dose_in_mg(own_dose[0], own_dose[1]) if own_dose is not None else None
            if own_dose is not None and not (dose_mass and own_mass and dose_mass[1] == own_mass[1]
                                             and abs(dose_mass[0] - own_mass[0]) < 1e-9):
                # the arm states its own dose, unlike the study's one (1 mg IV against 3 mg oral in one crossover)
                value, unit, written = own_dose
                if dose_info and salt_ratio and unit == "mg":
                    inputs_rows.append(InputRow(block="protocol", owner=owner, name="InputDose", label="Dose",
                                                value=round(value * salt_ratio, 6), unit="mg", status="calculated",
                                                sources=((arm.source,) if arm.source else ()) + dose_info.sources,
                                                note=f"the arm's {written} as the salt, given as the free base ({dose_info.rule})"))
                elif dose_held or (salt_ratio and unit != "mg"):
                    inputs_rows.append(InputRow(block="protocol", owner=owner, name="InputDose", label="Dose", unit=unit,
                                                status="missing", sources=(arm.source,) if arm.source else (),
                                                note=f"the arm's {written}: " + (dose_held or (
                                                    f"a salt's dose in {unit}, not converted to the free base (only mg "
                                                    "is); not sent as written"))))
                else:
                    inputs_rows.append(InputRow(block="protocol", owner=owner, name="InputDose", label="Dose", value=value,
                                                unit=unit, status="sponsor", sources=(arm.source,) if arm.source else (),
                                                note=f"as the arm states it: {written}"))
            elif dose_v and dose_v.value is not None and not dose_u:
                # T84: a dose no word gives a unit for is never sent as mg; the send waits for its unit
                inputs_rows.append(InputRow(
                    block="protocol", owner=owner, name="InputDose", label="Dose", status="missing", sources=dose_v.sources,
                    note=f"the dose {dose_v.as_written or dose_v.value} states no one unit: {DOSE_UNIT_NOT_STATED}"))
            elif (dose_v and dose_info and dose_info.basis == "salt" and dose_info.dose_as_base_mg is not None
                    and dose_v_mg is not None and abs(dose_v_mg - (dose_info.dose_as_salt_mg or 0)) < 1e-9):
                # the study's dose is the salt's: PK-Sim is given the free base's (R14), both bases on the card
                inputs_rows.append(InputRow(block="protocol", owner=owner, name="InputDose", label="Dose",
                                            value=dose_info.dose_as_base_mg, unit="mg", status="calculated",
                                            sources=dose_v.sources + dose_info.sources, note=dose_info.rule))
            elif dose_v and dose_v.value is not None and dose_info and (dose_held or salt_ratio):
                # (T69) another amount of a salt (a study's own dose beside the card's), or one no free-base amount can
                # be worked out for: converted by the card's ratio when it is one mass (in mg), else never sent as written
                written = f"{dose_v.value} {dose_u}"
                if salt_ratio and dose_v_mg is not None and dose_v.status != "conflict":
                    inputs_rows.append(InputRow(
                        block="protocol", owner=owner, name="InputDose", label="Dose", value=round(dose_v_mg * salt_ratio, 6),
                        unit="mg", status="calculated", sources=dose_v.sources + dose_info.sources,
                        note=f"{written} as the salt, given as the free base ({dose_info.rule})"))
                else:
                    inputs_rows.append(InputRow(
                        block="protocol", owner=owner, name="InputDose", label="Dose", unit=dose_u,
                        status="missing", sources=dose_v.sources, note=dose_held or (
                            f"the files disagree on the salt's dose ({written} among them): settle it; not sent"
                            if dose_v.status == "conflict" else
                            f"a salt's dose of {written}, not converted to the free base (only one mass is); not "
                            "sent as written")))
            else:
                # no dose read: the row asks for one, in mg (the unit PK-Sim's dose is entered in; there is no value)
                inputs_rows.append(InputRow(block="protocol", owner=owner, name="InputDose", label="Dose",
                                            value=dose_v.value if dose_v else None,
                                            unit=dose_u if dose_v else "mg",
                                            status=dose_v.status if dose_v else "missing",
                                            sources=dose_v.sources if dose_v else ()))
            if adm.route in ("iv", "iv_infusion", "iv_bolus"):
                pass                        # an IV dose drinks no water: no row to fill
            elif water and isinstance(water.value, float) and weight:
                inputs_rows.append(InputRow(block="protocol", owner=owner, name="Volume of water/body weight",
                                            label="Water with the dose", value=round(water.value / weight[0], 3), unit="ml/kg",
                                            status="calculated", sources=water.sources,
                                            note=f"{water.as_written} ÷ {weight[1]} {weight[0]:g} kg"))
            else:
                # never a silent default: the record says the water is not given, and why (the MAP can show it)
                inputs_rows.append(InputRow(
                    block="protocol", owner=owner, name="Volume of water/body weight", label="Water with the dose",
                    unit="ml/kg", status="missing", sources=water.sources if water else (),
                    note=(f"{water.as_written} stated, but no mean weight to divide it by" if water and
                          isinstance(water.value, float) else f"{water.as_written!r} is not one volume" if water else
                          "the water drunk with the dose is not stated") + f": {WATER_DEFAULT}"))
            profile = next((p for p in view.profiles if p.treatment == arm.treatment and p.analysis_set == set_name), None)
            n = profile.n_subjects if profile else 0
            # each observed profile says its statistic exactly (plan 2026-11-24 §8 feature 5): ours, and the client's
            # as its own table states it
            inputs_rows.append(InputRow(block="observed", owner=owner, name="ObservedData",
                                        label=f"Mean profile, {sets[set_name].label if set_name in sets else set_name}",
                                        value=f"arithmetic mean ± SD (below the LLOQ as 0) and geometric mean (quantifiable "
                                              f"values only), N = {n}",
                                        unit=view.concentration_unit, status="calculated", decision=f"analysis-set:{sid}"))
            for m in view.client_means:
                if (m.group and _code_key(m.group) == _code_key(arm.treatment)) or (not m.group and len(view.arms) <= 1):
                    inputs_rows.append(_client_mean_row(m, owner, view.concentration_unit))
            role = arm.role or ""
            arm_fed = food_of_arm.get(arm.treatment)
            if food_effect and arm_fed == "fed":
                planned, why = "verification", ("a food-effect question: the fed arm is predicted by the model built on "
                                                "the fasted data and checks it, never fitted (MS-01 §3.3 rule 5)")
            elif role == "reference":
                planned, why = "calibration", "the reference product's observed profile sets the model"
            else:
                planned, why = "verification", "the test product's profile checks the model built on the reference"
            plan.append(PlanRow(formulation=arm.product or arm.meaning or arm.treatment,
                                condition=f"{sid}, {arm_fed or 'food not stated'}" + (f", {dose_v.as_written}" if dose_v else ""),
                                observed=f"{sid} {occasion} {arm.treatment} (N = {n})", role=planned,  # type: ignore[arg-type]
                                why=f"{PLAN_PROPOSED}: {why}"))
        codes = {_code_key(a.treatment) for a in view.arms}
        for m in view.client_means:
            # a client's mean profile no arm of the study names: shown on the study, with its statistic
            if not ((m.group and _code_key(m.group) in codes) or (not m.group and len(view.arms) <= 1)):
                inputs_rows.append(_client_mean_row(m, f"{sid} · {m.group}" if m.group else sid, view.concentration_unit))
        meal = chosen.get(f"meal:{sid}")
        times = next((v for v in view.facts if v.key.startswith("study.meal_times")), None)
        if meal:
            # the meal times, and the fed condition's meal where the fed statement times it ("a high-fat breakfast 30
            # minutes before dosing"): the sign of each time is what places it (before the dose: the fed arms only)
            timed = [v for v in (times, fed) if v is not None and meal_times(v.as_written)]
            parsed = sorted({t for v in timed for t in meal_times(v.as_written) or ()}) or None
            inputs_rows.append(InputRow(
                block="event", owner=sid, name=MEAL_HIGH_FAT if meal == "high_fat" else MEAL_STANDARD, label="Meal",
                value="; ".join(f"{t:g}" for t in parsed) if parsed else None, unit="h after the dose (negative: before)",
                status=timed[0].status if parsed else "missing",  # type: ignore[arg-type]
                sources=tuple(c for v in timed for c in v.sources) if parsed else times.sources if times else (),
                decision=f"meal:{sid}",
                note=("as written: " + "; ".join(v.as_written for v in timed)) if parsed else
                (f"no time with its unit in {times.as_written!r}" if times else "no meal time found")))
            # a meal no rule places: proposed, then confirmed (the owner's rule 1); the send waits for the choice
            # an arm's food as the files say it, else as the study's fed-or-fasted decision has it (step 3), so the two
            # proposals never contradict each other
            food_ask = next((d for d in decisions if d.id == f"food:{sid}"), None)
            fed_arms = [a.treatment for a in view.arms
                        if (food_of_arm.get(a.treatment) or (_pick(food_ask) if food_ask else None)) == "fed"]
            how = None
            if parsed and fed_arms and all(t > 0 for t in parsed):
                ask = _decision(inputs.decisions, _fed_meal_decision(sid, fed_arms, parsed))
                at = float(_pick(ask))
                value, how = "; ".join(f"{t:g}" for t in sorted({*parsed, at})), f"the fed meal at {at:g} h"
            elif parsed and view.arms and not fed_arms and any(t <= 0 for t in parsed):
                ask = _decision(inputs.decisions, _fed_arm_decision(sid, view.arms, parsed))
                pick = _pick(ask)
                if pick == "none":
                    value, how = "; ".join(f"{t:g}" for t in parsed if t > 0), "the meal at dosing left out"
                else:
                    value, how = inputs_rows[-1].value, f"treatment {pick} fed"
                    inputs_rows.insert(len(inputs_rows) - 1, InputRow(
                        block="protocol", owner=f"{sid} · {pick}", name="Food state", label="Fed or fasted", value="fed",
                        status="entered" if ask.chosen else "missing", decision=ask.id,
                        note=f"chosen by {ask.by}" if ask.chosen else "proposed, waiting for your choice"))
            if how:
                decisions.append(ask)
                row = inputs_rows[-1]
                inputs_rows[-1] = row.model_copy(update={"value": value, "decision": ask.id, "note": (
                    f"{row.note}; {how}: " + (f"chosen by {ask.by}" if ask.chosen else "proposed, waiting for your choice"))})
        for e in view.exposures:
            if e.statistic != "median":
                inputs_rows.append(InputRow(block="target", owner=f"{sid} · {e.treatment}", name=e.metric,
                                            label=f"{e.metric} ({e.statistic.replace('_', ' ')}, {e.analysis_set} set, N = {e.n})",
                                            value=e.value, unit=e.unit, status="verified" if e.difference_percent is not None
                                            and abs(e.difference_percent) <= rules.nca.tolerance_percent else "calculated",
                                            note="" if e.client is None else f"the client's {e.client}"))
    for product in sorted({d.product or d.batch for d in diss}):
        if not any(r.formulation == product for r in plan):
            plan.append(PlanRow(formulation=product, condition="no clinical study", observed="dissolution only",
                                role="prediction", why=f"{PLAN_PROPOSED}: no clinical data: the model predicts its exposure"))

    # --- sections --------------------------------------------------------------------------------------------------------
    written = inputs.writing.get("findings", {})
    basis = inputs.writing.get("basis", {})

    def section(sid: str, title: str, finding: str, ok: bool, empty: bool) -> Section:
        # the writer's line only while code still finds what it found when the line was written: a line written before
        # the room changed said "No dissolution profiles" beside three profiles (a new delivery, 2026-11-24)
        line = written.get(sid) if basis.get(sid) == finding else None
        return Section(id=sid, title=title, finding=line or finding, computed=finding,
                       status="empty" if empty else ("ok" if ok else "attention"))

    n_ocr = sum(len(f.ocr_pages) for f in inputs.files)
    open_requests = [r for r in requests if r.status == "open"]
    # the exposure numbers recomputed beside the client's: how many agree within the NCA tolerance
    compared = [e.difference_percent for s in studies for e in s.exposures
                if e.difference_percent is not None and e.metric != "tmax"]
    agree = sum(1 for d in compared if abs(d) <= rules.nca.tolerance_percent)
    # the arms of each study in its chosen analysis set (a profile is kept per set and arm)
    arms = sum(1 for s in studies for p in s.profiles if p.analysis_set == chosen.get(f"analysis-set:{s.study_id}", "modeling"))
    observed_finding = (f"{arms} mean profiles; {agree} of {len(compared)} of the client's exposure numbers reproduced within "
                        f"{rules.nca.tolerance_percent:g} %" if compared else f"{arms} mean profiles; no client exposure to compare")
    # a subject's own value off can hide in an arm's geometric mean: said beside it (a new delivery, 2026-11-24)
    differing = sum(1 for s in studies for p in s.problems if p.code == "NCA_DIFFERS")
    if differing:
        observed_finding += f"; {differing} subject {'value differs' if differing == 1 else 'values differ'} from the client's"
    sections = [
        section("files", "Files", f"{len(inputs.files)} files read" + (f", {n_ocr} scanned pages read by our OCR" if n_ocr else ""),
                all(f.state in ("read", "partly_read") for f in inputs.files), not inputs.files),
        section("requirements", "Requirements for this question", *checklist.finding(needs)),
        section("substance", "Drug substance", f"{len(substance)} {'property' if len(substance) == 1 else 'properties'} found",
                not any(v.status == "conflict" for v in substance), not substance),
        section("adme", "ADME and disposition", f"{len(adme)} {'fact' if len(adme) == 1 else 'facts'} found", True, not adme),
        section("formulation", "Formulation", f"{len(composition)} components, {sum(1 for c in composition if c.changed)} changed"
                + (f"; {len(checks['formulation'])} functional class{'es differ' if len(checks['formulation']) > 1 else ' differs'}"
                   if checks.get("formulation") else ""), not checks.get("formulation"), not composition),
        section("solubility", "Solubility", f"{len(solubility)} media" + (
            f"; the dose number is above 1 in {limited} of them" if (limited := max(
                (sum(1 for x in a.dose_numbers if x.dose_number > 1) for a in absorption), default=0)) else ""),
                True, not solubility),
        section("dissolution", "Dissolution", f"{len(diss)} profiles; {sum(1 for d in diss if d.very_rapid)} release ≥ 85 % "
                "within 15 min", not any(d.problems for d in diss) and not checks.get("dissolution"), not diss),
        section("clinical", "Clinical studies", "; ".join(
            f"{s.study_id}: {len(next((x.subjects for x in s.sets if x.name == 'modeling'), ()))} subjects in the modeling set"
            for s in studies), not any(p.severity == "error" for s in studies for p in s.problems), not studies),
        section("observed", "Observed PK", observed_finding, all(abs(d) <= rules.nca.tolerance_percent for d in compared),
                not any(s.profiles for s in studies)),
        section("decisions", "Decisions", f"{sum(1 for d in decisions if not d.chosen)} waiting", all(d.chosen for d in decisions),
                not decisions),
        section("requests", "Data requests", f"{len(open_requests)} open", not open_requests, not requests),
        section("plan", "Simulation plan", f"{len(plan)} simulations: " + ", ".join(
            f"{n} {role}" for role in ("calibration", "verification", "prediction")
            if (n := sum(1 for r in plan if r.role == role))), True, not plan),
        section("inputs", "PK-Sim inputs", f"{sum(1 for r in inputs_rows if r.status != 'missing')} of {len(inputs_rows)} filled",
                not any(r.status == "missing" for r in inputs_rows), not inputs_rows),
    ]
    view = DataRoomView(rules=rules.label(), files=tuple(inputs.files), question=question,
                        question_confirmed=inputs.question_confirmed, sections=tuple(sections), substance=tuple(substance),
                        adme=tuple(adme), products=tuple(products), composition=tuple(composition), solubility=tuple(solubility),
                        absorption=tuple(absorption), dissolution=tuple(diss), f2=tuple(f2s), studies=tuple(studies),
                        other_analytes=tuple(other_analytes), dose_card=dose_info, decisions=tuple(decisions),
                        requests=tuple(requests), plan=tuple(plan), inputs=tuple(inputs_rows),
                        problems=tuple(problems), checks=checks, requirements=needs)
    # the page in its groups (plan 2026-11-26 §9, slice 5a): code places every part, the page draws it
    layout = build_layout(view, required=required_from_drafts(needs.items if needs else ()))
    # what needs a person first, each opening where it is done (slice 5d)
    return view.model_copy(update={"layout": layout, "needs_you": needs_you(view, layout, inputs_of=_inputs_of(view, rules))})


# a value the files state was fitted to clinical PK, not measured
_FITTED = re.compile(r"(?i)\bfitted\b|\bfit\s+(?:to|against|on)\b|\boptimi[sz]ed\b|parameter\s+identification|"
                     r"\bestimated\s+from\s+(?:the\s+)?(?:clinical|in\s+vivo|plasma|pk)\b|back[-\s]?calculated")


def _permeability(substance: Sequence[Value], rules: Rules, products: Sequence[str]
                  ) -> tuple[list[Value], list[Value], list[Value]]:
    """The substance values with each permeability sorted (plan 2026-11-24 §8 feature 6): a value the files give for one
    of the lab's reference compounds (`permeability.reference_compounds`: its fact's subject names it, or, with no
    subject, its quote) is that calibration set's evidence, never the drug's permeability; a value the files state was
    fitted to clinical PK says so. A reference compound that is the drug itself (named in a product) is the drug's.
    Returns the substance values, the drug's own permeabilities and the reference compounds'."""
    from modeler_project.dataroom.rules import first_named

    out: list[Value] = []
    own: list[Value] = []
    refs: list[Value] = []
    for v in substance:
        if not v.key.startswith("substance.permeability"):
            out.append(v)
            continue
        subject = v.key.split("[", 1)[1].rstrip("]") if "[" in v.key else ""
        quote = " ".join([v.as_written] + [c.text for c in v.sources])
        ref = rules.reference_compound(subject) if subject else rules.reference_compound(quote)
        if ref and not first_named(" ".join(products), [(ref, True)]):
            v = v.model_copy(update={
                "key": f"substance.permeability.reference[{ref}]",
                "label": f"Permeability of {ref}, a reference compound of the lab's assay",
                "note": "the lab's calibration set: evidence for calibrating the assay, not the drug's permeability"})
            refs.append(v)
        else:
            if _FITTED.search(quote):
                fitted = "the files state it was fitted to clinical PK: a fitted value, not a measurement"
                v = v.model_copy(update={"note": "; ".join(x for x in (v.note, fitted) if x)})
            own.append(v)
        out.append(v)
    return out, own, refs


def _doses(facts: Sequence[CheckedFact], question: QuestionCard | None, fallback: CheckedFact | None, *,
           ratio: float | None = None) -> list[tuple[str, float, str, tuple[Chip, ...]]]:
    """Each card product's dose for the absorption checks: its own strength fact, else the room's one dose (the first
    strength or the study's dose); (product, mg, as written, sources). With no card: the room's dose for the drug.

    T84: in mg of the free base, as PK-Sim is given it: a mass in its stated unit (its unit, else its own words), times
    the dose card's salt ratio (`ratio`, MW base / MW salt) when the dose is the salt's; a strength that states no mass
    is left out, never taken as mg."""
    names = [p.name for p in (question.products if question else ())]
    strengths = [f for f in facts if f.ok and f.fact.field == "product.strength" and f.number]

    def base_mg(f: CheckedFact) -> float | None:
        got = dose_in_mg(f.number, dose_unit(f.fact.unit, f.fact.value)) if f.number else None
        if got is None or got[1]:
            return None
        return round(got[0] * ratio, 6) if ratio else got[0]

    out = []
    for name in names:
        f = next((f for f in strengths if named_in(f.fact.product or f.fact.subject, [name]) == name), None) or fallback
        if f is not None and (mg := base_mg(f)):
            out.append((name, mg, f"{f.fact.value} {f.fact.unit}".strip(), (f.chip,) if f.chip else ()))
    if not names and fallback is not None and (mg := base_mg(fallback)):
        out.append(("", mg, f"{fallback.fact.value} {fallback.fact.unit}".strip(), (fallback.chip,) if fallback.chip else ()))
    return out


def _by_dose(doses: Sequence[tuple[str, float, str, tuple[Chip, ...]]]
             ) -> dict[tuple[float, str, tuple[Chip, ...]], list[str]]:
    """The products of each dose, so one statement names every product that dose stands for."""
    out: dict[tuple[float, str, tuple[Chip, ...]], list[str]] = {}
    for product, mg, written, chips in doses:
        key = next((k for k in out if k[0] == mg), (mg, written, chips))
        out.setdefault(key, []).append(product)
    return {k: [p for p in v if p] for k, v in out.items()}


def _client_mean_row(m: ClientMean, owner: str, unit: str) -> InputRow:
    """The client's own mean profile as an observed-data row: its statistic and spread exactly as its table states them;
    Missing while the table does not say which statistic it is."""
    return InputRow(block="observed", owner=owner, name="ObservedData",
                    label="The client's mean profile" + (f" ({m.group})" if m.group else ""), value=statistic_words(m),
                    unit=m.unit or unit, status="sponsor" if m.statistic else "missing", sources=m.sources,
                    note=m.note if m.statistic else "the table does not state its statistic: ask before comparing it")


def _field_label(field: str) -> str:
    """A fact's field as a person reads it: the vocabulary's words ("molecular weight"), else its last name part."""
    from modeler_intake.room_specs import FIELDS

    return FIELDS.get(field) or field.rsplit(".", 1)[-1].replace("_", " ")


def _sides(facts: Iterable[CheckedFact], tolerance: float) -> list[list[CheckedFact]]:
    """The sides of a conflict: the facts grouped by the value they state (within the tolerance), in their order."""
    out: list[list[CheckedFact]] = []
    for f in facts:
        side = next((g for g in out if _agree([g[0], f], tolerance)), None)
        side.append(f) if side is not None else out.append([f])
    return out


def _choice(side: Sequence[CheckedFact]) -> InputChoice:
    first = side[0]
    return InputChoice(value=first.number if first.number is not None else first.fact.value, unit=first.fact.unit,
                       sources=tuple(dict.fromkeys(f.chip for f in side if f.chip)))


def _inputs_of(view: DataRoomView, rules: Rules) -> dict[str, str]:
    """The drug's compound Values (not a metabolite's, a labelled form's or a lab reference compound's) by their key, each
    with the PK-Sim input row it feeds: a name, or the family of the pKa rows ("phys.pka."). The reference solubility is
    chosen in its own decision, so its Values are not mapped (T27: a conflict is settled on its input row)."""
    out: dict[str, str] = {}
    for v in (*view.substance, *view.adme):
        field, _, subject = v.key.partition("[")
        subject = subject.rstrip("]")
        if _NOT_THE_DRUG.search(subject) or (subject and rules.reference_compound(subject)):
            continue
        for key, _n, of, _u in COMPOUND:
            if of == field and key != "phys.solubility.ref":
                out[v.key] = "phys.pka." if key.startswith("phys.pka.") else key
    return out


def _value_sides(got: Value, tolerance: float) -> tuple[InputChoice, ...]:
    """A conflicting Value's sides (T27): its own value with the sources that state it (not those of its `others`), then
    each other value, the values that agree within the tolerance as one side with all their sources."""
    others = {c for o in got.others for c in o.sources}
    out: list[InputChoice] = []
    for v, chips in ((got, tuple(c for c in got.sources if c not in others)), *((o, o.sources) for o in got.others)):
        if not isinstance(v.value, float):
            continue
        same = next((n for n, c in enumerate(out) if isinstance(c.value, float)
                     and abs(c.value - v.value) <= tolerance / 100 * max(abs(c.value), abs(v.value))), None)
        if same is None:
            out.append(InputChoice(value=v.value, unit=v.unit, sources=chips))
        else:
            out[same] = out[same].model_copy(update={"sources": tuple(dict.fromkeys(out[same].sources + chips))})
    # a side read with no unit from the line that states another side's unit keeps that unit ("165.6 g/mol (salt); 129.16
    # (base)": the base was picked and sent with no unit, and the model could not be built, T19-M2); a side with no unit
    # and no such line stays without one, and the send blocks until a person enters it with its unit (T54). Only a line
    # (and cell) that states one unit lends it: two units on it leave the side without one, never a guess between them
    lines: dict[tuple[str, str, int, int | None], set[str]] = defaultdict(set)
    for side in out:
        for c in side.sources if side.unit else ():
            lines[(c.file, c.part, c.line, c.cell)].add(side.unit)

    def lent(side: InputChoice) -> str:
        units = {u for c in side.sources for u in lines.get((c.file, c.part, c.line, c.cell), ())}
        return units.pop() if len(units) == 1 else ""

    out = [side if side.unit else side.model_copy(update={"unit": lent(side)}) for side in out]
    return tuple(out) if len(out) > 1 else ()


def _pka_rows(facts: Sequence[CheckedFact], paper_files: set[str], tolerance: float,
              entered: Mapping[str, Value] | None = None) -> list[InputRow]:
    """One row per stated pKa: acid or base by the words beside it (phys.pka.acid.N / phys.pka.base.N, as plan §7.1);
    a pKa whose type is not stated, or that is not one number, is Missing with the reason, never guessed. Where the client
    states a pKa of a type, a paper's pKa of that type never makes a row: if it disagrees it is a note on the client's row
    (the owner, 2026-12-04), and where the client's is not one number, every paper of its type is on its Missing row.

    The pKa are the facts' `_pka_clusters` per type and class (the drug's, or a metabolite's or labelled form's,
    `_NOT_THE_DRUG`): the pKa one file states are each a value, and files that agree on one make one row with all their
    sources (T27). A pKa is a conflict when its facts disagree (the client's where there are any, else the papers'): one
    row per value stated, side by side, each with the sides to pick from (`choices`), which blocks sending. A pKa whose
    own words state no type takes the type its file's sentence states, and its row says so ("pKa 12.4 (strongly basic
    biguanide); a second pKa of 2.8": both basic).

    A value a person entered (`phys.pka.<type>.<n>`) is matched by its value, never by its position: it settles the
    conflict of its type that has it as a side (the page's pick), else it replaces the row of its type nearest to it (and
    a Missing row that states it), else it is a row of its own. Its row carries the entered key as its name."""
    entered = entered or {}
    by_name = {k: v for k, v in entered.items() if re.fullmatch(r"phys\.pka\.(acid|base)\.\d+", k)}

    def type_of(f: CheckedFact) -> str | None:
        return pka_type(f"{f.fact.value} {f.fact.quote}")      # the file's words, never the agent's note

    def paper(f: CheckedFact) -> bool:
        return bool(f.chip and f.chip.file in paper_files)

    def not_the_drug(f: CheckedFact) -> bool:
        return bool(_NOT_THE_DRUG.search(f.fact.subject or f.fact.product))

    def beside(f: CheckedFact) -> str | None:
        """The type the words beside its number state, where its quote has several pieces; else its type."""
        number = re.escape(f.fact.value.strip())
        pieces = [p for p in re.split(r";|\n", f.fact.quote) if re.search(rf"(?<![\d.]){number}(?![\d])", p)]
        return pka_type(f"{f.fact.value} {pieces[0]}") if len(pieces) == 1 and pieces[0] != f.fact.quote else type_of(f)

    def agrees(a: object, b: object) -> bool:
        return isinstance(a, float) and isinstance(b, float) and abs(a - b) <= tolerance / 100 * max(abs(a), abs(b))

    groups: dict[object, list[CheckedFact]] = defaultdict(list)
    for f in facts:
        groups[type_of(f) or f.number].append(f)
    client_states = {key for key, got in groups.items() if any(not paper(f) for f in got)}

    # each pKa: its type, its client facts (else papers), the papers noted on it, whether it is a conflict
    usable = [f for f in facts if type_of(f) is not None and number_of(f.fact.value, f.fact.unit) is not None]
    pka_of: dict[int, int] = {}
    pkas: list[dict[str, Any]] = []
    for kind in ("base", "acid"):
        of_kind = [f for f in usable if type_of(f) == kind]
        for cls in dict.fromkeys(not_the_drug(f) for f in of_kind):
            for cluster in _pka_clusters([f for f in of_kind if not_the_drug(f) == cls], tolerance):
                client = [f for f in cluster if not paper(f)]
                if kind in client_states and not client:
                    # a paper's pKa the client does not state, in a type it does: a note on the client's first pKa
                    first = next((p for p in pkas if p["kind"] == kind and p["cls"] == cls and p["client"]), None)
                    if first is not None:
                        first["noted"] += cluster
                    continue
                kept, noted = _split_papers(cluster, paper_files, tolerance) if client else (cluster, [])
                judged = client or kept
                pkas.append({"kind": kind, "cls": cls, "client": bool(client), "facts": judged, "noted": list(noted),
                             "conflict": not _agree(judged, tolerance), "at": min(facts.index(f) for f in cluster)})
                pka_of.update({id(f): len(pkas) - 1 for f in cluster})
    pkas.sort(key=lambda p: p["at"])

    # the rows, in the order of their first fact; each draft carries the name it must have (an entered key) or none
    drafts: list[tuple[str, InputRow, int | None]] = []     # (kind, row, its pKa's index or None for a Missing row)
    missing_numbers: dict[int, float | None] = {}
    done: set[int] = set()
    for f in facts:
        kind = type_of(f)
        value = number_of(f.fact.value, f.fact.unit)
        if value is None or kind is None:
            if paper(f) and kind in client_states:
                continue
            why = ("not one number as written" if value is None else "its type (acid or base) is not stated") + \
                f": {f.fact.value!r}"
            # the client's pKa of a type is not one number: the papers of that type stay visible (they made no row)
            papers = _paper_notes(g for g in groups[kind] if paper(g)) if kind is not None and not paper(f) else []
            row = InputRow(block="compound", name="phys.pka", label="pKa", status="missing",
                           sources=(f.chip,) if f.chip else (), note="; ".join([why, *papers]))
            missing_numbers[id(row)] = f.number
            drafts.append(("", row, None))
            continue
        i = pka_of.get(id(f))
        if i is None or i in done:
            continue
        done.add(i)
        p = pkas[i]
        words = "acidic" if kind == "acid" else "basic"
        sides = _sides(p["facts"], tolerance)
        choices = tuple(_choice(side) for side in sides) if p["conflict"] else ()
        notes = _paper_notes(p["noted"])
        for side in (sides if p["conflict"] else [p["facts"]]):
            taken = [] if any(beside(g) == kind for g in side) else [(
                f"its type is not stated beside it: taken as {words} from the file's words "
                f"({side[0].fact.quote.strip()!r}); check it")]
            chips = tuple(dict.fromkeys(g.chip for g in side if g.chip))
            files = {c.file for c in chips}
            status = "conflict" if p["conflict"] else ("verified" if len(files) > 1 else "sponsor")
            drafts.append((kind, InputRow(block="compound", name="", label=f"pKa ({words})",
                                          value=number_of(side[0].fact.value, side[0].fact.unit), status=status,
                                          sources=chips, note="; ".join([*taken, *notes]), choices=choices), i))

    # a person's values, matched by value: a conflict's pick, else the nearest row of its type, else a row of its own
    fixed: dict[int, Value] = {}                        # draft index -> the entered value that replaces it
    dropped: set[int] = set()
    extra: list[tuple[str, Value]] = []
    for key, v in by_name.items():
        kind = key.split(".")[2]
        rows_of_kind = [(n, row, i) for n, (k, row, i) in enumerate(drafts) if k == kind and n not in fixed and n not in dropped]
        conflict = next((i for _n, row, i in rows_of_kind if row.status == "conflict"
                         and any(agrees(c.value, v.value) for c in row.choices)), None)
        if conflict is not None:
            at = [n for n, _row, i in rows_of_kind if i == conflict]
            fixed[at[0]] = v
            dropped.update(at[1:])
            continue
        drug = [(n, row) for n, row, i in rows_of_kind if row.status != "conflict" and not pkas[i]["cls"]]  # type: ignore[index]
        if drug and isinstance(v.value, float):
            n, _row = min(drug, key=lambda nr: abs(float(nr[1].value or 0.0) - float(v.value)))  # type: ignore[arg-type]
            fixed[n] = v
        else:
            extra.append((key, v))
        if isinstance(v.value, float):
            dropped.update(n for n, (k, row, _i) in enumerate(drafts)
                           if not k and isinstance(missing_numbers.get(id(row)), float) and agrees(missing_numbers[id(row)], v.value))

    taken_names = {v.key for v in fixed.values()} | {key for key, _v in extra}
    seen: dict[str, int] = defaultdict(int)
    out: list[InputRow] = []
    for n, (kind, row, _i) in enumerate(drafts):
        if n in dropped:
            continue
        if n in fixed:
            v = fixed[n]
            out.append(row.model_copy(update={"name": v.key, "value": v.value, "unit": v.unit, "status": "entered",
                                              "sources": (), "note": v.note, "choices": ()}))
            continue
        if kind:
            while f"phys.pka.{kind}.{seen[kind]}" in taken_names:
                seen[kind] += 1
            row = row.model_copy(update={"name": f"phys.pka.{kind}.{seen[kind]}"})
            seen[kind] += 1
        out.append(row)
    for key, v in extra:
        out.append(InputRow(block="compound", name=key, label=v.label or label_of(key), value=v.value, unit=v.unit,
                            status="entered", note=v.note))
    return out

def label_of(key: str) -> str:
    return next((label for k, label, _f, _u in COMPOUND if k == key), key)


def chips_of(view: DataRoomView) -> list[Chip]:
    """Every source chip the view shows (for checking that each opens its place)."""
    out: list[Chip] = []
    for v in (*view.substance, *view.adme, *view.products):
        out += v.sources
    for s in view.studies:
        for v in s.facts:
            out += v.sources
    for d in view.dissolution:
        out += d.sources
    return out
