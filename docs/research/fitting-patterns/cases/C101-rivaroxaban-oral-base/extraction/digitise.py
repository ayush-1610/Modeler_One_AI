"""Digitise Willmann 2014 (rivaroxaban) Fig 2 and Fig 3a-d from the vector PDF.

Calibration: per axis, the tick values printed on the figure, each placed at the figure's own gridline / frame line
(dark thin vector segments within 2 pt of the printed label), least squares over all ticks; reported as two reference
points for pbpk_domain.digitize.AxisCalibration. Markers: the page rendered at 600 dpi, pixels of the marker grey,
greedily decomposed into discs of the marker size (overlapping markers -> several points; a marker hidden behind
others cannot be recovered, so counts are a lower bound). Pixel -> data mapping is digitize.digitize().
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pdfplumber
import pypdfium2 as pdfium
from PIL import Image, ImageDraw

from pbpk_domain.digitize import AxisCalibration, Calibration, digitize

DPI = 600
# marker grey band (0-1): above the black lines (0.09) and below the grey prediction band (0.75)
LO, HI = 30 / 255, 165 / 255
S = DPI / 72.0

# Panel definitions: tick (value, printed label centre in pt). Log axes give exponents.
PANELS = {
    "fig2": dict(page=7, grey=0.4902, main=dict(
        x=[(0, 234.99), (2, 285.54), (4, 336.74), (6, 387.28), (8, 438.93), (10, 488.86), (12, 539.84)],
        y=[(0, 689.99), (20, 651.44), (40, 615.59), (60, 578.6)]),
        inset=dict(x=[(12, 443.34), (18, 466.4), (24, 489.86), (30, 513.24), (36, 536.65)],
                   y=[(-3, 633.84), (-2, 623.45), (-1, 613.22), (0, 602.79), (1, 592.49), (2, 582.57)])),
    "fig3a": dict(page=9, grey=0.37647, main=dict(
        x=[(0, 239.5), (2, 289.29), (4, 339.73), (6, 389.53), (8, 439.97), (10, 488.82), (12, 539.26)],
        y=[(0, 173.77), (100, 143.38), (200, 112.98), (300, 82.58)]),
        inset=dict(x=[(12, 451.24), (24, 491.61), (36, 531.97)],
                   y=[(-3, 118.9), (-2, 109.13), (-1, 99.66), (0, 89.63), (1, 80.17), (2, 70.43)])),
    "fig3b": dict(page=9, grey=0.37647, main=dict(
        x=[(0, 239.47), (2, 289.09), (4, 339.36), (6, 389.32), (8, 440.08), (10, 488.77), (12, 539.04)],
        y=[(0, 331.66), (100, 308.46), (200, 285.57), (300, 263.17), (400, 240.78)]),
        inset=dict(x=[(12, 487.32), (24, 510.31), (36, 533.0)],
                   y=[(-2, 277.98), (-1, 267.96), (0, 257.94), (1, 247.93), (2, 237.91), (3, 228.18)])),
    "fig3c": dict(page=9, grey=0.37647, main=dict(
        x=[(0, 239.64), (2, 289.44), (4, 339.88), (6, 389.68), (8, 440.12), (10, 488.97), (12, 539.42)],
        y=[(0, 490.91), (100, 468.09), (200, 445.68), (300, 422.82), (400, 400.41)]),
        inset=dict(x=[(12, 464.65), (24, 499.05), (36, 533.34)],
                   y=[(-3, 436.81), (-2, 427.99), (-1, 419.57), (0, 411.38), (1, 402.96), (2, 394.88), (3, 386.58)])),
    "fig3d": dict(page=9, grey=0.37647, main=dict(
        x=[(0, 239.47), (2, 289.23), (4, 339.63), (6, 389.38), (8, 439.78), (10, 489.92), (12, 539.75)],
        y=[(0, 654.04), (200, 624.84), (400, 594.3), (600, 563.92)]),
        inset=dict(x=[(12, 487.58), (24, 510.51), (36, 533.24)],
                   y=[(-3, 600.09), (-2, 592.72), (-1, 585.64), (0, 578.55), (1, 571.47), (2, 564.39), (3, 557.31),
                      (4, 550.22)])),
}


def dark_segments(page, box):
    """(orientation, position, weight) of thin dark vector segments inside box (x0, top, x1, bottom), in pt."""
    out = []
    for o in page.curves + page.rects + page.lines:
        # overlap (not containment): a frame line may run past the box
        if o["x1"] < box[0] or o["x0"] > box[2] or o["bottom"] < box[1] or o["top"] > box[3]:
            continue
        col = o.get("non_stroking_color") or o.get("stroking_color")
        if not isinstance(col, (list, tuple)) or not col or col[0] > 0.2:
            continue
        w, h = o["x1"] - o["x0"], o["bottom"] - o["top"]
        if h < 0.8 and w > h and box[1] <= (o["top"] + o["bottom"]) / 2 <= box[3]:
            out.append(("h", (o["top"] + o["bottom"]) / 2, min(o["x1"], box[2]) - max(o["x0"], box[0])))
        if w < 0.8 and h > w and box[0] <= (o["x0"] + o["x1"]) / 2 <= box[2]:
            out.append(("v", (o["x0"] + o["x1"]) / 2, min(o["bottom"], box[3]) - max(o["top"], box[1])))
    return out


def snap(label_pos, segs, orient, tol=2.0):
    """Gridline / frame position nearest the label: the length-weighted mean of the strongest 0.4-pt cluster."""
    cand = [(p, w) for o, p, w in segs if o == orient and abs(p - label_pos) <= tol]
    if not cand:
        return label_pos, False
    best = max(cand, key=lambda c: sum(w for p, w in cand if abs(p - c[0]) <= 0.4))
    grp = [(p, w) for p, w in cand if abs(p - best[0]) <= 0.4]
    if sum(w for _, w in grp) < 6.0:
        return label_pos, False
    return sum(p * w for p, w in grp) / sum(w for _, w in grp), True


def fit_axis(ticks, segs, orient, log):
    pos, snapped = [], []
    for v, lp in ticks:
        p, ok = snap(lp, segs, orient)
        pos.append(p)
        snapped.append(ok)
    vals = np.array([v for v, _ in ticks], float)  # exponents for log axes
    pos = np.array(pos)
    a, b = np.polyfit(vals, pos, 1)  # pos = a*val + b
    resid = pos - (a * vals + b)
    v1, v2 = vals[0], vals[-1]
    p1, p2 = (a * v1 + b) * S, (a * v2 + b) * S
    cal = AxisCalibration(p1=p1, v1=10 ** v1 if log else v1, p2=p2, v2=10 ** v2 if log else v2,
                          scale="log" if log else "linear")
    return cal, dict(ticks=[[float(v), round(float(p), 3), bool(s)] for v, p, s in zip(vals, pos, snapped)],
                     max_residual_pt=round(float(np.abs(resid).max()), 3))


def disk(r):
    n = int(np.ceil(r))
    yy, xx = np.mgrid[-n:n + 1, -n:n + 1]
    return (xx ** 2 + yy ** 2) <= r * r


def conv_same(img, ker):
    """2-D correlation (same size) via FFT."""
    H, W = img.shape
    kh, kw = ker.shape
    sh = (H + kh, W + kw)
    out = np.fft.irfft2(np.fft.rfft2(img, sh) * np.fft.rfft2(ker[::-1, ::-1], sh), sh)
    return np.rint(out[kh // 2:kh // 2 + H, kw // 2:kw // 2 + W])


def erode(mask, r):
    k = disk(r).astype(float)
    return conv_same(mask.astype(float), k) >= k.sum() - 0.5


def find_markers(gray, grey_level, box_px, exclude_px, r_px, min_gain=0.30):
    x0, y0, x1, y1 = [round(v) for v in box_px]
    sub = gray[y0:y1, x0:x1].astype(float) / 255.0
    mask = (sub > LO) & (sub < HI)
    for ex in exclude_px:
        ex0, ey0, ex1, ey1 = [round(v) for v in ex]
        mask[max(ey0 - y0, 0):max(ey1 - y0, 0), max(ex0 - x0, 0):max(ex1 - x0, 0)] = False
    # opening: remove thin anti-aliasing artefacts (line edges), keep discs
    core = erode(mask, max(r_px * 0.35, 1.5))
    k = disk(max(r_px * 0.35, 1.5)).astype(float)
    mask = (conv_same(core.astype(float), k) > 0.5) & mask
    dk = disk(r_px).astype(float)
    area = dk.sum()
    cand = erode(mask, r_px * 0.55)
    uncovered = mask.copy()
    centres = []
    while True:
        gain = conv_same(uncovered.astype(float), dk)
        gain[~cand] = 0
        idx = np.unravel_index(np.argmax(gain), gain.shape)
        if gain[idx] < min_gain * area:
            break
        cy, cx = idx
        # the centre is the disc position covering the most uncovered marker pixels; mark that disc as covered
        n = int(np.ceil(r_px))
        ys, xs = np.mgrid[max(cy - n, 0):min(cy + n + 1, mask.shape[0]), max(cx - n, 0):min(cx + n + 1, mask.shape[1])]
        inside = ((ys - cy) ** 2 + (xs - cx) ** 2 <= r_px * r_px) & uncovered[ys, xs]
        centres.append((cx + x0, cy + y0, float(gain[idx] / area)))
        uncovered[ys[inside], xs[inside]] = False
        cand[ys[inside], xs[inside]] = False if gain[idx] / area > 0.9 else cand[ys[inside], xs[inside]]
        cand[cy, cx] = False
    return centres, mask


def marker_radius(gray, box):
    """Marker radius (pt): the most common horizontal run of marker pixels (>= 8 px) in the box; markers stacked in a
    column at one sampling time are exactly one diameter wide."""
    x0, y0, x1, y1 = [round(v * S) for v in box]
    m = (gray[y0:y1, x0:x1] > LO * 255) & (gray[y0:y1, x0:x1] < HI * 255)
    counts: dict[int, int] = {}
    for r in m:
        d = np.diff(np.concatenate([[0], r.astype(int), [0]]))
        for a, b in zip(np.where(d == 1)[0], np.where(d == -1)[0]):
            if b - a >= 8:
                counts[int(b - a)] = counts.get(int(b - a), 0) + 1
    mode = max(counts, key=counts.get)
    return mode / 2 / S, counts[mode]


def main(pdf_path: str, out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(pdf_path)
    meta = {}
    with pdfplumber.open(pdf_path) as pl:
        for name, spec in PANELS.items():
            page = pl.pages[spec["page"] - 1]
            img = doc[spec["page"] - 1].render(scale=S, grayscale=True).to_pil()
            gray = np.array(img.convert("L"))
            res = {}
            # boxes (pt)
            mx, my = spec["main"]["x"], spec["main"]["y"]
            ix, iy = spec["inset"]["x"], spec["inset"]["y"]
            main_box = (mx[0][1] - 6, my[-1][1] - 8, mx[-1][1] + 6, my[0][1] + 4)
            inset_box = (ix[0][1] - 18, min(p for _, p in iy) - 5, main_box[2] + 2, max(p for _, p in iy) + 13)
            inset_left = ix[0][1] - 18
            inset_bottom = max(p for _, p in iy) + 13
            # main gridlines only where the inset does not cover them: verticals below it, horizontals left of it
            segs_main = [s for s in dark_segments(page, (main_box[0], inset_bottom, main_box[2], main_box[3])) if s[0] == "v"]
            segs_main += [s for s in dark_segments(page, (main_box[0], main_box[1], inset_left, main_box[3])) if s[0] == "h"]
            segs_inset = dark_segments(page, inset_box)
            for part, ticks, segs in (("main", spec["main"], segs_main), ("inset", spec["inset"], segs_inset)):
                log = part == "inset"
                cx, ix_meta = fit_axis(ticks["x"], segs, "v", False)
                cy, iy_meta = fit_axis(ticks["y"], segs, "h", log)
                res[part] = dict(cal=Calibration(x=cx, y=cy), x=ix_meta, y=iy_meta)
            # marker radii
            r_main, n_main = marker_radius(gray, main_box)
            res["main"]["r_pt"] = r_main
            res["main"]["n_shapes"] = n_main
            # inset: plot area = between x ticks 12 and 36 (+/- margin), y ticks (+/- margin)
            ix0 = res["inset"]["cal"].x.p1 / S - 4
            ix1 = res["inset"]["cal"].x.p2 / S + 4
            iy_top = min(t[1] for t in res["inset"]["y"]["ticks"]) - 3
            iy_bot = max(t[1] for t in res["inset"]["y"]["ticks"]) + 3
            r_in, n_in = marker_radius(gray, (ix0, iy_top, ix1, iy_bot))
            res["inset"]["r_pt"] = r_in
            res["inset"]["n_shapes"] = n_in
            meta[name] = res
            # detect
            inset_excl_pt = (ix0 - 22, main_box[1] - 2, main_box[2] + 4, iy_bot + 14)
            main_det_box = (main_box[0], main_box[1], main_box[2] + 2, main_box[3] + 2)
            rm = (r_main or 1.95)
            cm, mask_m = find_markers(gray, spec["grey"], [v * S for v in main_det_box], [[v * S for v in inset_excl_pt]],
                                      rm * S * 0.97)
            ri = (r_in or 0.9)
            ci, mask_i = find_markers(gray, spec["grey"], [ix0 * S, iy_top * S, ix1 * S, iy_bot * S], [], ri * S * 0.97)
            fm = {(x, y): f for x, y, f in cm}
            fi = {(x, y): f for x, y, f in ci}
            pts_m = digitize(res["main"]["cal"], [(x, y) for x, y, _ in cm])
            pts_i = digitize(res["inset"]["cal"], [(x, y) for x, y, _ in ci])
            (out / f"{name}.json").write_text(json.dumps(dict(
                main=[dict(px=p.px, py=p.py, x=p.x, y=p.y, dx=p.dx, dy=p.dy, visible=fm[(p.px, p.py)]) for p in pts_m],
                inset=[dict(px=p.px, py=p.py, x=p.x, y=p.y, dx=p.dx, dy=p.dy, visible=fi[(p.px, p.py)]) for p in pts_i],
                cal={k: dict(x=vars(v["cal"].x), y=vars(v["cal"].y), x_fit=v["x"], y_fit=v["y"], r_pt=v["r_pt"],
                             n_shapes=v["n_shapes"]) for k, v in res.items()},
                boxes_pt=dict(main=main_det_box, inset_excluded=inset_excl_pt, inset=(ix0, iy_top, ix1, iy_bot)),
            ), indent=1, default=float))
            # overlay: marker mask (grey) + detected centres (red rings), no simulated curves
            ov = Image.new("RGB", (gray.shape[1], gray.shape[0]), "white")
            ovp = np.array(ov)
            # only the opened marker masks (thin curve edges removed): no simulated profile is drawn
            for (bx0, by0), msk in ((main_det_box[:2], mask_m), ((ix0, iy_top), mask_i)):
                ox, oy = round(bx0 * S), round(by0 * S)
                ovp[oy:oy + msk.shape[0], ox:ox + msk.shape[1]][msk] = (170, 170, 170)
            ov = Image.fromarray(ovp)
            d = ImageDraw.Draw(ov)
            for x, y, _ in cm:
                d.ellipse([x - rm * S, y - rm * S, x + rm * S, y + rm * S], outline=(220, 0, 0), width=3)
            for x, y, _ in ci:
                d.ellipse([x - ri * S, y - ri * S, x + ri * S, y + ri * S], outline=(0, 0, 220), width=2)
            crop = [int(v * S) for v in (main_box[0] - 30, main_box[1] - 10, main_box[2] + 10, main_box[3] + 20)]
            ov.crop(crop).save(out / f"{name}_overlay.png")
            print(name, "main", len(cm), "inset", len(ci), "r", r_main, n_main, r_in, n_in,
                  "resid", res["main"]["x"]["max_residual_pt"], res["main"]["y"]["max_residual_pt"],
                  res["inset"]["x"]["max_residual_pt"], res["inset"]["y"]["max_residual_pt"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
