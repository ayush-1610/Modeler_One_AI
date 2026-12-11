# Reading checklists

What a complete reading of each document type gives (spec `docs/plans/2026-12-10-reproducible-complete-reading.md`
§5.3; plan `docs/plans/2026-12-11-reproducible-complete-reading-plan.md` T75 and T88). A client file is read once
against the checklist of its document type(s) and the reading is frozen; these files decide what "complete" means.

## Governance
- **Science content.** A change here changes what every new reading asks. It is made only with the owner's explicit
  approval, recorded in `CHANGELOG.md` (what, why, impact).
- **UNVERIFIED** until the SME has reviewed the set; `set.yaml` says so (`status`).
- **Bump the version** in `set.yaml` on every change to any `.yaml` file here, and record the new content hash in
  `packages/project-model/tests/test_dataroom_reading_checklists.py` (`CONTENT_SHA256`). The version is part of the
  reading key, so a frozen reading is never reused against a different checklist.
- **Not locked at first** (spec §7); it may be locked once the SME has reviewed it.
- **Added items are read additively**: a new item is read on its own and added as a new reading version; existing facts
  stay untouched, and projects take it at their next send. A removed item hides nothing already read (spec §5.3).

## Files
- `set.yaml`: the version, the status, and the checklists in order.
- One file per document type (its `doc_type` is its own name, a `DocType` of `modeler_project.dataroom.doc_types`).
  `extends: <type>` takes every item of another checklist first (the full CSR asks all the synopsis asks).
  A document type with no file here gets the open pass only.

## An item
| key | meaning |
|---|---|
| `id` | the question's name. The same id in two files is the same question: `field`, `description`, `form`, `group` and `code_reads` must be the same; only `required` and `labels` may differ |
| `field` | the fact's key in the room's vocabulary (`modeler_intake.room_specs.FIELDS`), or `table:<TableKind>` |
| `description` | what to look for, said to the reader |
| `required` | read twice (a second, independent reading must agree) and, when the file lacks it, flagged for a person |
| `form` | `number_unit`, `subjects` (a set of subject numbers), `text`, or `table` (answered by a table description, whose kind is the field's `table:<kind>`, or `be_statistics` for `study.be_result`) |
| `group` | the items of one group are asked in one call |
| `labels` | what files typically write it under: hints to the reader, and the row labels code reads (`code_reads`) |
| `code_reads` | code may read it (T76); what code does not answer is asked |

Every item asks for every value the file gives, each as written with its quote. When a file of several types is read,
each id is asked once: required when any of its types requires it, with every type's labels.
