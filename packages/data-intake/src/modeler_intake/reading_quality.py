"""How far a reading can be trusted (plan 2026-11-28 R2): the bars and measures the PDF reader, the OCR engine and the
grading share (`room.part_quality`). Reading parameters, UNVERIFIED: set 2026-11-29 on made-up scans, to be checked on
real ones; a change to one is a new reading (`source.parse.SOURCE_VERSION`)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

OCR_GOOD = 0.90             # two readings that agree on this share of the words or more: good
OCR_READABLE = 0.75         # below this a reading is not trusted
GARBLED_PARTIAL = 0.05      # a text layer with this share of characters it cannot say or more is checked against OCR
GARBLED_UNREADABLE = 0.30   # and with no OCR to replace it, from this share on it is unreadable
SEARCHABLE_SCAN_AREA = 0.70  # one image over this share of a page with a text layer: a scan with the scanner's own OCR


def agreement(first: Sequence[str], second: Sequence[str]) -> float:
    """How far two readings of one page agree: twice the words both read (as a multiset, case ignored) over all the words
    they read (1.0: the same words; 0.0: none in common, or nothing read)."""
    count: dict[str, int] = {}
    for w in second:
        count[w.casefold()] = count.get(w.casefold(), 0) + 1
    both = 0
    for w in first:
        if count.get(w.casefold(), 0) > 0:
            both += 1
            count[w.casefold()] -= 1
    total = len(first) + len(second)
    return 2 * both / total if total else 0.0


def char_agreement(first: Sequence[str], second: Sequence[str]) -> float:
    """How far two readings agree character by character, spaces ignored: twice the three-character runs both hold (as a
    multiset, case ignored) over all they hold. OCR splits and joins words where a page has little space between them
    ("labelclaim", "label claim"); this does not count that against it."""
    def runs(words: Sequence[str]) -> dict[str, int]:
        text = "".join(w.casefold() for w in words).replace(" ", "")
        out: dict[str, int] = {}
        for i in range(len(text) - 2):
            out[text[i:i + 3]] = out.get(text[i:i + 3], 0) + 1
        return out

    a, b = runs(first), runs(second)
    both = sum(min(n, b.get(k, 0)) for k, n in a.items())
    total = sum(a.values()) + sum(b.values())
    return 2 * both / total if total else 0.0


def reading_agreement(first: Sequence[str], second: Sequence[str]) -> float:
    """How far two readings of a page agree: the better of the words' and the characters' agreement (measured 2026-11-29:
    on clean made-up scans the words agreed on 56 to 97 %, as OCR split words differently, and the characters on 90 to
    93 %; on a degraded page 28 % right both fell, to 33 and 58 %)."""
    return max(agreement(first, second), char_agreement(first, second))


def garbled_share(chars: Iterable[str]) -> float:
    """The share of a text layer's characters it cannot say: a glyph with no character ("(cid:12)", a font with no
    Unicode map), the replacement character, a private-use character or a control character."""
    total = bad = 0
    for ch in chars:
        total += 1
        if ch.startswith("(cid:") or ch == "�" or (len(ch) == 1 and (0xE000 <= ord(ch) <= 0xF8FF or
                                                                           (ord(ch) < 0x20 and ch not in "\t\n\r"))):
            bad += 1
    return bad / total if total else 0.0
