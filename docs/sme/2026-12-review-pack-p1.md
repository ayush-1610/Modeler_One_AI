# SME review pack, December 2026: the P1 items

**For:** the PBPK SME and the owner, who sign together. **From:** task T32 (2026-12-08), from `origin/main` 73884c37.
**Register:** [`docs/SME_SIGNOFF.md`](../SME_SIGNOFF.md) (every item, its file, version and priority; this pack covers
only P1). **Nothing here changes a value:** every file named stays as it is, `UNVERIFIED`, until the SME and the owner
sign, then changes in its own PR (one PR per locked file) with a CHANGELOG entry and a version bump.

**Project 1** throughout is validation project 1 (`validation/walkthroughs/2026-12-07-project-1-docker.md`):
metformin hydrochloride 500 mg IR tablets from two sites (VBE), no IV study, run on the Mac's Docker PK-Sim
(development evidence, not the qualified image). S0 passed, S1 skipped, S2 escalated in round 2.

**How to read each item:** the question in plain words; what the platform does today; a recommendation and its
sources; the alternatives; what it changes for project 1. A source is listed in the references at the end with its
DOI or URL. Where no source was found, the text says "source needed" and the recommendation is marked as judgement.

| # | Item (register ID) | Recommendation in one line | Locked file to change |
|---|---|---|---|
| 1 | GFR-fraction bounds (R01a, R05) | **Owner's decision (2026-12-08):** a per-compound ceiling 1 / (FF × fu) in place of [0, 3]; the SME confirms. Long term, model active secretion as transport | `PBPK_MODELING_WORKFLOW.md`, then `fit_bounds.yaml` |
| 2 | Elimination derivation (R14) | Keep the formula; use the simulated individual's GFR, not a fixed 120 ml/min | none (`elimination.py`, not locked) |
| 3 | Exposure fallback and the escalation gap (R04) | Add the renal actions; let the fallback fire at the applied acceptance limit | `diag_rules.yaml` |
| 4 | Acceptance tiers (R02) | Keep the numbers; correct two sources; say which metric the high tier binds | `pbpk_acceptance_criteria.yaml` |
| 5 | The 10 % internal target (R03) | Keep for PBBM / VBE, as the mean \|PE\| over formulations with 15 % per formulation | none (`brief.py`, `plan.py`) |
| 6 | S2 elimination switch (R15) | Approve as built | `campaign/map.py` (none needed) |
| 7 | Salt rule and dose basis (R10, R11) | Approve as built | none |
| 8 | Solubility lower bound (R12) | Approve, with the dose number computed on the free-base dose | none |
| 9 | Unlabelled pKa type (R13) | Approve as built | none |
| 10 | M15 draft ratings (R21) | Approve the rules; show the suggestion after the person rates | none (`m15_draft.yaml`) |
| 11 | Slot catalog tolerances and fill rules (R07) | Approve the structure and the MW rule; the SME sets the other tolerances | `slots/catalog.yaml` |
| 12 | MS-01 [SME] defaults on project 1's path (R01) | Sign items 1, 3 and 6 here; the rest stays open (register §2) | `PBPK_MODELING_WORKFLOW.md` |

---

## 1. The GFR fraction's default bounds [0, 3] (R01a, R05)

**Owner's decision (2026-12-08): replace [0, 3] with a per-compound physiological ceiling, 1 / (FF × fu), computed
from the simulated individual's own GFR and renal plasma flow read from PK-Sim.** It chose this over a fixed [0, 10]
(this pack's first draft) and a fixed [0, 7]. It stays `UNVERIFIED` until the SME confirms it; the change goes in its
own PR (MS-01 is locked), proposed as task T37 in `docs/plans/TRACKER.md`.

**Question.** PK-Sim's Glomerular Filtration process scales filtration by a "GFR fraction". When a drug's renal
clearance is higher than filtration (active tubular secretion), the room puts that secretion into the GFR fraction
(item 2). How high may the fit go?

**Today.** MS-01 §2.2: `elim.renal.gfr_fraction`, default 1, fitted at S1 with urine or fe data, bounds **[0, 3]**;
`fit_bounds.yaml` copies them. Since D-37 these bounds decide what the diagnosis may fit. A start value outside the
bounds stays fixed unless a person frees it.

### Clarification for the SME: the GFR fraction is not the filtration fraction

The owner asked (2026-12-08) why a value above 1 is allowed, since the filtration fraction cannot exceed 1. The two
quantities differ:

| | Filtration fraction (FF) | PK-Sim's "GFR fraction" |
|---|---|---|
| Definition | GFR / renal plasma flow (RPF) | A multiplier on the individual's GFR for this compound |
| Describes | The kidney: the share of renal plasma filtered | The drug: its renal clearance relative to filtration of the unbound drug |
| Relation | FF = GFR / RPF | CL_renal = GFR fraction × fu × GFR |
| Healthy value | about 0.15–0.20 | 1 for a drug that is only filtered |
| Range | 0 to 1 (a part of a whole) | 0 to above 1: below 1 net reabsorption, 1 filtration only, above 1 net secretion |

So a GFR fraction above 1 is not a filtration fraction above 1: it lumps active tubular secretion into the filtration
process. Metformin's renal clearance is 510 ± 130 ml/min, about 4.3 ± 1.5 times creatinine clearance [1]; with
fu ≈ 1 and GFR 120 ml/min its GFR fraction is 510 / 120 = **4.25**. The OSP Dabigatran model in this repository gives
its glucuronide **6.36** (`services/engine-worker/golden/fixtures/Dabigatran-Model.json`, compound `DabiGluc`) [15].
[0, 3] is too narrow for drugs with net secretion.

**The filtration fraction still sets the ceiling.** The kidney cannot clear more drug than the plasma that flows
through it: CL_renal ≤ RPF. With CL_renal = GFR fraction × fu × GFR and RPF = GFR / FF:

  **GFR fraction ≤ RPF / (fu × GFR) = 1 / (FF × fu)**

- Metformin (fu ≈ 1, FF 0.15–0.20): ceiling about **5 to 6.7**. Its 4.25 is possible and near the maximum: a drug the
  kidney clears almost completely in one pass. A fixed [0, 10] would allow non-physiological values for it.
- A secreted drug bound to plasma proteins (fu = 0.2, FF 0.15–0.20): ceiling about **25 to 33**. A fixed 7 or 10
  would cut off valid fits.
- The ceiling follows the individual: in renal impairment GFR and RPF change, and so does the ceiling.

**A refinement for the SME (a derivation from clearance theory, not taken from a cited paper: source needed).** The
ceiling above assumes the drug stays in plasma. The strict limit is on blood clearance: CL_renal,blood ≤ renal blood
flow (Q_kidney). In plasma terms, CL_renal ≤ Q_kidney × (B:P), where B:P is the blood-to-plasma ratio
(`dist.bp_ratio`). For a drug that stays in plasma, B:P = 1 − haematocrit and Q_kidney × (1 − Hct) = RPF, which gives
1 / (FF × fu). For a drug that enters red cells (B:P above 1 − Hct) the ceiling is higher. **Question for the SME:**
use the general form Q_kidney × B:P / (fu × GFR), falling back to RPF / (fu × GFR) when B:P is unknown? Metformin's
B:P: source needed.

**What the build needs (task T37, not done here).** The individual's GFR and kidney blood flow (or plasma flow) and
its haematocrit, read from PK-Sim for the simulated individual, never assumed. Names already harvested in
`services/engine-worker/golden/`: `Organism|Kidney|GFR (specific)` and `Organism|Hematocrit`. The kidney's blood flow
and the individual's total GFR have no harvested name yet: they are harvested from the engine first (CLAUDE.md: never
invent PK-Sim names). fu is the compound's `bind.fu`. When fu or the individual is not known, the ceiling is not
computed and a person sets the bound, with a reason.

**Long term (for a regulatory model):** follow OSP practice and model active secretion as transport. The OSP metformin
model in this repository keeps the GFR fraction at **1.0** and adds OCT1, OCT2, MATE1 and PMAT transport processes
(`Metformin-Model.json`) [2, 15]. A lumped GFR fraction above 1 fits plasma data but cannot predict a transporter DDI
(cimetidine) or the effect of renal impairment on secretion, which Hanke et al. model explicitly [2].

**Alternatives (not chosen).**
- A fixed [0, 10] (this pack's first draft): simple; allows non-physiological values when fu is near 1 (metformin).
- A fixed [0, 7]: covers metformin; too tight for bound, secreted drugs.
- Keep [0, 3]; the person frees the GFR fraction with a wider bound and a reason (today's path).
- Keep the GFR fraction at 1 and fit `elim.renal.ts_clspec` (MS-01 [0, 10] 1/min) for the excess: needs item 2's
  derivation to write the secretion there instead (owner's rule T1b changes).

**Effect on project 1.** With the ceiling, the key's 4.25 is inside the bounds (about 5 to 6.7 for the individual,
computed by PK-Sim): S2 may fit it (S2's elimination switch is on, item 6) instead of keeping it fixed. A fit above the
ceiling is impossible, so the optimizer cannot push renal clearance past the kidney's plasma flow. The fit then moves
renal clearance and permeability together; the non-identifiable-pair rule (R30) watches the pair. Item 2 (deriving
4.25 with the individual's GFR) and this item use the same harvested values.

## 2. The elimination derivation, GFR 120 ml/min (R14)

**Question.** The room derives the GFR fraction as CLr / (fu × 120 ml/min). Should 120 be a constant?

**Today.** `pm/dataroom/elimination.py`, `GFR_ML_MIN = 120` ("a healthy adult, as validation project 1"); hepatic
Total Hepatic Clearance (CL − CLr) / body weight; CLr = fe × CL when not stated. A person confirms the derivation
before the send.

**Recommendation.** Keep the formulas (they are the standard partition of clearance: CL = CLr + CLnr; CLr = fe × CL
[1]). Replace the constant with **the GFR PK-Sim computes for the simulated individual** (European_ICRP_2002 female
for project 1), harvested from the engine, not invented: PK-Sim multiplies the GFR fraction by its own GFR, so a
fraction derived against 120 ml/min gives a different renal clearance in an individual whose GFR is not 120. Until
that is built, say on the room's decision which GFR was assumed. (Recommendation is reasoning from the model's
structure; the individual's GFR value: source needed, read from the engine.)

**Alternatives.** A. Keep 120 and note it as an assumption (today). B. Use the study population's measured CLcr when
the delivery states it (Graham's 4.3 × CLcr ratio is per CLcr [1]).

**Effect on project 1.** The derived fraction would change by the ratio 120 / GFR(individual); the renal clearance
simulated would then match the stated 510 ml/min.

## 3. The exposure fallback, its missing renal action, and the escalation gap (R04)

**Question.** (a) `exposure_fallback` fits hepatic clearance, transport and logP, but never renal clearance. (b) Its
threshold is 1.5-fold, while project 1 is judged at 1.25-fold with a 10 % internal target. What should happen between
the two?

**Today.** `diag_rules.yaml` 0.7: the fallback fires only when no other rule matches and AUC is off by more than
1.5-fold; its actions are hepatic clspec, kcat, Total Hepatic Clearance, transport kcat, formation (SM), logP. The
`clearance` rule (which needs t½ and AUC off together) offers the GFR fraction and tubular secretion; the fallback
does not.

**Recommendation.**
- (a) Add `elim.renal.gfr_fraction` and `elim.renal.ts_clspec` to the fallback, after the hepatic actions and before
  logP, as the `clearance` rule already orders them (diag-rules 0.2's reason: otherwise a renal error is "fixed" by
  bending logP). The candidate filter still offers them only where the CPF's fit policy allows (urine or fe data, or
  S2's switch). For a renally cleared drug such as metformin (renal about 80 % of systemic clearance: CLr 510 of
  CL ≈ CL/F × F = 1140 × 0.55 ≈ 630 ml/min [1]) the renal action is the relevant one.
- (b) Let the fallback's threshold follow the **applied acceptance limit** of the round (the tier's fold, or the
  internal target when it is stricter), not a fixed 1.5. Today, a study between the target and 1.5-fold has no rule
  that can fire, so every such round escalates with "no diagnostic rule matched". This is a design judgement (no
  published source); escalation stays the end point after the rule's actions are tried.

**Alternatives.** A. Keep the fallback as is and let a person act on each escalation. B. Add only (a).

**Effect on project 1.** Round 2 ended at AUC 1.11× (Cmax 0.95×) with "no rule matched". With (b) the fallback would
have offered the next clearance action; with (a) and item 1 that action can be the GFR fraction. Note that round 2's
numbers came from the uncorrected 500 mg dose (T25 has since fixed it); the next run (T30) gives the real evidence.

## 4. The acceptance tiers (R02)

**Question.** Are the tier limits right, and are their sources right?

**Today.** `pbpk_acceptance_criteria.yaml` 2026.2-draft: high 1.25-fold on AUC and Cmax (source: an FDA-review
analysis), medium 1.5-fold (attributed to EMA), low 2-fold; DDI ratios by Guest's variable limit (medium) or 2-fold
(low); fraction within 1.0 / 0.8 / 0.8.

**Recommendation.**
- Keep the numbers as platform defaults: no agency sets a single numeric criterion; EMA makes them depend on the
  regulatory impact [8], ICH M15 asks for criteria pre-defined in the MAP and commensurate with model risk [12], and
  consortium and FDA authors say the same [6, 7].
- Correct the `guest_2011` title to PubMed's: "Critique of the two-fold measure of prediction success for ratios:
  application for the assessment of drug-drug interactions" [5] (already raised in
  `docs/research/2026-11-24-note-for-the-sme-acceptance-ruleset.md`).
- Change the medium tier's source from `ema_pbpk_reporting` to "platform default (SME judgement)": the EMA guideline
  gives no 1.5-fold figure [8] (same note).
- State that the high tier's 1.25-fold binds **the decision metric** (the BE ratio for VBE, the DDI ratio, the
  food-effect ratio), and that base AUC and Cmax at S1–S3 may be judged at the medium tier unless the MAP says
  otherwise. Kuemmel et al. apply the tight limit to the decision metric [7]; a fixed fold on base PK ignores the
  observed study's own variability, which Abduljalil et al. show can make even 2-fold unreachable for small studies
  [4].

**Alternatives.** A. Keep 1.25-fold on base PK too (strictest; today). B. Variability-linked limits per study [4]
(needs the observed CV and n per study: a larger change).

**Effect on project 1.** Today S2 judges base AUC and Cmax at 1.25-fold; round 2 (1.11× / 0.95×) is inside it. With
the recommendation, the high tier binds S6's BE ratio; S2 would be judged at 1.5-fold plus the internal target (item 5).

## 5. The 10 % internal target applied by default (R03)

**Question.** When no one sets an internal target, the platform applies |PE| ≤ 10 % to internal AUC and Cmax. Is that
right, and how should it be read?

**Today.** `pm/brief.py` `DEFAULT_INTERNAL_TARGET_PE = 10.0` (owner, 2026-11-06, "apply the 10 % target
automatically"); `plan.applied_internal_target`; each internal comparison must be within 10 %.

**Recommendation.** Keep 10 % for **PBBM / VBE** projects, but read it as the FDA IVIVC internal-predictability rule
it matches: **the mean absolute %PE over the formulations ≤ 10 % for Cmax and AUC, and each formulation's %PE ≤ 15 %**
[10]. FDA's PBBM draft guidance points to the same body of biopharmaceutics evidence for model verification [11].
For other applications (no formulation bridging), apply no default target: the tier decides (item 4), as ICH M15 asks
the sponsor to pre-define criteria [12]. The 10 % default is the owner's choice and has no other published source.

**Alternatives.** A. Keep 10 % on each comparison for every project (today). B. No default target at all.

**Effect on project 1.** Round 2's AUC PE +11 % on one formulation would pass the per-formulation 15 % limit; the mean
over the two formulations decides the 10 %. Project 1 has two formulations (sites A and B), so the rule applies as
written in [10].

## 6. The S2 elimination switch (R15)

**Question.** With no IV study, S1 identifies no clearance. May S2 fit clearance?

**Today.** `campaign/map.py` `S2_ELIMINATION`: S2 fits no clearance after IV disposition unless a person allows it;
with no study training S1 the switch is on by default, signed with the MAP (owner, 2026-12-06 and 2026-12-07).

**Recommendation.** Approve as built. It matches MS-01's own table ("S1 (S2 if no IV)" for hepatic clspec) and the
practice of identifying disposition from IV data where it exists [6]. With oral data only, clearance and absorption
are fitted together and their correlation is checked (R30); the MAP should state the limitation (judgement).

**Alternatives.** Keep clearance fixed at its derived value when there is no IV (stricter; leaves a derivation error
in place).

**Effect on project 1.** Already on. With item 1, S2 can reach the GFR fraction.

## 7. The salt rule and the dose-basis question (R10, R11)

**Question.** Are a salt's molecular weight and dose converted to the free base correctly, and should every salt
project ask a person?

**Today.** MW base = MW salt − counterion mass (`identity.COUNTERIONS`, e.g. HCl 36.461); dose base = dose salt × MW
base / MW salt; an "equivalent to N" stated amount is checked (2 %); a salt / base ratio must be 1–5; an unreadable
counterion leaves the value to a person. The room asks "Dose basis: salt or free base" for every salt project.

**Recommendation.** Approve as built. PK-Sim takes one molecular weight per compound and doses in mass; the free base
is the modelled species. PubChem gives metformin 129.16 g/mol and metformin hydrochloride 165.62 g/mol [14]:
165.62 − 36.46 = 129.16, so 500 mg as HCl = 500 × 129.16 / 165.62 = **389.93 mg** of base. Keep the dose-basis
question: labels state strength as the salt or as the base depending on the product, and only the label decides.

**Alternatives.** Convert silently when the label says "equivalent to" (fewer questions; loses the person's check).

**Effect on project 1.** The 1.28× dose error of T3 is gone: 389.93 mg is sent. Round 2's fitted permeability (which
compensated the error) is not evidence for any value.

## 8. A solubility written as a lower bound (R12)

**Question.** "> 300 mg/mL": may the bound be used as the value?

**Today.** Used, labelled "a lower bound", only when Amidon's dose number at the bound, for the largest dose in
250 mL, is ≤ 1; otherwise the send blocks until a person decides.

**Recommendation.** Approve. The dose number Do = (M / 250 mL) / Cs [3]; at Do ≤ 1 the dose dissolves in the reference
volume, so a solubility above the bound cannot limit absorption; 250 mL is the reference volume of BCS solubility
[3, 13]. One refinement: compute Do on the **free-base dose** after item 7 (the solubility is of the drug, so the
masses must match), and state the medium's pH beside the bound.

**Alternatives.** Always ask a person (no rule).

**Effect on project 1.** Do = (389.93 mg / 250 mL) / 300 mg/mL = 0.0052 (0.0067 with the 500 mg salt mass): far below
1, so "use" is suggested; metformin is BCS class III (high solubility, low permeability) [2], so absorption is
permeability-limited and the bound does not matter.

## 9. A pKa written without its type (R13)

**Question.** "pKa 12.4 (strongly basic biguanide); a second pKa of 2.8": what type is the second?

**Today.** A pKa whose own words state no type takes the type its file's sentence states, flagged "check it"; a quote
with no type at all stays Missing and is asked. Two pKa of one file are two values, not a conflict.

**Recommendation.** Approve as built: the rule never guesses beyond the file's own sentence and always flags it.
Metformin is a hydrophilic base, more than 99.9 % cationic at physiological pH [1], consistent with a basic pKa well
above 7.4. The literature value of the second (low) pKa: source needed (the delivery's 2.8 is used, flagged).

**Alternatives.** Leave every untyped pKa Missing (more questions, no wrong type).

**Effect on project 1.** Both pKa are sent as basic, as the answer key has them. Ionization at gut pH barely changes
(cationic either way), so the effect on S2 is small.

## 10. The ICH M15 draft ratings (R21)

**Question.** Code (and the intake agent) pre-select model influence and decision consequence on Start. Are the rules
right, and does pre-selection anchor the person?

**Today.** `m15_draft.yaml` 0.1: influence high when the model "replaces a clinical study or supports a waiver",
medium with a regulatory word, else low; consequence high for children, pregnancy, NTI or FIH. Every value is DRAFTED
and a person saves it; the tier is human-only.

**Recommendation.** Approve the rules: a VBE that stands in for a BE study makes the model the main evidence, which is
high influence in ICH M15's terms [12] and in FDA's credibility framework [7]. Change the presentation: show the
suggestion **after** the person rates (or next to an unselected control), so the draft informs rather than anchors
the rating M15 asks the sponsor to justify (judgement; no published study of anchoring in M15 ratings found: source
needed).

**Alternatives.** Keep the pre-selection (today); or no suggestion at all.

**Effect on project 1.** Influence high, consequence medium, tier high, kept as drafted. The verdicts follow the high
tier (item 4).

## 11. The slot catalog's tolerances and fill rules (R07)

**Question.** Each PK-Sim input slot has a comparison tolerance, a rule for when the client is silent, a preferred
source and a gate. Which are right?

**Today.** `slots/catalog.yaml` 0.2: the MW tolerance (1 %, relative) comes from `intake_rules.yaml`; every other
tolerance is a new proposal; `if_silent` is literature, calculated, to be fitted, PK-Sim default or ask the client;
the client wins for product-specific values (decision 5).

**Recommendation.** Approve the structure (one slot per harvested PK-Sim input; nothing empty and unnoticed) and the
MW rule: 1 % separates a free base from any salt or hydrate in `COUNTERIONS` (the smallest, water, adds 18.0 g/mol,
14 % of metformin's MW [14]). The other tolerances need a value per measurement type from the SME (assay
reproducibility of logP, pKa, fu, solubility, B/P): source needed for each; this pack makes no recommendation for
them. Confirm "client wins for product-specific values" (formulation, dose, dissolution) and "literature or
calculated" for drug-substance values.

**Alternatives.** One tolerance for all continuous inputs (simpler; wrong for log-scale values such as logP).

**Effect on project 1.** MW and dose as in item 7. The other slots compare only when two sources disagree; project 1's
remaining gaps (T3: 9 before the send) are filled by T15–T19 on these rules.

## 12. MS-01's [SME] defaults on project 1's path (R01)

**Question.** Which MS-01 defaults does project 1 rely on, beyond items 1, 3 and 6?

**Answer for the sign-off.** The output resolution (20 points per hour for 0–2 h, then 4 per hour [SME]) sets how well
Cmax is resolved at S2; the §7 budget share of S2 (20 %); the equal weight per study (R31, two studies). **Recommendation:**
sign items 1, 3 and 6 now (they change project 1's outcome); keep the rest open in the register (§2) for the full
MS-01 review. For the output resolution, a check on PK-Sim (Cmax at 20 vs 60 points per hour for metformin's
absorption phase) would settle it with evidence rather than a citation (proposed, not run here).

---

## References

All PubMed records were retrieved on 2026-12-08; PubChem values were read from its PUG REST service the same day.
Agency documents are cited by title, issuer, number and date; find them on the agency's guidance search page given.

1. Graham GG, Punt J, Arora M, et al. Clinical pharmacokinetics of metformin. *Clin Pharmacokinet* 2011;50(2):81–98.
   doi:[10.2165/11534750-000000000-00000](https://doi.org/10.2165/11534750-000000000-00000). PMID 21241070.
2. Hanke N, Türk D, Selzer D, et al. A comprehensive whole-body physiologically based pharmacokinetic drug-drug-gene
   interaction model of metformin and cimetidine in healthy adults and renally impaired individuals. *Clin
   Pharmacokinet* 2020;59(11):1419–1431. doi:[10.1007/s40262-020-00896-w](https://doi.org/10.1007/s40262-020-00896-w).
   PMID 32449077.
3. Amidon GL, Lennernäs H, Shah VP, Crison JR. A theoretical basis for a biopharmaceutic drug classification: the
   correlation of in vitro drug product dissolution and in vivo bioavailability. *Pharm Res* 1995;12(3):413–420.
   doi:[10.1023/a:1016212804288](https://doi.org/10.1023/a:1016212804288). PMID 7617530.
4. Abduljalil K, Cain T, Humphries H, Rostami-Hodjegan A. Deciding on success criteria for predictability of
   pharmacokinetic parameters from in vitro studies: an analysis based on in vivo observations. *Drug Metab Dispos*
   2014;42(9):1478–1484. doi:[10.1124/dmd.114.058099](https://doi.org/10.1124/dmd.114.058099). PMID 24989891.
5. Guest EJ, Aarons L, Houston JB, Rostami-Hodjegan A, Galetin A. Critique of the two-fold measure of prediction
   success for ratios: application for the assessment of drug-drug interactions. *Drug Metab Dispos*
   2011;39(2):170–173. doi:[10.1124/dmd.110.036103](https://doi.org/10.1124/dmd.110.036103). PMID 21036951.
6. Shebley M, Sandhu P, Emami Riedmaier A, et al. Physiologically based pharmacokinetic model qualification and
   reporting procedures for regulatory submissions: a consortium perspective. *Clin Pharmacol Ther*
   2018;104(1):88–110. doi:[10.1002/cpt.1013](https://doi.org/10.1002/cpt.1013). PMID 29315504.
7. Kuemmel C, Yang Y, Zhang X, et al. Consideration of a credibility assessment framework in model-informed drug
   development: potential application to physiologically-based pharmacokinetic modeling and simulation. *CPT
   Pharmacometrics Syst Pharmacol* 2020;9(1):21–28. doi:[10.1002/psp4.12479](https://doi.org/10.1002/psp4.12479).
   PMID 31652029.
8. European Medicines Agency, CHMP. Guideline on the reporting of physiologically based pharmacokinetic (PBPK)
   modelling and simulation. EMA/CHMP/458101/2016 (effective 1 July 2019, as the ruleset cites it). Search the
   number at https://www.ema.europa.eu.
9. US FDA, CDER. Physiologically Based Pharmacokinetic Analyses — Format and Content. Guidance for Industry, August
   2018. https://www.fda.gov/regulatory-information/search-fda-guidance-documents.
10. US FDA, CDER. Extended Release Oral Dosage Forms: Development, Evaluation, and Application of In Vitro/In Vivo
    Correlations. Guidance for Industry, September 1997 (internal predictability: mean absolute %PE ≤ 10 % for Cmax
    and AUC; each formulation ≤ 15 %). https://www.fda.gov/regulatory-information/search-fda-guidance-documents.
11. US FDA, CDER. The Use of Physiologically Based Pharmacokinetic Analyses — Biopharmaceutics Applications for Oral
    Drug Product Development, Manufacturing Changes, and Controls. Draft Guidance for Industry, October 2020.
    https://www.fda.gov/regulatory-information/search-fda-guidance-documents.
12. ICH M15: General Principles for Model-Informed Drug Development (cited by the ruleset as Step 4, 29 January
    2026; the SME confirms the step and date). https://www.ich.org/page/multidisciplinary-guidelines.
13. ICH M9: Biopharmaceutics Classification System-based Biowaivers, Step 4, November 2019.
    https://www.ich.org/page/multidisciplinary-guidelines.
14. PubChem. Metformin, CID 4091, MW 129.16 g/mol (https://pubchem.ncbi.nlm.nih.gov/compound/4091); Metformin
    Hydrochloride, CID 14219, MW 165.62 g/mol (https://pubchem.ncbi.nlm.nih.gov/compound/14219).
15. Open Systems Pharmacology model snapshots kept in this repository (`services/engine-worker/golden/fixtures/`):
    `Metformin-Model.json` (compound Metformin: GFR fraction 1.0; processes GlomerularFiltration and
    ActiveTransportSpecific for OCT1, OCT2, MATE1 and PMAT) and `Dabigatran-Model.json` (compound DabiGluc: GFR
    fraction 6.36). Read with a JSON parser on 2026-12-08; the published models are those of the OSP model repository
    (https://github.com/Open-Systems-Pharmacology).
