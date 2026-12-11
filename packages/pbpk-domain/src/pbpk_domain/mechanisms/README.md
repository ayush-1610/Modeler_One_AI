# The mechanism catalog: governance

The catalog is the fitting strategist's knowledge as data (design `docs/plans/2026-12-11-fitting-strategist-design.md`
§6.2): one entry per mechanism, never a rule per drug in code. Schema, loader and checks: `catalog.py` (FS-10). Content:
FS-11 and later rows.

## Files
- `catalog.yaml`: the header, `version` and `status` (the only file that carries them).
- `<family>.yaml`, one per family (`distribution`, `elimination`, `absorption`, `formulation`, `binding`, `interaction`,
  `population`, `large_molecule`): a `mechanisms` list and nothing else. Ids are unique across all files.

## Rules
- **Science content, SME-governed.** `status: UNVERIFIED` until a PBPK SME signs; then the files are locked
  (`docs/architecture/locked-files.json`, in their own owner-approved PR). Every change bumps `version` (and the
  changed entry's own `version`), needs the owner's approval and a CHANGELOG entry; SME questions go to
  `docs/SME_SIGNOFF.md`.
- **Engine names only.** A `realisation.pksim` name is harvested (`services/engine-worker/golden/catalog.json`), never
  invented. Keys: `process`, `formulation`, `parameter`, `calculation_method`, `expression`, `event`; any other key
  fails the check. An entry PK-Sim or the builder cannot yet build is `expressible: false` with its gap (`G#`).
- **Every value has a source.** Each parameter's start value and bounds carry a `Source` (doi, pmid, url, osp,
  delivery, regulatory) and a physiological reason. Bounds are physiology. Where physiology gives no limit, a cited
  empirical range is allowed (`bound_kind: empirical`) and its `reason` says `empirical, no physiological limit` (e.g.
  EMA 2018: 10-fold for CYP, 30-fold for transporters). A person's bound for one project is a signed plan amendment,
  never a catalog edit.
- **Parameter ids are registry ids** (`pbpk_domain/parameters/registry.yaml`): an id the registry does not place fails.
- **A mechanism not in the catalog never becomes a runnable alternative.** One proposed by the AI or the literature
  goes to the owner and the SME as a proposed entry.

## The check
`check_catalog(catalog(), harvested=<golden catalog.json>)` runs in `make test`
(`packages/pbpk-domain/tests/test_mechanism_catalog.py`); a catalog change that fails it does not merge.
