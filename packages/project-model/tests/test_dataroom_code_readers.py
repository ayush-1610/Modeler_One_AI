"""T76: what code can read reliably is read by code, so it repeats exactly (spec 2026-12-10 §5.4 step 1). T66 missed
project 1's "PK population 22" and the salt's molecular weight; both are read here from the real files, parsed as the
room parses them."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest
from pydantic import ValidationError

from modeler_intake.room import read_file
from modeler_intake.source_model import BodyItem, Page, PageTable, SourceDocument, TableCell, Word
from modeler_project.dataroom.clinical import stated_count
from modeler_project.dataroom.code_readers import MW_LABELS, MwPair, _rows, base_salt_pairs, mw_pairs, read_by_code
from modeler_project.dataroom.doc_types import doc_types
from modeler_project.dataroom.extract import check_fact
from modeler_project.dataroom.reading_checklists import ChecklistItem, checklists

pytestmark = pytest.mark.req("T76")

PACKAGE_1 = (Path(__file__).resolve().parents[3]
             / "validation/projects/01-metformin-vbe/client-delivery/HGL-MET-101 data package")
SYNOPSIS = "Clinical/HGL-MET-101 CSR synopsis.pdf"
SUBSTANCE = "CMC/Drug substance summary metformin hydrochloride.pdf"


def _doc(path: str) -> SourceDocument:
    file = PACKAGE_1 / path
    doc = read_file(file.name, file.read_bytes()).document
    assert doc is not None
    return doc


def _items(doc: SourceDocument) -> tuple[ChecklistItem, ...]:
    return checklists().for_types(doc_types(doc, name=doc.name).types)


def _page(rows: Sequence[tuple[str, str]]) -> SourceDocument:
    """A one-page PDF as the parser gives it: each row a label at x 56 and a value at x 200, 14 points apart (a label
    "" continues the value above, as a wrapped table cell does)."""
    words: list[Word] = []
    for i, (label, value) in enumerate(rows):
        top = 100.0 + 14 * i
        for text, x in ((label, 56.0), (value, 200.0)):
            for w in text.split():
                words.append(Word(index=len(words), text=w, box=(x, top, x + 5.0 * len(w), top + 10)))
                x += 5.0 * len(w) + 3
    page = Page(number=1, width=595, height=842, n_chars=sum(len(w.text) for w in words), words=tuple(words), tables=())
    return SourceDocument(file_sha256="0" * 64, name="synthetic.pdf", size_bytes=1, format="pdf", parser="test",
                          parser_version="1", state="read", pages=(page,))


def _text(text: str) -> SourceDocument:
    doc = read_file("synthetic.txt", text.encode()).document
    assert doc is not None
    return doc


def _word_table(rows: Sequence[Sequence[str]]) -> SourceDocument:
    """A Word document whose one table has these rows of cells."""
    cells = tuple(TableCell(row=r, column=c, text=t) for r, row in enumerate(rows, start=1)
                  for c, t in enumerate(row, start=1))
    table = PageTable(index=0, box=None, n_rows=len(rows), n_cols=max(len(r) for r in rows), cells=cells,
                      engine="docx")
    return SourceDocument(file_sha256="0" * 64, name="synthetic.docx", size_bytes=1, format="docx", parser="test",
                          parser_version="1", state="read", body=(BodyItem(kind="table", table=table),))


def _item(item_id: str) -> ChecklistItem:
    return next(i for i in checklists().for_types(("csr_synopsis", "drug_substance_summary")) if i.id == item_id)


def _passes_check(doc: SourceDocument, facts) -> None:
    for f in facts:
        checked = check_fact(f.fact, doc, file=doc.name, sha256=doc.file_sha256)
        assert checked.ok, checked.problem


# --- the plan's five (T76 "Done when") -------------------------------------------------------------------------------


def test_pk_population_row():
    doc = _doc(SYNOPSIS)
    facts = [f for f in read_by_code(doc, _items(doc)) if f.item == "statistical-set"]
    assert len(facts) == 1
    f = facts[0]
    assert f.how == "code"
    assert f.fact.field == "study.statistical_set"
    assert f.fact.value == "22 subjects with evaluable profiles in both periods."
    assert f.fact.value.startswith("22")
    assert f.fact.file == "" and f.fact.unit == ""
    assert f.position.part == "p1" and f.position.line == 31
    # the label and the wrapped value ("periods." on the next line) are the quote, and the fact passes the room's checks
    # as a model's fact would; the clinical sets read its count, naming no one (T36)
    assert f.fact.quote == "PK population | 22 subjects with evaluable profiles in both periods."
    _passes_check(doc, facts)
    assert stated_count(f.fact.value, f.fact.quote) == 22


def test_mw_salt_and_base():
    doc = _doc(SUBSTANCE)
    got = mw_pairs(doc)
    assert [(m.value, m.unit, m.form, m.salt) for m in got] == [(165.62, "g/mol", "salt", "hydrochloride"),
                                                              (129.16, "g/mol", "base", "")]
    # "(free base)" wraps to line 7; each molecular weight is placed where its number stands
    assert [(m.position.part, m.position.line) for m in got] == [("p1", 6), ("p1", 6)]
    assert [m.quote for m in got] == ["165.62 g/mol (hydrochloride)", "129.16 g/mol (free base)"]
    # the slot agents' pairing (moved here from slots/compound.py) makes one pair of them for the hydrochloride
    assert base_salt_pairs(got, "hydrochloride") == ((129.16, 165.62),)
    # read_by_code answers the substance's molecular weights, each one's form in its own words (what the dose card
    # reads a form from: the value, subject and note, not the quote)
    facts = [f for f in read_by_code(doc, _items(doc)) if f.item == "substance-mw"]
    assert [(f.fact.field, f.fact.value, f.fact.unit, f.fact.note, f.how) for f in facts] == [
        ("substance.mw", "165.62", "g/mol", "hydrochloride", "code"),
        ("substance.mw", "129.16", "g/mol", "free base", "code")]
    _passes_check(doc, facts)


@pytest.mark.parametrize("doc", [
    pytest.param(_page([("Molecular weight", "165.62 g/mol (hydro-"), ("", "chloride); 129.16 g/mol (free base)")]),
                 id="pdf-row"),
    pytest.param(_text("Molecular weight: 165.62 g/mol (hydro-\nchloride); 129.16 g/mol (free base)\n"), id="text"),
])
def test_mw_form_word_wrapped(doc):
    got = mw_pairs(doc)
    assert [(m.value, m.form, m.salt) for m in got] == [(165.62, "salt", "hydrochloride"), (129.16, "base", "")]
    facts = read_by_code(doc, [_item("substance-mw")])
    assert [(f.fact.value, f.fact.note) for f in facts] == [("165.62", "hydrochloride"), ("129.16", "free base")]
    _passes_check(doc, facts)


def test_deterministic():
    for path in (SYNOPSIS, SUBSTANCE):
        first, again = _doc(path), _doc(path)          # two parses of the same bytes, as two runs make them
        items = _items(first)
        once = read_by_code(first, items)
        assert once
        assert read_by_code(first, items) == once
        assert read_by_code(again, items) == once
        assert mw_pairs(again) == mw_pairs(first)


def test_only_code_reads_items():
    doc = _doc(SYNOPSIS)
    items = _items(doc)
    read = {f.item for f in read_by_code(doc, items)}
    assert read and read <= {i.id for i in items if i.code_reads}
    # the same item with code_reads off is never answered by code: it is the reader's to ask
    off = [i.model_copy(update={"code_reads": False}) for i in items]
    assert read_by_code(doc, off) == ()
    substance = _doc(SUBSTANCE)
    assert read_by_code(substance, [i.model_copy(update={"code_reads": False}) for i in _items(substance)]) == ()


# --- what code does not read is left to the reader, whole --------------------------------------------------------------


def test_word_table_row_is_read():
    value = "22 subjects (all who completed both periods except subject 007)"
    doc = _word_table([("Study", "HGL-MET-101"), ("Pharmacokinetic population", value)])
    facts = read_by_code(doc, [_item("statistical-set")])
    assert [(f.fact.value, f.position.part, f.position.cell) for f in facts] == [(value, "body", "t0/r2/c2")]
    _passes_check(doc, facts)


def test_a_molecular_weight_with_no_form_word_leaves_the_item_to_the_reader():
    # whose molecular weight 129.16 is (the salt's or the base's) is not written: code does not read the item at all,
    # rather than answer it with the hydrochloride alone
    doc = _page([("Molecular weight", "165.62 g/mol (hydrochloride);"), ("", "129.16 g/mol")])
    assert mw_pairs(doc) == ()
    assert read_by_code(doc, [_item("substance-mw")]) == ()


def test_a_molecular_weight_elsewhere_in_the_file_leaves_the_item_to_the_reader():
    # the row is read, but the file states a molecular weight in running text too, which code does not read
    doc = _text("Molecular weight: 165.62 g/mol (hydrochloride)\n\n"
                "The free base has a molecular weight of 129.16 g/mol.\n")
    assert [r.value for r in _rows(doc, MW_LABELS)] == ["165.62 g/mol (hydrochloride)"]     # the row is read
    assert mw_pairs(doc) == ()
    assert read_by_code(doc, [_item("substance-mw")]) == ()


def test_no_unit_is_invented():
    doc = _page([("Molecular weight", "165.62 (hydrochloride); 129.16 (free base)")])
    assert mw_pairs(doc) == ()
    # a unit the label gives is the unit of its values
    labelled = _page([("Molecular weight (g/mol)", "165.62 (hydrochloride); 129.16 (free base)")])
    assert [(m.value, m.unit, m.form) for m in mw_pairs(labelled)] == [(165.62, "g/mol", "salt"), (129.16, "g/mol", "base")]


def test_a_bare_count_is_refused_as_the_models_is():
    # check_fact refuses a set that is only a count ("22 subjects"): code's fact gets no exemption, so the item is the
    # reader's to ask (T77), not answered by code
    doc = _page([("PK population", "22 subjects")])
    assert read_by_code(doc, [_item("statistical-set")]) == ()


def test_two_value_cells_are_not_read():
    # "PK population | 22 subjects (test) | 24 subjects (reference)": which cell is the set is not code's to say
    doc = _word_table([("PK population", "22 subjects (test)", "24 subjects (reference)")])
    assert read_by_code(doc, [_item("statistical-set")]) == ()


def test_mw_pairs_type():
    m = mw_pairs(_doc(SUBSTANCE))[0]
    assert isinstance(m, MwPair)
    with pytest.raises(ValidationError):
        m.value = 1.0  # type: ignore[misc]   # frozen


def test_a_set_with_no_number_is_left_to_the_reader():
    # "Not applicable", or a set defined in words: no count and no subject number for the clinical sets to read
    for value in ("Not applicable", "All subjects who completed both periods"):
        assert read_by_code(_page([("Per-protocol population", value)]), [_item("statistical-set")]) == ()


def test_number_and_unit():
    # a number_unit item code may read (none in set 0.1 but the molecular weight): one number and its unit, nothing else
    item = ChecklistItem(id="half-life", field="pk.t_half", description="the plasma half-life", required=False,
                         form="number_unit", group="pk", labels=("Plasma half-life",), code_reads=True)
    facts = read_by_code(_page([("Plasma half-life", "6.2 h")]), [item])
    assert [(f.fact.value, f.fact.unit, f.how) for f in facts] == [("6.2", "h", "code")]
    assert read_by_code(_page([("Plasma half-life", "About 6.2 h")]), [item]) == ()


def _pages(*pages: Sequence[tuple[str, str]], footer: str = "") -> SourceDocument:
    """Several pages of `_page` rows, each ending with the same footer far below (page furniture), when given."""
    built = []
    for number, rows in enumerate(pages, start=1):
        page = _page(rows).pages[0]
        words = list(page.words)
        for w in (footer.replace("#", str(number))).split():
            x = 56.0 + 40 * (len(words) - len(page.words))
            words.append(Word(index=len(words), text=w, box=(x, 780.0, x + 5.0 * len(w), 790.0)))
        built.append(page.model_copy(update={"number": number, "words": tuple(words)}))
    return _page([]).model_copy(update={"pages": tuple(built)})


def test_a_row_at_the_foot_of_a_page_may_go_on_and_is_left_to_the_reader():
    # the set's subject list breaks at the page's end: code does not join pages, so it does not read a part of it
    broken = _pages([("Study", "HGL-MET-101"), ("PK population", "Subjects 001-012, 014-")], [("", "016 to 024.")],
                    footer="Synthetic data, page # of 2")
    assert [r.why for r in _rows(broken, _item("statistical-set").labels)] == ["the value may go on to the next page"]
    assert read_by_code(broken, [_item("statistical-set")]) == ()
    # a value that ends its sentence there, or on the last page, is read
    ended = _pages([("PK population", "22 subjects with evaluable profiles.")], [("Sampling", "0-24 h")],
                   footer="Synthetic data, page # of 2")
    assert [f.fact.value for f in read_by_code(ended, [_item("statistical-set")])] == ["22 subjects with evaluable profiles."]
    last = _pages([("Sampling", "0-24 h")], [("PK population", "22 subjects with evaluable profiles")],
                  footer="Synthetic data, page # of 2")
    assert [f.fact.value for f in read_by_code(last, [_item("statistical-set")])] == ["22 subjects with evaluable profiles"]


@pytest.mark.parametrize("elsewhere", [
    "The molecular weight (free base): 129.16",
    "M.W. of the free base 129.16",
    "Mol. weight of the free base is 129.16.",
])
def test_molecular_weight_words_with_a_number_elsewhere_leave_the_item_to_the_reader(elsewhere):
    doc = _text(f"Molecular weight: 165.62 g/mol (hydrochloride)\n\n{elsewhere}\n")
    assert mw_pairs(doc) == ()


def test_daltons_are_a_unit():
    doc = _page([("Molecular weight", "165.62 Daltons (hydrochloride); 129.16 Daltons (free base)")])
    assert [(m.value, m.unit, m.form) for m in mw_pairs(doc)] == [(165.62, "Daltons", "salt"), (129.16, "Daltons", "base")]


def test_a_note_in_brackets_is_no_unit():
    item = ChecklistItem(id="pka", field="substance.pka", description="pKa", required=False, form="number_unit",
                         group="physchem", labels=("pKa",), code_reads=True)
    assert read_by_code(_page([("pKa", "12.4 (basic)")]), [item]) == ()
    assert [(f.fact.value, f.fact.unit) for f in read_by_code(_page([("pKa", "12.4")]), [item])] == [("12.4", "")]
