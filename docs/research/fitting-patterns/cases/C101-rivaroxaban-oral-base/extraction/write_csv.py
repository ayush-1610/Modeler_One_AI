"""Write the case CSVs from the digitiser JSON (one CSV per study arm). Run after digitise.py:
    python write_csv.py <digitise output folder> docs/research/fitting-patterns/cases"""

import json
import sys
from pathlib import Path

OUT, CASES = Path(sys.argv[1]), Path(sys.argv[2])
ARMS = [
    ("fig2", "C101-rivaroxaban-oral-base", "fig2_B-iv-1mg.csv", "B-iv-1mg", "Fig 2", 7,
     "1 mg rivaroxaban, 30-min IV infusion, healthy adults"),
    ("fig3a", "C101-rivaroxaban-oral-base", "fig3a_tab-10mg-fasted.csv", "tab-10mg-fasted", "Fig 3a", 9,
     "IR tablet 10 mg, fasted, healthy adults"),
    ("fig3b", "C101-rivaroxaban-oral-base", "fig3b_tab-20mg-fasted.csv", "tab-20mg-fasted", "Fig 3b", 9,
     "IR tablet 20 mg, fasted, healthy adults"),
    ("fig3c", "C102-rivaroxaban-food-suspension", "fig3c_tab-10mg-fed.csv", "tab-10mg-fed", "Fig 3c", 9,
     "IR tablet 10 mg, fed, healthy adults"),
    ("fig3d", "C102-rivaroxaban-food-suspension", "fig3d_tab-20mg-fed.csv", "tab-20mg-fed", "Fig 3d", 9,
     "IR tablet 20 mg, fed, healthy adults"),
]
INSET_FROM_H = 12.5  # inset points at <= 12.5 h repeat the main graph's 12-h points; only later times are taken


def cal_line(part, c):
    x, y = c["x"], c["y"]
    sx = sum(t[2] for t in c["x_fit"]["ticks"])
    sy = sum(t[2] for t in c["y_fit"]["ticks"])
    return (f"# calibration {part}: x {x['scale']} pixel {x['p1']:.2f} = {x['v1']:g} h, pixel {x['p2']:.2f} = {x['v2']:g} h; "
            f"y {y['scale']} pixel {y['p1']:.2f} = {y['v1']:g} ug/L, pixel {y['p2']:.2f} = {y['v2']:g} ug/L "
            f"(least squares over {len(c['x_fit']['ticks'])} x and {len(c['y_fit']['ticks'])} y ticks, of which {sx} x and {sy} y "
            f"sit on a gridline / frame line and the rest at the printed label; max residual "
            f"x {c['x_fit']['max_residual_pt']} pt, y {c['y_fit']['max_residual_pt']} pt; marker radius {c['r_pt']:.2f} pt)")


summary = []
for key, case, fname, sid, fig, page, arm in ARMS:
    d = json.loads((OUT / f"{key}.json").read_text())
    rows = [("main", p) for p in d["main"]] + [("inset", p) for p in d["inset"] if p["x"] > INSET_FROM_H]
    lines = [
        "# digitised, UNVERIFIED (FS-02, 2026-12-10). Source: sources/s40262-013-0090-5.pdf (Willmann 2014, PMID 23912563),",
        f"# {fig}, PDF page {page}: individually observed plasma concentrations (dots) after {arm}.",
        "# Main graph linear 0-12 h; semi-log inset 12-36 h (inset points at or before 12.5 h repeat the main graph and are",
        "# not taken). Pixels are of the page rendered at 600 dpi (pypdfium2, scale 600/72, origin top-left).",
        "# Mapping pixel -> data: pbpk_domain.digitize (two reference points per axis, below). dx_h / dy_ug_per_L: data units",
        "# per pixel at that point (digitisation resolution). marker_visible: share of the marker disc not hidden by other",
        "# markers; markers fully hidden behind others cannot be recovered, so the count is a lower bound. Subjects are not",
        "# identifiable: points are pooled individual observations, not linked across times. Method: see",
        "# C101-rivaroxaban-oral-base/extraction/README.md.",
        cal_line("main", d["cal"]["main"]),
        cal_line("inset", d["cal"]["inset"]),
        "# at_zero_line: true when the marker centre is within one marker radius of the 0 ug/L axis (main graph): the marker",
        "# overlaps the axis, so it may be zero, below the LLOQ (not stated) or a small concentration, and its reading (which",
        "# can be slightly negative) is the least reliable; treat it as censored, never in a geometric mean or log transform.",
        "study_id,figure,graph,time_h,conc_ug_per_L,pixel_x,pixel_y,dx_h,dy_ug_per_L,marker_visible,at_zero_line,status",
    ]
    r_px = d["cal"]["main"]["r_pt"] * 600 / 72
    for part, p in sorted(rows, key=lambda r: (r[1]["x"], r[1]["y"])):
        zero = part == "main" and p["y"] <= r_px * p["dy"]
        lines.append(f"{sid},{fig},{part},{p['x']:.3f},{p['y']:.4g},{p['px']:.0f},{p['py']:.0f},{p['dx']:.4f},{p['dy']:.3g},"
                     f"{p['visible']:.2f},{'true' if zero else 'false'},digitised UNVERIFIED")
    (CASES / case / "data" / fname).write_text("\n".join(lines) + "\n", encoding="utf-8")
    n_main = sum(1 for r in rows if r[0] == "main")
    summary.append((fname, n_main, len(rows) - n_main, min(r[1]["y"] for r in rows), max(r[1]["y"] for r in rows)))
for s in summary:
    print(s)
