"use client";

// Model inputs by building block (task T10, plan 2026-12-05 slot-first Data room, decisions 3 and 7): one row per
// PK-Sim input slot, grouped by building block, each with its state, value, source and the reason for the state. A slot
// the gate blocks is red, so the gaps are seen before Send and the MAP.
// The single source of readiness (task T51): `required` and `gate` are the T11 gate's answer for this project, the one
// Inputs' readiness shows (its routes and question, the study-level, listed and S0 rules); a study-level slot shows each
// arm's study record, and a fed arm with no meal the PK-Sim default meal the MAP lists.
// The review queue (task T17): a slot a slot agent filled shows the verifier's outcome (matched / differs, both values and
// both sources / not found) and the person only confirms: [Accept] the suggested value, or pick the other of two (with a
// reason picked with one click). Each choice is the person's room decision and goes to the CPF as theirs.
// Accept says what it records (UX-11, audit R24): its accessible description says no reason is recorded; only pressing
// the button itself accepts, and no keyboard shortcut accepts this or any other option.
// Every block (task T43): an Administration, Events or Individual slot's choice is the room decision only (the CPF holds
// compound parameters); each arm's study record is shown beside it, and an arm that holds another value blocks the send
// until the person keeps the study record's value here (with a reason picked with one click) or changes the study.

import { Fragment, type ReactNode, useState } from "react";

import { send, type Schema } from "@/lib/api";
import { put, useMutation, useResource } from "@/lib/hooks";

import { ROOM } from "./acts";

import { Card, Nothing, Row, Table } from "./kit";

export const SLOTS = "/api/v1/projects/{project_id}/slots" as const;

type SlotRow = Schema<"SlotRow">;
type SlotsPage = Schema<"SlotsPage">;
type Review = Schema<"SlotReviewView">;
type Option = Schema<"SlotOptionView">;

const CHOOSE = "/api/v1/projects/{project_id}/slots/{slot_id}/choose" as const;
const VERIFY = "/api/v1/projects/{project_id}/slots:verify" as const;
const OUTCOME: Record<string, string> = {
  matched: "matched", differs: "differs", not_found: "not found", not_checked: "not checked", unavailable: "lookup unavailable", pending: "check pending",
};
const OUTCOME_CLASS: Record<string, string> = {
  matched: "verified", differs: "conflict", not_found: "empty", not_checked: "entered", unavailable: "empty", pending: "empty",
};
// why the person takes a value other than the suggested one: picked with one click (the owner's rule 2: nothing to type)
const PICK_REASONS = [
  "The public source is the primary measurement",
  "The file's value is misread or a typing error",
  "Checked against the original source",
] as const;
// why the study record's value stands over the value accepted in the review (T43)
const STUDY_REASONS = [
  "The study record is right; the file's value is another arm's or study's",
  "The study is modelled as sent; the difference is known",
] as const;

const BLOCKS: Record<string, string> = {
  compound: "Compound", adme: "ADME", expression: "Expression", formulation: "Formulation", administration: "Administration",
  events: "Events", individual: "Individual", simulation: "Simulation", observed_data: "Observed data",
};
const STATE: Record<SlotRow["state"], string> = {
  empty: "empty", matched: "matched", assumed: "assumed", differs: "differs", literature: "literature", calculated: "calculated",
  to_be_fitted: "to be fitted", default: "PK-Sim default",
};
const STATE_CLASS: Record<SlotRow["state"], string> = {
  empty: "empty", matched: "verified", assumed: "assumed", differs: "conflict", literature: "literature", calculated: "calculated",
  to_be_fitted: "sponsor", default: "entered",
};

/** A slot the gate blocks for this project (Inputs' readiness says the same): the red gap. */
export const isGap = (s: SlotRow) => s.gate === "blocks";

/** The section's dot: missing while a required slot is empty, to confirm while values differ, else done. */
export function slotsStatus(page: SlotsPage | null | undefined): "ok" | "attention" | "missing" | "empty" {
  if (!page) return "empty";
  if (page.slots.some(isGap)) return "missing";
  return page.slots.some((s) => s.state === "differs") ? "attention" : "ok";
}

function shown(s: SlotRow): ReactNode {
  if (s.arms.length > 0) {
    return (
      <ul className="dr-list dr-small" data-testid={`slot-arms-${s.slot_id}`}>
        {s.arms.map((a) => <li key={a.arm}>{a.arm}: {a.value}{a.default ? " (nobody chose it from the data)" : ""}</li>)}
      </ul>
    );
  }
  if (s.value === null || s.value === undefined) return "–";
  const v = Array.isArray(s.value) ? s.value.map((x) => x ?? "–").join(" · ") : String(s.value);
  return s.unit ? `${v} ${s.unit}` : v;
}

function Chip({ slot }: { slot: SlotRow }) {
  const red = isGap(slot);
  return (
    <span className={`dr-status ${red ? "missing" : STATE_CLASS[slot.state]}`} data-status={red ? "missing" : slot.state}
          data-testid={`slot-state-${slot.slot_id}`}>
      <span className="dr-status-dot" aria-hidden />{STATE[slot.state]}{red ? `, required${slot.required_routes.includes("any") ? "" : ` for ${slot.required_routes.join(" / ").replace(/_/g, " ")}`}` : ""}
    </span>
  );
}

function valueWords(o: Pick<Option, "value" | "unit">): string {
  return o.unit ? `${o.value} ${o.unit}` : String(o.value);
}

function Source({ o }: { o: Option }) {
  const href = o.url || (o.doi ? `https://doi.org/${o.doi}` : "");
  return href ? <a href={href} target="_blank" rel="noreferrer">{o.source}</a> : <>{o.source}</>;
}

/** A slot's review: the outcome, the values side by side with their sources, and [Accept] / pick one. */
function ReviewCell({ slot, review, projectId }: { slot: SlotRow; review: Review; projectId: string }) {
  const { run, busy } = useMutation();
  const [picking, setPicking] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const params = { project_id: projectId };
  const choose = async (option: string, reason: string) => {
    const got = await run(() => send("post", CHOOSE, { ...params, slot_id: slot.slot_id }, { option, reason }),
                          { write: (data, c) => put(c, [SLOTS, params, {}], data), reads: [ROOM] });
    setProblem(got.problem);
    if (!got.problem) setPicking(null);
  };
  const chosen = review.options.find((o) => o.id === review.chosen);
  const id = (o: Option) => `slot-option-${slot.slot_id}-${o.id}`;
  return (
    <div className="dr-slot-review" data-testid={`slot-review-${slot.slot_id}`}>
      {review.outcome && (
        <span className={`dr-status ${OUTCOME_CLASS[review.outcome] ?? "entered"}`} data-status={review.outcome}
              data-testid={`slot-outcome-${slot.slot_id}`} title={review.reason}>
          <span className="dr-status-dot" aria-hidden />{OUTCOME[review.outcome] ?? review.outcome}
        </span>
      )}
      <ul className="dr-list dr-slot-options">
        {review.options.map((o) => (
          <li key={o.id} data-testid={id(o)} data-offered={o.offered ? "yes" : "no"}>
            <strong>{valueWords(o)}</strong> <span className="muted dr-small">· <Source o={o} />{o.id === review.suggested ? " · suggested" : ""}</span>
            {o.note && <div className="muted dr-small">{o.note}</div>}
            {!o.offered && <div className="muted dr-small" data-testid={`${id(o)}-why-not`}>Not offered: {o.why_not}</div>}
            {o.offered && review.settle_here && review.chosen !== o.id && (
              o.id === review.suggested ? (
                <>
                  <button type="button" className="btn primary" disabled={busy} onClick={() => void choose(o.id, "")}
                          aria-describedby={`${id(o)}-accept-says`} data-testid={`${id(o)}-accept`}>Accept</button>
                  <span id={`${id(o)}-accept-says`} className="sr-only">accepts the suggested value; no reason is recorded</span>
                </>
              ) : picking === o.id ? (
                <div className="dr-reasons" role="group" aria-label="Why this value">
                  <span className="dr-reasons-label">Why this value</span>
                  <div className="dr-seg">
                    {PICK_REASONS.map((r, i) => (
                      <button key={r} type="button" disabled={busy} onClick={() => void choose(o.id, r)}
                              data-testid={`${id(o)}-reason-${i}`}>{r}</button>
                    ))}
                  </div>
                </div>
              ) : (
                <>
                  <button type="button" className="btn" disabled={busy}
                          onClick={() => (review.suggested ? setPicking(o.id) : void choose(o.id, ""))}
                          aria-describedby={review.suggested ? undefined : `${id(o)}-accept-says`}
                          data-testid={`${id(o)}-pick`}>{review.suggested ? "Pick this one" : "Accept"}</button>
                  {!review.suggested && <span id={`${id(o)}-accept-says`} className="sr-only">accepts this value; no reason is recorded</span>}
                </>
              )
            )}
          </li>
        ))}
      </ul>
      {chosen && (
        <p className="dr-small" data-testid={`slot-chosen-${slot.slot_id}`}>
          Chosen by {review.chosen_by}: {valueWords(chosen)} ({chosen.source}){review.chosen_reason ? `, ${review.chosen_reason}` : ""}
        </p>
      )}
      {review.chosen === "study" && (
        <p className="dr-small" data-testid={`slot-chosen-${slot.slot_id}`}>
          The study record's value kept by {review.chosen_by}{review.chosen_reason ? `: ${review.chosen_reason}` : ""}
        </p>
      )}
      {review.lands === "decision" && review.settle_here && (
        <p className="muted dr-small" data-testid={`slot-lands-${slot.slot_id}`}>{review.settle_note}</p>
      )}
      {review.study.length > 0 && (
        <ul className="dr-list dr-small" data-testid={`slot-study-${slot.slot_id}`}>
          {review.study.map((v) => (
            <li key={v.arm} data-differs={v.differs ? "yes" : "no"}>
              Study record {v.arm}: {v.value}{v.differs ? " (differs from your choice)" : ""}
            </li>
          ))}
        </ul>
      )}
      {review.study_differs && (
        <div className="banner warn" role="status" data-testid={`slot-study-differs-${slot.slot_id}`}>
          The study record holds another value: the send waits until you settle it. Keep the study record's value, or
          change the study.
          <div className="dr-seg">
            {STUDY_REASONS.map((r, i) => (
              <button key={r} type="button" disabled={busy} onClick={() => void choose("study", r)}
                      data-testid={`slot-keep-study-${slot.slot_id}-${i}`}>Keep the study record's: {r}</button>
            ))}
          </div>
        </div>
      )}
      {!review.settle_here && review.settle_note && <p className="muted dr-small">{review.settle_note}</p>}
      {review.flags.length > 0 && <ul className="dr-list dr-small">{review.flags.map((f) => <li key={f}>{f}</li>)}</ul>}
      {problem && <div className="banner err" role="alert">{problem}</div>}
    </div>
  );
}

function VerifyButton({ projectId, page }: { projectId: string; page: SlotsPage }) {
  const { run, busy } = useMutation();
  const [problem, setProblem] = useState<string | null>(null);
  if (!page.slots.some((s) => s.review)) return null;
  const params = { project_id: projectId };
  return (
    <>
      <button type="button" className="btn" disabled={busy || page.verifying} data-testid="slots-verify"
              onClick={async () => {
                const got = await run(() => send("post", VERIFY, params, {}), { write: (data, c) => put(c, [SLOTS, params, {}], data) });
                setProblem(got.problem);
              }}>
        {page.verifying ? "Checking public sources…" : "Check against public sources"}
      </button>
      {problem && <div className="banner err" role="alert">{problem}</div>}
    </>
  );
}

export function SlotMap({ projectId }: { projectId: string }) {
  const page = useResource(SLOTS, { project_id: projectId }, { poll: (d) => d.verifying });
  if (page.problem) return <div className="banner err" role="alert">{page.problem}</div>;
  if (!page.data) return <p className="muted">Reading the model inputs…</p>;
  const { slots } = page.data;
  const gaps = slots.filter(isGap);
  const blocks = [...new Set(slots.map((s) => s.building_block))];
  const reviewing = slots.some((s) => s.review);
  const waiting = slots.filter((s) => s.review?.settle_here && !s.review.chosen && s.review.options.some((o) => o.offered)).length;
  return (
    <>
      {reviewing && (
        <Card title="Review" testId="slot-review" aside={<VerifyButton projectId={projectId} page={page.data} />}>
          <p className="dr-lede" data-testid="slot-review-waiting">
            {waiting === 0 ? "No value the slot agents found waits for you."
              : `${waiting} ${waiting === 1 ? "value" : "values"} the slot agents found ${waiting === 1 ? "waits" : "wait"} for you: accept the suggested value, or pick the other of two.`}
            {" "}Your choice goes to the model inputs as yours, with its source; nothing the agents find goes there without it.
          </p>
        </Card>
      )}
      <Card title="Gaps" testId="slot-gaps"
            aside={<span className="muted dr-small">catalog {page.data.catalog_version}, {page.data.catalog_status.toLowerCase()}</span>}>
        <p className="muted dr-small" data-testid="slot-routes">
          Routes {page.data.routes.join(", ").replace(/_/g, " ")} ({page.data.routes_from})
          {page.data.questions.length > 0 ? `; question ${page.data.questions.join(", ").replace(/_/g, " ")}` : ""}. Inputs&apos; readiness reads the same gate.
        </p>
        {gaps.length === 0 ? <Nothing>Every required input has a value or a PK-Sim default.</Nothing> : (
          <ul className="dr-gaps">
            {gaps.map((s) => (
              <li key={s.slot_id} className="dr-gap" data-testid={`slot-gap-${s.slot_id}`}>
                <span className="dr-status missing"><span className="dr-status-dot" aria-hidden />{s.label} · empty</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
      {blocks.map((b) => (
        <Card key={b} title={BLOCKS[b] ?? b} testId={`slots-${b}`}>
          <Table label={`${BLOCKS[b] ?? b} inputs`} head={["Input", "State", "Value", "Source", "Why"]}>
            {slots.filter((s) => s.building_block === b).map((s) => (
              <Fragment key={s.slot_id}>
                <Row testId={`slot-${s.slot_id}`} highlight={isGap(s)} cells={[
                  s.label, <Chip key="c" slot={s} />, shown(s), s.source_ref ?? "–",
                  s.gate === "listed" || s.gate === "met" ? s.gate_line : s.reason]} />
                {s.review && (
                  <tr className="dr-detail"><td colSpan={5}><ReviewCell slot={s} review={s.review} projectId={projectId} /></td></tr>
                )}
              </Fragment>
            ))}
          </Table>
        </Card>
      ))}
    </>
  );
}
