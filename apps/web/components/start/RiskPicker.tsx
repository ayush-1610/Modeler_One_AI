"use client";

import { useState } from "react";

import { InlineIssue } from "@/components/kit";
import { Button } from "@/components/kit/Button";
import { Block, Fields } from "@/components/start/Blocks";
import { NeedsYou, Seg } from "@/components/start/FieldRow";
import { useMayWrite } from "@/components/start/may-write";
import type { BriefView } from "@/lib/brief";
import { drafter, recordOf, valueOf, type BriefChange, type Marks, type Open, type Save } from "@/lib/start";

const RATINGS = ["low", "medium", "high"];
type Rating = string | null;

/** The internal target (MS-01 §8): a stricter |prediction error| the internal comparisons must also meet, never looser
 *  than the tier. An acceptance criterion, so it sits under the tier (page review 1), not in the notes. Where no one set
 *  one, the default (10 %) applies without saving (the owner, 2026-11-06; `plan.internal_target`): changed here it is the
 *  person's; emptied, there is none (NOT_APPLICABLE), and "Use the default" brings it back. */
function InternalTarget({ view, save, marks, tier }: { view: BriefView; save: Save; marks: Marks; tier: Rating }) {
  const path = "acceptance.internal_target_pe";
  const stored = valueOf(view, path) as number | null;
  const none = recordOf(view, path).status === "NOT_APPLICABLE";
  const widest = tier ? view.start.risk.target_max[tier] : null;
  const fallback = Math.min(view.start.risk.target_default, widest ?? Infinity);   // never looser than the tier
  const shown = stored != null ? String(stored) : none ? "" : String(fallback);
  const [text, setText] = useState(shown);
  const [problem, setProblem] = useState<string | null>(null);
  const write = useMayWrite();     // read only (T92): the target shown, not changed
  const changed = text.trim() !== shown;
  const isDefault = stored == null && !none;

  async function commit(change: BriefChange) {
    setProblem(await save([change]));
  }

  return (
    <div className={`risk-row${marks.issues(path).length ? " needs-you" : ""}`} data-testid="risk-target">
      <label className="sb-label" htmlFor="risk-target-input">Internal target</label>
      <div className="sb-value">
        <div className="row gap-6 items-center">
          <span className="muted">|prediction error| at most</span>
          <input id="risk-target-input" type="number" min={0} step="any" value={text} className="w-90" placeholder="none"
                 data-testid="risk-target-input" onChange={(e) => setText(e.target.value)} disabled={!write} />
          <span className="muted">%</span>
          <button type="button" className="btn" disabled={!write || !changed} data-testid="risk-target-save"
                  onClick={() => void commit(text.trim() ? { path, status: "EDITED", value: Number(text) } : { path, status: "NOT_APPLICABLE" })}>
            Save
          </button>
          {isDefault && !changed && (
            <span className="risk-preselected risk-default" data-testid="risk-target-default">
              <span className="chip medium">default</span>
              <span>{tier ? "applied; change it, or empty it for none" : "applies once the model risk is saved"}</span>
            </span>
          )}
          {none && !changed && (
            <span className="risk-preselected risk-default" data-testid="risk-target-none">
              <span>none: the tier&apos;s limits alone</span>
              <button type="button" className="btn small" data-testid="risk-target-use-default" disabled={!write}
                      onClick={() => void commit({ path, status: "MISSING" })}>Use the default ({view.start.risk.target_default} %)</button>
            </span>
          )}
        </div>
        <span className="muted fs-12-5">
          Applied to the internal AUC and Cmax comparisons (S1–S4), on top of the tier
          {widest != null ? `; at most ${widest} % at the ${tier} tier.` : "; rate the tier first."}
        </span>
        {problem && <InlineIssue severity="error">{problem}</InlineIssue>}
        <NeedsYou issues={marks.issues(path)} />
      </div>
    </div>
  );
}

/** The fields the model risk shows: a change to any of them re-reads the picker from the stored brief (its `key`). */
export function riskKey(view: BriefView): string {
  return ["m15.influence_rating", "m15.consequence_rating", "acceptance.tier", "m15.risk_justification",
    "m15.influence_suggested", "m15.consequence_suggested"].map((p) => view.brief.fields[p]?.at ?? "").join("|");
}

/** A rating the intake agent suggested (DRAFTED): a starting point only, never the rating. */
function suggestion(view: BriefView, path: string): Rating {
  const record = recordOf(view, path);
  return record.status === "DRAFTED" ? (record.value as Rating) : null;
}

type Disagreement = BriefView["start"]["risk"]["disagreements"][number];

/** The intake agent's suggestion for one rating. Before the person saves a rating it is pre-selected above, with its
 *  reason (the owner, 2026-11-05, reversing 2026-11-02's "shown only after rating"): saving keeps it as the person's.
 *  Once saved, the same rating is noted; a different one is flagged and settles on one: the suggestion taken (it is
 *  picked above, for the person to save with the tier), or the person's rating kept with a reason. */
function Suggestion({ dimension, stored, suggested, differs, reasoned, who, save, marks, onTake }: {
  dimension: "influence" | "consequence"; stored: Rating; suggested: Rating; differs: Disagreement | undefined;
  /** Who suggested it: the intake agent, or the ICH M15 rule (UNVERIFIED) when the agent did not. */
  who: string;
  /** Whether the agent's reason for the rating is written under the ratings. */
  reasoned: boolean;
  save: Save; marks: Marks; onTake: (rating: string) => void;
}) {
  const path = `m15.${dimension}_differs`;
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const write = useMayWrite();
  if (!suggested) return null;
  const testId = `risk-${dimension}`;
  if (!stored) {
    return (
      <span className="risk-suggestion risk-preselected" data-testid={`${testId}-preselected`}>
        <span className="chip medium">pre-selected</span>
        <span>{who[0].toUpperCase() + who.slice(1)} suggests <strong>{suggested}</strong>{reasoned ? ", for the reason under the ratings" : ""}; save
          to keep it, or pick another.</span>
      </span>
    );
  }
  if (!differs) {
    return <span className="muted risk-suggestion" data-testid={`${testId}-agrees`}>{who[0].toUpperCase() + who.slice(1)} suggested the same: {suggested}.</span>;
  }

  async function keep() {
    setProblem(await save([{ path, status: "EDITED", value: reason.trim() }]));
  }

  return (
    <div className={`risk-differs${differs.settled ? "" : " needs-you"}`} data-testid={`${testId}-differs`}>
      <span>You rated <strong>{differs.rating}</strong>; {who} suggested <strong>{differs.suggested}</strong>.</span>
      {differs.settled ? (
        <span className="muted" data-testid={`${testId}-kept`}>Kept {differs.rating}: {differs.reason}</span>
      ) : (
        <fieldset disabled={!write} style={{ display: "contents" }}>
          <div className="row gap-6">
            <button type="button" className="btn" data-testid={`${testId}-take`} onClick={() => onTake(differs.suggested)}>
              Take {differs.suggested}</button>
            <span className="muted fs-12-5">then save the model risk below</span>
          </div>
          <label className="muted fs-12-5" htmlFor={`${testId}-reason`}>or keep {differs.rating}, and say why</label>
          <textarea id={`${testId}-reason`} rows={2} value={reason} data-testid={`${testId}-reason`}
                    onChange={(e) => setReason(e.target.value)} />
          <div className="row">
            <Button type="button" className="btn" disabled={!reason.trim()} why={!reason.trim() && "Say why first"} hint
                    data-testid={`${testId}-keep`} onClick={keep}>
              Keep {differs.rating}</Button>
          </div>
        </fieldset>
      )}
      {problem && <InlineIssue severity="error">{problem}</InlineIssue>}
      <NeedsYou issues={marks.issues(path)} />
    </div>
  );
}

/** The ICH M15 model risk (§2.1.5): the person rates the model's influence and the decision's consequence; the tiers
 *  those ratings admit are offered (the API's table, so the rule lives in one place); different ratings need a reason.
 *  The tier is never assumed (R0): without it the plan cannot be signed. The intake agent's suggested ratings are
 *  pre-selected until the person saves (the owner, 2026-11-05: "preselect, with reason"), and so is the tier when the two
 *  ratings admit only one; saving makes them the person's, and a later difference settles on one rating
 *  (`Suggestion`). Why each rating is what it is sits under the ratings, the agent's draft confirmed or changed in place
 *  (page review 1, decision 1b). The tier's acceptance criteria are shown beside it, and the internal target under it. */
export function RiskPicker({ view, save, open, marks, numbered = true }: {
  view: BriefView; save: Save; open: Open; marks: Marks; /** false in the Data room, which has no numbered blocks */ numbered?: boolean;
}) {
  const stored = {
    influence: valueOf(view, "m15.influence_rating") as Rating,
    consequence: valueOf(view, "m15.consequence_rating") as Rating,
    tier: valueOf(view, "acceptance.tier") as Rating,
    // a person's reason only: the agent's draft is offered below, not counted as saved
    why: recordOf(view, "m15.risk_justification").status === "DRAFTED" ? ""
      : (valueOf(view, "m15.risk_justification") as string | null) ?? "",
  };
  const whyRecord = recordOf(view, "m15.risk_justification");
  const agentWhy = whyRecord.status === "DRAFTED" ? String(whyRecord.value ?? "").trim() : "";
  const suggested = { influence: suggestion(view, "m15.influence_suggested"), consequence: suggestion(view, "m15.consequence_suggested") };
  // the agent's suggestion pre-selected where the person has saved nothing yet (build D); saving makes it theirs
  const [influence, setInfluence] = useState<Rating>(stored.influence ?? suggested.influence);
  const [consequence, setConsequence] = useState<Rating>(stored.consequence ?? suggested.consequence);
  const differs = (d: string) => view.start.risk.disagreements.find((x) => x.dimension === d);
  const [tier, setTier] = useState<Rating>(stored.tier);
  const [why, setWhy] = useState(stored.why || agentWhy);
  const [problem, setProblem] = useState<string | null>(null);
  const write = useMayWrite();     // read only (T92): the ratings, the tier and why, as saved; Save drawn disabled

  const admitted = influence && consequence ? view.start.risk.admitted[`${influence}/${consequence}`] ?? [] : [];
  // a tier the new ratings do not admit is dropped; a single admitted tier is offered selected, and of two or three the
  // stricter (the owner, 2026-11-06), for the person to save or change
  const stricter = admitted.reduce<Rating>((a, b) => (a && RATINGS.indexOf(a) > RATINGS.indexOf(b) ? a : b), null);
  const draftTier = tier && admitted.includes(tier) ? tier : stricter;
  const tierOffered = admitted.length > 1 && !(tier && admitted.includes(tier)) && stricter !== stored.tier;
  const needsWhy = admitted.length > 1;
  const changed = influence !== stored.influence || consequence !== stored.consequence || draftTier !== stored.tier
    || (needsWhy && why.trim() !== stored.why);
  const shownTier = draftTier ?? stored.tier;
  const issues = marks.issues("acceptance.tier");

  async function commit() {
    const changes: BriefChange[] = [];
    const set = (path: string, before: Rating, after: Rating) => {
      if (after !== before) changes.push(after ? { path, status: "EDITED", value: after } : { path, status: "MISSING" });
    };
    set("m15.influence_rating", stored.influence, influence);
    set("m15.consequence_rating", stored.consequence, consequence);
    set("acceptance.tier", stored.tier, draftTier);
    if (needsWhy && why.trim() && why.trim() !== stored.why) {
      // the agent's reason kept as it is is confirmed (the person's word on it); changed, it is the person's edit
      changes.push(why.trim() === agentWhy ? { path: "m15.risk_justification", status: "CONFIRMED" }
        : { path: "m15.risk_justification", status: "EDITED", value: why.trim() });
    }
    setProblem(changes.length ? await save(changes) : null);
  }

  return (
    <Block n={numbered ? 3 : undefined} title="Model risk (ICH M15)" testId="start-risk"
           lede="Rate how much the model weighs in the decision and what a wrong decision would mean; the tier follows from both and sets the acceptance criteria.">
      <div className={`risk-grid${issues.length ? " needs-you" : ""}`}>
        <div className="risk-row">
          <span className="sb-label">Model influence</span>
          <div className="sb-value">
            <Seg options={RATINGS} value={influence} onPick={setInfluence} testId="risk-influence" />
            <Suggestion dimension="influence" stored={stored.influence} suggested={suggested.influence}
                        differs={differs("influence")} reasoned={!!valueOf(view, "m15.influence")}
                        who={drafter(recordOf(view, "m15.influence_suggested"))} save={save} marks={marks} onTake={setInfluence} />
          </div>
        </div>
        <div className="risk-row">
          <span className="sb-label">Decision consequence</span>
          <div className="sb-value">
            <Seg options={RATINGS} value={consequence} onPick={setConsequence} testId="risk-consequence" />
            <Suggestion dimension="consequence" stored={stored.consequence} suggested={suggested.consequence}
                        differs={differs("consequence")} reasoned={!!valueOf(view, "m15.consequence")}
                        who={drafter(recordOf(view, "m15.consequence_suggested"))} save={save} marks={marks} onTake={setConsequence} />
          </div>
        </div>
        <div className="risk-row">
          <span className="sb-label">Model risk</span>
          <div className="sb-value">
            {admitted.length ? (
              <Seg options={RATINGS.filter((r) => admitted.includes(r))} value={draftTier} onPick={setTier} testId="risk-tier" />
            ) : <span className="muted">rate both first</span>}
            {tierOffered && (
              <span className="risk-suggestion risk-preselected" data-testid="risk-tier-preselected">
                <span className="chip medium">pre-selected</span>
                <span>the stricter of the tiers these ratings admit{why.trim() && why.trim() === agentWhy
                  ? ", with the intake agent's reason below" : ""}; save to keep it, or pick another.</span>
              </span>
            )}
            {shownTier && view.start.risk.criteria[shownTier] && (
              <span className="muted fs-12-5" data-testid="risk-criteria">
                {shownTier}: {view.start.risk.criteria[shownTier]} · {view.start.risk.ruleset}
              </span>
            )}
          </div>
        </div>
        {needsWhy && (
          <div className="risk-row">
            <label className="sb-label" htmlFor="risk-why">Why this tier</label>
            <div className="sb-value">
              <textarea id="risk-why" rows={2} value={why} data-testid="risk-why" onChange={(e) => setWhy(e.target.value)} className="w-full"
                        readOnly={!write}
                        placeholder="Influence and consequence differ: say why the risk is the tier you chose" />
              {agentWhy && why.trim() === agentWhy && (
                <span className="risk-suggestion risk-preselected" data-testid="risk-why-drafted">
                  <span className="chip medium">draft</span><span>the intake agent&apos;s reason; save to keep it, or change it</span>
                </span>
              )}
            </div>
          </div>
        )}
      </div>
      <div className="row mt-10">
        <button type="button" className="btn primary" disabled={!write || !changed || (needsWhy && !!draftTier && !why.trim() && !stored.why)}
                data-testid="risk-save" onClick={commit}>Save the model risk</button>
        {stored.tier && <span className="muted" data-testid="risk-current">Saved: {stored.tier}</span>}
      </div>
      {problem && <InlineIssue severity="error">{problem}</InlineIssue>}
      <NeedsYou issues={issues} testId="risk-problem" />
      <Fields view={view} paths={["m15.influence", "m15.consequence"]} save={save} open={open} marks={marks}
              confirmable={["m15.influence", "m15.consequence"]} />
      <InternalTarget key={view.brief.fields["acceptance.internal_target_pe"]?.at ?? ""} view={view} save={save} marks={marks}
                      tier={stored.tier} />
    </Block>
  );
}
