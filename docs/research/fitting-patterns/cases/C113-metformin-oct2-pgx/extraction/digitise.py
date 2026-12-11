"""Digitise the semilogarithmic plasma panels of the metformin ESM (Hanke 2020, PMID 32449077), FS-02b, UNVERIFIED.

The ESM figures are vector graphics drawn by R: observed means are ZapfDingbats glyph "l" (filled dot), filled
triangle paths or filled squares, error bars are vertical line segments in the marker's colour, axis ticks are thin
black segments with their printed labels. This script reads those objects from the PDF (pdfplumber), so a marker's
position is the drawn position, not a pixel estimate. Positions are in PDF points (origin top-left, the page as
pdfplumber reports it); the mapping point -> data is `pbpk_domain.digitize` with two reference points per axis
(first and last labelled tick of a least-squares fit through all labelled ticks).

Run from the repo root:
    uv run python <this file> <ESM pdf> <out.json> [--overlays DIR]
Writes one JSON record per panel (page, panel letter, title, axes calibration, series with points).
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

import pdfplumber

from pbpk_domain.digitize import AxisCalibration, Calibration, digitize

# ESM pages (1-based) holding semilogarithmic plasma figures: S2.4.1, S2.4.2 (healthy), S5.3.1 (SLC22A2 genotypes),
# S8.4.1 (renal impairment)
PAGES = {11: "S2.4.1", 12: "S2.4.2", 13: "S2.4.2", 14: "S2.4.2", 15: "S2.4.2", 72: "S5.3.1", 93: "S8.4.1",
         94: "S8.4.1"}
BLACK = (0.0, 0.0, 0.0)
# ZapfDingbats "l" (a2 0x6C, filled circle): advance 791, glyph box 35 -14 757 708 (font units / 1000, AFM)
DING_CX, DING_CY = (35 + 757) / 2000, (708 - 14) / 2000


def _r(v, n=3):
    return round(v, n)


def _close(a, b, tol):
    return abs(a - b) <= tol


def _colour(c):
    if c is None:
        return None
    if isinstance(c, (int, float)):
        return (float(c),) * 3
    return tuple(round(float(v), 3) for v in c)


def frames(page):
    """R draws bty='l' as one open 3-point black path: the panel's plot region."""
    out = []
    for c in page.curves:
        if len(c["pts"]) == 3 and not c["fill"] and _colour(c.get("stroking_color")) == BLACK:
            out.append((c["x0"], c["top"], c["x1"], c["bottom"]))
    return sorted(out, key=lambda f: (round(f[1] / 50), f[0]))


def _label_value_y(chars):
    """Rotated y-axis label (reads bottom to top): base digits large, exponent small and left -> 10^exp or a number."""
    chars = sorted(chars, key=lambda c: -c["bottom"])
    sizes = sorted({round(c["x1"] - c["x0"], 1) for c in chars})
    big = max(c["x1"] - c["x0"] for c in chars)
    base = "".join(c["text"] for c in chars if c["x1"] - c["x0"] > big - 0.5)
    exp = "".join(c["text"] for c in chars if c["x1"] - c["x0"] <= big - 0.5).replace("−", "-")
    if base == "10" and exp and len(sizes) > 1:
        return 10.0 ** int(exp)
    return float(base.replace("−", "-") + exp)


def y_axis(page, frame):
    x0, top, _x1, bottom = frame
    ticks = [ln for ln in page.lines if _colour(ln.get("stroking_color")) == BLACK and _close(ln["top"], ln["bottom"], 0.01)
             and _close(ln["x1"], x0, 0.05) and 1.8 < ln["x1"] - ln["x0"] < 2.5 and top - 1 <= ln["top"] <= bottom + 1]
    ys = sorted({_r(t["top"], 2) for t in ticks})
    chars = [c for c in page.chars if not c["upright"] and c["fontname"].startswith("Helvetica") and x0 - 13 < c["x0"] < x0 - 2
             and top - 6 < c["top"] and c["bottom"] < bottom + 6]
    labelled = []
    for y in ys:
        group = [c for c in chars if abs((c["top"] + c["bottom"]) / 2 - y) < 6.5]
        # each glyph belongs to the nearest tick
        group = [c for c in group if min(ys, key=lambda t: abs((c["top"] + c["bottom"]) / 2 - t)) == y]
        if group:
            labelled.append((y, _label_value_y(group)))
    return labelled


def x_axis(page, frame):
    x0, _top, x1, bottom = frame
    ticks = [ln for ln in page.lines if _colour(ln.get("stroking_color")) == BLACK and _close(ln["x0"], ln["x1"], 0.01)
             and _close(ln["top"], bottom, 0.05) and 1.8 < ln["bottom"] - ln["top"] < 2.5 and x0 - 1 <= ln["x0"] <= x1 + 1]
    xs = sorted({_r(t["x0"], 2) for t in ticks})
    chars = [c for c in page.chars if c["upright"] and c["fontname"].startswith("Helvetica") and bottom + 1 < c["top"] < bottom + 6
             and x0 - 8 < c["x0"] < x1 + 8]
    labelled = []
    for x in xs:
        group = sorted([c for c in chars if min(xs, key=lambda t: abs((c["x0"] + c["x1"]) / 2 - t)) == x
                        and abs((c["x0"] + c["x1"]) / 2 - x) < 8], key=lambda c: c["x0"])
        if group:
            labelled.append((x, float("".join(c["text"] for c in group).replace("−", "-"))))
    return labelled


def fit_axis(pairs, scale):
    """Least squares pos = a + b * t(value); returns AxisCalibration on the first and last tick, and max residual."""
    t = [math.log10(v) if scale == "log" else v for _, v in pairs]
    p = [pos for pos, _ in pairs]
    n = len(p)
    mt, mp = sum(t) / n, sum(p) / n
    b = sum((ti - mt) * (pi - mp) for ti, pi in zip(t, p)) / sum((ti - mt) ** 2 for ti in t)
    a = mp - b * mt
    resid = max(abs(a + b * ti - pi) for ti, pi in zip(t, p))
    v1, v2 = pairs[0][1], pairs[-1][1]
    tv = (lambda v: math.log10(v)) if scale == "log" else (lambda v: v)
    return AxisCalibration(p1=a + b * tv(v1), v1=v1, p2=a + b * tv(v2), v2=v2, scale=scale), resid


def markers(page, frame):
    x0, top, x1, bottom = frame
    inside = lambda x, y: x0 - 3 <= x <= x1 + 3 and top - 3 <= y <= bottom + 3
    out = []
    for c in page.chars:
        if c["fontname"].endswith("ZapfDingbats") and c["text"] == "l":
            m = c["matrix"]
            cx = m[4] + DING_CX * c["size"]
            cy = page.height - (m[5] + DING_CY * c["size"])
            if inside(cx, cy):
                out.append({"shape": "dot", "x": cx, "y": cy, "size": c["size"], "colour": _colour(c.get("non_stroking_color"))})
    for c in page.curves:
        if len(c["pts"]) == 4 and c["fill"] and c["x1"] - c["x0"] < 6:
            pts = c["pts"]
            ys = sorted(p[1] for p in pts)
            # R pch 17: apex up, centre two thirds of the height below the apex
            cy = c["top"] + (c["bottom"] - c["top"]) * 2 / 3
            cx = (c["x0"] + c["x1"]) / 2
            if inside(cx, cy) and ys[0] < ys[-1]:
                out.append({"shape": "triangle", "x": cx, "y": cy, "size": c["x1"] - c["x0"],
                            "colour": _colour(c.get("stroking_color")), "fill": _colour(c.get("non_stroking_color"))})
    for r in page.rects:
        if r["fill"] and r["x1"] - r["x0"] < 6 and _close(r["x1"] - r["x0"], r["bottom"] - r["top"], 0.3):
            cx, cy = (r["x0"] + r["x1"]) / 2, (r["top"] + r["bottom"]) / 2
            if inside(cx, cy):
                out.append({"shape": "square", "x": cx, "y": cy, "size": r["x1"] - r["x0"],
                            "colour": _colour(r.get("stroking_color")), "fill": _colour(r.get("non_stroking_color"))})
    return out


def legend(page, frame):
    """Legend rows: a short thick coloured line, a marker at its centre and the text to its right."""
    x0, top, x1, bottom = frame
    rows = []
    for ln in page.lines:
        if (_close(ln["top"], ln["bottom"], 0.01) and 7 < ln["x1"] - ln["x0"] < 10 and ln["linewidth"] > 0.5
                and x0 <= ln["x0"] <= x1 and top - 2 <= ln["top"] <= bottom):
            y = ln["top"]
            text = "".join(c["text"] for c in sorted(page.chars, key=lambda c: c["x0"]) if c["upright"]
                           and c["fontname"].startswith("Helvetica") and abs((c["top"] + c["bottom"]) / 2 - y) < 1.8
                           and ln["x1"] < c["x0"] < x1 + 2)
            rows.append({"x": (ln["x0"] + ln["x1"]) / 2, "y": y, "colour": _colour(ln.get("stroking_color")), "text": text.strip()})
    return rows


def error_bars(page, frame):
    x0, top, x1, bottom = frame
    return [ln for ln in page.lines if _close(ln["x0"], ln["x1"], 0.01) and ln["bottom"] - ln["top"] > 0.3
            and _colour(ln.get("stroking_color")) != BLACK and x0 - 1 <= ln["x0"] <= x1 + 1 and top - 30 <= ln["top"]
            and ln["bottom"] <= bottom + 30]


def title_and_letter(page, frame):
    x0, top, x1, bottom = frame
    title = "".join(c["text"] for c in sorted(page.chars, key=lambda c: c["x0"]) if c["upright"] and _close(c["size"], 6.0, 0.05)
                    and top - 14 < c["top"] < top - 2 and x0 - 5 < c["x0"] < x1 + 5)
    bold = "".join(c["text"] for c in sorted(page.chars, key=lambda c: c["x0"]) if c["fontname"].endswith("Bold")
                   and top - 30 < c["top"] < top and x0 - 40 < c["x0"] < x1)
    letter = re.search(r"\(\s*([a-z]{1,2})\s*\)", bold)
    xtitle = "".join(c["text"] for c in sorted(page.chars, key=lambda c: c["x0"]) if c["upright"] and _close(c["size"], 6.6, 0.05)
                     and bottom + 8 < c["top"] < bottom + 16 and x0 < c["x0"] < x1).strip()
    ytitle = "".join(c["text"] for c in sorted(page.chars, key=lambda c: -c["bottom"]) if not c["upright"]
                     and x0 - 23 < c["x0"] < x0 - 16 and top - 10 < c["top"] < bottom + 10).strip()
    return title.strip(), (letter.group(1) if letter else ""), xtitle, ytitle


def panel_records(pdf_path):
    pdf = pdfplumber.open(pdf_path)
    records = []
    for pno, fig in PAGES.items():
        page = pdf.pages[pno - 1]
        for frame in frames(page):
            ylab = y_axis(page, frame)
            xlab = x_axis(page, frame)
            if len(ylab) < 2 or len(xlab) < 2:
                continue
            if not all(v > 0 for _, v in ylab) or not any(v < 1 for _, v in ylab):
                continue  # not a log concentration axis
            ycal, yres = fit_axis(ylab, "log")
            xcal, xres = fit_axis(xlab, "linear")
            cal = Calibration(x=xcal, y=ycal)
            title, letter, xtitle, ytitle = title_and_letter(page, frame)
            leg = legend(page, frame)
            ms = markers(page, frame)
            # markers sitting on a legend line are legend symbols
            data = [m for m in ms if not any(_close(m["x"], r["x"], 0.6) and _close(m["y"], r["y"], 0.6) for r in leg)]
            legsym = {}
            for r in leg:
                sym = [m for m in ms if _close(m["x"], r["x"], 0.6) and _close(m["y"], r["y"], 0.6)]
                if sym:
                    legsym[(sym[0]["shape"], sym[0]["colour"], sym[0].get("fill"))] = r["text"]
            bars = error_bars(page, frame)
            series = defaultdict(list)
            for m in data:
                key = (m["shape"], m["colour"], m.get("fill"))
                label = legsym.get(key)
                if label is None and m["shape"] == "dot":
                    label = next((t for (s, c, _f), t in legsym.items() if s == "dot" and c == m["colour"]), None)
                if label is None:  # legend symbol drawn with another stroke colour: the shape alone, if unique
                    same = [t for (s, _c, _f), t in legsym.items() if s == m["shape"]]
                    label = same[0] if len(same) == 1 else None
                p = digitize(cal, [(m["x"], m["y"])])[0]
                ink = m.get("fill") or m["colour"]  # error bars are drawn in the marker's fill colour
                hits = [b for b in bars if _close(b["x0"], m["x"], 0.3) and b["top"] - 0.3 <= m["y"] <= b["bottom"] + 0.3
                        and _colour(b.get("stroking_color")) == ink]
                upper = lower = None
                if hits:
                    upper = ycal.value(min(b["top"] for b in hits))
                    low_end = max(b["bottom"] for b in hits)
                    lower = ycal.value(low_end) if low_end > m["y"] + 0.05 else None
                series[label or f"UNLABELLED {key}"].append({
                    "time_as_plotted": p.x, "conc": p.y, "px": m["x"], "py": m["y"], "dx": p.dx, "dy": p.dy, "shape": m["shape"],
                    "colour": m["colour"], "sd_upper": upper, "sd_lower": lower,
                    "below_axis": m["y"] > frame[3] + 0.1})
            records.append({
                "page": pno, "figure": fig, "panel": letter, "title": title, "x_title": xtitle, "y_title": ytitle, "frame": [_r(v, 2) for v in frame],
                "x_ticks": xlab, "y_ticks": ylab, "x_cal": [xcal.p1, xcal.v1, xcal.p2, xcal.v2], "x_resid": xres,
                "y_cal": [ycal.p1, ycal.v1, ycal.p2, ycal.v2], "y_resid": yres,
                "legend": [r["text"] for r in leg],
                "series": {k: sorted(v, key=lambda q: q["time_as_plotted"]) for k, v in series.items()},
            })
    return records


def overlays(pdf_path, records, out_dir, dpi=150):
    import pypdfium2 as pdfium
    from PIL import ImageDraw

    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(str(pdf_path))
    s = dpi / 72
    by_page = defaultdict(list)
    for r in records:
        by_page[r["page"]].append(r)
    for pno, recs in by_page.items():
        img = doc[pno - 1].render(scale=s).to_pil().convert("RGB")
        d = ImageDraw.Draw(img)
        for r in recs:
            for pts in r["series"].values():
                for q in pts:
                    x, y = q["px"] * s, q["py"] * s
                    d.ellipse([x - 5, y - 5, x + 5, y + 5], outline=(255, 0, 0), width=2)
                    d.line([x - 7, y, x + 7, y], fill=(255, 0, 0))
        img.save(out_dir / f"esm_p{pno:03d}_overlay.png")


def main(argv):
    pdf, out = Path(argv[1]), Path(argv[2])
    recs = panel_records(pdf)
    out.write_text(json.dumps(recs, indent=1, ensure_ascii=False), encoding="utf-8")
    if "--overlays" in argv:
        overlays(pdf, recs, Path(argv[argv.index("--overlays") + 1]))
    for r in recs:
        print(r["page"], r["panel"], r["title"], r["x_title"], r["y_title"], "|", {k: len(v) for k, v in r["series"].items()},
              f"xres={r['x_resid']:.3f} yres={r['y_resid']:.3f}")


if __name__ == "__main__":
    main(sys.argv)
