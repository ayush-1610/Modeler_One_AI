"""Read once (plan 2026-11-28, phase 1): what is worked out from a read document (its numbered parts, its plain lines,
the index a quote is searched in) is worked out once per document instance, and the answers are the same as before."""

from __future__ import annotations

import gc

import pytest

from modeler_intake import room
from modeler_intake.room import document_parts, document_text, find_quote, read_file

pytestmark = pytest.mark.req("T-47")

CSV = (b"Subject,Time (h),Concentration (ng/mL)\n001,0.5,3.28\n001,1,7.84\n002,0.5,4.00\n"
       b"Note: samples below 0.5 ng/mL\nwere written as BLQ\n")


def _doc():
    return read_file("Clinical/EX-01 concentrations.csv", CSV).document


def test_a_documents_parts_are_worked_out_once_and_a_copy_works_them_out_again(monkeypatch):
    made: list[object] = []
    real = room._document_parts
    monkeypatch.setattr(room, "_document_parts", lambda d: made.append(d) or real(d))
    doc = _doc()
    first = document_parts(doc)
    assert document_parts(doc) is first and document_text(doc) is document_text(doc)
    find_quote(doc, "001 | 1 | 7.84")
    find_quote(doc, "were written as BLQ")
    assert made == [doc]                                          # once, for the parts, the text and both quotes
    copy = doc.model_copy()
    assert document_parts(copy) == first and made == [doc, copy]  # another instance: worked out again


def test_what_was_worked_out_goes_with_the_document():
    doc = _doc()
    document_parts(doc)
    find_quote(doc, "7.84")
    keys = [k for k in room._MEMO.values if k[0] == id(doc)]
    assert {k[1] for k in keys} == {"parts", "text", "quotes"}
    del doc
    gc.collect()
    assert not [k for k in keys if k in room._MEMO.values]


def test_a_quote_is_found_where_it_starts_even_across_lines_and_column_marks():
    doc = _doc()
    (part,) = {name for name, _lines in document_text(doc)}
    assert find_quote(doc, "Subject Time (h)") == (part, 1)
    assert find_quote(doc, "002 0.5 4.00") == (part, 4)
    assert find_quote(doc, "below 0.5 ng/mL were written as BLQ") == (part, 5)   # spans two lines
    assert find_quote(doc, "003 0.5") is None and find_quote(doc, "ab") is None


def test_the_lines_an_agents_search_looks_in_are_normalised_once():
    from modeler_intake.room import searchable_lines, unmarked

    doc = _doc()
    lines = searchable_lines(doc)
    assert searchable_lines(doc) is lines
    assert [(n, t) for _p, n, t, _u in lines] == [(ln.number, ln.text) for p in document_parts(doc) for ln in p.lines]
    assert all(u == unmarked(t) for _p, _n, t, u in lines)
    assert [n for _p, n, _t, u in lines if unmarked("0.5 | 4.00") in u] == [4]
