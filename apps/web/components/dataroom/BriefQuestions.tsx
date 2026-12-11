"use client";

// The brief's question fields in the Data room (T18b-2; parity v2 S1b, S2b to S2d, S7a, S8): the drug's identity, the
// BCS class, each field's Confirm with its source chip, the open questions (Answer, "Accept as a limitation"), "Read the
// proposal again" and "Confirm all N drafts". The same brief, calls and rules as Start (no second write path); the pieces
// are Start's own. Since `/start` leads here (UX-25, parity v2 S7b and S6): "Fill from the Data room", the one way to retry
// a brief redraft that failed after a send (the send's note points here), and who read the proposal (the intake agent's
// status). A value's source opens in the source peek (UX-03, ST-23).

import { useState } from "react";

import { BriefList } from "@/components/brief/BriefList";
import { IntakeStatus } from "@/components/brief/IntakeStatus";
import { useCitationPeek } from "@/components/brief/useCitationPeek";

import { Card } from "./kit";
import { Fields, HiddenMarks } from "@/components/start/Blocks";
import { QuestionRow } from "@/components/start/FieldRow";
import { useMayWrite } from "@/components/start/may-write";
import { narrow, send } from "@/lib/api";
import type { BriefView } from "@/lib/brief";
import { useMutation, useResource, type After } from "@/lib/hooks";
import { LINEAR_DRAFT, marks as startMarks, recordOf, type BriefChange } from "@/lib/start";

const BRIEF = "/api/v1/projects/{project_id}/brief" as const;
const BRIEF_CHANGED: After = {
  reads: [BRIEF, "/api/v1/projects/{project_id}/documents", "/api/v1/projects/{project_id}/steps",
          "/api/v1/projects/{project_id}/inputs", "/api/v1/projects/{project_id}/client-data", "/api/v1/projects/{project_id}/dataroom"],
  server: true,
};

const IDENTITY = ["drug.pubchem_cid", "drug.smiles"];
const OFF_SCREEN = ["drug.mw_free_base", "drug.inchikey"];
const DISPOSITION = ["drug.bcs_class"];
/** Fields other cards of the section (or a later task's) already show with their own questions. */
const ELSEWHERE = /^(scope\.|scenarios|drug\.modality|m15\.|acceptance\.)/;

export function BriefQuestions({ projectId }: { projectId: string }) {
  const page = useResource(BRIEF, { project_id: projectId }, { select: (d) => narrow<BriefView>(d), poll: (d) => d.extraction_running });
  const { run, busy } = useMutation();
  const [note, setNote] = useState<string | null>(null);
  const { open, peek } = useCitationPeek(projectId);
  const write = useMayWrite();     // read only (T92): Read again, Fill and Confirm all drawn disabled
  const view = page.data;
  if (page.problem) return <Card title="The drug and the brief" testId="brief-questions"><div className="banner err" role="alert">{page.problem}</div></Card>;
  if (!view) return null;

  async function save(changes: BriefChange[]): Promise<string | null> {
    const { problem } = await run(() => send("put", BRIEF, { project_id: projectId }, { changes }), BRIEF_CHANGED);
    return problem;
  }
  async function answer(questionId: string, text: string, status: "answered" | "accepted_as_limitation") {
    const { problem } = await run(() => send("post", "/api/v1/projects/{project_id}/brief/questions/{question_id}",
      { project_id: projectId, question_id: questionId }, { answer: text, status }), BRIEF_CHANGED);
    if (problem) setNote(problem);
  }
  // T5: a failed redraft after a stored send answers 200 with its note, shown as is
  async function readAgain() {
    const { data, problem } = await run(() => send("post", "/api/v1/projects/{project_id}/brief:extract", { project_id: projectId }, {}), BRIEF_CHANGED);
    setNote(problem ?? (data?.agents ? "The intake agent is reading the documents; the screen fills in as it finishes."
      : `${data?.problem ? `${data.problem}. ` : ""}Code read the proposal again; each draft waits for you below.`));
  }
  // S7b (UX-25): the room's confirmed question card and studies drafted into the brief, as on Start; a person's own value
  // is never overwritten. It retries a redraft that failed after a send (T5's note names this button).
  async function fillFromRoom() {
    const { data, problem } = await run(() => send("post", "/api/v1/projects/{project_id}/brief:from-dataroom", { project_id: projectId }, {}),
      BRIEF_CHANGED);
    if (problem || !data) {
      setNote(problem ?? "The Data room could not be read.");
      return;
    }
    const drafted = data.drafted.length;
    const kept = data.kept.length;
    setNote((drafted ? `The Data room drafted ${drafted} ${drafted === 1 ? "field" : "fields"} into the brief; each waits for you below.`
      : "Nothing new from the Data room: the brief already holds what it says.")
      + (kept ? ` ${kept} ${kept === 1 ? "value" : "values"} you or a document set ${kept === 1 ? "was" : "were"} kept.` : ""));
  }
  const drafts = [...new Set(view.start.issues.filter((i) => i.message.endsWith("confirm the draft, or change it")).map((i) => i.path))];
  async function confirmAll() {
    const problem = await save(drafts.map((path): BriefChange =>
      path === "scope.nonlinearity" && recordOf(view!, path).value === LINEAR_DRAFT ? { path, status: "NOT_APPLICABLE" }
        : { path, status: "CONFIRMED" }));
    if (problem) setNote(problem);
  }

  const marks = startMarks(view, answer);
  const shown = new Set([...IDENTITY, ...OFF_SCREEN, ...DISPOSITION]);
  const others = view.brief.questions.filter((q) => q.status === "open" && !shown.has(q.field) && !ELSEWHERE.test(q.field));
  return (
    <div data-testid="brief-questions" className="start-screen">
      <Card title="The drug and the brief" testId="brief-drug">
        <div className="row">
          <button type="button" className="btn" disabled={!write || busy || view.extraction_running} onClick={readAgain} data-testid="brief-read">
            {view.extraction_running ? "Reading the proposal…" : "Read the proposal again"}</button>
          {view.start.room?.confirmed_card && (
            <button type="button" className="btn" disabled={!write || busy || view.extraction_running} onClick={fillFromRoom}
                    data-testid="brief-fill-from-room"
                    title="Draft the question, applications, products, scenarios and populations the room's confirmed card and studies state">
              Fill from the Data room</button>
          )}
          {drafts.length > 1 && (
            <button type="button" className="btn" disabled={!write || busy} data-testid="brief-confirm-all" onClick={confirmAll}
                    title="Each draft is kept as it is shown, recorded as confirmed by you">
              Confirm all {drafts.length} drafts as shown</button>
          )}
        </div>
        {(note || view.extraction_running) && (
          <p className="start-notice muted" data-testid="brief-notice">
            {view.extraction_running ? "The intake agent is reading the documents; the screen fills in as it finishes." : note}</p>
        )}
        <IntakeStatus view={view} testId="brief-intake" />
        <div className="sb-rows">
          <div className="sb-row">
            <div className="sb-label">Drug</div>
            <div className="sb-value"><span className="sb-text" data-testid="brief-drug-name">{view.brief.drug_name}</span></div>
          </div>
        </div>
        <Fields view={view} paths={IDENTITY} save={save} open={open} marks={marks} confirmable={IDENTITY} />
        <HiddenMarks paths={OFF_SCREEN} marks={marks} />
        <h3 className="start-sub">The drug&apos;s disposition, as the proposal or the FDA label states it</h3>
        <Fields view={view} paths={DISPOSITION} save={save} open={open} marks={marks} confirmable={DISPOSITION} />
        {others.length > 0 && (
          <div data-testid="brief-other-questions">
            <h3 className="start-sub">Open questions on other brief fields</h3>
            {others.map((q) => <QuestionRow key={q.id} q={q} onAnswer={answer} />)}
          </div>
        )}
      </Card>
      {/* T18c (I7a): the populations the proposal names, the same list and calls as Inputs' Individuals */}
      <BriefList projectId={projectId} group="populations" testId="room-populations"
                 fields={["kind", "age_range", "sex", "ethnicity", "impairment_class", "genotype", "species"]}
                 title="The populations the proposal names"
                 lede="The populations the predictions are made for; each study is simulated in its own individual." />
      {peek}
    </div>
  );
}
