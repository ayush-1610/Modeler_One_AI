# Reproducible, complete reading of a client delivery (design, 2026-12-10)

Status: **approved by the owner, 2026-12-11** (brainstormed in the T66 chat, 2026-12-10; builder check done, owner's
D-15 answer added 2026-12-11). Nothing here is built.
Priority: the owner's first priority, before the fitting strategist and before T30.

## 1. Intent and why

A client sends a delivery; the Data room reads it and the model is built from what it read. Today the same files can
give different facts on different runs: T19 (2026-12-09) and T66 (2026-12-10) read the **same** CSR synopsis; T19's
reader took 20 facts from it, T66's took 11 and missed "PK population 22" and "Subject 007 … excluded", so the analysis
set, the BE and the VBE's observed BE came out wrong, and the dose reached PK-Sim as 500 mg instead of 389.9 mg
(`validation/walkthroughs/2026-12-10-project-1-reality-check.md`). Earlier fixes (T36, T25) "held" only on runs where
the reader happened to read the fact.

The owner's requirement, in his words: whatever was found in the first run must be found in every run; **everything
must come in one run, with no missing part**. A client who re-runs the same data, or a modeller who rebuilds the model,
must get the same inputs every time. Without this no model result can be trusted or defended to a regulator.

Why it varies today (findings, with file references in the T66 report and the 2026-12-10 code map):
1. **The reader is a language model, and its answers are not repeatable**, even at temperature 0 (provider batching
   and floating-point effects; documented for extraction tasks). Each run that reads a file again may differ.
2. **Earlier readings are reused only under an exact match** of tenant, file, **path**, question card, triage topics,
   model and prompt (`pm/dataroom/answer_cache.py:57-76`). The same file dropped another way, or under another
   question card, is read again.
3. **The reading depends on the question.** The extractor's task carries the question card, the card's checklist, the
   triage topics (which choose the vocabulary and the focus pages) and the path (`ag/dataroom/stages.py:705-818`), so a
   different question changes what is read from the same file.
4. **Two independent readers.** The extractor (A8) and the five slot agents read the same files separately; the dose
   card, clinical sets and the send read A8's facts, the slot review reads the slot agents' (`pm/dataroom/publish.py:1099`).
   They can disagree (T66: the slot agents had 389.93 mg, A8 had no salt).
5. **Nothing checks completeness.** A8's `not_found` is never read; there is no per-document-type list of what a CSR
   or a drug substance summary must give; when a fact is missing, code falls back silently (`clinical.py:948-951`,
   `assemble.py:2159-2164`).

## 2. Goals, non-goals, anti-goals

Goals
- **G1 Same file, same facts.** A file's content (its bytes) read once gives a frozen reading; every later use of that
  content in the tenant (a rerun, a new project, a zip or loose files, another question) uses exactly that reading,
  with zero model calls.
- **G2 Complete in one run.** For each document type, every fact on its reading checklist is either read (value,
  unit, quote, position) or explicitly recorded as "not in this file" after a focused search. Required facts are read
  twice and must agree.
- **G3 Missing is loud.** A fact the model needs that no file gives is shown as "missing from the delivery" (a data
  request or a person's entry) and blocks the send when required. No code path falls back silently.
- **G4 One reader, one fact store.** Every screen (room sections, dose card, slot map, Inputs) and the send read the
  same facts.
- **G5 Re-read only on purpose.** A new reader version (prompt, model, checklist) never replaces a frozen reading by
  itself; a person re-reads, sees what changed (added / removed / changed facts) and accepts it.
- **G6 Proven on both upload routes.** A Data room fix counts as done only when validation projects 1–5 pass uploaded
  as the zip and as loose files.

Non-goals
- Fitting, the MAP, the campaign (the fitting strategist is the second priority, designed separately).
- Choosing the agents' models (Admin → Models stays as it is); prompt wording beyond what the checklist reading needs.
- The CDISC path (already read by code) and the Delivery (Inputs) intake path.
- A UI redesign; the room only gains the reading's status, "not in this file", "readings disagree" and the re-read diff.

Anti-goals (would make this a failure even if it works)
- A silent fallback anywhere (a default value, "the first fact found", the as-written dose when a conversion fails).
- A reading that changes because the question, the path, the project or the model changed.
- A reading silently replaced (a later run overwriting an earlier one).
- Sharing one tenant's file readings with another tenant.
- Averaging or picking between disagreeing values in code.

## 3. Constraints

- 21 CFR Part 11: a frozen reading is an immutable record (who/which reader/when); a person's correction is an
  appended, audited, signed-where-required change, never an edit in place.
- Locked files (`docs/architecture/locked-files.json`): the requirement templates, the slot catalog and metadata,
  `parameters/registry.yaml`, `modeler_project/store.py` change only with the owner's approval in their own PR. This
  design reads from them; if storage must change in `store.py`, that is one owner-approved PR.
- Science content (what a document type must give) is UNVERIFIED until the SME reviews it; checklists are versioned
  data files, owner-approved, marked UNVERIFIED, bumped on change.
- Cost and time: the first reading may cost about 2–3× today's tokens and take roughly 15–20 min for project 1 (today
  ~8 min); rereads cost nothing. The estimate is shown before the run (T66 R-05).
- Tenancy: readings stay per tenant (today's cache already is).

## 4. Approaches (the owner chose the combination, 2026-12-10)

| Approach | How | Trade-off |
|---|---|---|
| 1. Checklist reading | per document type, a list of the facts the room needs; each asked explicitly; an open pass for the rest; "not in this file" recorded | strongest guarantee for what we know we need; ~30–60 small model calls per file, once |
| 2. Read several times and merge | the current extractor 3× (or two models), union, disagreements to a person | little to build; random misses rare; no definition of complete; 3× cost |
| 3. Code reads first | parsers for tables, "label \| value" lines, MW pairs | perfectly repeatable where it applies; brittle per layout; endless if it is the whole answer |

**Chosen (owner, 2026-12-10): 1 as the backbone, 3 for what code reads reliably, 2 only as a second, agreeing reading
of the required facts** — inside a read-once, frozen reading (G1, owner's answer: "reuse the frozen reading").

## 5. The design (decided)

### 5.1 The frozen file reading
- **Key:** tenant + the file's content sha256 + the reading's version (`reader_version` = checklist set version +
  reading prompt version + line-reader version). **Not** the path, the project, the question card, the triage, the
  model. (The model that read it is recorded, not keyed.)
- **Context-free:** the reading of a file must not depend on the question or the project. What the question needs is
  chosen afterwards, in code, from the frozen facts. (This is the change that makes G1 possible.)
- **Content:** document type(s); facts (key, value as written, unit, quote, part, line, cell, how read: code / reader /
  second reading); tables (as today's `TableDescription`, positions only); per checklist item a status: `read`,
  `not_in_file` (with the parts searched), `readings_disagree` (both values and quotes), `unreadable` (e.g. OCR);
  the reader identity (models, versions), timestamps, cost.
- **Positions, not paths:** facts point to part/line/cell; the project maps its file path to the content hash, so a
  reading is valid under any path or upload route.
- **Storage:** per tenant, immutable, one record per (content hash, reader_version), e.g.
  `<root>/<tenant>/readings/<sha256>/<reader_version>.json`; corrections in an append-only file beside it
  (`corrections.jsonl`: who, when, why, the fact before and after, signature when the change is to a value the model
  uses). A project records which reading version it uses.
- **Reuse:** any run, any project of the tenant, uses the newest *accepted* reading of that content; no model call.
- **Re-read on purpose (G5):** when a newer `reader_version` exists, the room offers "Re-read with the new reader";
  the new reading is stored beside the old one; the room shows the difference (facts added, removed, changed, statuses
  changed); a person accepts it for the project (audited) or keeps the old one. Never automatic.
- **Two kinds of change, two scopes (my call):**
  - A **reading correction** says the reader got the file wrong ("the file says 22, not 24"). It is stored with the
    file's reading as a new reading version (tenant-wide), and like a re-read it reaches another project only when
    a person there accepts it; a project that was sent or signed never changes underneath.
  - A **project choice** (which file's solubility to use, which elimination scenario, the dose basis, a slot-review
    pick between sources) is a modelling decision, stored per project as today (`decisions.jsonl`, `entered.jsonl`).
    It never changes the reading.
  - The reproducibility hash covers the reading versions a project uses plus its choices.

### 5.2 Document types
- A file gets one or more document types before reading: CSR / CSR synopsis, protocol / protocol synopsis,
  bioanalytical report, drug substance summary (CMC 3.2.S), drug product composition (Q1/Q2), certificate of analysis,
  dissolution report, NCA output, concentration listing, demographics listing, label / SmPC, literature paper, proposal
  / technical request, cover e-mail, other.
- Types come from code first (`modeler_intake/source/roles.py` already classifies documents at parse time and is not
  used by the room today) and A7's triage second; a disagreement is recorded, both types' checklists apply.
- "Other" is read with the open pass only (no checklist), and flagged so a person can type it.

### 5.3 Reading checklists (per document type)
- Versioned data files (one per document type), owner-approved, UNVERIFIED for the SME, not locked at first. Each
  item: the fact key (the room's existing `FIELDS` vocabulary, `room_specs.py:33-75`), a description, `required`
  (yes/no), the expected form (number + unit, subject list, text, table), typical labels (hints), and whether code can
  read it.
- **A checklist that gains items (my call):** the new items are read on their own and added to the reading as a new,
  additive reading version (existing facts untouched); projects take it at their next send, never retroactively. A
  removed item hides nothing that was read.
- Built from what exists: the requirement drafts' `room_fields`, the slot catalog (44 slots), the A–D checklist, and
  the validation projects' value keys (what a correct reading must contain). Example, CSR synopsis (required unless
  noted): study id, design, periods/sequences, n planned/dosed/completed, withdrawals (subject + reason), exclusions from
  the analysis (subject + reason, vomiting included), statistical / PK population (n and subjects), dose as written
  with salt, fasting and meals, analyte, matrix, LLOQ, BE results table, PK results table (not required), deviations
  (not required).

### 5.4 Reading one file (in one run)
1. **Code readers first** (deterministic, repeatable): tables (existing `read_table`), "label | value" rows from PDF and
   Word tables (e.g. "PK population | 22 subjects …"), molecular-weight pairs and salt forms ("165.62 g/mol
   (hydrochloride); 129.16 g/mol (free base)", also when the form word wraps to the next line), units. They fill
   checklist items with quotes and positions.
2. **Checklist reading:** for every checklist item code did not fill, the reader is asked explicitly (related items
   grouped in one call, e.g. "disposition"), with today's tools (outline, read lines, search). The answer for each item
   is a value with its quote, or "not in this file" with where it looked.
3. **Second reading of required items:** an independent ask for every required item (a separate conversation with the
   items in another order and phrasing; a second model when configured). Values must agree after normalisation; if
   not, the item is `readings_disagree` with both values and quotes, for a person.
4. **Open pass:** "anything else of PK / biopharmaceutical relevance not in the list" (today's A8 task, context-free),
   for facts outside the checklist.
5. **Code checks** (existing `check_fact`) on every fact; a refused fact is asked once more with the problem; still
   refused → `unreadable` with the reason.
6. The result is frozen (5.1).

### 5.5 Completeness across the delivery (G3)
- After all files are read, code assembles the project's facts from the frozen readings (choosing among files by the
  existing rules), then checks every fact the project needs (from the question's context of use, the requirement
  drafts and the slot catalog's required slots) against them.
- A needed fact no file gives → "missing from the delivery": a data request, a literature value or a person's entry —
  never a default. A required one blocks the send with a plain message.
- Every silent fallback in the room's code is replaced by an explicit state (first instances: T68 statistical set,
  T69 salt dose, T71 one writer).

### 5.6 One reader, one fact store (G4)
- The slot agents stop reading raw files independently: the slot catalog's items become checklist items of the
  relevant document types, so their values are in the frozen readings; the slot map, the dose card, clinical sets and
  the send all read the same facts. The salt-to-base rule runs once, in code, on those facts.
- The public-source verifier (PubChem, A2) stays: it checks frozen facts, it does not replace them.
- A person's pick in the slot review is a project choice (5.1), so there is one writer per value (T71).
- **Which slot values fold in, and how (my call):** "the same inputs every time" covers everything the model receives.
  - A slot that is one fact in one file → read from the frozen reading.
  - A slot derived from several facts (salt-to-base: an MW from one file, a dose from another; the elimination
    scenarios' fm/fe remainder) → computed in code from frozen facts, using the rules the owner already approved
    (the slot agents' salt rule, 2026-12-08; `elimination-scenarios-0.1`). No new science rule is invented here; a
    slot with no approved rule keeps its slot agent, but that agent reads only frozen facts and its answer is frozen
    the same way (key: the facts' hashes + its version).
  - A literature or public value (A2 search, PubChem) → frozen per lookup (query + source + version); a person accepts
    it; reruns reuse it.
  - A PK-Sim default is already deterministic and stays as it is.

### 5.7 Files withheld until the MAP is signed (D-15; owner's answer 2026-12-11: "read, keep hidden")
- **Read like any other file.** A withheld file is read in the same run, by the same steps, and its reading is frozen
  tenant-wide (5.1). Reading is not showing: withholding is a property of the project, not of the file's reading. This
  is how A8 already works today; T47 kept only the slot agents away from withheld files.
- **Hidden by the existing rule.** What a project withholds stays decided by the one rule every view follows
  (`modeler_project.blinded_sources.BlindedSources`, applied by `modeler_project/dataroom/withheld.py` and at the send by
  `dataroom.publish`). No second list. That rule now filters facts taken from frozen readings: every value resting on a
  withheld file stays out of the sections, the dose card, the slot map, the slot review, the Inputs and the send.
- **Completeness without a leak.** A needed fact that only a withheld file gives counts as present and shows as
  "withheld until the MAP is signed", with no value, quote or position. It is not "missing from the delivery" and raises
  no data request. This is the existing rule's "a requirement that a withheld file satisfied keeps its coverage, without
  its chips or words".
- **After the signature.** When the MAP is signed the facts appear at once from the frozen reading, with no new model
  call, so the values seen after the signature are exactly the values read before it.
- **Corrections and re-reads stay hidden too (my call).** A reading correction or a re-read of a withheld file, made in
  another project where the file is not withheld, is offered to this project only after its MAP is signed. Accepting
  it means seeing its diff, and the diff shows values.
- **Slot fold-in (5.6).** Once the slot values come from frozen readings, the same view rule removes the withheld
  files' facts from what the slot map and the slot review show. A derived value (code rule or a remaining slot agent)
  is computed before the signature only from facts the project may show, so nothing withheld reaches it through a
  derivation. After the signature it is computed again with all the facts. The derived value is keyed by its input
  facts (5.6), so it is a new frozen value, and the change is shown.

### 5.8 Proving it (G6)
- **Reproducibility test:** project 1 through the room by three routes (zip + Context, loose files + Proposal, a new
  project with the same files): the second and third runs make zero model calls and give identical facts (same hash).
- **First-read stability test (the finish line; my pick, for the owner's approval with this doc):** project 1's first
  reading done 5 times with the frozen store bypassed. The work is done when, in each of the 5 readings, every required
  checklist item is either read with the value the value key holds, or flagged for a person (`readings_disagree`, or
  `not_in_file` where the key says the file lacks it). No required item may be silently missing, and no wrong value may
  stand as read. A required item flagged in some readings and read in others is allowed but counted; more than one such
  item across the 5 readings is a design defect to fix before done. Any wrong value that stands as read, or any required
  item missing without a flag, is a failure. Run before the change is called done, and again whenever the reader
  version changes. The stricter line ("all 5 readings identical") was considered and not taken: it measures the
  model's randomness rather than what the modeller is given. The frozen reading (5.1) already makes every reuse identical.
- **Completeness test:** validation projects 1–5 scored against their value keys, with the scorer extended from tables
  to quoted facts (`pm/scoring.py`, today tables only); every value-key fact found with the right value, or recorded
  `not_in_file` where the key says the delivery lacks it (e.g. B:P ratio).
- **CI:** recorded readings for validation projects 1–5 committed as fixtures; every Data room PR builds the room from
  them by both upload routes and runs the checks above without a model. A scheduled live run re-reads with the current
  reader and reports differences.

## 6. What the builder decides

- The reading-file schema and storage layout details within 5.1; how corrections are signed (reuse the existing
  step-up when a corrected value reaches the model).
- How items are grouped into calls, the re-ask limits, and the concrete prompt wording.
- The code readers' patterns and which checklist items each covers; the document-type classifier's rules.
- The order of work, e.g. (my call, as a suggestion): freeze + context-free reading for the clinical and compound
  facts first (where T66 failed), then the slot fold-in (5.6), then the remaining document types.
- How existing projects move over: they keep their current readings; a person may re-read them on purpose (5.1).

## 7. Calls made in this design (not discussed with the owner; open to correction)

- Readings stay per tenant (privacy), so the same file in two tenants is read twice.
- The model that read a file is recorded, not part of the key; a model change alone never re-reads.
- The second reading uses the same model in an independent conversation by default; a second model is a setting.
- Checklists start unlocked (owner-approved, UNVERIFIED) and may be locked once the SME has reviewed them.
- "Other" documents get the open pass only.
- First-read cost up to about 3× today's is accepted for the guarantee; reruns are free.
- Reading corrections are tenant-wide and offered to other projects; project choices stay per project (5.1).
- New checklist items are read additively, without touching existing facts (5.3).
- Every slot value is covered: file facts from the reading, derived values by the approved code rules, literature
  values frozen per lookup; a slot without an approved rule keeps an agent over frozen facts, itself frozen (5.6).
- A needed fact only a withheld file gives counts as present ("withheld until the MAP is signed"), not missing, and
  raises no data request (5.7).
- Corrections and re-reads of a withheld file reach a project only after its MAP is signed. Derived values use only the
  facts the project may show until then (5.7).
- The finish line (5.8): at most one required item may be flagged in some readings and read in others across the five;
  a wrong value standing as read, or a missing item without a flag, fails.

## 8. Settled after the builder check

- **D-15 (owner, 2026-12-11): read, keep hidden.** A withheld file is read and frozen like any other, and hidden in
  the project by the existing D-15 rule until the MAP is signed (5.7).
- **When the work is done (my pick, approved with this doc or corrected):** no required fact is ever silently missing
  or wrong in five first readings; a disagreement goes to a person (5.8).
