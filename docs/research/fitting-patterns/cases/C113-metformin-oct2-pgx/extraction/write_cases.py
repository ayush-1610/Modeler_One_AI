"""Write the data CSVs and the studies / data / evidence-role sections of C113 and C114 (FS-02b, UNVERIFIED).

Run from the repo root:
    uv run python docs/research/fitting-patterns/cases/C113-metformin-oct2-pgx/extraction/write_cases.py
It runs digitise.py on the ESM, writes one CSV per arm into each case's data/, each case's case.yaml (the hand-written
case_head_<case>.yaml and case_tail_<case>.yaml of this folder around the generated studies, data and evidence roles)
and each case's proposed criteria.yaml (criteria_head / criteria_tail around one exposure entry per arm).
"""

from __future__ import annotations

import csv
import importlib.util
import io
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
CASES = HERE.parents[1]
ESM_NAME = "40262_2020_896_MOESM1_ESM.pdf"
ESM = CASES / "C113-metformin-oct2-pgx" / "sources" / ESM_NAME
CASE_DIRS = {"C113": CASES / "C113-metformin-oct2-pgx", "C114": CASES / "C114-metformin-renal"}
TABLE_PAGE = {"Table S2.2.1": "8-9", "Table S5.2.1": "71", "Table S8.2.1": "91"}


def _load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _unit(title):
    m = re.search(r"\[(.+?)\]", title)
    return m.group(1) if m else "not printed"


def _fmt(v, sig=4):
    return f"{v:.{sig}g}"


def _row_fields(arm):
    cols = [c.strip() for c in arm["row"].split("|")]
    dose, route = cols[0], cols[1]
    parts = route.split(",")
    r = {"dose": dose, "route_raw": route, "n": cols[2], "men": cols[3], "age": cols[4], "weight": cols[5],
         "height": cols[6], "bmi": cols[7], "dataset": cols[-2], "reference": cols[-1]}
    if arm["table"] == "Table S8.2.1":
        r.update(ckd=cols[8], gfr=cols[9], clcr=cols[10])
    if arm["table"] == "Table S5.2.1":
        r.update(genotype=cols[8])
    r["route"] = "IV" if parts[0] == "iv" else "oral"
    if parts[0] == "iv":
        r["formulation"] = {"bolus": "intravenous bolus"}.get(parts[1], f"intravenous infusion over {parts[1]}")
        r["food"] = "not applicable (IV)"
    else:
        form = parts[1] if len(parts) > 1 else "-"
        unknown = "not determinable: the panel-to-row mapping is not stated (see design)"
        r["formulation"] = {"sol": "oral solution", "tab": "tablet", "-": "not given in the table", "?": unknown}[form]
        food = parts[2] if len(parts) > 2 else "-"
        r["food"] = {"fast": "fasted", "fed": "fed", "-": "not given in the table", "?": unknown}[food]
    return r


def _population(arm, r):
    who = "healthy adults" if arm["table"] != "Table S8.2.1" else f"patients with chronic kidney disease stage {r['ckd']}"
    if arm["table"] == "Table S5.2.1":
        who = f"healthy adults, genotype {r['genotype']}"
    bits = [f"n={r['n']}", f"men {r['men']} %", f"age {r['age']} y", f"weight {r['weight']} kg",
            f"height {r['height']} cm", f"BMI {r['bmi']}"]
    if "gfr" in r:
        bits += [f"GFR {r['gfr']}", f"CLCR {r['clcr']}"]
    return f"{who}; " + ", ".join(bits) + " (as printed; '-' = not given)"


def study_and_rows(arm, panel, case_id):
    r = _row_fields(arm)
    series = panel["series"][next(k for k in panel["series"] if k.startswith(arm["legend"]))]
    unit = _unit(panel["y_title"])
    tunit = _unit(panel["x_title"])
    n_sd = sum(1 for q in series if q["sd_upper"] is not None)
    times = [q["time_as_plotted"] for q in series]
    note = f" Note: {arm['note']}." if arm.get("note") else ""
    study = {
        "id": arm["id"],
        "design": (f"{arm['table']} (ESM p. {TABLE_PAGE[arm['table']]}) row, as printed: '{arm['row']}'. The paper's dataset "
                   f"label: {r['dataset']}. Plotted in ESM Fig {panel['figure']} ({panel['panel']}), title "
                   f"'{panel['title']}', legend '{arm['legend']}'.{note}"),
        "dose_regimen": f"{r['dose']} mg ({'table footnotes in design' if '(' in r['dose'] else 'as printed in the table'})",
        "route": r["route"],
        "formulation": r["formulation"],
        "food": r["food"],
        "population": _population(arm, r),
        "sampling": (f"digitised from ESM Fig {panel['figure']} ({panel['panel']}): {len(series)} "
                     f"{'individual (one patient)' if r['n'] == '1' else 'mean'} points, "
                     f"{_fmt(min(times))} to {_fmt(max(times))} {tunit} as plotted; see data CSV"),
        "assay_lloq": "not given in the paper or the ESM",
        "summary": "individual" if r["n"] == "1" else "mean",
        "sd": (f"error bars on {n_sd} of {len(series)} points (mean + SD read at the bar's upper end; the figure caption: "
               f"'if available ± standard deviation')" if n_sd else "no error bars in the figure"),
        "ref": {"source": ESM_NAME, "page": f"{panel['page']}; {TABLE_PAGE[arm['table']]}",
                "figure": f"ESM Fig {panel['figure']} ({panel['panel']})", "table": arm["table"]},
    }
    if r["dose"].startswith("0.00"):
        study["dose_regimen"] = f"{r['dose']} mg (table); figure title '{panel['title']}'"
    rows = []
    for q in series:
        t_plot = q["time_as_plotted"]
        t_h = t_plot / 60 if tunit == "min" else t_plot
        sd = q["sd_upper"] - q["conc"] if q["sd_upper"] is not None else None
        rows.append({
            "study_id": arm["id"], "figure": f"ESM Fig {panel['figure']} ({panel['panel']})", "esm_page": panel["page"],
            "matrix": arm["matrix"], "time_h": _fmt(t_h, 5), "time_as_plotted": _fmt(t_plot, 5), "time_unit_as_plotted": tunit,
            "conc": _fmt(q["conc"]), "conc_unit": unit, "sd": "" if sd is None else _fmt(sd, 3),
            "sd_lower_end": "" if q["sd_lower"] is None else _fmt(q["sd_lower"]),
            "x_pt": f"{q['px']:.3f}", "y_pt": f"{q['py']:.3f}", "dx_per_pt": _fmt(q["dx"], 3), "dy_per_pt": _fmt(q["dy"], 3),
            "status": "digitised UNVERIFIED"})
    data = {"file": f"{arm['id']}.csv", "study_id": arm["id"], "origin": "digitized",
            "units": f"time h (as plotted: {tunit}); concentration {unit} (y-axis label '{panel['y_title']}'); matrix {arm['matrix']}",
            "ref": {"source": ESM_NAME, "page": panel["page"], "figure": f"ESM Fig {panel['figure']} ({panel['panel']})"}}
    return study, data, rows, r["dataset"]


def csv_text(arm, panel, rows):
    xc, yc = panel["x_cal"], panel["y_cal"]
    what = "Observed values of one patient" if _row_fields(arm)["n"] == "1" else "Observed arithmetic means"
    head = [
        f"# digitised, UNVERIFIED (FS-02b, 2026-12-11). Source: sources/{ESM_NAME} (Hanke 2020 ESM, PMID 32449077),",
        f"# ESM Fig {panel['figure']} panel ({panel['panel']}), ESM page {panel['page']}: '{panel['title']}', legend '{arm['legend']}',",
        f"# y-axis '{panel['y_title']}', x-axis '{panel['x_title']}'. {what} (the figure's markers); sd is the",
        "# error bar's upper end minus the mean (sd empty: no bar drawn); sd_lower_end is the bar's lower end as drawn (log axis).",
        "# Method: the ESM figures are vector graphics; marker and tick positions are read from the PDF objects (pdfplumber),",
        "# in PDF points, origin top-left (x_pt, y_pt); mapping point -> data with pbpk_domain.digitize (two reference points per",
        "# axis). dx_per_pt / dy_per_pt: data units per PDF point at that marker.",
        (f"# calibration: x linear point {xc[0]:.3f} = {xc[1]:g} {_unit(panel['x_title'])}, point {xc[2]:.3f} = {xc[3]:g}; "
         f"y log point {yc[0]:.3f} = {yc[1]:g} {_unit(panel['y_title'])}, point {yc[2]:.3f} = {yc[3]:g} "
         f"(least squares over {len(panel['x_ticks'])} x and {len(panel['y_ticks'])} y labelled ticks; max residual "
         f"x {panel['x_resid']:.3f} pt, y {panel['y_resid']:.3f} pt)"),
    ]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return "\n".join(head) + "\n" + buf.getvalue()


def main():
    dig = _load("digitise")
    arms = _load("arms").ARMS
    panels = dig.panel_records(ESM)
    by_key = {(p["page"], p["panel"]): p for p in panels}
    out = {c: {"studies": [], "data": [], "development": [], "evaluation": []} for c in CASE_DIRS}
    for c, d in CASE_DIRS.items():
        (d / "data").mkdir(parents=True, exist_ok=True)
        for f in (d / "data").glob("*.csv"):
            f.unlink()
    used = set()
    for arm in arms:
        panel = by_key[(arm["page"], arm["panel"])]
        study, data, rows, dataset = study_and_rows(arm, panel, arm["case"])
        used.add((arm["page"], arm["panel"], next(k for k in panel["series"] if k.startswith(arm["legend"]))))
        o = out[arm["case"]]
        o["studies"].append(study)
        o["data"].append(data)
        o["development" if dataset == "training" else "evaluation"].append(arm["id"])
        (CASE_DIRS[arm["case"]] / "data" / data["file"]).write_text(csv_text(arm, panel, rows), encoding="utf-8")
    unused = [(p["page"], p["panel"], k) for p in panels for k in p["series"] if (p["page"], p["panel"], k) not in used]
    for c, d in CASE_DIRS.items():
        head = (HERE / f"case_head_{c}.yaml").read_text(encoding="utf-8")
        body = {"studies": out[c]["studies"], "data": out[c]["data"],
                "evidence_roles": {"development": out[c]["development"], "evaluation": out[c]["evaluation"]}}
        gen = yaml.safe_dump(body, sort_keys=False, allow_unicode=True, width=120)
        marker = "# --- generated by extraction/write_cases.py from extraction/arms.py and the ESM figures ---\n"
        tail = (HERE / f"case_tail_{c}.yaml").read_text(encoding="utf-8")
        (d / "case.yaml").write_text(head + marker + gen + tail, encoding="utf-8")
        # the owner's acceptance rule (2026-12-11, FS-28): |PE| < 10 % for AUC and Cmax, ratio bounds at its edges
        exposure = [{"study_id": sid, "auc_ratio": [0.9, 1.1], "cmax_ratio": [0.9, 1.1], "pe_limit_pct": 10}
                    for sid in [st["id"] for st in out[c]["studies"]]]
        crit = (HERE / f"criteria_head_{c}.yaml").read_text(encoding="utf-8")
        crit += yaml.safe_dump({"exposure": exposure}, sort_keys=False, width=120, default_flow_style=None)
        crit += (HERE / f"criteria_tail_{c}.yaml").read_text(encoding="utf-8")
        (d / "criteria.yaml").write_text(crit, encoding="utf-8")
        print(c, len(out[c]["studies"]), "arms;", len(out[c]["development"]), "development,", len(out[c]["evaluation"]), "evaluation")
    print("panel series not used:", unused)


if __name__ == "__main__":
    main()
