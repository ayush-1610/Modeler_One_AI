"""Check a validation project's run end to end against its expected results (`expected/expected.json`): what the Data
room read and decided, what Start was drafted with, whether Inputs became ready, what the plan and the signed MAP hold,
and how each campaign stage ended. Read-only: it reads the platform's stores and changes nothing.

On the server (the read root is where the platform keeps projects and campaigns):

    uv run python validation/check_project.py --project <project id> \\
        --expected validation/projects/01-metformin-vbe/expected/expected.json [--root ~/modeler-data/read-root]

Each line is PASS (as expected), DIFF (read, but not as expected: look at it), MISSING (expected, not found) or
NOT REACHED (the step was not done yet, e.g. no MAP signed). A DIFF is a finding for a person to judge, never a
verdict on PBPK: the campaign lines are expectations until a first approved run becomes the baseline.
The values of the room (the concentrations, PK parameters, BE ratios, dissolution means) are scored by the value
scorer with `expected/value_key.xlsx` (see the project's EXPECTED_RESULTS.md); this checker covers the rest.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PASS, DIFF, MISSING, NOT_REACHED, INFO = "PASS", "DIFF", "MISSING", "NOT REACHED", "INFO"


@dataclass
class Line:
    stage: str
    item: str
    verdict: str
    expected: str
    got: str


def key(text: Any) -> str:
    """Names compared loosely: case, spaces and punctuation aside."""
    return re.sub(r"[^a-z0-9]+", "", str(text).lower())


def close(a: float | None, b: float | None, tol: float) -> bool:
    return a is not None and b is not None and abs(a - b) <= tol


class Checker:
    def __init__(self, expected: dict, root: Path, tenant: str | None, project: str):
        from modeler_project import FileProjectStore, Workspace

        self.e = expected
        self.root = root
        self.project = project
        self.tenant = tenant or self._tenant()
        self.ws = Workspace(FileProjectStore(root), self.tenant, project)
        self.lines: list[Line] = []

    def _tenant(self) -> str:
        for t in sorted(self.root.iterdir()):
            if (t / "projects" / self.project).is_dir():
                return t.name
        sys.exit(f"no project {self.project!r} under {self.root} (is --root the platform's read root?)")

    def add(self, stage: str, item: str, verdict: str, expected: Any, got: Any) -> None:
        self.lines.append(Line(stage, item, verdict, str(expected), str(got)))

    def same(self, stage: str, item: str, expected: Any, got: Any, ok: bool | None = None) -> None:
        if got is None or got == "" or got == []:
            self.add(stage, item, MISSING, expected, "—")
            return
        self.add(stage, item, PASS if (ok if ok is not None else key(expected) == key(got)) else DIFF, expected, got)

    # --- the Data room ----------------------------------------------------------------------------------------------

    def dataroom(self) -> None:
        from modeler_project.dataroom import DataRoomStore, room_view

        e = self.e.get("dataroom", {})
        store = DataRoomStore(self.ws)
        if not store.available or not store.files():
            self.add("Data room", "the delivery", NOT_REACHED, "uploaded and read", "no Data room files")
            return
        view = room_view(store)
        S = "Data room"
        files = e.get("files", {})
        if files:
            read = [f for f in view.files if f.state in ("read", "partly_read")]
            self.same(S, "files delivered", files.get("count"), len(view.files), len(view.files) == files.get("count"))
            if "read" in files:
                self.same(S, "files read", files["read"], len(read), len(read) == files["read"])
            for name in files.get("unsupported", []):
                f = next((f for f in view.files if f.path.endswith(name)), None)
                self.same(S, f"unsupported on purpose: {name}", "unsupported", f.state if f else None,
                          bool(f) and f.state == "unsupported")
            for name in files.get("needs_ocr", []):
                f = next((f for f in view.files if f.path.endswith(name)), None)
                self.same(S, f"read by OCR: {name}", "OCR pages", list(f.ocr_pages) if f else None, bool(f and f.ocr_pages))
        q = e.get("question", {})
        card = view.question
        if q and card is None:
            self.add(S, "question card", MISSING, "drafted", "no card")
        elif q:
            got = {key(p.name): p.role for p in card.products}
            for name, role in q.get("products", []):
                match = next((r for n, r in got.items() if key(name) in n or n in key(name)), None)
                self.same(S, f"product {name}", role, match, match == role)
            if "regulator" in q:
                self.same(S, "regulator", q["regulator"], card.regulator,
                          bool(card.regulator) and key(q["regulator"]) in key(card.regulator))
            self.same(S, "card confirmed by a person", True, view.question_confirmed, view.question_confirmed)
        if q.get("application_choice"):
            d = next((d for d in view.decisions if d.id == "applications"), None)
            self.same(S, "applications decision suggested", q["application_choice"], d.suggested if d else None,
                      bool(d) and key(q["application_choice"]) == key(d.suggested))
        for es in e.get("studies", []):
            self._study(view, es)
        dis = e.get("dissolution", {})
        if dis:
            self.same(S, "dissolution profiles", dis.get("profiles"), len(view.dissolution),
                      len(view.dissolution) == dis.get("profiles"))
            for medium, ph in (dis.get("medium_by_convention") or {}).items():
                v = next((d for d in view.dissolution if key(medium) in key(d.medium)), None)
                self.same(S, f"'{medium}' pH by convention", ph, (v.ph_convention or v.ph) if v else None,
                          bool(v) and close(v.ph_convention or v.ph, ph, 0.05))
        sub = e.get("substance", {})
        names = {"mw_base": ("substance.mw",), "mw_salt": ("substance.mw",), "pka": ("substance.pka",),
                 "logp": ("substance.logp", "substance.log_p", "substance.lipophilicity"), "fu": ("substance.fu", "adme.fu")}
        values = [*view.substance, *view.adme]
        for k, want in sub.items():
            found = [v.value for v in values if any(v.key.startswith(p) for p in names.get(k, (f"substance.{k}",)))
                     and isinstance(v.value, (int, float))]
            ok = any(close(float(x), float(want), max(abs(float(want)) * 0.01, 0.005)) for x in found)
            self.same(S, f"substance {k}", want, found or None, ok)
        codes = {p.code for p in view.problems} | {p.code for s in view.studies for p in getattr(s, "problems", ())}
        for want in e.get("problems_expected", []):
            code = want.split()[0] if want.split()[0].isupper() else None
            if code:
                self.same(S, f"problem {code}", "raised", "raised" if code in codes else None, code in codes)
            else:
                self.add(S, f"to look at: {want}", INFO, "on the page", "check by eye")
        titles = " | ".join(r.title for r in view.requests if r.status == "open")
        for want in e.get("requests_expected", []):
            words = [w for w in re.findall(r"[a-z]{4,}", want.lower()) if w not in ("with", "reference")][:2]
            ok = all(w in titles.lower() for w in words)
            self.same(S, f"data request: {want}", "open", "open" if ok else None, ok)
        self._send(store, view, e)

    def _study(self, view: Any, es: dict) -> None:
        S = f"Data room {es['id']}"
        study = next((s for s in view.studies if key(es["id"]) in key(s.study_id)), None)
        if study is None:
            self.add(S, "study found", MISSING, es["id"], [s.study_id for s in view.studies])
            return
        self.add(S, "study found", PASS, es["id"], study.study_id)
        for trt, role in es.get("arms", []):
            arm = next((a for a in study.arms if key(a.treatment) == key(trt)), None)
            self.same(S, f"arm {trt}", role, arm.role if arm else None, bool(arm) and key(arm.role) == key(role))
        sets = {s.name: len(s.subjects) for s in study.sets}
        for name, n in es.get("sets", {}).items():
            self.same(S, f"set {name}", n, sets.get(name), sets.get(name) == n)
        for subj, why in es.get("excluded", {}).items():
            got = next((v for k, v in study.excluded.items() if key(k).lstrip("0") == key(subj).lstrip("0")), None)
            self.same(S, f"subject {subj} out of the modeling set", why, got, got is not None)
        if es.get("analyte"):
            self.same(S, "analyte", es["analyte"], study.analyte or None,
                      bool(study.analyte) and key(es["analyte"]) in key(study.analyte))
        rep = es.get("nca_reproduction")
        if rep:
            r = study.nca_reproduction
            if r is None:
                self.add(S, "client's NCA reproduced", MISSING, "compared", "no reproduction")
            else:
                want = rep.get("settings", {})
                for k, v in want.items():
                    got = getattr(r.settings, k, None)
                    self.same(S, f"client's NCA setting {k}", v, got, bool(got) and key(v) in key(got))
                n = len(rep.get("not_reproduced", []))
                self.same(S, "client's NCA values not reproduced", n, r.differ + r.investigate, r.differ + r.investigate == n)
        for metric, want in (es.get("be_by_code") or {}).items():
            m = {"Cmax": "cmax", "AUC0-t": "auc_t", "AUC0-inf": "auc_inf"}.get(metric, metric)
            be = next((b for b in study.be if b.metric == m and b.source == "ours"), None)
            if be is None:
                self.add(S, f"BE {metric} by code", MISSING, want["gmr"], "—")
                continue
            ok = close(be.gmr_percent, want["gmr"], 0.5) and close(be.ci_low_percent, want["ci"][0], 0.5) \
                and close(be.ci_high_percent, want["ci"][1], 0.5)
            self.same(S, f"BE {metric} by code (GMR, 90 % CI)", f"{want['gmr']} [{want['ci'][0]}, {want['ci'][1]}]",
                      f"{be.gmr_percent:.2f} [{be.ci_low_percent:.2f}, {be.ci_high_percent:.2f}]", ok)
        card = es.get("dose_card")
        if card and card.get("free_base_mg") is not None:
            dc = view.dose_card
            self.same(S, "dose as free base (mg)", card["free_base_mg"], dc.dose_as_base_mg if dc else None,
                      bool(dc) and close(dc.dose_as_base_mg, card["free_base_mg"], 0.5))

    def _send(self, store: Any, view: Any, e: dict) -> None:
        sends = store.publications()
        if not sends:
            self.add("Data room", "sent to the model", NOT_REACHED, "sent (signed)", "not sent yet")
            return
        self.add("Data room", "sent to the model", PASS, "sent (signed)", f"{len(sends)} send(s), last {sends[-1].get('id')}")

    # --- Start, Inputs, plan, MAP, campaign -------------------------------------------------------------------------

    def start(self) -> None:
        from modeler_project.artifacts import ArtifactKind
        from modeler_project.brief import ProjectBrief

        e = self.e.get("start", {})
        version = self.ws.latest(ArtifactKind.BRIEF, "main")
        if version is None:
            self.add("Start", "the brief", NOT_REACHED, "drafted", "no brief")
            return
        brief = ProjectBrief.from_content(version.content)
        for path in ("qoi.applications", "proj.agencies", "scope.formulation_types"):
            if path not in e:
                continue
            got = brief.value(path) or []
            got_codes = {key(str(x).split(" ", 1)[0]) for x in got} | {key(x) for x in got}
            want = e[path]
            ok = all(key(str(w).split(" ", 1)[0]) in got_codes or key(w) in got_codes for w in want)
            self.same("Start", path, want, got, ok)

    def inputs(self) -> None:
        from modeler_project.artifacts import ArtifactKind

        version = self.ws.latest(ArtifactKind.READINESS, "main")
        if version is None:
            self.add("Inputs", "readiness", NOT_REACHED, "ready", "not assembled yet")
            return
        content = version.content
        failing = [c["check"] for c in content.get("checks", []) if not c.get("ok")]
        self.same("Inputs", "ready to plan", True, content.get("ready"), bool(content.get("ready")))
        if failing:
            self.add("Inputs", "checks still failing", INFO, "none", "; ".join(failing))

    def plan(self) -> None:
        from modeler_project.plan import current

        e = self.e.get("plan", {})
        _version, plan = current(self.ws)
        if plan is None:
            self.add("Review & sign", "the plan", NOT_REACHED, "built", "no plan")
            return
        st = plan.structure
        pinned = [a.template for a in st.applications]
        for t in e.get("applications_pinned", []):
            self.same("Review & sign", f"application pinned: {t}", t, pinned, t in pinned)
        if "food_effect_in_question" in e:
            self.same("Review & sign", "food effect in question", e["food_effect_in_question"], st.food_effect_in_question,
                      st.food_effect_in_question == e["food_effect_in_question"])
        from modeler_project.map_artifact import latest_map

        latest = latest_map(self.ws)
        if latest is None:
            self.add("Review & sign", "MAP signed", NOT_REACHED, "signed", "no MAP")
            return
        _v, artifact = latest
        self.same("Review & sign", "MAP signed", True, artifact.signed, bool(artifact.signed))
        doc = artifact.map
        limits = " | ".join([*doc.get("split_limitations", []), *doc.get("limitations", [])]) if isinstance(doc, dict) else ""
        for want in e.get("limitations_contain", []):
            self.same("Review & sign", f"MAP limitation: {want}", "listed", "listed" if key(want) in key(limits) else None,
                      key(want) in key(limits))

    def campaign(self) -> None:
        path = self.root / self.tenant / "campaigns.json"
        rows = json.loads(path.read_text()).get("campaigns", []) if path.exists() else []
        mine = [c for c in rows if c.get("project") == self.project]
        if not mine:
            self.add("Campaign", "a campaign", NOT_REACHED, "run on PK-Sim", "no campaign for this project")
            return
        c = mine[-1]
        engine = (c.get("engine") or {}).get("kind", "")
        self.add("Campaign", "engine", INFO, "PK-Sim", engine or "not recorded")
        stages = {s["stage"]: s for s in c.get("stages", [])}
        for stage, want in self.e.get("campaign", {}).get("stages", {}).items():
            s = stages.get(stage)
            if s is None:
                self.add("Campaign", stage, NOT_REACHED, want, "not run")
                continue
            status = s.get("status", "")
            w = want.lower()
            ok = ("pass" in w and status in ("PASSED", "ACCEPTED")) or ("not achievable" in w and status in ("SKIPPED", "NOT_ACHIEVABLE")) \
                or ("escalat" in w and status == "ESCALATED") or ("runs" in w and status in ("PASSED", "ACCEPTED"))
            self.add("Campaign", stage, PASS if ok else DIFF, want, status)

    def run(self) -> list[Line]:
        self.dataroom()
        self.start()
        self.inputs()
        self.plan()
        self.campaign()
        return self.lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--project", required=True, help="the platform's project id (from its address)")
    parser.add_argument("--expected", required=True, type=Path)
    parser.add_argument("--root", type=Path, default=Path(os.environ.get("MODELER_READ_ROOT", "~/modeler-data/read-root")).expanduser())
    parser.add_argument("--tenant")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    lines = Checker(json.loads(args.expected.read_text()), args.root.expanduser(), args.tenant, args.project).run()
    if args.json:
        print(json.dumps([line.__dict__ for line in lines], indent=1, ensure_ascii=False))
    else:
        width = max(len(f"{line.stage}: {line.item}") for line in lines)
        for line in lines:
            print(f"{line.verdict:12s} {(line.stage + ': ' + line.item):<{width}}  expected {line.expected[:60]}  got {line.got[:70]}")
    counts = {v: sum(1 for line in lines if line.verdict == v) for v in (PASS, DIFF, MISSING, NOT_REACHED, INFO)}
    print("\n" + "  ".join(f"{k}: {n}" for k, n in counts.items()))
    return 1 if counts[DIFF] or counts[MISSING] else 0


if __name__ == "__main__":
    raise SystemExit(main())
