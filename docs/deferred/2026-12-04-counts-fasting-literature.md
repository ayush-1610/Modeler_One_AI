# Deferred: counts, fasting key, paper notes (2026-12-04)

The work itself (the owner's three decisions of 2026-12-04, plan `docs/plans/2026-12-04-counts-fasting-literature.md`) is
merged to `main` (fabe9499). None of the items below blocks the end-to-end flow (upload → Data room → Send → Inputs →
MAP → snapshots → campaign → results). The count flags are Needs-you checks, not blocks on sending.

| # | What | Where | Next step | Size |
|---|------|-------|-----------|------|
| 1 | Re-scored baselines not recorded. The 2026-12-04 `--show` gave in-house 48/60, claude-demo 58/60, 12-04 free 44/60. claude-demo still scores `study.fasting` "overnight fast" WRONG, though `main`'s scorer accepts it, so the server was probably not on `main` (check: `grep -c ALSO_RIGHT ~/Modeler_One_AI/packages/project-model/src/modeler_project/dataroom/synthetic.py`). Two rows at 0/60 are command errors: the `again-*` glob ran relative to home, and `20261129T070902Z-free` is probably not that folder's name. | `deploy/dev/calibrate_dataroom.py --show` | Owner: confirm the deploy; re-run with `ls $C` names and `$C/20261204T054730Z-free/again-*`. Then record the rows in CHANGELOG (calibration key entry), CONTINUATION §4 and the progress page. | S |
| 2 | `--show` on a folder that does not exist prints "0 of 60" instead of stopping. | `deploy/dev/calibrate_dataroom.py` ~161 | Exit with a message when the folder has no `report.json` and no `run/`. Test in `services/api/tests/test_calibrate_dataroom.py`. | XS |
| 3 | The calibration key expects `excluded_subjects` 4.0 (a count); by decision 1 the room keeps a subject list, so it is always MISSING. | `synthetic.py` key | Owner: should the key be the subject list ["4"]? | XS |
| 4 | The scorer keeps a sentence-final period: "Overnight fast." scores WRONG. The owner ruled out loosening word matching in general. | `synthetic.py` `words()` ~357 | Owner decision. | XS |
| 5 | Should the paper note ("a published source reports X") reach the CPF evidence note? Today it is on the room value and the Inputs row only. | `assemble.py`, CPF evidence | Owner decision. | M |
| 6 | A paper's study facts still reach the client's study view (pre-existing): a paper's excluded "3, 5" drops those subjects from the completed set. | `assemble.py` study_view | Owner decision; then skip `paper_files` facts for client studies. | S |
| 7 | A conflict among papers alone still raises a Needs-you conflict. | `layout.py` NEEDS_YOU | Owner decision (keep or note). | XS |
| 8 | pKa: a client metabolite's pKa makes its own `phys.pka.base.N` row for the drug; a paper's pKa row (client states none) is labelled "sponsor" (both pre-existing). | `assemble.py` `_pka_rows` | Keep `_NOT_THE_DRUG` subjects out of the drug's rows; label papers' rows "literature". | S |
| 9 | Rare subject-list readings: "2 (case 3, case 7)" reads subject 2 (silent); "2 (P2)", "(V2)", "(Day1)" read as IDs (flagged, not in the data); "two or three subjects withdrew" no longer flagged (nothing read); "03, 05 (vomiting)" flags subject 5 only; the not-known check runs in `study_view` only. | `clinical.py` `_names_a_subject`, `subjects_in`; `flags.py` | One test each, then the smallest fix. | S |
| 10 | `count_in` uses two regexes for numbers (`_COUNT_NUMBER` beside `_NUMBER`). | `extract.py` ~417 | Tidy only. | XS |

Only the owner: item 1's deploy check and re-run; decisions 3–7. When end-to-end testing is done, turn the
authenticator back on: `ssh -t adt-server 'bash ~/Modeler_One_AI/deploy/server/keycloak.sh authenticator on'`.
